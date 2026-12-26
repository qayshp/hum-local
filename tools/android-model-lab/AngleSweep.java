package org.humlocal.scorelab;

import android.content.res.AssetManager;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import org.json.JSONArray;
import org.json.JSONObject;

/** Invented constant-pitch rotations through the public supervised callback. */
final class AngleSweep {
    private static final int COLUMNS = 180;
    private static final int WINDOW = 25;

    private AngleSweep() {}

    static JSONObject run(ArchivedEngine engine, AssetManager assets, int first, int count, boolean reverse)
            throws Exception {
        if (first < 0 || count < 1 || count > 12 || first + count > (reverse ? 88 : 89)) {
            throw new IOException("Invalid range for angle sweep");
        }
        GuidedPlan.Target[] targets = GuidedPlan.surfaces();
        JSONArray names = new JSONArray();
        for (GuidedPlan.Target target : targets) {
            names.put(target.zone);
        }
        JSONArray rows = new JSONArray();
        for (int row = first; row < first + count; row++) {
            int pitch = 2 * row - (reverse ? 87 : 88);
            byte[][] packets = rotation(pitch, reverse);
            double[] rolls = new double[COLUMNS];
            double[] pitches = new double[COLUMNS];
            int[] masks = new int[COLUMNS];
            for (int bit = 0; bit < targets.length; bit++) {
                String target = targets[bit].zone;
                // Virtual sensitivity chosen for angular resolution. No user calibration.
                try (LiveScorer scorer = new LiveScorer(engine, assets, 0.0625f, 1f)) {
                    for (int i = 0; i < packets.length; i++) {
                        JSONObject update = scorer.add(i * 20L, target, false, packets[i]);
                        if ((update != null) != ((i + 1) % WINDOW == 0)) {
                            throw new IOException("Unexpected sweep callback timing");
                        }
                        if (update == null || i < WINDOW) {
                            continue;
                        }
                        int column = i / WINDOW - 1;
                        JSONObject angles = update.getJSONObject("orientation_degrees");
                        double r = angles.getDouble("roll");
                        double p = angles.getDouble("pitch");
                        if (bit == 0) {
                            rolls[column] = r;
                            pitches[column] = p;
                        }
                        if (r != rolls[column] || p != pitches[column]
                                || !target.equals(update.getString("reported_zone"))) {
                            throw new IOException("Cannot pair sweep results");
                        }
                        if (update.getBoolean("zone_correct")) {
                            masks[column] |= 1 << bit;
                        }
                    }
                }
            }
            rows.put(new JSONObject().put("pitch", pitch).put("rolls", new JSONArray(rolls))
                    .put("pitches", new JSONArray(pitches)).put("masks", new JSONArray(masks)));
        }
        return new JSONObject().put("targets", names).put("reverse", reverse).put("rows", rows);
    }

    private static byte[][] rotation(int pitchDegrees, boolean reverse) {
        double pitch = Math.toRadians(pitchDegrees);
        double start = reverse ? 180 : -181;
        int rate = reverse ? -4 : 4;
        byte[][] packets = new byte[WINDOW * (COLUMNS + 1)][];
        for (int i = 0; i < packets.length; i++) {
            // One stationary window seeds tilt. Then rotate about the handle axis.
            double roll = Math.toRadians(start + rate * Math.max(0, i - WINDOW) / 50.0);
            ByteBuffer packet = ByteBuffer.allocate(20).order(ByteOrder.LITTLE_ENDIAN);
            packet.putShort((short) i);
            packet.putShort((short) Math.round(-16000 * Math.sin(pitch)));
            packet.putShort((short) Math.round(16000 * Math.cos(pitch) * Math.sin(roll)));
            packet.putShort((short) Math.round(16000 * Math.cos(pitch) * Math.cos(roll)));
            packet.putShort((short) (i < WINDOW ? 0 : 1000 * rate));
            packets[i] = packet.array();
        }
        return packets;
    }
}
