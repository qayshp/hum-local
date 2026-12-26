package org.humlocal.scorelab;

import static org.humlocal.scorelab.ArchivedEngine.KML;
import static org.humlocal.scorelab.ArchivedEngine.call;

import android.content.res.AssetManager;
import java.io.IOException;
import java.lang.ref.Reference;
import java.lang.reflect.Array;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;

/** Offline diagnostic only. Neither of the paths in add() receives a prompt. */
final class SurfaceProbe implements AutoCloseable {
    private final List<Object> owned = new ArrayList<>();
    private final Object free;
    private final Method feedFree;
    private final Method feedAngles;
    private final Object[] angles = new Object[2];
    private final Object[] candidates = new Object[2];
    private final JSONArray nearest = new JSONArray();

    SurfaceProbe(ArchivedEngine engine) throws Exception {
        ClassLoader sdk = engine.sdk;
        Class<?> raw = sdk.loadClass(KML + "RawData");
        Class<?> pause = sdk.loadClass(KML + "PauseStatus");
        Class<?> zone = sdk.loadClass(KML + "MouthZone16");
        Class<?> vector = sdk.loadClass(KML + "MouthZone16Vector");
        GuidedPlan.Target[] areas = GuidedPlan.surfaces();
        try {
            free = engine.freeProcessor();
            owned.add(free);
            feedFree = free.getClass().getMethod("addRawData", raw, pause);
            call(free, "start");
            for (int order = 0; order < 2; order++) {
                Object values = Array.newInstance(zone, areas.length);
                for (int i = 0; i < areas.length; i++) {
                    int pos = order == 0 ? i : areas.length - 1 - i;
                    Array.set(values, i, zone.getField(areas[pos].zone).get(null));
                }
                candidates[order] = vector.getConstructor(values.getClass()).newInstance(values);
                owned.add(candidates[order]);
                angles[order] = engine.angleProcessor();
                owned.add(angles[order]);
            }
            feedAngles = angles[0].getClass().getMethod("addRawData", raw, pause, vector);
        } catch (Exception error) {
            close();
            throw error;
        }
    }

    void add(int index, Object raw, Object pause) throws Exception {
        feedFree.invoke(free, raw, pause);
        boolean ready = (boolean) feedAngles.invoke(angles[0], raw, pause, candidates[0]);
        if (ready != (boolean) feedAngles.invoke(angles[1], raw, pause, candidates[1])) {
            throw new IOException("Different callback timing for reversed candidate order");
        }
        if (ready) {
            nearest.put(new JSONObject().put("sample_index", index)
                    .put("nearest", closest(angles[0])).put("nearest_reversed", closest(angles[1])));
        }
    }

    private static Object closest(Object context) throws Exception {
        Object result = call(context, "getLastResult");
        Object optional = call(result, "getOptionalClosestZone");
        Object zone = (boolean) call(optional, "getFirst") ? call(optional, "getSecond") : JSONObject.NULL;
        Reference.reachabilityFence(result);
        return zone == JSONObject.NULL ? zone : zone.toString();
    }

    private static Object finish(Object processor, boolean guided) throws Exception {
        if (!(boolean) call(processor, "isFullBrushingProcessingPossible")) {
            return JSONObject.NULL;
        }
        Object holder = call(processor, "processFullBrushing");
        try {
            Object typed = guided ? call(holder, "getProcessedBrushing16") : holder;
            if (typed == null) {
                return JSONObject.NULL;
            }
            Object brushing = call(typed, "toProcessedBrushing");
            try {
                return new JSONObject((String) call(brushing, "toJSON"));
            } finally {
                call(brushing, "delete");
            }
        } finally {
            call(holder, "delete");
        }
    }

    JSONObject compare(ArchivedEngine engine, AssetManager assets, JSONArray samples,
                       float accelScale, float gyroScale, LiveScorer original) throws Exception {
        JSONObject results = new JSONObject();
        JSONArray baseline = original.report().getJSONArray("updates");
        // 2.27.0 can advertise a full result and then throw when all windows
        // were paused. There is no score to compare in that case.
        boolean active = false;
        for (int i = 0; i < baseline.length(); i++) {
            active |= !baseline.getJSONObject(i).getBoolean("paused");
        }
        for (GuidedPlan.Target area : GuidedPlan.surfaces()) {
            // Reset all history between targets. Never train on a prior replay's result.
            try (LiveScorer scorer = new LiveScorer(engine, assets, accelScale, gyroScale)) {
                LiveReplay.feed(scorer, samples, area.zone, null);
                JSONArray updates = scorer.report().getJSONArray("updates");
                if (updates.length() != baseline.length()) {
                    throw new IOException("Different callback counts for fixed targets");
                }
                JSONArray accepted = new JSONArray();
                for (int i = 0; i < updates.length(); i++) {
                    JSONObject update = updates.getJSONObject(i);
                    JSONObject reference = baseline.getJSONObject(i);
                    if (update.getInt("sample_index") != reference.getInt("sample_index")
                            || !area.zone.equals(update.getString("reported_zone"))
                            || !update.getJSONObject("orientation_degrees").toString()
                                    .equals(reference.getJSONObject("orientation_degrees").toString())) {
                        throw new IOException("Unexpected timing, zone or orientation in fixed-target replay");
                    }
                    if (update.getBoolean("prompt_credit")) {
                        accepted.put(update.getInt("sample_index"));
                    }
                }
                results.put(area.zone, new JSONObject().put("accepted_indices", accepted)
                        .put("processed", active ? finish(scorer.supervisedProcessor(), true) : JSONObject.NULL));
            }
        }
        return new JSONObject().put("angles", nearest).put("fixed", results)
                .put("guided", active ? finish(original.supervisedProcessor(), true) : JSONObject.NULL)
                .put("free", active ? finish(free, false) : JSONObject.NULL);
    }

    @Override
    public void close() throws Exception {
        for (int i = owned.size() - 1; i >= 0; i--) {
            call(owned.get(i), "delete");
        }
        owned.clear();
    }
}
