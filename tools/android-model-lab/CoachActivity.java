package org.humlocal.scorelab;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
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
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.text.DateFormat;
import java.text.NumberFormat;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.Consumer;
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
    private static final int EXPORT_ORIGINAL = 15;
    private static final int EXPORT_RECORDING_BACKUP = 16;
    private static final int EXPORT_BACKUP = 17;
    private static final int PICK_PHONE_BACKUP = 18;
    private static final int PICK_LEGACY_HE1_BACKUP = 19;
    private static final String SCORE_STATE = "stored_score";
    private static final String RECORDING_STATE = "saved_recording";
    private static final String RECORDING_NAME_STATE = "saved_recording_name";
    private static final String RECORDING_NOTICE_STATE = "saved_recording_notice";
    private static final String BACKUP_FILE_STATE = "library_backup_file";
    private static final String BACKUP_SUMMARY_STATE = "library_backup_summary";
    private static final String BACKUP_PHONE_STATE = "backup_from_phone";
    private static final String BACKUP_FILE_PREFIX = "hum-recordings-";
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
    private String recordingId;
    private String recordingName;
    private String recordingNotice;
    private File pendingBackupFile;
    private String pendingBackupSummary;
    private boolean pendingBackupFromPhone;
    private TextView setup;
    private TextView scanState;
    private TextView recent;
    private Button choose;
    private Button find;
    private Button start;
    private Button readStored;
    private Button readQueue;
    private Button history;
    private Button scoreRecording;
    private Button scorePhoneBackup;
    private Button savedRecordings;
    private CheckBox leftHand;
    private LinearLayout brushes;

    @Override
    public void onCreate(Bundle state) {
        super.onCreate(state);
        home();
        if (state != null) {
            String file = state.getString(BACKUP_FILE_STATE);
            if (file != null && file.matches(BACKUP_FILE_PREFIX + "[0-9]+\\.json")) {
                pendingBackupFile = new File(getCacheDir(), file);
                pendingBackupSummary = state.getString(BACKUP_SUMMARY_STATE);
                pendingBackupFromPhone = state.getBoolean(BACKUP_PHONE_STATE);
            }
        }
        String savedRecording = state == null ? null : state.getString(RECORDING_STATE);
        recordingId = savedRecording;
        if (savedRecording != null) {
            recordingName = state.getString(RECORDING_NAME_STATE);
            recordingNotice = state.getString(RECORDING_NOTICE_STATE);
        }
        if (state != null && state.getString(SCORE_STATE) != null) {
            try {
                showStoredCheckup(StoredCheckup.parse(new JSONObject(state.getString(SCORE_STATE))));
            } catch (JSONException error) {
                if (savedRecording == null) {
                    showScoreFailure("Choose the recording again to recreate its score.");
                }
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
                if (savedRecording != null && storedCheckup == null && savedRecording.equals(recordingId)) {
                    openSavedRecording(savedRecording, recordingNotice);
                }
            });
        });
    }

    @Override
    protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        if (storedCheckup != null) {
            state.putString(SCORE_STATE, storedCheckup.report.toString());
        }
        if (recordingId != null) {
            state.putString(RECORDING_STATE, recordingId);
            state.putString(RECORDING_NAME_STATE, recordingName);
            state.putString(RECORDING_NOTICE_STATE, recordingNotice);
        }
        if (pendingBackupFile != null) {
            state.putString(BACKUP_FILE_STATE, pendingBackupFile.getName());
            state.putString(BACKUP_SUMMARY_STATE, pendingBackupSummary);
            state.putBoolean(BACKUP_PHONE_STATE, pendingBackupFromPhone);
        }
    }

    private void home() {
        clearRecording();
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
        scanState = text(selected == null ? "" : "Selected " + selected.label(), 16, MUTED);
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
        readStored = button("Read stored brushing", false, this::readStoredBrushing);
        add(page, readStored, 8);
        readQueue = button("Read queued brushings", false, this::readStoredQueue);
        add(page, readQueue, 8);
        recent = text("", 16, MUTED);
        add(page, recent, 18);
        history = button("History", false, this::showHistory);
        add(page, history, 8);
        scoreRecording = button("Score saved recording", false, () -> pickDocument(PICK_RECORDING));
        add(page, scoreRecording, 8);
        scorePhoneBackup = button("Score Hum Electric phone backup", false, this::choosePhoneBackup);
        add(page, scorePhoneBackup, 8);
        savedRecordings = button("Stored recordings", false, this::showSavedRecordings);
        add(page, savedRecordings, 8);
        refreshHome();
    }

    private void refreshHome() {
        setup.setText(archiveReady ? "Offline model ready"
                : "Choose your local Colgate Connect 2.27.0 archive to enable coaching and scoring.");
        choose.setEnabled(!busy);
        find.setEnabled(!busy);
        start.setEnabled(archiveReady && !busy && selected != null);
        leftHand.setVisibility(selected == null ? CheckBox.GONE : CheckBox.VISIBLE);
        start.setVisibility(selected == null ? Button.GONE : Button.VISIBLE);
        readStored.setEnabled(!busy && selected != null);
        readStored.setVisibility(selected == null ? Button.GONE : Button.VISIBLE);
        readQueue.setEnabled(!busy && selected != null);
        readQueue.setVisibility(selected == null ? Button.GONE : Button.VISIBLE);
        history.setEnabled(!busy);
        scoreRecording.setEnabled(archiveReady && !busy);
        scoreRecording.setAlpha(scoreRecording.isEnabled() ? 1f : 0.5f);
        scorePhoneBackup.setEnabled(archiveReady && !busy);
        scorePhoneBackup.setAlpha(scorePhoneBackup.isEnabled() ? 1f : 0.5f);
        savedRecordings.setEnabled(!busy);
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

    private void choosePhoneBackup() {
        new AlertDialog.Builder(this)
                .setTitle("Which recordings should be scored?")
                .setItems(new String[] {"Identified Hum Electric HE1 recordings",
                        "Include unlabeled recordings from known HE1 brushes"},
                        (dialog, choice) -> pickDocument(choice == 0 ? PICK_PHONE_BACKUP : PICK_LEGACY_HE1_BACKUP))
                .setNegativeButton("Cancel", null)
                .show();
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == EXPORT_BACKUP) {
            finishBackupExport(result == RESULT_OK && data != null ? data.getData() : null);
            return;
        }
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
        if (request == PICK_PHONE_BACKUP || request == PICK_LEGACY_HE1_BACKUP) {
            prepareBackup(data.getData(), request == PICK_LEGACY_HE1_BACKUP);
            return;
        }
        if (request == EXPORT_SCORE) {
            exportScore(data.getData());
            return;
        }
        if (request == EXPORT_ORIGINAL) {
            exportOriginal(data.getData());
            return;
        }
        if (request == EXPORT_RECORDING_BACKUP) {
            exportRecordingBackup(data.getData());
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

    private void readStoredBrushing() {
        if (selected == null || busy) {
            return;
        }
        BrushPicker.Brush brush = selected;
        boolean scoreAfterRead = archiveReady;
        Context app = getApplicationContext();
        stopDiscovery();
        busy = true;
        clearRecording();
        add(page(), text("Reading stored brushing…", 26, INK), 28);
        worker.execute(() -> {
            AtomicReference<StoredRecordingStore.Entry> captured = new AtomicReference<>();
            String notice;
            String readProblem = null;
            try {
                GattStoredRecording.Result result = GattStoredRecording.read(app, brush.device,
                        (frame, count) -> captured.set(StoredRecordingStore.save(
                                app, brush.device.getAddress(), brush.name, frame, count)));
                if (result.pendingBefore == 0) {
                    post(() -> showReadStatus("No stored brushing", "The brush reported an empty Classic file queue."));
                    return;
                }
                notice = result.pendingAfter < 0 ? "Queue count after reading is unavailable."
                        : "Pending on brush · " + result.pendingBefore + " before, " + result.pendingAfter + " after";
                if (result.warning != null) {
                    notice += "\n" + result.warning;
                }
            } catch (Exception error) {
                notice = "The connection ended before the queue could be checked.";
                if (error instanceof IOException) {
                    readProblem = error.getMessage();
                } else if (error instanceof SecurityException) {
                    readProblem = "Allow Nearby Devices to read the brush.";
                }
            }
            StoredRecordingStore.Entry original = captured.get();
            if (original == null) {
                String detail = readProblem == null ? "Wake the brush, leave its motor off, and try again." : readProblem;
                post(() -> showReadStatus("Could not read stored brushing",
                        detail));
                return;
            }
            presentOriginal(original, notice, scoreAfterRead);
        });
    }

    private void readStoredQueue() {
        if (selected == null || busy) {
            return;
        }
        BrushPicker.Brush brush = selected;
        Context app = getApplicationContext();
        stopDiscovery();
        clearRecording();
        busy = true;
        LinearLayout page = page();
        add(page, text("Reading queued brushings", 30, INK), 14);
        add(page, text(brush.name, 18, MUTED), 8);
        TextView status = text("Checking the brush queue…", 18, INK);
        add(page, status, 12);
        AtomicBoolean stopping = new AtomicBoolean();
        AtomicInteger verified = new AtomicInteger();
        Button stop = button("Stop after current recording", false, () -> {
            stopping.set(true);
            status.setText("Finishing the current Bluetooth operation…");
        });
        add(page, stop, 20);
        worker.execute(() -> {
            try {
                GattStoredRecording.Result result = GattStoredRecording.readQueue(app, brush.device,
                        (frame, count) -> {
                            StoredRecordingStore.save(app, brush.device.getAddress(), brush.name, frame, count);
                            int total = verified.incrementAndGet();
                            post(() -> {
                                if (!stopping.get()) {
                                    status.setText(verifiedRecordings(total));
                                }
                            });
                        }, stopping::get);
                post(() -> showQueueResult(result));
            } catch (Exception error) {
                String message = error instanceof IOException ? error.getMessage() : null;
                String detail = message == null ? "Wake the brush, leave its motor off, and try again." : message;
                int total = verified.get();
                post(() -> showReadStatus("Could not finish reading the queue",
                        verifiedRecordings(total) + "\n" + detail));
            }
        });
    }

    private void showQueueResult(GattStoredRecording.Result result) {
        String title;
        switch (result.stopReason) {
            case EMPTY:
                showReadStatus("No stored brushings", "The brush reported an empty Classic file queue.");
                return;
            case REPEATED_FILE:
                title = "Stopped at a repeated recording";
                break;
            case COUNT_CHANGED:
                title = "Stopped after the queue count changed";
                break;
            case STOPPED:
                title = "Queued read stopped";
                break;
            case INTERRUPTED:
                title = "Queued read interrupted";
                break;
            default:
                title = "Queued read complete";
                break;
        }
        String detail = verifiedRecordings(result.distinctFiles);
        if (result.pendingBefore >= 0) {
            detail += "\nPending on brush · " + result.pendingBefore + " before, "
                    + (result.pendingAfter < 0 ? "after unavailable" : result.pendingAfter + " after");
        }
        if (result.warning != null) {
            detail += "\n" + result.warning;
        }
        showReadStatus(title, detail);
    }

    private static String verifiedRecordings(int count) {
        return count + (count == 1 ? " distinct recording verified" : " distinct recordings verified");
    }

    private void showReadStatus(String title, String detail) {
        showBackupStatus(title, detail, false);
    }

    private void showBackupStatus(String title, String detail, boolean fromPhone) {
        busy = false;
        LinearLayout page = page();
        add(page, text(title, 30, INK), 14);
        add(page, text(detail, 18, MUTED), 10);
        add(page, button("Back to coaching", true, this::home), 18);
        if (fromPhone) {
            add(page, button("Score another Hum Electric backup", false, this::choosePhoneBackup), 8);
        } else {
            add(page, button("Stored recordings", false, this::showSavedRecordings), 8);
        }
    }

    private void showSavedRecordings() {
        stopDiscovery();
        clearRecording();
        LinearLayout page = page();
        add(page, text("Stored recordings", 32, INK), 12);
        add(page, button("Back to coaching", false, this::home), 16);
        LinearLayout items = new LinearLayout(this);
        items.setOrientation(LinearLayout.VERTICAL);
        add(page, items, 8);
        worker.execute(() -> {
            try {
                List<StoredRecordingStore.Entry> originals = StoredRecordingStore.all(this);
                post(() -> {
                    if (originals.isEmpty()) {
                        add(items, text("No original files saved yet.", 17, MUTED), 12);
                    } else {
                        add(items, button("Export stored recordings backup", true, () -> prepareBackup(null, false)), 12);
                    }
                    DateFormat date = DateFormat.getDateTimeInstance(DateFormat.MEDIUM, DateFormat.SHORT);
                    for (StoredRecordingStore.Entry original : originals) {
                        String label = original.brushName + "\n" + date.format(new Date(original.timestampSeconds * 1000L));
                        add(items, button(label, false, () -> showSavedRecording(original, null, null)), 10);
                    }
                });
            } catch (IOException error) {
                post(() -> add(items, text("Could not open the saved recordings.", 17, MUTED), 12));
            }
        });
    }

    private void prepareBackup(Uri phoneBackup, boolean includeUnidentified) {
        stopDiscovery();
        clearRecording();
        boolean fromPhone = phoneBackup != null;
        LinearLayout page = page();
        add(page, text(fromPhone ? "Scoring phone backup…" : "Preparing recording backup…", 30, INK), 14);
        TextView progress = text(fromPhone ? "Checking the selected backup…" : "Checking saved recordings…", 17, MUTED);
        add(page, progress, 10);
        AtomicBoolean stopped = new AtomicBoolean();
        Consumer<String> update = message -> post(() -> progress.setText(message));
        Button cancel = button("Cancel backup", false, () -> {
            stopped.set(true);
            returnFromBackup(fromPhone);
        });
        add(page, cancel, 16);
        worker.execute(() -> {
            File staged = null;
            try {
                staged = File.createTempFile(BACKUP_FILE_PREFIX, ".json", getCacheDir());
                String summary;
                try (OutputStream stream = new FileOutputStream(staged)) {
                    summary = fromPhone
                            ? writeScoredPhoneBackup(phoneBackup, stream, includeUnidentified, stopped, update)
                            : writeStoredLibraryBackup(stream, stopped, update);
                }
                File complete = staged;
                runOnUiThread(() -> {
                    if (stopped.get() || isFinishing() || isDestroyed()) {
                        discardBackupFile(complete);
                    } else {
                        chooseBackupExport(complete, summary, fromPhone);
                    }
                });
                staged = null;
            } catch (InterruptedException error) {
                Thread.currentThread().interrupt();
                post(() -> {
                    if (!stopped.get()) {
                        showBackupStatus("Preparing the backup was interrupted", "Try preparing the backup again.",
                                fromPhone);
                    }
                });
            } catch (IOException | JSONException | SecurityException error) {
                post(() -> {
                    if (!stopped.get()) {
                        showBackupStatus("Could not prepare the recording backup", error.getMessage() == null
                                ? "Try preparing the backup again." : error.getMessage(), fromPhone);
                    }
                });
            } finally {
                discardBackupFile(staged);
            }
        });
    }

    private String writeStoredLibraryBackup(OutputStream stream, AtomicBoolean stopped, Consumer<String> update)
            throws IOException, JSONException, InterruptedException {
        boolean modelReady = CoachArchive.isReady(this);
        PortableRecordingBackup.Result result = PortableRecordingBackup.writeLibrary(this, stream,
                modelReady ? this::calculateCheckup : null, stopped::get, (completed, total) -> {
                    if (completed == total || completed % 25 == 0) {
                        update.accept("Prepared " + completed + " of " + total);
                    }
                });
        String summary = "Originals · " + result.recordings + "\nCheck-ups · " + result.scores;
        if (result.failedScores > 0) {
            summary += "\nCould not score " + result.failedScores
                    + (result.failedScores == 1 ? " original. It is included." : " originals. They are included.");
        } else if (!modelReady) {
            summary += "\nImport the offline model to include check-ups.";
        }
        if (result.missingSavedTimes > 0) {
            summary += "\nThe backup uses the export time for originals without a saved time.";
        }
        return summary;
    }

    private String writeScoredPhoneBackup(Uri backup, OutputStream stream, boolean includeUnidentified,
                                          AtomicBoolean stopped, Consumer<String> update)
            throws IOException, JSONException, InterruptedException {
        if (!CoachArchive.isReady(this)) {
            throw new IOException("Choose the Colgate Connect archive to enable scoring first.");
        }
        PortableBackupScorer.Result result;
        try (InputStream source = getContentResolver().openInputStream(backup)) {
            if (source == null) {
                throw new IOException("Could not open the selected backup.");
            }
            result = PortableBackupScorer.score(source, stream, this::calculateCheckup, includeUnidentified,
                    stopped::get, processed -> {
                if (processed == 1 || processed % 25 == 0) {
                    update.accept("Checked " + processed + (processed == 1 ? " recording." : " recordings."));
                }
            });
        }
        String summary = "Originals · " + result.recordings + "\nNew check-ups · " + result.scoresAdded
                + "\nExisting check-ups kept · " + result.scoresKept;
        if (result.otherModel > 0) {
            summary += "\nOther brush models kept · " + result.otherModel;
        }
        if (result.unidentified > 0) {
            summary += "\nNo model saved · " + result.unidentified;
        }
        if (result.unsupported > 0) {
            summary += "\nUnsupported recordings kept · " + result.unsupported;
        }
        if (result.failedScores > 0) {
            summary += "\nCould not score · " + result.failedScores;
        }
        return summary;
    }

    private void chooseBackupExport(File staged, String summary, boolean fromPhone) {
        pendingBackupFile = staged;
        pendingBackupSummary = summary;
        pendingBackupFromPhone = fromPhone;
        showBackupStatus("Recording backup ready", summary, fromPhone);
        try {
            chooseExport(EXPORT_BACKUP, fromPhone ? "hum-local-phone-checkups.json" : "hum-local-stored-recordings.json");
        } catch (ActivityNotFoundException error) {
            finishBackupExport(null);
            showBackupStatus("Could not open the file picker", "Try preparing the backup again.", fromPhone);
        }
    }

    private void finishBackupExport(Uri destination) {
        File staged = pendingBackupFile;
        String summary = pendingBackupSummary;
        boolean fromPhone = pendingBackupFromPhone;
        pendingBackupFile = null;
        pendingBackupSummary = null;
        pendingBackupFromPhone = false;
        if (destination == null) {
            discardBackupFile(staged);
            returnFromBackup(fromPhone);
            return;
        }
        if (staged == null) {
            showBackupStatus("The temporary backup expired", "Try preparing the backup again.", fromPhone);
            return;
        }
        add(page(), text("Saving recording backup…", 30, INK), 18);
        worker.execute(() -> {
            try (InputStream source = Files.newInputStream(staged.toPath());
                 OutputStream stream = getContentResolver().openOutputStream(destination, "wt")) {
                if (stream == null) {
                    throw new IOException("Could not open export destination.");
                }
                source.transferTo(stream);
            } catch (IOException | SecurityException error) {
                post(() -> showBackupStatus("Could not save the recording backup",
                        "Check the destination and try again.", fromPhone));
                return;
            } finally {
                discardBackupFile(staged);
            }
            post(() -> showBackupStatus("Recording backup saved", summary, fromPhone));
        });
    }

    private void returnFromBackup(boolean fromPhone) {
        if (fromPhone) {
            home();
        } else {
            showSavedRecordings();
        }
    }

    private static void discardBackupFile(File file) {
        if (file != null) {
            try {
                Files.deleteIfExists(file.toPath());
            } catch (IOException | SecurityException ignored) {
                // Android may reclaim files in this private cache.
            }
        }
    }

    private void openSavedRecording(String id, String notice) {
        busy = true;
        add(page(), text("Opening saved brushing…", 26, INK), 28);
        worker.execute(() -> {
            try {
                StoredRecordingStore.Entry original = StoredRecordingStore.get(this, id);
                post(() -> showSavedRecording(original, notice, null));
            } catch (IOException error) {
                post(() -> showReadStatus("Could not open the saved brushing", "Open Stored recordings to choose a file."));
            }
        });
    }

    private StoredCheckup calculateCheckup(byte[] frame) throws Exception {
        return StoredCheckup.parse(StoredScorer.score(engine(getApplicationContext()), frame));
    }

    private void presentOriginal(StoredRecordingStore.Entry original, String notice, boolean score) {
        if (score) {
            try {
                StoredCheckup checkup = calculateCheckup(original.frame);
                post(() -> {
                    useRecording(original, notice);
                    showStoredCheckup(checkup);
                });
            } catch (Exception error) {
                post(() -> showSavedRecording(original, notice, "Could not calculate a score. The original is saved."));
            }
        } else {
            post(() -> showSavedRecording(original, notice, null));
        }
    }

    private void useRecording(StoredRecordingStore.Entry original, String notice) {
        recordingId = original.id;
        recordingName = original.brushName;
        recordingNotice = notice;
    }

    private void clearRecording() {
        storedCheckup = null;
        recordingId = null;
        recordingName = null;
        recordingNotice = null;
    }

    private void showSavedRecording(StoredRecordingStore.Entry original, String notice, String scoringError) {
        busy = false;
        storedCheckup = null;
        useRecording(original, notice);
        LinearLayout page = page();
        add(page, text("Saved brushing", 32, INK), 12);
        add(page, text(original.brushName, 20, INK), 12);
        DateFormat date = DateFormat.getDateTimeInstance(DateFormat.MEDIUM, DateFormat.SHORT);
        NumberFormat numbers = NumberFormat.getNumberInstance();
        numbers.setMaximumFractionDigits(3);
        add(page, text(date.format(new Date(original.timestampSeconds * 1000L))
                + "\nMotor-on time · " + secondsLabel(numbers, original.motorOnMs), 17, INK), 8);
        String queue = notice == null ? "Pending when read · " + original.pendingCount : notice;
        add(page, text(queue, 16, MUTED), 8);
        if (scoringError != null) {
            add(page, text(scoringError, 16, MUTED), 8);
        }
        if (archiveReady) {
            add(page, button("Score saved brushing", true, () -> {
                busy = true;
                add(page(), text("Scoring recording…", 26, INK), 28);
                worker.execute(() -> presentOriginal(original, notice, true));
            }), 16);
        }
        add(page, button("Export recording backup", !archiveReady, this::chooseRecordingBackup), 8);
        add(page, button("Export original recording", false, this::chooseOriginalExport), 8);
        add(page, button("Stored recordings", false, this::showSavedRecordings), 8);
        add(page, button("Back to coaching", false, this::home), 8);
    }

    private void scoreRecording(Uri source) {
        if (busy) {
            return;
        }
        busy = true;
        clearRecording();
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
                StoredCheckup checkup = calculateCheckup(frame);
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
        if (recordingName != null) {
            String label = recordingNotice == null ? recordingName : recordingName + "\n" + recordingNotice;
            add(page, text(label, 16, MUTED), 8);
        }
        if (recordingId != null) {
            add(page, button("Export recording backup", true, this::chooseRecordingBackup), 16);
        }
        add(page, button("Export score JSON", recordingId == null,
                () -> chooseExport(EXPORT_SCORE, "hum-local-brushing-score.json")), 8);
        if (recordingId != null) {
            add(page, button("Export original recording", false, this::chooseOriginalExport), 8);
            add(page, button("Stored recordings", false, this::showSavedRecordings), 8);
        } else {
            add(page, button("Score another recording", false, () -> pickDocument(PICK_RECORDING)), 8);
        }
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
        clearRecording();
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
        chooseExport(request, filename, "application/json");
    }

    private void chooseOriginalExport() {
        chooseExport(EXPORT_ORIGINAL, "hum-local-original.brush", "application/octet-stream");
    }

    private void chooseRecordingBackup() {
        chooseExport(EXPORT_RECORDING_BACKUP, "hum-local-recording-backup.json");
    }

    private void chooseExport(int request, String filename, String mimeType) {
        startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                               .setType(mimeType)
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

    private void exportOriginal(Uri destination) {
        String id = recordingId;
        if (id == null) {
            Toast.makeText(this, "Open Stored recordings to choose an original.", Toast.LENGTH_LONG).show();
            return;
        }
        worker.execute(() -> {
            try {
                StoredRecordingStore.Entry original = StoredRecordingStore.get(this, id);
                writeDocument(destination, original.frame);
                post(() -> Toast.makeText(this, "Original recording exported", Toast.LENGTH_SHORT).show());
            } catch (IOException | SecurityException error) {
                post(() -> Toast.makeText(this, "Could not export the original recording", Toast.LENGTH_LONG).show());
            }
        });
    }

    private void exportRecordingBackup(Uri destination) {
        String id = recordingId;
        StoredCheckup displayedScore = storedCheckup;
        if (id == null) {
            Toast.makeText(this, "Open Stored recordings to choose an original.", Toast.LENGTH_LONG).show();
            return;
        }
        worker.execute(() -> {
            try {
                StoredRecordingStore.Entry original = StoredRecordingStore.get(this, id);
                StoredCheckup checkup = displayedScore;
                boolean scoreUnavailable = false;
                if (checkup == null && CoachArchive.isReady(this)) {
                    try {
                        checkup = calculateCheckup(original.frame);
                    } catch (Exception error) {
                        scoreUnavailable = true;
                    }
                }
                writeJson(destination, PortableRecordingBackup.encode(original, checkup));
                String message = scoreUnavailable ? "Original saved in the backup. Check-up unavailable."
                        : checkup == null ? "Original saved in the backup."
                        : "Original and check-up saved in the backup.";
                post(() -> Toast.makeText(this, message, Toast.LENGTH_LONG).show());
            } catch (IOException | JSONException | SecurityException error) {
                post(() -> Toast.makeText(this, "Could not export the recording backup", Toast.LENGTH_LONG).show());
            }
        });
    }

    private void writeJson(Uri destination, JSONObject report) throws IOException, JSONException {
        writeDocument(destination, report.toString(2).getBytes(StandardCharsets.UTF_8));
    }

    private void writeDocument(Uri destination, byte[] bytes) throws IOException {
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
