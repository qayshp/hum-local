package org.humlocal.scorelab;

import java.util.Locale;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Progress through the local guided sequence using observed motor-on time. */
final class GuidedPlan {
    static final long GOAL_MS = 120_000;
    private static final Target[] SEQUENCE = {
        new Target("UpMolLeExt", "Upper left molars, outside"),
        new Target("UpIncExt", "Upper front teeth, outside"),
        new Target("UpMolRiExt", "Upper right molars, outside"),
        new Target("UpMolRiOcc", "Upper right molars, chewing surfaces"),
        new Target("UpMolRiInt", "Upper right molars, inside"),
        new Target("UpIncInt", "Upper front teeth, inside"),
        new Target("UpMolLeInt", "Upper left molars, inside"),
        new Target("UpMolLeOcc", "Upper left molars, chewing surfaces"),
        new Target("LoMolLeExt", "Lower left molars, outside"),
        new Target("LoIncExt", "Lower front teeth, outside"),
        new Target("LoMolRiExt", "Lower right molars, outside"),
        new Target("LoMolRiOcc", "Lower right molars, chewing surfaces"),
        new Target("LoMolRiInt", "Lower right molars, inside"),
        new Target("LoIncInt", "Lower front teeth, inside"),
        new Target("LoMolLeInt", "Lower left molars, inside"),
        new Target("LoMolLeOcc", "Lower left molars, chewing surfaces"),
    };
    static final long AREA_MS = GOAL_MS / SEQUENCE.length;
    private final boolean guided;
    private final JSONArray prompts = new JSONArray();
    private int index = -1;
    private JSONObject completion;

    GuidedPlan(boolean guided) {
        this.guided = guided;
    }

    boolean advance(long activeMs, long elapsedMs) throws JSONException {
        int due = guided ? (int) Math.min(activeMs / AREA_MS, SEQUENCE.length - 1) : 0;
        boolean changed = due != index;
        if (changed) {
            index = due;
            prompts.put(stamp(activeMs, elapsedMs).put("position", position()).put("target_zone", zone()));
        }
        return reachGoal(activeMs, elapsedMs) || changed;
    }

    boolean reachGoal(long activeMs, long elapsedMs) throws JSONException {
        if (guided && activeMs >= GOAL_MS && completion == null) {
            completion = stamp(activeMs, elapsedMs);
            return true;
        }
        return false;
    }

    long nextBoundary() {
        return guided && !completed() ? (index + 1) * AREA_MS : -1;
    }

    boolean completed() {
        return completion != null;
    }

    String mode() {
        return guided ? "guided" : "single_area";
    }

    int position() {
        return Math.max(0, index) + 1;
    }

    String zone() {
        return target().zone;
    }

    String screen(String status, long activeMs) {
        if (!guided) {
            return status.equals("Paused") ? status : status + " · " + target().label;
        }
        long seconds = Math.min(activeMs, GOAL_MS) / 1000;
        String time = String.format(Locale.ROOT, "%d:%02d / 2:00", seconds / 60, seconds % 60);
        if (completed()) {
            return "Two minutes complete\n" + time;
        }
        return status + "\n" + target().label + "\nArea " + position() + " of " + SEQUENCE.length + " · " + time;
    }

    JSONObject report() throws JSONException {
        return new JSONObject()
                .put("mode", mode())
                .put("goal_ms", guided ? GOAL_MS : JSONObject.NULL)
                .put("area_ms", guided ? AREA_MS : JSONObject.NULL)
                .put("prompts", prompts)
                .put("completion", completed() ? completion : JSONObject.NULL);
    }

    private Target target() {
        return guided ? SEQUENCE[position() - 1] : SEQUENCE[1];
    }

    static Target[] surfaces() {
        return SEQUENCE.clone();
    }

    private static JSONObject stamp(long activeMs, long elapsedMs) throws JSONException {
        return new JSONObject().put("motor_on_ms", activeMs).put("elapsed_ms", elapsedMs);
    }

    static final class Target {
        final String zone;
        final String label;

        Target(String zone, String label) {
            this.zone = zone;
            this.label = label;
        }
    }
}
