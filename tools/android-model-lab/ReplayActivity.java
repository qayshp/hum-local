package org.humlocal.scorelab;

import android.app.Activity;
import static org.humlocal.scorelab.ArchivedEngine.KML;

import android.content.res.Configuration;
import android.content.res.Resources;
import android.content.res.loader.ResourcesLoader;
import android.content.res.loader.ResourcesProvider;
import android.os.Bundle;
import android.os.ParcelFileDescriptor;
import android.util.Log;
import android.view.Gravity;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.widget.TextView;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.lang.ref.Reference;
import java.lang.reflect.InvocationTargetException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.util.HexFormat;
import java.util.zip.CRC32;
import org.json.JSONObject;

public final class ReplayActivity extends Activity {
    private static final String TAG = "HumScoreLab";
    private static final String APK_SHA = "f7e4677083c90eaa36d0aefb34da4cb2c566e81a991f117dbbddabb2434f026a";
    private static final String LIB_SHA = "869e4da994adf90996a766dd61c98581228d002fafe0004e526e162d2b1f4da2";
    private static final int MAX_PAYLOAD = 10240;
    private volatile String phase = "start";

    @Override
    public void onCreate(Bundle state) {
        super.onCreate(state);
        TextView view = new TextView(this);
        view.setGravity(Gravity.CENTER);
        view.setPadding(48, 48, 48, 48);
        view.setTextSize(26);
        view.setTextColor(0xff172c39);
        view.setBackgroundColor(0xfff1f6f7);
        view.setText("Hum Local brushing replay");
        setContentView(view, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        String run = getIntent().getStringExtra("run");
        if (run == null || !run.matches("run_[a-f0-9]{32}")) {
            view.setText("Use the Hum Local replay command to open a stored brushing.");
            return;
        }
        File input = new File(getFilesDir(), run);
        boolean live = getIntent().getBooleanExtra("live", false);
        boolean bluetooth = getIntent().getBooleanExtra("bluetooth", false);
        boolean guided = bluetooth && getIntent().getBooleanExtra("guided", false);
        if (bluetooth) {
            getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        }
        try {
            File archive = pinned(input, "archive.apk", APK_SHA);
            Resources resources = loadResources(archive);
            new Thread(() -> {
                try {
                    checkpoint("verify inputs");
                    pinned(input, "libkml_jni.so", LIB_SHA);
                    checkpoint("load SDK code");
                    ArchivedEngine engine = new ArchivedEngine(this, input, archive, resources);
                    JSONObject result;
                    if (bluetooth) {
                        checkpoint("coach over Bluetooth");
                        result = GattCoach.run(this, engine, message -> runOnUiThread(() -> view.setText(message)),
                                               guided);
                    } else if (live) {
                        checkpoint("process live motion");
                        result = LiveReplay.run(engine, getAssets(), input);
                    } else {
                        checkpoint("process brushing");
                        result = score(input, engine);
                    }
                    result.put("engine", "Colgate Connect Android 2.27.0 ARM64");
                    result.put("brush_model", "HE1");
                    writeResult(input, "result.json", result.toString());
                    checkpoint("success");
                    String finished = bluetooth ? "Coaching session complete" : "Brushing replay complete";
                    if (guided && !result.getJSONObject("guidance").isNull("completion")) {
                        finished = "Two minutes complete";
                    }
                    String status = finished;
                    runOnUiThread(() -> {
                        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                        view.setText(status);
                    });
                } catch (Throwable error) {
                    report(error, view, input);
                }
            }, "score-replay").start();
        } catch (Throwable error) {
            report(error, view, input);
        }
    }

    private void checkpoint(String step) {
        phase = step;
        Log.i(TAG, step);
    }

    private void report(Throwable error, TextView view, File input) {
        if (error instanceof InvocationTargetException && error.getCause() != null) {
            error = error.getCause();
        }
        String message = "Failed at " + phase + " with " + error.getClass().getName();
        Log.e(TAG, message);
        try {
            writeResult(input, "error.txt", message);
        } catch (IOException reportError) {
            Log.e(TAG, "Could not save replay status");
        }
        runOnUiThread(() -> {
            getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            view.setText("Replay stopped at " + phase);
        });
    }

    private static void writeResult(File parent, String name, String content) throws IOException {
        File temporary = new File(parent, name + ".part");
        Files.write(temporary.toPath(), content.getBytes(StandardCharsets.UTF_8));
        Files.move(temporary.toPath(), new File(parent, name).toPath(), StandardCopyOption.ATOMIC_MOVE);
    }

    private Resources loadResources(File archive) throws IOException {
        checkpoint("read resources");
        // Keep vendor resources in a managed resource context separate from the UI.
        Configuration configuration = new Configuration(getResources().getConfiguration());
        Resources resources = createConfigurationContext(configuration).getResources();
        ResourcesLoader loader = new ResourcesLoader();
        try (ParcelFileDescriptor descriptor = ParcelFileDescriptor.open(archive, ParcelFileDescriptor.MODE_READ_ONLY)) {
            loader.addProvider(ResourcesProvider.loadFromApk(descriptor));
        }
        resources.addLoaders(loader);
        return resources;
    }

    static String hexDigest(byte[] bytes) {
        return HexFormat.of().formatHex(bytes);
    }

    private static File pinned(File parent, String name, String expected) throws Exception {
        File file = new File(parent, name);
        if (!file.isFile() || file.canWrite()) {
            throw new IOException("Missing read-only input");
        }
        MessageDigest hash = MessageDigest.getInstance("SHA-256");
        try (InputStream content = Files.newInputStream(file.toPath())) {
            byte[] buffer = new byte[65536];
            for (int count; (count = content.read(buffer)) != -1;) {
                hash.update(buffer, 0, count);
            }
        }
        if (!hexDigest(hash.digest()).equals(expected)) {
            throw new IOException("Input fingerprint did not verify");
        }
        return file;
    }

    private JSONObject score(File input, ArchivedEngine engine) throws Exception {
        byte[] frame;
        try (InputStream recording = Files.newInputStream(new File(input, "recording.brush").toPath())) {
            frame = recording.readNBytes(MAX_PAYLOAD + 11);
        }
        short[] recording = validatedClassicPayload(frame);

        ClassLoader sdk = engine.sdk;
        Object processor = engine.storedProcessor();
        Class<?> vectorType = sdk.loadClass(KML + "ShortVector");
        Object vector = vectorType.getConstructor(short[].class).newInstance((Object) recording);
        Object stored = processor.getClass().getMethod("processBrushing", vectorType).invoke(processor, vector);
        Object typed = stored.getClass().getMethod("getProcessedBrushing").invoke(stored);
        Object brushing = typed.getClass().getMethod("toProcessedBrushing").invoke(typed);
        Reference.reachabilityFence(stored);
        String json = (String) brushing.getClass().getMethod("toJSON").invoke(brushing);
        Class<?> config = sdk.loadClass(KML + "CheckupCalculatorConfig");
        Object settings = config.getConstructor().newInstance();
        Object calculator = sdk.loadClass(KML + "CheckupCalculator").getConstructor(config).newInstance(settings);
        Object checkup = calculator.getClass().getMethod("computeCheckup", brushing.getClass())
                .invoke(calculator, brushing);
        Object timestamp = checkup.getClass().getMethod("getTimestampInSeconds").invoke(checkup);
        Object duration = checkup.getClass().getMethod("getDurationInMilliseconds").invoke(checkup);
        Object coverage = checkup.getClass().getMethod("getCoverage").invoke(checkup);
        Object percent = coverage.getClass().getMethod("value").invoke(coverage);
        Reference.reachabilityFence(checkup);
        return new JSONObject()
                .put("timestamp_seconds", timestamp)
                .put("duration_ms", duration)
                .put("coverage_percent", percent)
                .put("frame_sha256", hexDigest(MessageDigest.getInstance("SHA-256").digest(frame)))
                .put("processed_data", new JSONObject(json));
    }

    private static short[] validatedClassicPayload(byte[] frame) throws IOException {
        if (frame.length < 19 || frame.length > MAX_PAYLOAD + 10 || frame[0] != 1 || frame[1] != 2) {
            throw new IOException("Expected a Classic v2 file with CRC");
        }
        ByteBuffer bytes = ByteBuffer.wrap(frame).order(ByteOrder.LITTLE_ENDIAN);
        int payload = bytes.getInt(2);
        int samples = Short.toUnsignedInt(bytes.getShort(11));
        int blocks = (samples + 7) / 8;
        if (payload != frame.length - 10 || frame[10] != 0 || samples == 0 ||
                bytes.getShort(13) != 500 || payload != 9 + blocks + 8 * samples) {
            throw new IOException("Invalid Classic payload or unsupported sample period");
        }
        int rawLength = frame.length - Integer.BYTES;
        CRC32 crc = new CRC32();
        crc.update(frame, 0, rawLength);
        if ((int) crc.getValue() != bytes.getInt(rawLength)) {
            throw new IOException("Stored brushing CRC mismatch");
        }
        short[] recording = new short[rawLength];
        for (int index = 0; index < rawLength; index++) {
            recording[index] = frame[index];
        }
        return recording;
    }
}
