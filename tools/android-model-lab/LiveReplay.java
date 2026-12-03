package org.humlocal.scorelab;

import static org.humlocal.scorelab.ArchivedEngine.KML;
import static org.humlocal.scorelab.ArchivedEngine.call;

import android.content.res.AssetManager;
import dalvik.system.InMemoryDexClassLoader;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.lang.ref.Reference;
import java.lang.reflect.Constructor;
import java.lang.reflect.Method;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.HashSet;
import java.util.HexFormat;
import java.util.Set;
import java.util.function.Consumer;
import org.json.JSONArray;
import org.json.JSONObject;

final class LiveReplay {
    private static final int MAX_INPUT_BYTES = 2_000_000;
    private static final int MAX_SAMPLES = 15_000;
    private static final Set<String> ZONES = new HashSet<>(Arrays.asList(
            "LoMolLeOcc", "LoMolLeExt", "LoMolLeInt", "LoMolRiOcc", "LoMolRiExt", "LoMolRiInt",
            "LoIncExt", "LoIncInt", "UpMolLeOcc", "UpMolLeExt", "UpMolLeInt", "UpMolRiOcc",
            "UpMolRiExt", "UpMolRiInt", "UpIncExt", "UpIncInt"));

    private LiveReplay() {}

    static JSONObject run(ArchivedEngine engine, AssetManager assets, File input) throws Exception {
        byte[] source;
        try (InputStream stream = Files.newInputStream(new File(input, "motion.json").toPath())) {
            source = stream.readNBytes(MAX_INPUT_BYTES + 1);
        }
        if (source.length > MAX_INPUT_BYTES) {
            throw new IOException("Motion input exceeds the replay limit");
        }
        JSONObject recording = new JSONObject(new String(source, StandardCharsets.UTF_8));
        if (recording.getInt("version") != 1) {
            throw new IOException("Unsupported motion input version");
        }
        float accelScale = scale(recording, "accelerometer_scale");
        float gyroScale = scale(recording, "gyroscope_scale");
        JSONArray samples = recording.getJSONArray("samples");
        if (samples.length() == 0 || samples.length() > MAX_SAMPLES) {
            throw new IOException("Motion input must contain between 1 and 15000 samples");
        }

        Class<?> callbackType = engine.sdk.loadClass(KML + "SupervisedCallback16");
        Class<?> pauseType = engine.sdk.loadClass(KML + "PauseStatus");
        Class<?> zoneType = engine.sdk.loadClass(KML + "MouthZone16");
        Class<?> rawType = engine.sdk.loadClass(KML + "RawData");
        Constructor<?> raw = rawType.getConstructor(long.class, float.class, float.class, float.class,
                                                     float.class, float.class, float.class);
        Object running = pauseType.getField("Running").get(null);
        Object paused = pauseType.getField("InPause").get(null);
        Feedback feedback = new Feedback();
        Object processor = engine.liveProcessor();
        Object callback = null;
        Class<?> processorType = processor.getClass();
        boolean fullResultAvailable;
        long lastTime = -1;
        int pausedSamples = 0;
        try {
            callback = createCallback(engine, assets, feedback);
            Method add = processorType.getMethod("addRawData", rawType, pauseType, zoneType);
            processorType.getMethod("start", callbackType).invoke(processor, callback);
            for (int index = 0; index < samples.length(); index++) {
                JSONObject sample = samples.getJSONObject(index);
                long time = sample.getLong("elapsed_ms");
                String target = sample.getString("target_zone");
                boolean inPause = sample.getBoolean("paused");
                byte[] packet = HexFormat.of().parseHex(sample.getString("raw_hex"));
                if (time <= lastTime || time > 300_000 || !ZONES.contains(target) || packet.length != 20) {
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
                feedback.prepare(index, time, tick, target, inPause);
                add.invoke(processor, motion, inPause ? paused : running, zoneType.getField(target).get(null));
                feedback.check();
                lastTime = time;
                if (inPause) {
                    pausedSamples++;
                }
            }
            fullResultAvailable = (Boolean) call(processor, "isFullBrushingProcessingPossible");
        } finally {
            try {
                call(processor, "delete");
            } finally {
                if (callback != null) {
                    call(callback, "delete");
                }
            }
        }
        return new JSONObject()
                .put("motion_sha256", ReplayActivity.hexDigest(MessageDigest.getInstance("SHA-256").digest(source)))
                .put("sample_count", samples.length())
                .put("paused_sample_count", pausedSamples)
                .put("full_result_available", fullResultAvailable)
                .put("updates", feedback.updates);
    }

    private static float scale(JSONObject recording, String field) throws Exception {
        float value = (float) recording.getDouble(field);
        if (!Float.isFinite(value) || value <= 0 || value > 1000) {
            throw new IOException("Invalid motion scale");
        }
        return value;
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
        private final Thread replayThread = Thread.currentThread();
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
                if (Thread.currentThread() != replayThread || index < 0) {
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
