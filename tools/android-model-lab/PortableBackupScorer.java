package org.humlocal.scorelab;

import android.util.JsonReader;
import android.util.JsonToken;
import android.util.JsonWriter;
import java.io.FilterInputStream;
import java.io.FilterOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.io.OutputStreamWriter;
import java.math.BigDecimal;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.util.Base64;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.function.BooleanSupplier;
import java.util.regex.Pattern;
import java.util.zip.CRC32;
import org.json.JSONException;

/** Copy a portable history backup and attach verified scores without reassigning its recordings. */
final class PortableBackupScorer {
    private static final int MAX_BYTES = PortableRecordingBackup.MAX_BACKUP_BYTES;
    private static final int MAX_REPORT_BYTES = PortableRecordingBackup.MAX_SCORE_BYTES;
    private static final int MAX_JSON_DEPTH = 128;
    // Even a maximum-size report is representable when every Base64 character uses a JSON Unicode escape.
    private static final int MAX_TOKEN_BYTES = 6 * (4 * ((MAX_REPORT_BYTES + 2) / 3)) + 2;
    private static final Set<String> DOCUMENT_FIELDS = Set.of(
            "format", "version", "people", "brush_assignments", "observations", "recordings", "warnings");
    private static final Set<String> PERSON_FIELDS = Set.of("id", "name");
    private static final Set<String> ASSIGNMENT_FIELDS = Set.of("brush_id", "person_id");
    private static final Set<String> OBSERVATION_FIELDS = Set.of(
            "id", "brush_id", "brush_name", "observed_start_unix_s", "motor_seconds", "person_id");
    private static final Set<String> RECORDING_FIELDS = Set.of(
            "brush_id", "brush_name", "saved_at_unix_s", "pending_count", "sha256", "frame_base64",
            "person_id", "checkup", "brush_model_code");
    private static final Set<String> CHECKUP_FIELDS = Set.of("report");
    private static final Pattern INTEGER = Pattern.compile("-?(?:0|[1-9][0-9]*)");

    interface Progress {
        void update(int processed);
    }

    static final class Result {
        final int recordings;
        final int scoresAdded;
        final int scoresKept;
        final int unsupported;
        final int failedScores;
        final int otherModel;
        final int unidentified;

        private Result(int recordings, int scoresAdded, int scoresKept, int unsupported, int failedScores,
                       int otherModel, int unidentified) {
            this.recordings = recordings;
            this.scoresAdded = scoresAdded;
            this.scoresKept = scoresKept;
            this.unsupported = unsupported;
            this.failedScores = failedScores;
            this.otherModel = otherModel;
            this.unidentified = unidentified;
        }
    }

    private final JsonReader reader;
    private final JsonWriter writer;
    private final PortableRecordingBackup.Score model;
    private final boolean includeUnidentified;
    private final BooleanSupplier stopRequested;
    private final Set<UUID> people = new HashSet<>();
    private final Set<UUID> owners = new HashSet<>();
    private final Set<UUID> assignedBrushes = new HashSet<>();
    private final Set<UUID> observations = new HashSet<>();
    private final Set<String> recordingIDs = new HashSet<>();
    private int recordings;
    private int scoresAdded;
    private int scoresKept;
    private int unsupported;
    private int failedScores;
    private int otherModel;
    private int unidentified;

    private PortableBackupScorer(InputStream input, OutputStream output, PortableRecordingBackup.Score model,
                                 boolean includeUnidentified, BooleanSupplier stopRequested) {
        reader = new JsonReader(new InputStreamReader(new BoundedInput(input), StandardCharsets.UTF_8.newDecoder()));
        writer = new JsonWriter(new OutputStreamWriter(new BoundedOutput(output), StandardCharsets.UTF_8.newEncoder()));
        this.model = model;
        this.includeUnidentified = includeUnidentified;
        this.stopRequested = stopRequested;
    }

    /** Both streams belong to the caller. Use a staged output that can be discarded on failure. */
    static Result score(InputStream input, OutputStream output, PortableRecordingBackup.Score model,
                        boolean includeUnidentified, BooleanSupplier stopRequested, Progress progress)
            throws IOException, JSONException, InterruptedException {
        try {
            return new PortableBackupScorer(input, output, model, includeUnidentified, stopRequested).transform(progress);
        } catch (IllegalStateException | NumberFormatException malformed) {
            throw new IOException("The history file contains invalid JSON or an unexpected field type.", malformed);
        }
    }

    private Result transform(Progress progress) throws IOException, JSONException, InterruptedException {
        checkStopped();
        Set<String> fields = new HashSet<>();
        reader.beginObject();
        writer.beginObject();
        while (reader.hasNext()) {
            checkStopped();
            String key = readKey(fields);
            writer.name(key);
            switch (key) {
                case "format":
                    String format = string();
                    if (!PortableRecordingBackup.FORMAT.equals(format)) {
                        throw new IOException("Choose a version 1 Hum Coach history backup.");
                    }
                    writer.value(format);
                    break;
                case "version":
                    int version = integer("The history format version must be a JSON integer.");
                    if (version != PortableRecordingBackup.VERSION) {
                        throw new IOException("Choose a version 1 Hum Coach history backup.");
                    }
                    writer.value(version);
                    break;
                case "people":
                case "brush_assignments":
                case "observations":
                    transferHistoryRows(key);
                    break;
                case "recordings":
                    reader.beginArray();
                    writer.beginArray();
                    while (reader.hasNext()) {
                        scoreRecording();
                        progress.update(++recordings);
                    }
                    reader.endArray();
                    writer.endArray();
                    break;
                case "warnings":
                    reader.beginArray();
                    writer.beginArray();
                    while (reader.hasNext()) {
                        checkStopped();
                        writer.value(name(string()));
                    }
                    reader.endArray();
                    writer.endArray();
                    break;
                default:
                    transferValue(1);
            }
        }
        reader.endObject();
        if (reader.peek() != JsonToken.END_DOCUMENT || !fields.containsAll(DOCUMENT_FIELDS)) {
            throw new IOException("The Hum Coach history backup is incomplete or has trailing data.");
        }
        if (!people.containsAll(owners)) {
            throw new IOException("A history assignment refers to a missing family member.");
        }
        checkStopped();
        writer.endObject();
        writer.flush();
        return new Result(recordings, scoresAdded, scoresKept, unsupported, failedScores, otherModel, unidentified);
    }

    private void transferHistoryRows(String field) throws IOException, InterruptedException {
        Set<String> shape;
        switch (field) {
            case "people": shape = PERSON_FIELDS; break;
            case "brush_assignments": shape = ASSIGNMENT_FIELDS; break;
            default: shape = OBSERVATION_FIELDS;
        }
        reader.beginArray();
        writer.beginArray();
        while (reader.hasNext()) {
            writer.beginObject();
            Map<String, Object> row = transferRow(shape, false);
            if (shape == PERSON_FIELDS) {
                unique(people, uuid(row.get("id")), "person");
                name(row.get("name"));
            } else if (shape == ASSIGNMENT_FIELDS) {
                unique(assignedBrushes, uuid(row.get("brush_id")), "brush assignment");
                owners.add(uuid(row.get("person_id")));
            } else {
                unique(observations, uuid(row.get("id")), "observation");
                uuid(row.get("brush_id"));
                name(row.get("brush_name"));
                timestamp(row.get("observed_start_unix_s"));
                if (!(row.get("motor_seconds") instanceof BigDecimal)
                        || !Double.isFinite(((BigDecimal) row.get("motor_seconds")).doubleValue())
                        || ((BigDecimal) row.get("motor_seconds")).signum() < 0) {
                    throw new IOException("A history observation has an invalid duration.");
                }
                owner(row);
            }
            writer.endObject();
        }
        reader.endArray();
        writer.endArray();
    }

    private void scoreRecording() throws IOException, JSONException, InterruptedException {
        writer.beginObject();
        Map<String, Object> row = transferRow(RECORDING_FIELDS, true);
        UUID brush = uuid(row.get("brush_id"));
        name(row.get("brush_name"));
        timestamp(row.get("saved_at_unix_s"));
        owner(row);
        Object pending = row.get("pending_count");
        if (!(pending instanceof Integer) || (Integer) pending <= 0 || (Integer) pending > Short.MAX_VALUE) {
            throw new IOException("A saved recording has an invalid pending count.");
        }
        byte[] frame = binary(row.get("frame_base64"), StoredScorer.MAX_FRAME_BYTES);
        verifyFrame(frame);
        String sha = StoredRecordingStore.sha256(frame);
        Object declared = row.get("sha256");
        if (!(declared instanceof String) || !sha.equalsIgnoreCase((String) declared)) {
            throw new IOException("A saved recording failed its SHA-256 check.");
        }
        unique(recordingIDs, brush + "-" + sha, "recording");
        boolean existingScore = row.get("checkup") != null;
        Integer modelCode = (Integer) row.get("brush_model_code");
        if (modelCode != null && modelCode != PortableRecordingBackup.HE1_MODEL_CODE) {
            if (existingScore) {
                throw new IOException("A Hum Electric check-up is attached to a recording marked as a different brush model.");
            }
            otherModel++;
            finishUnscored(row);
            return;
        }
        if (modelCode == null && !existingScore && !includeUnidentified) {
            unidentified++;
            finishUnscored(row);
            return;
        }

        int motorOnMs;
        try {
            motorOnMs = StoredScorer.motorOnMilliseconds(frame);
        } catch (IOException unknown) {
            if (existingScore) {
                throw new IOException("A check-up is attached to an unsupported original.", unknown);
            }
            unsupported++;
            finishUnscored(row);
            return;
        }
        long timestamp = Integer.toUnsignedLong(ByteBuffer.wrap(frame).order(ByteOrder.LITTLE_ENDIAN).getInt(6));
        if (existingScore) {
            PortableRecordingBackup.verifyReport(sha, timestamp, motorOnMs, binary(row.get("checkup"), MAX_REPORT_BYTES));
            scoresKept++;
        } else {
            checkStopped();
            String report = null;
            try {
                report = PortableRecordingBackup.encodeReport(sha, timestamp, motorOnMs, model.score(frame));
            } catch (InterruptedException stopped) {
                throw stopped;
            } catch (Exception | LinkageError unavailable) {
                failedScores++;
            }
            checkStopped();
            if (report == null) {
                retainNullCheckup(row);
            } else {
                writer.name("checkup").beginObject().name("report").value(report).endObject();
                scoresAdded++;
            }
        }
        writer.endObject();
    }

    private void finishUnscored(Map<String, Object> row) throws IOException {
        retainNullCheckup(row);
        writer.endObject();
    }

    private void retainNullCheckup(Map<String, Object> row) throws IOException {
        if (row.containsKey("checkup")) {
            writer.name("checkup").nullValue();
        }
    }

    /** Copy a schema row, keeping only its known scalar members in memory. The writer is already in the object. */
    private Map<String, Object> transferRow(Set<String> shape, boolean recording)
            throws IOException, InterruptedException {
        Map<String, Object> captured = new HashMap<>();
        Set<String> fields = new HashSet<>();
        reader.beginObject();
        while (reader.hasNext()) {
            checkStopped();
            String key = readKey(fields);
            if (recording && "checkup".equals(key)) {
                if (reader.peek() == JsonToken.NULL) {
                    reader.nextNull();
                    captured.put(key, null);
                } else {
                    writer.name(key).beginObject();
                    Map<String, Object> checkup = transferRow(CHECKUP_FIELDS, false);
                    writer.endObject();
                    Object report = checkup.get("report");
                    if (!(report instanceof String)) {
                        throw new IOException("A saved check-up has no report.");
                    }
                    captured.put(key, report);
                }
            } else {
                writer.name(key);
                if (shape.contains(key)) {
                    if (recording && "pending_count".equals(key)) {
                        int pending = integer("A pending count must be a JSON integer.");
                        writer.value(pending);
                        captured.put(key, pending);
                    } else if (recording && "brush_model_code".equals(key) && reader.peek() != JsonToken.NULL) {
                        String error = "A brush model code must be a JSON integer from 0 through 255.";
                        int modelCode = integer(error);
                        if (modelCode < 0 || modelCode > 255) {
                            throw new IOException(error);
                        }
                        writer.value(modelCode);
                        captured.put(key, modelCode);
                    } else {
                        captured.put(key, transferScalar());
                    }
                } else {
                    transferValue(3);
                }
            }
        }
        reader.endObject();
        return captured;
    }

    private void transferValue(int depth) throws IOException, InterruptedException {
        if (depth > MAX_JSON_DEPTH) {
            throw new IOException("The history JSON exceeds the nesting limit.");
        }
        checkStopped();
        switch (reader.peek()) {
            case BEGIN_OBJECT:
                Set<String> fields = new HashSet<>();
                reader.beginObject();
                writer.beginObject();
                while (reader.hasNext()) {
                    writer.name(readKey(fields));
                    transferValue(depth + 1);
                }
                reader.endObject();
                writer.endObject();
                break;
            case BEGIN_ARRAY:
                reader.beginArray();
                writer.beginArray();
                while (reader.hasNext()) {
                    transferValue(depth + 1);
                }
                reader.endArray();
                writer.endArray();
                break;
            default:
                transferScalar();
        }
    }

    private Object transferScalar() throws IOException {
        switch (reader.peek()) {
            case STRING:
                String text = reader.nextString();
                writer.value(text);
                return text;
            case NUMBER:
                BigDecimal number = new BigDecimal(reader.nextString());
                writer.value(number);
                return number;
            case BOOLEAN:
                boolean flag = reader.nextBoolean();
                writer.value(flag);
                return flag;
            case NULL:
                reader.nextNull();
                writer.nullValue();
                return null;
            default:
                throw new IOException("A history field should contain a scalar value.");
        }
    }

    private String readKey(Set<String> fields) throws IOException {
        String key = reader.nextName();
        if (!fields.add(key)) {
            throw new IOException("The history backup repeats a JSON field.");
        }
        return key;
    }

    private String string() throws IOException {
        if (reader.peek() != JsonToken.STRING) {
            throw new IOException("A history field should contain text.");
        }
        return reader.nextString();
    }

    private int integer(String error) throws IOException {
        if (reader.peek() == JsonToken.NUMBER) {
            String number = reader.nextString();
            if (INTEGER.matcher(number).matches()) {
                return Integer.parseInt(number);
            }
        }
        throw new IOException(error);
    }

    private void owner(Map<String, Object> row) throws IOException {
        if (row.get("person_id") != null) {
            owners.add(uuid(row.get("person_id")));
        }
    }

    private static UUID uuid(Object value) throws IOException {
        if (value instanceof String && ((String) value).length() == 36) {
            try {
                UUID id = UUID.fromString((String) value);
                if (id.toString().equalsIgnoreCase((String) value)) {
                    return id;
                }
            } catch (IllegalArgumentException invalid) {
                // Report invalid and missing identities consistently.
            }
        }
        throw new IOException("The history backup contains an invalid or missing identity.");
    }

    private static <T> void unique(Set<T> values, T value, String kind) throws IOException {
        if (!values.add(value)) {
            throw new IOException("The history backup contains a duplicate " + kind + ".");
        }
    }

    private static String name(Object value) throws IOException {
        if (!(value instanceof String) || ((String) value).codePoints()
                .allMatch(character -> Character.isWhitespace(character) || Character.isSpaceChar(character))) {
            throw new IOException("A history name or notice is empty or missing.");
        }
        return (String) value;
    }

    private static void timestamp(Object value) throws IOException {
        if (value instanceof BigDecimal) {
            double seconds = ((BigDecimal) value).doubleValue();
            if (seconds >= -62_135_596_800L && seconds < 253_402_300_800L) {
                return;
            }
        }
        throw new IOException("A history date is outside the portable calendar range.");
    }

    private static byte[] binary(Object value, int maximum) throws IOException {
        if (value instanceof String) {
            String text = (String) value;
            if (text.length() <= 4 * ((maximum + 2) / 3)) {
                try {
                    byte[] raw = Base64.getDecoder().decode(text);
                    if (raw.length <= maximum && Base64.getEncoder().encodeToString(raw).equals(text)) {
                        return raw;
                    }
                } catch (IllegalArgumentException invalid) {
                    // Let the shared error cover invalid encoding as well as out-of-range lengths.
                }
            }
        }
        throw new IOException("A history recording or report has invalid Base64 or exceeds the size limit.");
    }

    /** A portable original can be CRC-valid even when the HE1 model does not support its layout. */
    private static void verifyFrame(byte[] frame) throws IOException {
        int payloadEnd = frame.length - Integer.BYTES;
        ByteBuffer bytes = ByteBuffer.wrap(frame).order(ByteOrder.LITTLE_ENDIAN);
        if (frame.length < 10 || bytes.getInt(2) != frame.length - 10) {
            throw new IOException("A saved recording has an invalid frame length.");
        }
        CRC32 crc = new CRC32();
        crc.update(frame, 0, payloadEnd);
        if ((int) crc.getValue() != bytes.getInt(payloadEnd)) {
            throw new IOException("A saved recording failed its CRC32 check.");
        }
    }

    private void checkStopped() throws InterruptedException {
        if (stopRequested.getAsBoolean() || Thread.currentThread().isInterrupted()) {
            throw new InterruptedException("Stopped checking the history backup.");
        }
    }

    private static final class BoundedInput extends FilterInputStream {
        private int remaining = MAX_BYTES;
        private int tokenBytes;
        private boolean quoted;
        private boolean escaped;

        BoundedInput(InputStream in) { super(in); }

        @Override public int read() throws IOException {
            int next = in.read();
            if (next != -1) {
                count(1);
                inspect(next);
            }
            return next;
        }

        @Override public int read(byte[] bytes, int offset, int length) throws IOException {
            int read = in.read(bytes, offset, Math.min(length, remaining + 1));
            if (read > 0) {
                count(read);
                for (int i = offset; i < offset + read; i++) {
                    inspect(Byte.toUnsignedInt(bytes[i]));
                }
            }
            return read;
        }

        private void count(int size) throws IOException {
            if (size > remaining) {
                throw new IOException("The input history exceeds the 128 MiB limit.");
            }
            remaining -= size;
        }

        private void inspect(int next) throws IOException {
            if (quoted) {
                if (next < 0x20) {
                    throw new IOException("A history text field contains an invalid control character.");
                }
                if (escaped) {
                    escaped = false;
                } else if (next == '\\') {
                    escaped = true;
                } else if (next == '"') {
                    quoted = false;
                }
            } else {
                switch (next) {
                    case '"': quoted = true; tokenBytes = 0; break;
                    case ' ': case '\r': case '\n': case '\t': case '{': case '}': case '[': case ']':
                    case ':': case ',': tokenBytes = 0; return;
                    default:
                }
            }
            if (++tokenBytes > MAX_TOKEN_BYTES) {
                throw new IOException("A history JSON field exceeds the supported size limit.");
            }
        }
    }

    private static final class BoundedOutput extends FilterOutputStream {
        private int remaining = MAX_BYTES;

        BoundedOutput(OutputStream out) { super(out); }

        @Override public void write(int value) throws IOException {
            reserve(1);
            out.write(value);
        }

        @Override public void write(byte[] bytes, int offset, int length) throws IOException {
            reserve(length);
            out.write(bytes, offset, length);
        }

        private void reserve(int length) throws IOException {
            if (length > remaining) {
                throw new IOException("The scored history exceeds the 128 MiB restore limit.");
            }
            remaining -= length;
        }
    }
}
