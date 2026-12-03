package org.humlocal.scorelab;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Interpret the native HE1 report without combining its measured and model durations. */
final class StoredCheckup {
    private static final long DEFAULT_GOAL_MS = 5_000;
    private static final long TICK_MS = 100;

    final JSONObject report;
    final int coveragePercent;
    final long timestampSeconds;
    final long motorOnMs;
    final long modelDurationMs;
    final List<Surface> surfaces;

    private StoredCheckup(JSONObject report, int coveragePercent, long timestampSeconds,
                          long motorOnMs, long modelDurationMs, List<Surface> surfaces) {
        this.report = report;
        this.coveragePercent = coveragePercent;
        this.timestampSeconds = timestampSeconds;
        this.motorOnMs = motorOnMs;
        this.modelDurationMs = modelDurationMs;
        this.surfaces = Collections.unmodifiableList(surfaces);
    }

    static StoredCheckup parse(JSONObject report) throws JSONException {
        if (!"HE1".equals(report.get("brush_model"))) {
            throw new JSONException("Expected a Hum Electric result.");
        }
        long timestampSeconds = nonnegative(report, "timestamp_seconds");
        long motorOnMs = nonnegative(report, "motor_on_ms");
        long modelDurationMs = nonnegative(report, "duration_ms");
        long coverage = nonnegative(report, "coverage_percent");
        JSONObject processed = report.getJSONObject("processed_data");
        if (integer(processed, "version") != 1) {
            throw new JSONException("Unsupported surface measurements.");
        }

        GuidedPlan.Target[] targets = GuidedPlan.surfaces();
        List<Surface> surfaces = new ArrayList<>(targets.length);
        long summedPercent = 0;
        for (GuidedPlan.Target target : targets) {
            Surface surface = readSurface(target, processed.getJSONObject(target.zone));
            surfaces.add(surface);
            long limitedMs = Math.min(surface.activeMs, DEFAULT_GOAL_MS);
            summedPercent += (limitedMs * 100 + DEFAULT_GOAL_MS / 2) / DEFAULT_GOAL_MS;
        }
        int computed = (int) ((summedPercent + targets.length / 2) / targets.length);
        if (coverage != computed) {
            throw new JSONException("Coverage did not match the surface measurements.");
        }
        return new StoredCheckup(report, computed, timestampSeconds, motorOnMs, modelDurationMs, surfaces);
    }

    private static Surface readSurface(GuidedPlan.Target target, JSONObject zone) throws JSONException {
        JSONArray passes = zone.getJSONArray("passes");
        long activeMs = 0;
        ticksToMs(zone, "expected_time");
        try {
            for (int index = 0; index < passes.length(); index++) {
                JSONObject pass = passes.getJSONObject(index);
                integer(pass, "pass_datetime");
                activeMs = Math.addExact(activeMs, ticksToMs(pass, "effective_time"));
            }
        } catch (ArithmeticException error) {
            throw new JSONException("Surface duration is too large.");
        }
        return new Surface(target.label, activeMs, passes.length());
    }

    private static long ticksToMs(JSONObject data, String key) throws JSONException {
        long ticks = nonnegative(data, key);
        if (ticks > Long.MAX_VALUE / TICK_MS) {
            throw new JSONException("Surface duration is too large.");
        }
        return ticks * TICK_MS;
    }

    private static long nonnegative(JSONObject data, String key) throws JSONException {
        long value = integer(data, key);
        if (value < 0) {
            throw new JSONException("Expected a nonnegative " + key + ".");
        }
        return value;
    }

    private static long integer(JSONObject data, String key) throws JSONException {
        Object value = data.get(key);
        if (!(value instanceof Integer) && !(value instanceof Long)) {
            throw new JSONException("Expected an integer " + key + ".");
        }
        return ((Number) value).longValue();
    }

    static final class Surface {
        final String label;
        final long activeMs;
        final int passCount;

        private Surface(String label, long activeMs, int passCount) {
            this.label = label;
            this.activeMs = activeMs;
            this.passCount = passCount;
        }
    }
}
