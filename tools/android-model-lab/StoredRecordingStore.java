package org.humlocal.scorelab;

import android.content.Context;
import android.util.AtomicFile;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.Comparator;
import java.util.HashSet;
import java.util.HexFormat;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Pattern;
import org.json.JSONException;
import org.json.JSONObject;
import org.json.JSONTokener;

/** App-private receipts containing the exact CRC-bearing Classic recording. */
final class StoredRecordingStore {
    private static final String DIRECTORY = "stored-recordings-v1";
    private static final String SUFFIX = ".json";
    private static final int MAX_BRUSH_NAME_CHARS = 248;
    private static final int MAX_RECEIPT_BYTES = 16 * 1024;
    private static final Pattern RECEIPT_ID = Pattern.compile("[a-f0-9]{64}-[a-f0-9]{64}");
    private static final Pattern BLUETOOTH_ADDRESS = Pattern.compile("(?i)(?:[a-f0-9]{2}[:-]){5}[a-f0-9]{2}");

    private StoredRecordingStore() {}

    static final class Entry {
        final String id;
        final String brushName;
        final byte[] frame;
        final long timestampSeconds;
        final int motorOnMs;
        final String sha256;
        final int pendingCount;
        final Long savedAtUnixSeconds;

        private Entry(String id, String brushName, byte[] frame, int motorOnMs, String sha256, int pendingCount,
                      Long savedAtUnixSeconds) {
            this.id = id;
            this.brushName = brushName;
            this.frame = frame;
            this.timestampSeconds = Integer.toUnsignedLong(
                    ByteBuffer.wrap(frame).order(ByteOrder.LITTLE_ENDIAN).getInt(6));
            this.motorOnMs = motorOnMs;
            this.sha256 = sha256;
            this.pendingCount = pendingCount;
            this.savedAtUnixSeconds = savedAtUnixSeconds;
        }
    }

    static synchronized Entry save(Context context, String brushIdentifier, String brushName,
                                   byte[] frame, int pendingCount) throws IOException {
        if (brushIdentifier == null || brushIdentifier.trim().isEmpty() || frame == null) {
            throw new IOException("The selected brush or recording is missing.");
        }
        checkedCount(pendingCount);
        byte[] original = frame.clone();
        StoredScorer.motorOnMilliseconds(original);
        String sha256 = sha256(original);
        String identity = "hum-local/android/brush/v1\0" + brushIdentifier.trim().toUpperCase(Locale.ROOT);
        String id = sha256(identity.getBytes(StandardCharsets.UTF_8)) + "-" + sha256;
        File directory = directory(context);
        Files.createDirectories(directory.toPath());
        File base = new File(directory, id + SUFFIX);
        AtomicFile destination = new AtomicFile(base);
        if (base.exists() || new File(base.getPath() + ".bak").exists()) {
            Entry existing = read(destination, id);
            if (!Arrays.equals(existing.frame, original)) {
                throw new IOException("The existing receipt does not contain the same original recording.");
            }
            return existing;
        }

        byte[] receipt;
        try {
            receipt = new JSONObject()
                    .put("version", 1)
                    .put("brush_name", displayName(brushName))
                    .put("pending_count", pendingCount)
                    .put("saved_at_unix_s", checkedSavedAt(Math.floorDiv(System.currentTimeMillis(), 1_000L)))
                    .put("frame", Base64.getEncoder().encodeToString(original))
                    .toString().getBytes(StandardCharsets.UTF_8);
        } catch (JSONException error) {
            throw new IOException("Could not encode the recording receipt.", error);
        }

        FileOutputStream output = destination.startWrite();
        try {
            output.write(receipt);
            output.getFD().sync();
            destination.finishWrite(output);
        } catch (IOException | RuntimeException error) {
            destination.failWrite(output);
            throw error;
        }
        Entry saved = read(destination, id);
        if (!Arrays.equals(saved.frame, original)) {
            throw new IOException("The saved recording could not be verified.");
        }
        return saved;
    }

    static synchronized Entry get(Context context, String id) throws IOException {
        if (id == null || !RECEIPT_ID.matcher(id).matches()) {
            throw new IOException("The recording receipt identifier is invalid.");
        }
        return read(new AtomicFile(new File(directory(context), id + SUFFIX)), id);
    }

    static synchronized List<Entry> all(Context context) throws IOException {
        List<Entry> entries = new ArrayList<>();
        for (String id : ids(context)) {
            entries.add(get(context, id));
        }
        entries.sort(Comparator.comparingLong((Entry entry) -> entry.timestampSeconds).reversed()
                .thenComparing(entry -> entry.id));
        return entries;
    }

    static synchronized List<String> ids(Context context) throws IOException {
        File directory = directory(context);
        List<String> ordered = new ArrayList<>();
        if (!directory.exists()) {
            return ordered;
        }
        String[] names = directory.list();
        if (names == null) {
            throw new IOException("Could not list saved brush recordings.");
        }
        Set<String> ids = new HashSet<>();
        for (String name : names) {
            // An interrupted first write only has a .new file and was never committed.
            String base = name.endsWith(SUFFIX + ".bak") ? name.substring(0, name.length() - 4) : name;
            if (!base.endsWith(SUFFIX)) {
                continue;
            }
            String id = base.substring(0, base.length() - SUFFIX.length());
            if (RECEIPT_ID.matcher(id).matches() && ids.add(id)) {
                ordered.add(id);
            }
        }
        ordered.sort(Comparator.naturalOrder());
        return ordered;
    }

    private static File directory(Context context) throws IOException {
        File files = context.getNoBackupFilesDir();
        if (files == null) {
            throw new IOException("Private app storage is unavailable.");
        }
        return new File(files, DIRECTORY);
    }

    private static Entry read(AtomicFile file, String id) throws IOException {
        byte[] bytes;
        try (FileInputStream input = file.openRead()) {
            bytes = input.readNBytes(MAX_RECEIPT_BYTES + 1);
        }
        if (bytes.length > MAX_RECEIPT_BYTES) {
            throw new IOException("A saved recording receipt exceeds the size limit.");
        }
        try {
            String text = StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(bytes)).toString();
            JSONTokener reader = new JSONTokener(text);
            Object value = reader.nextValue();
            if (!(value instanceof JSONObject) || reader.nextClean() != 0 || text.indexOf(0) >= 0) {
                throw new IOException("A saved recording receipt is invalid.");
            }
            JSONObject receipt = (JSONObject) value;
            Object name = receipt.opt("brush_name");
            Object original = receipt.opt("frame");
            if (!Integer.valueOf(1).equals(receipt.opt("version")) || !(name instanceof String)
                    || !displayName((String) name).equals(name) || !(original instanceof String)) {
                throw new IOException("A saved recording receipt has invalid metadata.");
            }
            int pendingCount = checkedCount(receipt.get("pending_count"));
            Long savedAtUnixSeconds = receipt.has("saved_at_unix_s")
                    ? checkedSavedAt(receipt.get("saved_at_unix_s")) : null;
            byte[] frame = Base64.getDecoder().decode((String) original);
            int motorOnMs = StoredScorer.motorOnMilliseconds(frame);
            String sha256 = sha256(frame);
            if (!id.endsWith("-" + sha256)) {
                throw new IOException("A saved recording does not match its fingerprint.");
            }
            return new Entry(id, (String) name, frame, motorOnMs, sha256, pendingCount, savedAtUnixSeconds);
        } catch (JSONException | IllegalArgumentException error) {
            throw new IOException("A saved recording receipt could not be decoded.", error);
        }
    }

    private static int checkedCount(Object count) throws IOException {
        if (!(count instanceof Integer) || (Integer) count < 1 || (Integer) count > Short.MAX_VALUE) {
            throw new IOException("The brush queue count is invalid.");
        }
        return (Integer) count;
    }

    static long checkedSavedAt(Object value) throws IOException {
        if (value instanceof Integer || value instanceof Long) {
            long seconds = ((Number) value).longValue();
            // Shared portable history uses Gregorian UTC years 1 through 9999.
            if (seconds >= -62_135_596_800L && seconds < 253_402_300_800L) {
                return seconds;
            }
        }
        throw new IOException("The recording save time is outside the portable calendar range.");
    }

    private static String displayName(String brushName) {
        String name = brushName == null ? "" : brushName.trim();
        return name.isEmpty() || name.length() > MAX_BRUSH_NAME_CHARS || BLUETOOTH_ADDRESS.matcher(name).find()
                ? "Hum Electric" : name;
    }

    static String sha256(byte[] bytes) throws IOException {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
        } catch (NoSuchAlgorithmException error) {
            throw new IOException("Could not verify the recording fingerprint.", error);
        }
    }
}
