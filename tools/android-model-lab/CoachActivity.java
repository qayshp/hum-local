package org.humlocal.scorelab;

import android.Manifest;
import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Insets;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.view.Gravity;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.text.DateFormat;
import java.text.NumberFormat;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** The standalone coach and stored check-up use local files and a shared offline model. */
public final class CoachActivity extends Activity {
    private static final int PICK_ARCHIVE = 10;
    private static final int NEARBY_ACCESS = 11;
    private static final int EXPORT_HISTORY = 12;
    private static final int PICK_RECORDING = 13;
    private static final int EXPORT_SCORE = 14;
    private static final String SCORE_STATE = "stored_score";
    private static final int PAPER = 0xfff1f7f5;
    private static final int INK = 0xff173731;
    private static final int MUTED = 0xff46615b;
    private static final int TEAL = 0xff145e51;
    private static final String[] BLUETOOTH_PERMISSIONS = {
        Manifest.permission.BLUETOOTH_SCAN, Manifest.permission.BLUETOOTH_CONNECT
    };
    private static ArchivedEngine cachedEngine;
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private BrushPicker picker;
    private BrushPicker.Brush selected;
    private boolean archiveReady;
    private boolean busy;
    private JSONObject latest;
    private StoredCheckup storedCheckup;
    private TextView setup;
    private TextView scanState;
    private TextView recent;
    private Button choose;
    private Button find;
    private Button start;
    private Button history;
    private Button scoreRecording;
    private CheckBox leftHand;
    private LinearLayout brushes;

    @Override
    public void onCreate(Bundle state) {
        super.onCreate(state);
        home();
        if (state != null && state.getString(SCORE_STATE) != null) {
            try {
                showStoredCheckup(StoredCheckup.parse(new JSONObject(state.getString(SCORE_STATE))));
            } catch (JSONException error) {
                showScoreFailure("Choose the recording again to recreate its score.");
            }
        }
        worker.execute(() -> {
            boolean ready = CoachArchive.isReady(this);
            JSONObject saved = null;
            try {
                saved = CoachHistory.latest(this);
            } catch (IOException error) {
                // The history view can show a readable error without blocking coaching.
            }
            JSONObject last = saved;
            post(() -> {
                archiveReady = ready;
                latest = last;
                refreshHome();
            });
        });
    }

    @Override
    protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        if (storedCheckup != null) {
            state.putString(SCORE_STATE, storedCheckup.report.toString());
        }
    }

    private void home() {
        storedCheckup = null;
        LinearLayout page = page();
        TextView title = text("Hum Local", 36, INK);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        add(page, title, 12);
        setup = text("", 16, MUTED);
        add(page, setup, 4);
        choose = button("Choose archive", false, () -> pickDocument(PICK_ARCHIVE));
        add(page, choose, 16);
        find = button("Find brushes", false, this::requestDiscovery);
        add(page, find, 12);
        scanState = text("", 16, MUTED);
        add(page, scanState, 6);
        brushes = new LinearLayout(this);
        brushes.setOrientation(LinearLayout.VERTICAL);
        add(page, brushes, 2);
        leftHand = new CheckBox(this);
        leftHand.setText("Use my left hand");
        leftHand.setTextColor(INK);
        leftHand.setChecked(getPreferences(MODE_PRIVATE).getBoolean("left_hand", false));
        leftHand.setOnCheckedChangeListener((view, selected) ->
                getPreferences(MODE_PRIVATE).edit().putBoolean("left_hand", selected).apply());
        add(page, leftHand, 8);
        start = button("Start coaching", true, this::startSession);
        add(page, start, 8);
        recent = text("", 16, MUTED);
        add(page, recent, 18);
        history = button("History", false, this::showHistory);
        add(page, history, 8);
        scoreRecording = button("Score saved recording", false, () -> pickDocument(PICK_RECORDING));
        add(page, scoreRecording, 8);
        refreshHome();
    }

    private void refreshHome() {
        setup.setText(archiveReady ? "Offline model ready"
                : "Choose your local Colgate Connect 2.27.0 archive to enable coaching and scoring.");
        choose.setEnabled(!busy);
        find.setEnabled(archiveReady && !busy);
        start.setEnabled(archiveReady && !busy && selected != null);
        leftHand.setVisibility(selected == null ? CheckBox.GONE : CheckBox.VISIBLE);
        start.setVisibility(selected == null ? Button.GONE : Button.VISIBLE);
        history.setEnabled(!busy);
        scoreRecording.setEnabled(archiveReady && !busy);
        scoreRecording.setAlpha(scoreRecording.isEnabled() ? 1f : 0.5f);
        recent.setVisibility(latest == null ? TextView.GONE : TextView.VISIBLE);
        if (latest != null) {
            recent.setText("Latest session\n" + summary(latest));
        }
    }

    private void pickDocument(int request) {
        stopDiscovery();
        startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                              .setType("*/*"), request);
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (result != RESULT_OK || data == null || data.getData() == null) {
            return;
        }
        if (request == EXPORT_HISTORY) {
            exportHistory(data.getData());
            return;
        }
        if (request == PICK_RECORDING) {
            scoreRecording(data.getData());
            return;
        }
        if (request == EXPORT_SCORE) {
            exportScore(data.getData());
            return;
        }
        if (request != PICK_ARCHIVE) {
            return;
        }
        Uri archive = data.getData();
        busy = true;
        refreshHome();
        setup.setText("Checking the archive…");
        worker.execute(() -> {
            String problem = null;
            try {
                CoachArchive.importArchive(this, archive);
            } catch (IOException | SecurityException error) {
                problem = error.getMessage();
                if (problem == null) {
                    problem = "Could not open the selected archive.";
                }
            }
            String importProblem = problem;
            boolean ready = CoachArchive.isReady(this);
            post(() -> {
                archiveReady = ready;
                busy = false;
                refreshHome();
                if (importProblem != null) {
                    setup.setText(importProblem + (ready ? "\nYour earlier model is still ready." : ""));
                }
            });
        });
    }

    private void requestDiscovery() {
        if (checkSelfPermission(BLUETOOTH_PERMISSIONS[0]) != PackageManager.PERMISSION_GRANTED
                || checkSelfPermission(BLUETOOTH_PERMISSIONS[1]) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(BLUETOOTH_PERMISSIONS, NEARBY_ACCESS);
        } else {
            discover();
        }
    }

    @Override
    public void onRequestPermissionsResult(int request, String[] permissions, int[] grants) {
        super.onRequestPermissionsResult(request, permissions, grants);
        if (request == NEARBY_ACCESS) {
            if (checkSelfPermission(BLUETOOTH_PERMISSIONS[0]) == PackageManager.PERMISSION_GRANTED
                    && checkSelfPermission(BLUETOOTH_PERMISSIONS[1]) == PackageManager.PERMISSION_GRANTED) {
                discover();
            } else {
                scanState.setText("Allow Nearby Devices to find and connect to your brush.");
            }
        }
    }

    private void discover() {
        stopDiscovery();
        selected = null;
        brushes.removeAllViews();
        refreshHome();
        scanState.setText("Wake your brush. Looking for Hum Electric handles…");
        try {
            picker = new BrushPicker(this, this::showBrushes, error -> {
                if (selected == null) {
                    scanState.setText(error != null ? error : brushes.getChildCount() == 0
                            ? "No Hum Electric found. Wake the brush and try again." : "Choose your brush.");
                }
            });
            picker.start();
        } catch (IOException | SecurityException error) {
            scanState.setText(error.getMessage());
        }
    }

    private void showBrushes(List<BrushPicker.Brush> found) {
        brushes.removeAllViews();
        scanState.setText("Choose your brush.");
        for (BrushPicker.Brush brush : found) {
            add(brushes, button(brush.label(), false, () -> {
                selected = brush;
                stopDiscovery();
                scanState.setText("Selected " + brush.label());
                refreshHome();
            }), 7);
        }
    }

    private void stopDiscovery() {
        if (picker != null) {
            picker.stop();
            picker = null;
        }
    }

    private static synchronized ArchivedEngine engine(Context context) throws Exception {
        if (cachedEngine == null) {
            if (!CoachArchive.isReady(context)) {
                throw new IOException("The offline model is unavailable. Choose the archive again.");
            }
            File directory = CoachArchive.directory(context);
            File apk = new File(directory, "archive.apk");
            cachedEngine = new ArchivedEngine(context, directory, apk, ArchivedEngine.loadResources(context, apk));
        }
        return cachedEngine;
    }

    private void scoreRecording(Uri source) {
        if (busy) {
            return;
        }
        busy = true;
        storedCheckup = null;
        add(page(), text("Scoring recording…", 26, INK), 28);
        worker.execute(() -> {
            try {
                byte[] frame;
                try (InputStream stream = getContentResolver().openInputStream(source)) {
                    if (stream == null) {
                        throw new IOException("Could not open the selected recording.");
                    }
                    frame = StoredScorer.readFrame(stream);
                }
                JSONObject report = StoredScorer.score(engine(getApplicationContext()), frame);
                StoredCheckup checkup = StoredCheckup.parse(report);
                post(() -> showStoredCheckup(checkup));
            } catch (IOException error) {
                String message = error.getMessage();
                post(() -> showScoreFailure(message == null ? "Could not read the selected recording." : message));
            } catch (Exception error) {
                post(() -> showScoreFailure("Choose an original .brush recording from a Hum Electric and try again."));
            }
        });
    }

    private void showStoredCheckup(StoredCheckup checkup) {
        busy = false;
        storedCheckup = checkup;
        LinearLayout page = page();
        add(page, text("Stored check-up", 32, INK), 12);
        NumberFormat numbers = NumberFormat.getNumberInstance();
        numbers.setMaximumFractionDigits(3);
        TextView coverage = text(numbers.format(checkup.coveragePercent) + "% estimated coverage", 28, INK);
        coverage.setTypeface(Typeface.DEFAULT_BOLD);
        add(page, coverage, 10);
        add(page, text("Colgate Connect 2.27.0 · Default check-up, 5 seconds per surface", 16, MUTED), 6);
        DateFormat date = DateFormat.getDateTimeInstance(DateFormat.MEDIUM, DateFormat.SHORT);
        add(page, text(date.format(new Date(checkup.timestampSeconds * 1000L)), 17, INK), 12);
        add(page, text("Motor-on time · " + secondsLabel(numbers, checkup.motorOnMs)
                + "\nModel-processed duration · " + secondsLabel(numbers, checkup.modelDurationMs), 17, INK), 6);
        add(page, button("Export score JSON", true,
                () -> chooseExport(EXPORT_SCORE, "hum-local-brushing-score.json")), 16);
        add(page, button("Score another recording", false, () -> pickDocument(PICK_RECORDING)), 8);
        add(page, button("Back to coaching", false, this::home), 8);
        TextView surfaces = text("Model-assigned surface times", 21, INK);
        surfaces.setTypeface(Typeface.DEFAULT_BOLD);
        add(page, surfaces, 22);
        for (StoredCheckup.Surface surface : checkup.surfaces) {
            LinearLayout row = new LinearLayout(this);
            row.setGravity(Gravity.CENTER_VERTICAL);
            TextView label = text(surface.label, 16, INK);
            row.addView(label, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
            String passes = surface.passCount == 1 ? "1 pass" : surface.passCount + " passes";
            TextView metric = text(secondsLabel(numbers, surface.activeMs) + " · " + passes, 16, MUTED);
            metric.setPadding(dp(12), 0, 0, 0);
            row.addView(metric);
            add(page, row, 12);
        }
    }

    private static String secondsLabel(NumberFormat numbers, long millis) {
        return numbers.format(millis / 1000.0) + " s";
    }

    private void showScoreFailure(String detail) {
        busy = false;
        storedCheckup = null;
        LinearLayout page = page();
        add(page, text("Could not score recording", 30, INK), 14);
        add(page, text(detail, 18, MUTED), 10);
        add(page, button("Choose another recording", true, () -> pickDocument(PICK_RECORDING)), 18);
        add(page, button("Back to coaching", false, this::home), 8);
    }

    private void startSession() {
        if (selected == null || !archiveReady || busy) {
            return;
        }
        BrushPicker.Brush brush = selected;
        boolean rightHanded = !leftHand.isChecked();
        stopDiscovery();
        busy = true;
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        LinearLayout page = page();
        TextView title = text("Two-minute coach", 30, INK);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        add(page, title, 12);
        add(page, text(brush.name, 18, MUTED), 4);
        TextView cue = text("Getting ready…", 26, INK);
        cue.setGravity(Gravity.CENTER);
        add(page, cue, 52);
        long started = System.currentTimeMillis();
        worker.execute(() -> {
            try {
                JSONObject result = GattCoach.runSelected(this, engine(getApplicationContext()),
                        message -> post(() -> cue.setText(message)), brush.device, rightHanded);
                JSONObject record = null;
                String failure = null;
                try {
                    CoachHistory.save(this, brush.name, started, result);
                    record = CoachHistory.latest(this);
                } catch (IOException error) {
                    failure = "The session ended. It could not be saved to history.";
                }
                JSONObject saved = record;
                String historyError = failure;
                post(() -> {
                    if (saved != null) {
                        latest = saved;
                    }
                    String verdict = result.optJSONObject("guidance").isNull("completion")
                            ? "Session ended" : "Two minutes complete";
                    endSession(verdict, duration(result.optLong("motor_on_ms")) + " motor-on"
                            + (historyError == null ? "\nSaved to history" : "\n" + historyError));
                });
            } catch (Exception error) {
                post(() -> endSession("Coaching stopped",
                        "Check that the brush is nearby and ready. Then try again."));
            }
        });
    }

    private void endSession(String title, String detail) {
        busy = false;
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        LinearLayout page = page();
        add(page, text(title, 34, INK), 14);
        add(page, text(detail, 19, MUTED), 14);
        add(page, button("Back to coaching", true, this::home), 24);
        add(page, button("History", false, this::showHistory), 12);
    }

    private void showHistory() {
        stopDiscovery();
        LinearLayout page = page();
        add(page, text("Brushing history", 32, INK), 12);
        add(page, button("Back to coaching", false, this::home), 16);
        add(page, button("Export JSON", false,
                () -> chooseExport(EXPORT_HISTORY, "hum-local-coaching-history.json")), 8);
        LinearLayout items = new LinearLayout(this);
        items.setOrientation(LinearLayout.VERTICAL);
        add(page, items, 8);
        worker.execute(() -> {
            try {
                JSONArray records = CoachHistory.all(this);
                post(() -> {
                    if (records.length() == 0) {
                        add(items, text("No sessions saved yet.", 17, MUTED), 12);
                    }
                    DateFormat date = DateFormat.getDateTimeInstance(DateFormat.MEDIUM, DateFormat.SHORT);
                    for (int index = records.length() - 1; index >= 0; index--) {
                        JSONObject row = records.optJSONObject(index);
                        String detail = summary(row) + "\n" + date.format(new Date(row.optLong("started_at_ms")));
                        add(items, text(detail, 18, INK), 14);
                    }
                });
            } catch (IOException error) {
                post(() -> add(items, text("Could not read the saved history.", 17, MUTED), 12));
            }
        });
    }

    private void chooseExport(int request, String filename) {
        startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                               .setType("application/json")
                               .putExtra(Intent.EXTRA_TITLE, filename), request);
    }

    private void exportHistory(Uri destination) {
        worker.execute(() -> {
            try {
                JSONObject report = new JSONObject().put("version", 1).put("sessions", CoachHistory.all(this));
                writeJson(destination, report);
                post(() -> Toast.makeText(this, "History exported", Toast.LENGTH_SHORT).show());
            } catch (Exception error) {
                post(() -> Toast.makeText(this, "Could not export history", Toast.LENGTH_LONG).show());
            }
        });
    }

    private void exportScore(Uri destination) {
        StoredCheckup checkup = storedCheckup;
        if (checkup == null) {
            Toast.makeText(this, "Choose the recording again to recreate its score.", Toast.LENGTH_LONG).show();
            return;
        }
        worker.execute(() -> {
            try {
                writeJson(destination, checkup.report);
                post(() -> Toast.makeText(this, "Score exported", Toast.LENGTH_SHORT).show());
            } catch (Exception error) {
                post(() -> Toast.makeText(this, "Could not export the score", Toast.LENGTH_LONG).show());
            }
        });
    }

    private void writeJson(Uri destination, JSONObject report) throws IOException, JSONException {
        byte[] bytes = report.toString(2).getBytes(StandardCharsets.UTF_8);
        try (OutputStream stream = getContentResolver().openOutputStream(destination, "wt")) {
            if (stream == null) {
                throw new IOException("Could not open export destination.");
            }
            stream.write(bytes);
        }
    }

    private static String summary(JSONObject record) {
        return record.optString("brush_name") + " · " + duration(record.optLong("motor_on_ms"))
                + (record.optBoolean("guided_goal_completed") ? " · Goal reached" : "");
    }

    private static String duration(long millis) {
        long seconds = millis / 1000;
        return String.format(Locale.ROOT, "%d:%02d", seconds / 60, seconds % 60);
    }

    private LinearLayout page() {
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(PAPER);
        scroll.setOnApplyWindowInsetsListener((view, insets) -> {
            Insets safeArea = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
            view.setPadding(safeArea.left, safeArea.top, safeArea.right, safeArea.bottom);
            WindowInsetsController controller = view.getWindowInsetsController();
            if (controller != null) {
                int lightBars = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                        | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
                controller.setSystemBarsAppearance(lightBars, lightBars);
            }
            return insets;
        });
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(24), dp(24), dp(24), dp(30));
        scroll.addView(page);
        setContentView(scroll);
        scroll.requestApplyInsets();
        return page;
    }

    private TextView text(String value, int size, int color) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextColor(color);
        view.setTextSize(size);
        return view;
    }

    private Button button(String label, boolean primary, Runnable action) {
        Button button = new Button(this);
        button.setText(label);
        button.setAllCaps(false);
        button.setTextColor(primary ? 0xffffffff : INK);
        button.setTextSize(17);
        button.setMinimumHeight(dp(52));
        GradientDrawable surface = new GradientDrawable();
        surface.setColor(primary ? TEAL : 0xffdcece8);
        surface.setCornerRadius(dp(14));
        button.setBackground(surface);
        button.setOnClickListener(view -> action.run());
        return button;
    }

    private void add(LinearLayout parent, android.view.View child, int gap) {
        LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        size.topMargin = dp(gap);
        parent.addView(child, size);
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private void post(Runnable action) {
        runOnUiThread(() -> {
            if (!isFinishing() && !isDestroyed()) {
                action.run();
            }
        });
    }

    @Override
    protected void onStop() {
        stopDiscovery();
        super.onStop();
    }

    @Override
    protected void onDestroy() {
        worker.shutdownNow();
        super.onDestroy();
    }
}
