package org.humlocal.scorelab;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Base64;
import java.util.UUID;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Encode one saved Android recording in the shared version 1 history format. */
final class PortableRecordingBackup {
    private static final int MAX_SCORE_BYTES = 1_048_576;
    private static final String SCORE_ENGINE = "Colgate Connect Android 2.27.0 ARM64";

    private PortableRecordingBackup() {}

    static JSONObject encode(StoredRecordingStore.Entry recording, StoredCheckup checkup)
            throws IOException, JSONException {
        // Recheck the exact bytes we will export, including the CRC in the original frame.
        byte[] frame = recording.frame.clone();
        int motorOnMs = StoredScorer.motorOnMilliseconds(frame);
        String digest = StoredRecordingStore.sha256(frame);
        if (!recording.sha256.equals(digest)) {
            throw new IOException("The original recording failed its fingerprint check.");
        }

        // The receipt ID's prefix is the private hash of the brush identity alone.
        // Use a stable UUID for that identity even when exporting different recordings.
        byte[] brushKey = recording.id.substring(0, 64).getBytes(StandardCharsets.US_ASCII);
        long savedAt = recording.savedAtUnixSeconds == null
                ? StoredRecordingStore.checkedSavedAt(Math.floorDiv(System.currentTimeMillis(), 1_000L))
                : recording.savedAtUnixSeconds;
        JSONObject row = new JSONObject()
                .put("brush_id", UUID.nameUUIDFromBytes(brushKey).toString())
                .put("brush_name", recording.brushName)
                .put("saved_at_unix_s", savedAt)
                .put("pending_count", recording.pendingCount)
                .put("sha256", digest)
                .put("frame_base64", Base64.getEncoder().encodeToString(frame));
        if (checkup != null) {
            String reportText = checkup.report.toString(0);
            byte[] reportBytes = reportText.getBytes(StandardCharsets.UTF_8);
            if (reportBytes.length > MAX_SCORE_BYTES) {
                throw new IOException("The check-up report exceeds 1 MiB.");
            }
            JSONObject report = new JSONObject(reportText);
            StoredCheckup validated = StoredCheckup.parse(report);
            if (!SCORE_ENGINE.equals(report.opt("engine")) || !digest.equals(report.opt("frame_sha256"))
                    || validated.timestampSeconds != recording.timestampSeconds || validated.motorOnMs != motorOnMs) {
                throw new IOException("The check-up does not match the original recording.");
            }
            row.put("checkup", new JSONObject().put("report", Base64.getEncoder().encodeToString(reportBytes)));
        }

        JSONArray warnings = new JSONArray();
        if (recording.savedAtUnixSeconds == null) {
            warnings.put("This original had no recorded save time. The backup uses its export time for that field.");
        }
        return new JSONObject()
                .put("format", "hum-local-iphone-history")
                .put("version", 1)
                .put("people", new JSONArray())
                .put("brush_assignments", new JSONArray())
                .put("observations", new JSONArray())
                .put("recordings", new JSONArray().put(row))
                .put("warnings", warnings);
    }
}
