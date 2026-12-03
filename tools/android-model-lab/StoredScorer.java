package org.humlocal.scorelab;

import static org.humlocal.scorelab.ArchivedEngine.KML;

import java.io.IOException;
import java.io.InputStream;
import java.lang.ref.Reference;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.security.MessageDigest;
import java.util.HexFormat;
import java.util.zip.CRC32;
import org.json.JSONObject;

final class StoredScorer {
    static final int MAX_FRAME_BYTES = 10250;
    private static final int SAMPLE_PERIOD_MS = 500;
    private static final int SAMPLE_BYTES = 8;
    private static final int SAMPLES_PER_BLOCK = 8;

    static byte[] readFrame(InputStream input) throws IOException {
        byte[] frame = input.readNBytes(MAX_FRAME_BYTES + 1);
        if (frame.length > MAX_FRAME_BYTES) {
            throw new IOException("Saved brushing exceeds the Classic file size limit");
        }
        return frame;
    }

    static JSONObject score(ArchivedEngine engine, byte[] frame) throws Exception {
        int motorOnMs = motorOnMilliseconds(frame);
        int rawLength = frame.length - Integer.BYTES;
        short[] recording = new short[rawLength];
        for (int index = 0; index < rawLength; index++) {
            recording[index] = frame[index];
        }

        ClassLoader sdk = engine.sdk;
        Object processor = engine.storedProcessor();
        Class<?> vectorType = sdk.loadClass(KML + "ShortVector");
        Object vector = vectorType.getConstructor(short[].class).newInstance((Object) recording);
        Object stored = processor.getClass().getMethod("processBrushing", vectorType).invoke(processor, vector);
        Object typed = stored.getClass().getMethod("getProcessedBrushing").invoke(stored);
        Object brushing = typed.getClass().getMethod("toProcessedBrushing").invoke(typed);
        String json = (String) brushing.getClass().getMethod("toJSON").invoke(brushing);
        Class<?> config = sdk.loadClass(KML + "CheckupCalculatorConfig");
        Object settings = config.getConstructor().newInstance();
        Object calculator = sdk.loadClass(KML + "CheckupCalculator").getConstructor(config).newInstance(settings);
        Object checkup = calculator.getClass().getMethod("computeCheckup", brushing.getClass())
                .invoke(calculator, brushing);
        Number timestamp = (Number) checkup.getClass().getMethod("getTimestampInSeconds").invoke(checkup);
        long expectedTimestamp =
                Integer.toUnsignedLong(ByteBuffer.wrap(frame).order(ByteOrder.LITTLE_ENDIAN).getInt(6));
        if (timestamp.longValue() != expectedTimestamp) {
            throw new IOException("Processed timestamp did not match the recording");
        }
        Object duration = checkup.getClass().getMethod("getDurationInMilliseconds").invoke(checkup);
        Object coverage = checkup.getClass().getMethod("getCoverage").invoke(checkup);
        Object percent = coverage.getClass().getMethod("value").invoke(coverage);
        Reference.reachabilityFence(stored);
        Reference.reachabilityFence(checkup);
        return new JSONObject()
                .put("engine", "Colgate Connect Android 2.27.0 ARM64")
                .put("brush_model", "HE1")
                .put("timestamp_seconds", timestamp)
                .put("motor_on_ms", motorOnMs)
                .put("duration_ms", duration)
                .put("coverage_percent", percent)
                .put("frame_sha256", HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(frame)))
                .put("processed_data", new JSONObject(json));
    }

    static int motorOnMilliseconds(byte[] frame) throws IOException {
        if (frame.length < 19 || frame.length > MAX_FRAME_BYTES || frame[0] != 1 || frame[1] != 2) {
            throw new IOException("Expected a Classic v2 file with CRC");
        }
        ByteBuffer bytes = ByteBuffer.wrap(frame).order(ByteOrder.LITTLE_ENDIAN);
        int payload = bytes.getInt(2);
        int samples = Short.toUnsignedInt(bytes.getShort(11));
        int blocks = (samples + SAMPLES_PER_BLOCK - 1) / SAMPLES_PER_BLOCK;
        if (payload != frame.length - 10 || frame[10] != 0 || samples == 0 ||
                bytes.getShort(13) != SAMPLE_PERIOD_MS || payload != 9 + blocks + SAMPLE_BYTES * samples) {
            throw new IOException("Invalid Classic payload or unsupported sample period");
        }
        int rawLength = frame.length - Integer.BYTES;
        CRC32 crc = new CRC32();
        crc.update(frame, 0, rawLength);
        if ((int) crc.getValue() != bytes.getInt(rawLength)) {
            throw new IOException("Stored brushing CRC mismatch");
        }
        int active = 0;
        int offset = 15;
        for (int remaining = samples; remaining > 0; remaining -= SAMPLES_PER_BLOCK) {
            int count = Math.min(remaining, SAMPLES_PER_BLOCK);
            int mask = Byte.toUnsignedInt(frame[offset++]);
            // The last block's mask can contain bits outside the declared sample count.
            active += Integer.bitCount(mask & ((1 << count) - 1));
            for (int sample = 0; sample < count; sample++, offset += SAMPLE_BYTES) {
                for (int angle = 0; angle < 3; angle++) {
                    if (Math.abs((int) frame[offset + angle]) > 90) {
                        throw new IOException("Classic motion sample angle is outside the supported range");
                    }
                }
            }
        }
        return active * SAMPLE_PERIOD_MS;
    }
}
