package org.humlocal.scorelab;

import android.content.res.AssetManager;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.util.HexFormat;
import org.json.JSONArray;
import org.json.JSONObject;

final class LiveReplay {
    private static final int MAX_INPUT_BYTES = 2_000_000;
    private static final int MAX_SAMPLES = 15_000;

    private LiveReplay() {}

    static JSONObject run(ArchivedEngine engine, AssetManager assets, File input, boolean compare) throws Exception {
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
        float accelScale = (float) recording.getDouble("accelerometer_scale");
        float gyroScale = (float) recording.getDouble("gyroscope_scale");
        JSONArray samples = recording.getJSONArray("samples");
        if (samples.length() == 0 || samples.length() > MAX_SAMPLES) {
            throw new IOException("Motion input must contain between 1 and 15000 samples");
        }
        try (LiveScorer scorer = new LiveScorer(engine, assets, accelScale, gyroScale);
             SurfaceProbe probe = compare ? new SurfaceProbe(engine) : null) {
            feed(scorer, samples, null, probe);
            JSONObject result = scorer.report().put("motion_sha256",
                    ReplayActivity.hexDigest(MessageDigest.getInstance("SHA-256").digest(source)));
            if (compare) {
                result.put("comparison", probe.compare(engine, assets, samples, accelScale, gyroScale, scorer));
            }
            return result;
        }
    }

    static void feed(LiveScorer scorer, JSONArray samples, String fixedTarget, SurfaceProbe probe) throws Exception {
        for (int index = 0; index < samples.length(); index++) {
            JSONObject sample = samples.getJSONObject(index);
            String target = fixedTarget == null ? sample.getString("target_zone") : fixedTarget;
            scorer.add(sample.getLong("elapsed_ms"), target, sample.getBoolean("paused"),
                       HexFormat.of().parseHex(sample.getString("raw_hex")), probe);
        }
    }
}
