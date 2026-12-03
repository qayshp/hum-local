package org.humlocal.scorelab;

import android.content.Context;
import android.util.AtomicFile;
import java.io.File;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import org.json.JSONTokener;

/** Compact, app-private summaries of completed coach sessions, in save order. */
final class CoachHistory {
    private static final String NAME = "coach-history-v1.json";

    private CoachHistory() {}

    static synchronized void save(Context context, String brushName, long startedAtMillis,
                                 JSONObject result) throws IOException {
        if (result == null) throw new IOException("The session has no result to save.");
        if (startedAtMillis <= 0) throw new IOException("The session start time is missing.");
        if (brushName == null || brushName.trim().isEmpty()) throw new IOException("The brush has no display name.");
        String label = brushName.trim();
        if (label.matches("(?i)([0-9a-f]{2}:){5}[0-9a-f]{2}")) label = "Hum electric";
        AtomicFile file = file(context);
        try {
            JSONObject guidance = result.getJSONObject("guidance");
            Object completion = guidance.get("completion");
            if (completion != JSONObject.NULL && !(completion instanceof JSONObject)) {
                throw new IOException("The guided completion field is invalid.");
            }
            long activeMillis = integer(result, "motor_on_ms");
            if (completion instanceof JSONObject) {
                long completedAt = integer((JSONObject) completion, "motor_on_ms");
                if (!"guided".equals(guidance.opt("mode")) || completedAt < GuidedPlan.GOAL_MS || completedAt > activeMillis) {
                    throw new IOException("Guided completion is inconsistent with the recorded motor time.");
                }
            }
            JSONObject row = new JSONObject()
                    .put("brush_name", label)
                    .put("started_at_ms", startedAtMillis)
                    .put("motor_on_ms", activeMillis)
                    .put("guided_goal_completed", completion != JSONObject.NULL)
                    .put("movement_feedback_count", integer(result, "movement_feedback_count"));
            JSONArray sessions = read(file);
            // A retried completion callback may deliver precisely the same summary.
            for (int i = sessions.length() - 1; i >= 0; --i) {
                JSONObject other = sessions.getJSONObject(i);
                if (other.getLong("started_at_ms") == startedAtMillis && other.getString("brush_name").equals(label)
                        && other.getLong("motor_on_ms") == row.getLong("motor_on_ms")
                        && other.getBoolean("guided_goal_completed") == row.getBoolean("guided_goal_completed")
                        && other.getLong("movement_feedback_count") == row.getLong("movement_feedback_count")) return;
            }
            sessions.put(row);
            byte[] bytes = new JSONObject().put("version", 1).put("sessions", sessions)
                    .toString().getBytes(StandardCharsets.UTF_8);
            FileOutputStream out = file.startWrite();
            try {
                out.write(bytes);
                out.getFD().sync();
                file.finishWrite(out);
            } catch (IOException | RuntimeException error) {
                file.failWrite(out);
                throw error;
            }
            if (!Arrays.equals(file.readFully(), bytes)) throw new IOException("The saved brushing could not be verified.");
        } catch (JSONException error) {
            throw new IOException("The session or its saved history has an invalid field.", error);
        }
    }

    static synchronized JSONObject latest(Context context) throws IOException {
        JSONArray sessions = read(file(context));
        return sessions.optJSONObject(sessions.length() - 1);
    }

    static synchronized JSONArray all(Context context) throws IOException {
        return read(file(context));
    }

    private static AtomicFile file(Context context) throws IOException {
        if (context == null || context.getFilesDir() == null) throw new IOException("App storage is unavailable.");
        return new AtomicFile(new File(context.getFilesDir(), NAME));
    }

    private static long integer(JSONObject data, String key) throws IOException {
        Object value = data.opt(key);
        if (!(value instanceof Integer || value instanceof Long) || ((Number) value).longValue() < 0) {
            throw new IOException("Expected a nonnegative whole number for " + key + ".");
        }
        return ((Number) value).longValue();
    }

    private static JSONArray read(AtomicFile file) throws IOException {
        byte[] bytes;
        try {
            bytes = file.readFully();
        } catch (FileNotFoundException error) {
            File base = file.getBaseFile();
            if (base.exists() || new File(base + ".bak").exists() || new File(base + ".new").exists()) {
                throw new IOException("Existing brushing history could not be opened.", error);
            }
            return new JSONArray();
        }
        try {
            String text = StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(bytes)).toString();
            if (text.indexOf(0) >= 0) throw new IOException("Unexpected null character in brushing history.");
            JSONTokener input = new JSONTokener(text);
            Object value = input.nextValue();
            if (!(value instanceof JSONObject) || input.nextClean() != 0) throw new IOException("Invalid brushing history.");
            JSONObject document = (JSONObject) value;
            if (integer(document, "version") != 1) throw new IOException("Unsupported brushing history version.");
            JSONArray sessions = document.getJSONArray("sessions");
            for (int i = 0; i < sessions.length(); ++i) {
                JSONObject row = sessions.getJSONObject(i);
                if (!(row.opt("brush_name") instanceof String) || row.getString("brush_name").trim().isEmpty()
                        || !(row.opt("guided_goal_completed") instanceof Boolean) || integer(row, "started_at_ms") == 0) {
                    throw new IOException("Invalid saved brushing at entry " + (i + 1) + ".");
                }
                integer(row, "motor_on_ms");
                integer(row, "movement_feedback_count");
            }
            return sessions;
        } catch (JSONException error) {
            throw new IOException("The saved brushing history could not be read.", error);
        }
    }
}
