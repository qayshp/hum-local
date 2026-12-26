package org.humlocal.scorelab;

import static org.humlocal.scorelab.ArchivedEngine.KML;
import static org.humlocal.scorelab.ArchivedEngine.call;

import android.content.res.AssetManager;
import dalvik.system.InMemoryDexClassLoader;
import java.io.IOException;
import java.io.InputStream;
import java.lang.ref.Reference;
import java.lang.reflect.Constructor;
import java.lang.reflect.Method;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.HashMap;
import java.util.Map;
import java.util.function.Consumer;
import org.json.JSONArray;
import org.json.JSONObject;

/** One native HE1 coaching session, used entirely on its owning thread. */
final class LiveScorer implements AutoCloseable {
    private static final String[] ZONES = {
        "LoMolLeOcc", "LoMolLeExt", "LoMolLeInt", "LoMolRiOcc", "LoMolRiExt", "LoMolRiInt",
        "LoIncExt", "LoIncInt", "UpMolLeOcc", "UpMolLeExt", "UpMolLeInt", "UpMolRiOcc",
        "UpMolRiExt", "UpMolRiInt", "UpIncExt", "UpIncInt"
    };
    private final float accelScale;
    private final float gyroScale;
    private final Constructor<?> raw;
    private final Object running;
    private final Object paused;
    private final Method addRaw;
    private final Map<String, Object> targets = new HashMap<>();
    private final Feedback feedback = new Feedback();
    private Object processor;
    private Object callback;
    private long lastTime = -1;
    private int sampleCount;
    private int pausedCount;

    LiveScorer(ArchivedEngine engine, AssetManager assets, float accelScale, float gyroScale) throws Exception {
        checkScale(accelScale);
        checkScale(gyroScale);
        this.accelScale = accelScale;
        this.gyroScale = gyroScale;
        Class<?> callbackType = engine.sdk.loadClass(KML + "SupervisedCallback16");
        Class<?> pauseType = engine.sdk.loadClass(KML + "PauseStatus");
        Class<?> zoneType = engine.sdk.loadClass(KML + "MouthZone16");
        Class<?> rawType = engine.sdk.loadClass(KML + "RawData");
        raw = rawType.getConstructor(long.class, float.class, float.class, float.class,
                                     float.class, float.class, float.class);
        running = pauseType.getField("Running").get(null);
        paused = pauseType.getField("InPause").get(null);
        for (String zone : ZONES) {
            targets.put(zone, zoneType.getField(zone).get(null));
        }
        processor = engine.liveProcessor();
        try {
            callback = createCallback(engine, assets, feedback);
            Class<?> processorType = processor.getClass();
            addRaw = processorType.getMethod("addRawData", rawType, pauseType, zoneType);
            processorType.getMethod("start", callbackType).invoke(processor, callback);
        } catch (Exception error) {
            try {
                close();
            } catch (Exception cleanup) {
                error.addSuppressed(cleanup);
            }
            throw error;
        }
    }

    static void checkScale(float value) throws IOException {
        if (!Float.isFinite(value) || value <= 0 || value > 1000) {
            throw new IOException("Invalid motion scale");
        }
    }

    JSONObject add(long time, String target, boolean inPause, byte[] packet) throws Exception {
        return add(time, target, inPause, packet, null);
    }

    JSONObject add(long time, String target, boolean inPause, byte[] packet, SurfaceProbe probe) throws Exception {
        Object zone = targets.get(target);
        if (time <= lastTime || time > 300_000 || zone == null || packet.length != 20) {
            throw new IOException("Invalid live sample time, target or packet size");
        }
        ByteBuffer bytes = ByteBuffer.wrap(packet).order(ByteOrder.LITTLE_ENDIAN);
        int tick = Short.toUnsignedInt(bytes.getShort());
        float ax = bytes.getShort() * accelScale;
        float ay = bytes.getShort() * accelScale;
        float az = bytes.getShort() * accelScale;
        float gx = bytes.getShort() * gyroScale;
        float gy = bytes.getShort() * gyroScale;
        float gz = bytes.getShort() * gyroScale;
        // The archived Android driver supplies gyro XYZ followed by accel XYZ.
        Object motion = raw.newInstance(time, gx, gy, gz, ax, ay, az);
        if (probe != null) {
            probe.add(sampleCount, motion, inPause ? paused : running);
        }
        feedback.prepare(sampleCount, time, tick, target, inPause);
        int before = feedback.updates.length();
        addRaw.invoke(processor, motion, inPause ? paused : running, zone);
        feedback.check();
        lastTime = time;
        sampleCount++;
        if (inPause) {
            pausedCount++;
        }
        return feedback.updates.length() > before ? feedback.updates.getJSONObject(before) : null;
    }

    Object supervisedProcessor() {
        return processor;
    }

    JSONObject report() throws Exception {
        return new JSONObject()
                .put("sample_count", sampleCount)
                .put("paused_sample_count", pausedCount)
                .put("full_result_available", call(processor, "isFullBrushingProcessingPossible"))
                .put("updates", feedback.updates);
    }

    @Override
    public void close() throws Exception {
        try {
            if (processor != null) {
                call(processor, "delete");
            }
        } finally {
            processor = null;
            if (callback != null) {
                Object director = callback;
                callback = null;
                call(director, "delete");
            }
        }
    }

    private static Object createCallback(ArchivedEngine engine, AssetManager assets, Feedback feedback)
            throws Exception {
        byte[] dex;
        try (InputStream stream = assets.open("hum-local-live-callback.dex")) {
            dex = stream.readAllBytes();
        }
        ClassLoader helpers = new InMemoryDexClassLoader(ByteBuffer.wrap(dex), engine.sdk);
        Class<?> callback = helpers.loadClass("org.humlocal.scorelab.bridge.LiveCallback");
        return callback.getConstructor(Consumer.class).newInstance(feedback);
    }

    private static final class Feedback implements Consumer<Object> {
        private final Thread owner = Thread.currentThread();
        private final JSONArray updates = new JSONArray();
        private int index = -1;
        private long time;
        private int tick;
        private String target;
        private boolean paused;
        private volatile Exception failure;

        void prepare(int index, long time, int tick, String target, boolean paused) {
            this.index = index;
            this.time = time;
            this.tick = tick;
            this.target = target;
            this.paused = paused;
        }

        @Override
        public void accept(Object result) {
            try {
                if (Thread.currentThread() != owner || index < 0) {
                    throw new IllegalStateException("Live callback was outside its input sample");
                }
                String zone = String.valueOf(call(result, "getZone"));
                boolean correct = (Boolean) call(result, "getIsZoneCorrect");
                JSONObject update = new JSONObject()
                        .put("sample_index", index).put("elapsed_ms", time).put("tick", tick)
                        .put("target_zone", target).put("paused", paused).put("reported_zone", zone)
                        .put("zone_correct", correct)
                        .put("prompt_credit", !paused && correct && target.equals(zone));
                Object orientation = call(result, "getOrientationDegrees");
                update.put("orientation_degrees", new JSONObject()
                        .put("roll", angle(orientation, "getRoll"))
                        .put("pitch", angle(orientation, "getPitch"))
                        .put("yaw", angle(orientation, "getYaw")));
                Object optional = call(result, "getOptionalKpi");
                if ((Boolean) call(optional, "getFirst")) {
                    Object kpi = call(optional, "getSecond");
                    update.put("quality", new JSONObject()
                            .put("movement_correct", call(kpi, "getIsMovementCorrect"))
                            .put("orientation_correct", call(kpi, "getIsOrientationCorrect"))
                            .put("pressure_correct", call(kpi, "getIsPressureCorrect"))
                            .put("speed", String.valueOf(call(kpi, "getSpeedCorrectness"))));
                }
                Reference.reachabilityFence(optional);
                Reference.reachabilityFence(result);
                updates.put(update);
            } catch (Exception error) {
                failure = error;
            }
        }

        void check() throws Exception {
            if (failure != null) {
                throw failure;
            }
        }

        private static Object angle(Object orientation, String method) throws Exception {
            float value = ((Number) call(orientation, method)).floatValue();
            return Float.isFinite(value) ? value : JSONObject.NULL;
        }
    }
}
