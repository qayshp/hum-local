package org.humlocal.scorelab;

import android.app.Activity;

import android.content.res.Resources;
import android.os.Bundle;
import android.util.Log;
import android.util.MalformedJsonException;
import android.view.Gravity;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.widget.TextView;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.lang.reflect.InvocationTargetException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.util.HexFormat;
import org.json.JSONException;
import org.json.JSONObject;

public final class ReplayActivity extends Activity {
    private static final String TAG = "HumScoreLab";
    private static final String APK_SHA = "f7e4677083c90eaa36d0aefb34da4cb2c566e81a991f117dbbddabb2434f026a";
    private static final String LIB_SHA = "869e4da994adf90996a766dd61c98581228d002fafe0004e526e162d2b1f4da2";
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
        boolean guidedRequested = getIntent().getBooleanExtra("guided", false);
        boolean guided = bluetooth && guidedRequested;
        boolean phoneBackup = getIntent().getBooleanExtra("phone_backup", false);
        boolean includeUnidentified = getIntent().getBooleanExtra("include_unidentified", false);
        int sweep = getIntent().getIntExtra("sweep_first", -1);
        if ((phoneBackup && (live || bluetooth || guidedRequested)) || (includeUnidentified && !phoneBackup)) {
            checkpoint("choose replay mode");
            report(new IOException("Choose phone backup scoring separately from other replay modes."), view, input, true);
            return;
        }
        if (bluetooth) {
            getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        }
        try {
            File archive = pinned(input, "archive.apk", APK_SHA);
            checkpoint("read resources");
            Resources resources = ArchivedEngine.loadResources(this, archive);
            new Thread(() -> {
                try {
                    checkpoint("verify inputs");
                    pinned(input, "libkml_jni.so", LIB_SHA);
                    checkpoint("load SDK code");
                    ArchivedEngine engine = new ArchivedEngine(this, input, archive, resources);
                    JSONObject result;
                    if (sweep >= 0 && !phoneBackup && !bluetooth && !live && !guidedRequested) {
                        checkpoint("synthetic angle sweep");
                        result = AngleSweep.run(engine, getAssets(), sweep, getIntent().getIntExtra("sweep_count", 1),
                                                getIntent().getBooleanExtra("reverse", false));
                    } else if (phoneBackup) {
                        checkpoint("score phone history");
                        runOnUiThread(() -> view.setText("Scoring phone history backup"));
                        result = scorePhoneBackup(input, engine, includeUnidentified);
                    } else if (bluetooth) {
                        checkpoint("coach over Bluetooth");
                        result = GattCoach.run(this, engine, message -> runOnUiThread(() -> view.setText(message)),
                                               guided);
                    } else if (live) {
                        checkpoint("process live motion");
                        result = LiveReplay.run(engine, getAssets(), input,
                                                getIntent().getBooleanExtra("compare_surfaces", false));
                    } else {
                        checkpoint("process brushing");
                        result = score(input, engine);
                    }
                    if (!phoneBackup) {
                        result.put("engine", "Colgate Connect Android 2.27.0 ARM64");
                        result.put("brush_model", "HE1");
                    }
                    writeResult(input, "result.json", result.toString());
                    checkpoint("success");
                    String finished = bluetooth ? "Coaching session complete" : "Brushing replay complete";
                    if (guided && !result.getJSONObject("guidance").isNull("completion")) {
                        finished = "Two minutes complete";
                    }
                    if (phoneBackup) {
                        finished = "Phone history scoring complete";
                    }
                    String status = finished;
                    runOnUiThread(() -> {
                        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                        view.setText(status);
                    });
                } catch (Throwable error) {
                    report(error, view, input, phoneBackup);
                }
            }, "score-replay").start();
        } catch (Throwable error) {
            report(error, view, input, phoneBackup);
        }
    }

    private void checkpoint(String step) {
        phase = step;
        Log.i(TAG, step);
    }

    private void report(Throwable error, TextView view, File input, boolean phoneBackup) {
        if (error instanceof InvocationTargetException && error.getCause() != null) {
            error = error.getCause();
        }
        String message = "Failed at " + phase + " with " + error.getClass().getName();
        Log.e(TAG, message);
        if (phoneBackup && error.getClass() == IOException.class && error.getMessage() != null) {
            message += ". " + error.getMessage();
        }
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
        try (InputStream recording = Files.newInputStream(new File(input, "recording.brush").toPath())) {
            return StoredScorer.score(engine, StoredScorer.readFrame(recording));
        }
    }

    private JSONObject scorePhoneBackup(File input, ArchivedEngine engine, boolean includeUnidentified) throws Exception {
        Path directory = input.toPath();
        Path temporary = Files.createTempFile(directory, "scored-history-", ".part");
        try {
            PortableBackupScorer.Result result;
            try (InputStream source = Files.newInputStream(directory.resolve("history-input.json"));
                 OutputStream destination = Files.newOutputStream(temporary)) {
                result = PortableBackupScorer.score(source, destination,
                        frame -> StoredCheckup.parse(StoredScorer.score(engine, frame)),
                        includeUnidentified, () -> false, processed -> {});
            } catch (MalformedJsonException | JSONException malformed) {
                throw new IOException("The phone history backup contains invalid JSON or an invalid check-up.", malformed);
            }
            JSONObject summary = new JSONObject()
                    .put("recordings", result.recordings)
                    .put("scores_added", result.scoresAdded)
                    .put("scores_kept", result.scoresKept)
                    .put("other_model", result.otherModel)
                    .put("unidentified", result.unidentified)
                    .put("unsupported", result.unsupported)
                    .put("failed_scores", result.failedScores);
            Files.move(temporary, directory.resolve("scored-history.json"), StandardCopyOption.ATOMIC_MOVE);
            return summary;
        } finally {
            Files.deleteIfExists(temporary);
        }
    }
}
