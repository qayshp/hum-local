package org.humlocal.scorelab;

import android.content.Context;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.Base64;
import java.util.List;
import java.util.UUID;
import java.util.function.BooleanSupplier;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import org.json.JSONTokener;

/** Encode saved Android recordings in the shared version 1 history format. */
final class PortableRecordingBackup {
    static final String FORMAT = "hum-local-iphone-history";
    static final int VERSION = 1;
    static final int MAX_BACKUP_BYTES = 128 * 1024 * 1024;
    static final int MAX_SCORE_BYTES = 1_048_576;
    static final int HE1_MODEL_CODE = 6;
    private static final String SCORE_ENGINE = "Colgate Connect Android 2.27.0 ARM64";
    private static final String MISSING_SAVE_TIME =
            "This original had no recorded save time. The backup uses its export time for that field.";

    private PortableRecordingBackup() {}

    static JSONObject encode(StoredRecordingStore.Entry recording, StoredCheckup checkup)
            throws IOException, JSONException {
        JSONObject row = encodeRecording(recording, exportTime());
        if (checkup != null) {
            row.put("checkup", encodeCheckup(recording, checkup));
        }
        JSONArray warnings = new JSONArray();
        if (recording.savedAtUnixSeconds == null) {
            warnings.put(MISSING_SAVE_TIME);
        }
        return new JSONObject()
                .put("format", FORMAT)
                .put("version", VERSION)
                .put("people", new JSONArray())
                .put("brush_assignments", new JSONArray())
                .put("observations", new JSONArray())
                .put("recordings", new JSONArray().put(row))
                .put("warnings", warnings);
    }

    interface Score {
        StoredCheckup score(byte[] frame) throws Exception;
    }

    interface Progress {
        void update(int completed, int total);
    }

    static final class Result {
        final int recordings;
        final int scores;
        final int failedScores;
        final int missingSavedTimes;

        private Result(int recordings, int scores, int failedScores, int missingSavedTimes) {
            this.recordings = recordings;
            this.scores = scores;
            this.failedScores = failedScores;
            this.missingSavedTimes = missingSavedTimes;
        }
    }

    /** Write to a temporary file the caller can discard on error. Leaves the output open. */
    static Result writeLibrary(Context context, OutputStream output, Score score, BooleanSupplier stopRequested,
                               Progress progress) throws IOException, JSONException, InterruptedException {
        checkStopped(stopRequested);
        List<String> ids = StoredRecordingStore.ids(context);
        if (ids.isEmpty()) {
            throw new IOException("There are no saved recordings to back up.");
        }
        progress.update(0, ids.size());
        long exportedAt = exportTime();
        int remaining = write(output, "{\"format\":\"" + FORMAT + "\",\"version\":" + VERSION
                + ",\"people\":[],\"brush_assignments\":[],\"observations\":[],\"recordings\":[", MAX_BACKUP_BYTES);
        int completed = 0;
        int scores = 0;
        int failedScores = 0;
        int missingSavedTimes = 0;

        for (String id : ids) {
            checkStopped(stopRequested);
            StoredRecordingStore.Entry recording = StoredRecordingStore.get(context, id);
            JSONObject row = encodeRecording(recording, exportedAt);
            if (recording.savedAtUnixSeconds == null) {
                missingSavedTimes++;
            }
            if (score != null) {
                try {
                    StoredCheckup checkup = score.score(recording.frame.clone());
                    row.put("checkup", encodeCheckup(recording, checkup));
                    scores++;
                } catch (InterruptedException stopped) {
                    throw stopped;
                } catch (Exception | LinkageError unavailable) {
                    // A failed or mismatched check-up cannot invalidate the original recording.
                    failedScores++;
                }
            }
            checkStopped(stopRequested);
            if (completed > 0) {
                remaining = write(output, ",", remaining);
            }
            remaining = write(output, row.toString(0), remaining);
            progress.update(++completed, ids.size());
        }

        JSONArray warnings = new JSONArray();
        if (missingSavedTimes > 0) {
            warnings.put("The backup uses its export time for " + missingSavedTimes
                    + " original(s) that did not have a recorded save time.");
        }
        if (failedScores > 0) {
            warnings.put("The backup saved " + failedScores
                    + " original(s) without check-ups because their check-ups could not be verified.");
        }
        checkStopped(stopRequested);
        write(output, "],\"warnings\":" + warnings.toString(0) + "}", remaining);
        return new Result(completed, scores, failedScores, missingSavedTimes);
    }

    private static long exportTime() {
        return Math.floorDiv(System.currentTimeMillis(), 1_000L);
    }

    private static void checkStopped(BooleanSupplier stopRequested) throws InterruptedException {
        if (stopRequested.getAsBoolean() || Thread.currentThread().isInterrupted()) {
            throw new InterruptedException("Stopped preparing the recording backup.");
        }
    }

    private static int write(OutputStream output, String text, int remaining) throws IOException {
        byte[] bytes = text.getBytes(StandardCharsets.UTF_8);
        if (bytes.length > remaining) {
            throw new IOException("The recording backup exceeds the 128 MiB restore limit.");
        }
        output.write(bytes);
        return remaining - bytes.length;
    }

    private static JSONObject encodeRecording(StoredRecordingStore.Entry recording, long exportedAt)
            throws IOException, JSONException {
        // Recheck the exact bytes we will export, including the CRC in the original frame.
        byte[] frame = recording.frame.clone();
        StoredScorer.motorOnMilliseconds(frame);
        String digest = StoredRecordingStore.sha256(frame);
        if (!recording.sha256.equals(digest)) {
            throw new IOException("The original recording failed its fingerprint check.");
        }

        // The receipt ID's prefix is the private hash of the brush identity alone.
        // Use a stable UUID for that identity even when exporting different recordings.
        byte[] brushKey = recording.id.substring(0, 64).getBytes(StandardCharsets.US_ASCII);
        long savedAt = recording.savedAtUnixSeconds == null
                ? StoredRecordingStore.checkedSavedAt(exportedAt)
                : recording.savedAtUnixSeconds;
        return new JSONObject()
                .put("brush_id", UUID.nameUUIDFromBytes(brushKey).toString())
                .put("brush_name", recording.brushName)
                // The Android receipt store has always been fed by the code-6-only BrushPicker.
                .put("brush_model_code", HE1_MODEL_CODE)
                .put("saved_at_unix_s", savedAt)
                .put("pending_count", recording.pendingCount)
                .put("sha256", digest)
                .put("frame_base64", Base64.getEncoder().encodeToString(frame));
    }

    private static JSONObject encodeCheckup(StoredRecordingStore.Entry recording, StoredCheckup checkup)
            throws IOException, JSONException {
        return new JSONObject().put("report", encodeReport(recording.sha256, recording.timestampSeconds,
                recording.motorOnMs, checkup));
    }

    static String encodeReport(String digest, long timestamp, int motorOnMs, StoredCheckup checkup)
            throws IOException, JSONException {
        if (checkup == null) {
            throw new IOException("The check-up is unavailable.");
        }
        byte[] reportBytes = checkup.report.toString(0).getBytes(StandardCharsets.UTF_8);
        verifyReport(digest, timestamp, motorOnMs, reportBytes);
        return Base64.getEncoder().encodeToString(reportBytes);
    }

    static void verifyReport(String digest, long timestamp, int motorOnMs, byte[] reportBytes)
            throws IOException, JSONException {
        if (reportBytes.length > MAX_SCORE_BYTES) {
            throw new IOException("The check-up report exceeds 1 MiB.");
        }
        String text = StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(reportBytes)).toString();
        JSONTokener parser = new JSONTokener(text);
        Object value = parser.nextValue();
        if (!(value instanceof JSONObject) || parser.nextClean() != 0 || text.indexOf(0) >= 0) {
            throw new IOException("The check-up report is invalid.");
        }
        JSONObject report = (JSONObject) value;
        StoredCheckup validated = StoredCheckup.parse(report);
        if (!SCORE_ENGINE.equals(report.opt("engine")) || !digest.equals(report.opt("frame_sha256"))
                || validated.timestampSeconds != timestamp || validated.motorOnMs != motorOnMs) {
            throw new IOException("The check-up does not match the original recording.");
        }
    }
}
