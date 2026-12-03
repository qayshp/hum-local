package org.humlocal.scorelab;

import android.content.ContentResolver;
import android.content.Context;
import android.net.Uri;
import android.util.Log;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

/** Imports the original archived engine through Android's user-selected document URI. */
final class CoachArchive {
    private static final String BASE = "archive.apk";
    private static final String NATIVE = "libkml_jni.so";
    private static final long XAPK_BYTES = 69_005_273;
    private static final long BASE_BYTES = 65_672_807;
    private static final long SPLIT_BYTES = 2_417_138;
    private static final long NATIVE_BYTES = 7_962_440;
    private static final String XAPK_SHA = "0c8c8524a814031d48f1f75770d77c30ed79854cb03372f90ad7d1ae07f9bd45";
    private static final String BASE_SHA = "f7e4677083c90eaa36d0aefb34da4cb2c566e81a991f117dbbddabb2434f026a";
    private static final String SPLIT_SHA = "cc61dfe06cc797f1fc399f5b15a5d15fe6305ee99be03d35de0dd637ff3fcd6d";
    private static final String NATIVE_SHA = "869e4da994adf90996a766dd61c98581228d002fafe0004e526e162d2b1f4da2";

    private CoachArchive() {}

    static File directory(Context context) {
        return new File(context.getNoBackupFilesDir(), "coach-engine-2.27.0");
    }

    static boolean isReady(Context context) {
        Path directory = directory(context).toPath();
        return Files.isDirectory(directory, LinkOption.NOFOLLOW_LINKS)
                && matches(directory.resolve(BASE), BASE_BYTES, BASE_SHA)
                && matches(directory.resolve(NATIVE), NATIVE_BYTES, NATIVE_SHA);
    }

    static synchronized void importArchive(Context context, Uri source) throws IOException {
        if (source == null || !ContentResolver.SCHEME_CONTENT.equals(source.getScheme())) {
            throw new IOException("Select the original Colgate Connect 2.27.0 XAPK in Android Files.");
        }
        Path destination = directory(context).toPath();
        Path staging = Files.createTempDirectory(destination.getParent(), ".coach-engine-import-");
        Path archive = staging.resolve("selected.xapk");
        Path split = staging.resolve("arm64.apk");
        Path payload = staging.resolve("engine");
        try {
            try (InputStream input = context.getContentResolver().openInputStream(source)) {
                if (input == null) {
                    throw new IOException("Android could not open the selected archive.");
                }
                copy(input, archive, XAPK_BYTES, XAPK_SHA, "the Colgate Connect 2.27.0 XAPK");
            } catch (SecurityException error) {
                throw new IOException("Android no longer grants access to the selected archive.", error);
            }
            Files.createDirectory(payload);
            try (ZipFile zip = new ZipFile(archive.toFile())) {
                extract(zip, "com.colgate.hum.apk", payload.resolve(BASE), BASE_BYTES, BASE_SHA);
                extract(zip, "config.arm64_v8a.apk", split, SPLIT_BYTES, SPLIT_SHA);
            }
            try (ZipFile zip = new ZipFile(split.toFile())) {
                extract(zip, "lib/arm64-v8a/" + NATIVE, payload.resolve(NATIVE), NATIVE_BYTES, NATIVE_SHA);
            }
            if (!isReady(context)) {
                activate(payload, destination, staging.getFileName().toString());
            }
        } finally {
            for (Path temporary : new Path[] {payload.resolve(BASE), payload.resolve(NATIVE), payload, split,
                                              archive, staging}) {
                try {
                    Files.deleteIfExists(temporary);
                } catch (IOException cleanupError) {
                    Log.w("HumScoreLab", "Could not remove an archive import temporary file");
                }
            }
        }
    }

    private static void activate(Path payload, Path destination, String stagingName) throws IOException {
        // Keep an unusable prior import intact. A verified prior import never reaches this branch.
        Path previous = null;
        if (Files.exists(destination, LinkOption.NOFOLLOW_LINKS)) {
            previous = destination.resolveSibling(stagingName + "-unusable");
            Files.move(destination, previous, StandardCopyOption.ATOMIC_MOVE);
        }
        try {
            Files.move(payload, destination, StandardCopyOption.ATOMIC_MOVE);
        } catch (IOException error) {
            if (previous != null) {
                try {
                    Files.move(previous, destination, StandardCopyOption.ATOMIC_MOVE);
                } catch (IOException restoreError) {
                    error.addSuppressed(restoreError);
                }
            }
            throw error;
        }
    }

    private static void extract(ZipFile zip, String name, Path destination, long bytes, String sha)
            throws IOException {
        ZipEntry entry = zip.getEntry(name);
        if (entry == null || entry.isDirectory() || entry.getSize() != bytes) {
            throw new IOException("Missing or unexpected archive member " + name);
        }
        try (InputStream input = zip.getInputStream(entry)) {
            copy(input, destination, bytes, sha, name);
        }
    }

    private static void copy(InputStream input, Path destination, long bytes, String sha, String label)
            throws IOException {
        File file = destination.toFile();
        MessageDigest hash = sha256();
        try (FileOutputStream output = new FileOutputStream(file)) {
            // Android 14+ requires the dynamically loaded source to be read-only before writing.
            if (!file.setReadOnly()) {
                throw new IOException("Could not protect the imported archive copy.");
            }
            byte[] buffer = new byte[65536];
            long remaining = bytes;
            while (remaining > 0) {
                int count = input.read(buffer, 0, (int) Math.min(remaining, buffer.length));
                if (count < 0) {
                    throw new IOException("Incomplete copy of " + label + ".");
                }
                output.write(buffer, 0, count);
                hash.update(buffer, 0, count);
                remaining -= count;
            }
            if (input.read() != -1 || !sha.equals(HexFormat.of().formatHex(hash.digest()))) {
                throw new IOException("The selected file does not match " + label + ".");
            }
            output.getFD().sync();
        }
    }

    private static boolean matches(Path path, long bytes, String sha) {
        try {
            if (!Files.isRegularFile(path, LinkOption.NOFOLLOW_LINKS)
                    || path.toFile().canWrite() || Files.size(path) != bytes) {
                return false;
            }
            MessageDigest hash = sha256();
            try (InputStream input = Files.newInputStream(path)) {
                byte[] buffer = new byte[65536];
                for (int count; (count = input.read(buffer)) != -1;) {
                    hash.update(buffer, 0, count);
                }
            }
            return sha.equals(HexFormat.of().formatHex(hash.digest()));
        } catch (IOException | SecurityException error) {
            return false;
        }
    }

    private static MessageDigest sha256() {
        try {
            return MessageDigest.getInstance("SHA-256");
        } catch (NoSuchAlgorithmException error) {
            throw new IllegalStateException("Android did not provide SHA-256.", error);
        }
    }
}
