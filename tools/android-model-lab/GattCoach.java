package org.humlocal.scorelab;

import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothGatt;
import android.bluetooth.BluetoothGattCallback;
import android.bluetooth.BluetoothGattCharacteristic;
import android.bluetooth.BluetoothGattDescriptor;
import android.bluetooth.BluetoothGattService;
import android.bluetooth.BluetoothManager;
import android.bluetooth.BluetoothProfile;
import android.bluetooth.BluetoothStatusCodes;
import android.bluetooth.le.BluetoothLeScanner;
import android.bluetooth.le.ScanCallback;
import android.bluetooth.le.ScanFilter;
import android.bluetooth.le.ScanRecord;
import android.bluetooth.le.ScanResult;
import android.bluetooth.le.ScanSettings;
import android.content.Context;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.SystemClock;
import android.util.Log;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.Collections;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.function.Consumer;
import org.json.JSONArray;
import org.json.JSONObject;

/** Connect the archived scorer to the marker-verified synthetic Android lab brush. */
final class GattCoach extends BluetoothGattCallback {
    private static final String NAME = "HumCoachLab";
    private static final String ADDRESS = "C2:F0:00:00:00:62";
    private static final long MOTION_TIMEOUT_MS = 250;
    private static final UUID MARKER_SERVICE = UUID.fromString("c24721d0-f15d-4a35-bf80-65d0786894cc");
    private static final UUID MARKER = UUID.fromString("c24721d1-f15d-4a35-bf80-65d0786894cc");
    private static final UUID DEVICE = UUID.fromString("04000000-a1d0-4989-b640-cfb64e5c34e0");
    private static final UUID SENSORS = UUID.fromString("01000000-a1d0-4989-b640-cfb64e5c34e0");
    private static final UUID VERSION = UUID.fromString("01000004-55d0-4989-b640-cfb64e5c34e0");
    private static final UUID PARAMS = UUID.fromString("02000004-55d0-4989-b640-cfb64e5c34e0");
    private static final UUID RAW = UUID.fromString("01000001-55d0-4989-b640-cfb64e5c34e0");
    private static final UUID CONTROL = UUID.fromString("04000001-55d0-4989-b640-cfb64e5c34e0");
    private static final UUID CCCD = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb");

    private enum Stage { SCAN, CONNECT, DISCOVER, MARKER, VERSION, MOTOR_NOTIFY, RAW_NOTIFY, SCALES, ENABLE, LIVE, DISABLE }
    private enum Motor { UNKNOWN, IDLE, RUNNING, PAUSED, ENDED }

    private final Context context;
    private final ArchivedEngine engine;
    private final Handler handler;
    private final Consumer<String> show;
    private final GuidedPlan guide;
    private final BluetoothDevice selected;
    private final boolean labFixture;
    private final byte hand;
    private final CountDownLatch done = new CountDownLatch(1);
    private final JSONArray motor = new JSONArray();
    private final Runnable motionTimeout = this::motionTimedOut;
    private final Runnable guideDeadline = this::guideDeadlineReached;
    private Stage stage = Stage.SCAN;
    private Motor state = Motor.UNKNOWN;
    private BluetoothLeScanner scanner;
    private BluetoothGatt gatt;
    private BluetoothGattCharacteristic params;
    private BluetoothGattCharacteristic raw;
    private BluetoothGattCharacteristic control;
    private LiveScorer scorer;
    private Exception failure;
    private JSONObject result;
    private boolean scanning;
    private boolean scaleWriteDone;
    private float[] scales;
    private int previousTick = -1;
    private int wraps;
    private int duplicates;
    private int missingTicks;
    private int motionTimeouts;
    private int movingStreak;
    private int positiveCues;
    private int receivedPackets;
    private long sensorTime;
    private long motorTime;
    private long runningSince;
    private long readyAt;
    private long lastMotionArrival = -1;

    private GattCoach(Context context, ArchivedEngine engine, Handler handler, Consumer<String> show, boolean guided,
                      BluetoothDevice selected, boolean rightHanded) {
        this.context = context;
        this.engine = engine;
        this.handler = handler;
        this.show = show;
        guide = new GuidedPlan(guided);
        this.selected = selected;
        labFixture = selected == null || ADDRESS.equals(selected.getAddress());
        hand = (byte) (rightHanded ? 1 : 0);
    }

    static JSONObject run(Context context, ArchivedEngine engine, Consumer<String> show, boolean guided)
            throws Exception {
        return run(context, engine, show, guided, null, true);
    }

    static JSONObject runSelected(Context context, ArchivedEngine engine, Consumer<String> show,
                                  BluetoothDevice device, boolean rightHanded) throws Exception {
        return run(context, engine, show, true, device, rightHanded);
    }

    private static JSONObject run(Context context, ArchivedEngine engine, Consumer<String> show, boolean guided,
                                  BluetoothDevice selected, boolean rightHanded) throws Exception {
        HandlerThread thread = new HandlerThread("hum-gatt");
        thread.start();
        Handler handler = new Handler(thread.getLooper());
        GattCoach coach = new GattCoach(context, engine, handler, show, guided, selected, rightHanded);
        handler.post(() -> coach.step(coach::start));
        try {
            if (!coach.done.await(selected != null ? 300 : guided ? 145 : 24, TimeUnit.SECONDS)) {
                throw new IOException("The brush did not finish its Bluetooth session");
            }
            if (coach.failure != null) {
                throw coach.failure;
            }
            return coach.result;
        } finally {
            CountDownLatch closed = new CountDownLatch(1);
            handler.post(() -> {
                try {
                    coach.close();
                } finally {
                    closed.countDown();
                }
            });
            try {
                closed.await(3, TimeUnit.SECONDS);
            } finally {
                thread.quitSafely();
            }
        }
    }

    @FunctionalInterface
    private interface Operation {
        void run() throws Exception;
    }

    private void step(Operation action) {
        if (done.getCount() == 0) {
            return;
        }
        try {
            action.run();
        } catch (Exception error) {
            Log.e("HumScoreLab", "Bluetooth failed at " + stage + " with " + error.getClass().getSimpleName()
                    + " " + error.getMessage());
            failure = error;
            done.countDown();
        }
    }

    private static void check(boolean condition, String message) throws IOException {
        if (!condition) {
            throw new IOException(message);
        }
    }

    private void scan() throws IOException {
        BluetoothManager manager = context.getSystemService(BluetoothManager.class);
        BluetoothAdapter adapter = manager.getAdapter();
        check(adapter != null && adapter.isEnabled(), "Enable Bluetooth in the disposable Android guest");
        scanner = adapter.getBluetoothLeScanner();
        check(scanner != null, "Android did not provide a BLE scanner");
        ScanFilter filter = new ScanFilter.Builder().setDeviceName(NAME).build();
        ScanSettings settings = new ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build();
        scanning = true;
        show.accept("Looking for the lab brush");
        scanner.startScan(Collections.singletonList(filter), settings, scanEvents);
    }

    private void start() throws IOException {
        if (selected == null) {
            scan();
        } else {
            connect(selected);
        }
    }

    private void connect(BluetoothDevice device) throws IOException {
        stage = Stage.CONNECT;
        show.accept("Connecting to the brush");
        gatt = device.connectGatt(context, false, this, BluetoothDevice.TRANSPORT_LE,
                                  BluetoothDevice.PHY_LE_1M_MASK, handler);
        check(gatt != null, "Android did not start a Bluetooth connection");
    }

    private final ScanCallback scanEvents = new ScanCallback() {
        @Override
        public void onScanResult(int type, ScanResult result) {
            handler.post(() -> step(() -> {
                ScanRecord record = result.getScanRecord();
                if (stage != Stage.SCAN || record == null || !NAME.equals(record.getDeviceName())
                        || !ADDRESS.equals(result.getDevice().getAddress())) {
                    return;
                }
                byte[] model = record.getManufacturerSpecificData(0x0460);
                check(model != null && model.length >= 6 && model[5] == 6,
                        "The lab advertisement did not identify model 6");
                stopScan();
                connect(result.getDevice());
            }));
        }

        @Override
        public void onScanFailed(int error) {
            handler.post(() -> step(() -> check(false, "BLE scan error " + error)));
        }
    };

    private void stopScan() {
        if (scanning) {
            scanner.stopScan(scanEvents);
            scanning = false;
        }
    }

    @Override
    public void onConnectionStateChange(BluetoothGatt link, int status, int newState) {
        step(() -> {
            if (link != gatt) {
                return;
            }
            check(status == BluetoothGatt.GATT_SUCCESS && newState == BluetoothProfile.STATE_CONNECTED
                    && stage == Stage.CONNECT, "BLE link ended or failed with status " + status);
            stage = Stage.DISCOVER;
            check(link.discoverServices(), "Could not start service discovery");
        });
    }

    @Override
    public void onServicesDiscovered(BluetoothGatt link, int status) {
        step(() -> {
            if (link != gatt) {
                return;
            }
            check(stage == Stage.DISCOVER && status == BluetoothGatt.GATT_SUCCESS, "Service discovery failed");
            params = characteristic(DEVICE, PARAMS);
            raw = characteristic(SENSORS, RAW);
            control = characteristic(SENSORS, CONTROL);
            if (labFixture) {
                BluetoothGattCharacteristic marker = characteristic(MARKER_SERVICE, MARKER);
                stage = Stage.MARKER;
                check(gatt.readCharacteristic(marker), "Could not read the lab marker");
            } else {
                readVersions();
            }
        });
    }

    private BluetoothGattCharacteristic characteristic(UUID serviceId, UUID valueId) throws IOException {
        BluetoothGattService service = gatt.getService(serviceId);
        BluetoothGattCharacteristic value = service == null ? null : service.getCharacteristic(valueId);
        check(value != null, "The selected brush is missing a required characteristic");
        return value;
    }

    @Override
    public void onCharacteristicRead(BluetoothGatt link, BluetoothGattCharacteristic value, byte[] bytes, int status) {
        step(() -> {
            if (link != gatt) {
                return;
            }
            if (stage == Stage.MARKER) {
                check(MARKER.equals(value.getUuid()) && status == BluetoothGatt.GATT_SUCCESS
                        && Arrays.equals(bytes, NAME.getBytes(StandardCharsets.US_ASCII)), "Lab marker did not verify");
                if (selected == null) {
                    subscribeMotor();
                } else {
                    readVersions();
                }
            } else {
                check(stage == Stage.VERSION && VERSION.equals(value.getUuid())
                        && status == BluetoothGatt.GATT_SUCCESS && normalVersions(bytes),
                      "The selected brush did not report a supported normal firmware response");
                subscribeMotor();
            }
        });
    }

    private void readVersions() throws IOException {
        stage = Stage.VERSION;
        check(gatt.readCharacteristic(characteristic(DEVICE, VERSION)), "Could not read the brush version");
    }

    private static boolean normalVersions(byte[] bytes) {
        return (bytes.length == 16 || bytes.length == 17) && bytes[11] == 0
                && (bytes.length == 16 || bytes[16] == 0 || bytes[16] == 1);
    }

    private void subscribeMotor() throws IOException {
        stage = Stage.MOTOR_NOTIFY;
        subscribe(params);
    }

    private void subscribe(BluetoothGattCharacteristic value) throws IOException {
        BluetoothGattDescriptor descriptor = value.getDescriptor(CCCD);
        check(descriptor != null && gatt.setCharacteristicNotification(value, true),
              "Could not enable local BLE notifications");
        check(gatt.writeDescriptor(descriptor, BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE)
                == BluetoothStatusCodes.SUCCESS, "Could not write the notification descriptor");
    }

    @Override
    public void onDescriptorWrite(BluetoothGatt link, BluetoothGattDescriptor descriptor, int status) {
        step(() -> {
            if (link != gatt) {
                return;
            }
            check(status == BluetoothGatt.GATT_SUCCESS && CCCD.equals(descriptor.getUuid()),
                  "Notification descriptor write failed");
            UUID parent = descriptor.getCharacteristic().getUuid();
            if (stage == Stage.MOTOR_NOTIFY && PARAMS.equals(parent)) {
                stage = Stage.RAW_NOTIFY;
                subscribe(raw);
            } else {
                check(stage == Stage.RAW_NOTIFY && RAW.equals(parent), "Unexpected notification descriptor reply");
                stage = Stage.SCALES;
                write(params, new byte[] {0x43});
            }
        });
    }

    private void write(BluetoothGattCharacteristic destination, byte[] data) throws IOException {
        int status = gatt.writeCharacteristic(destination, data, BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT);
        check(status == BluetoothStatusCodes.SUCCESS, "Could not start the BLE write " + status);
    }

    @Override
    public void onCharacteristicWrite(BluetoothGatt link, BluetoothGattCharacteristic value, int status) {
        step(() -> {
            if (link != gatt) {
                return;
            }
            check(status == BluetoothGatt.GATT_SUCCESS, "The lab brush rejected a BLE write " + status);
            if (stage == Stage.SCALES && PARAMS.equals(value.getUuid())) {
                scaleWriteDone = true;
                enableWhenReady();
            } else if (stage == Stage.ENABLE && CONTROL.equals(value.getUuid())) {
                stage = Stage.LIVE;
                if (state == Motor.UNKNOWN || state == Motor.IDLE) {
                    showCoach(selected == null ? "Ready" : "Press the brush’s power button to start",
                              SystemClock.elapsedRealtime());
                }
            } else {
                check(stage == Stage.DISABLE && CONTROL.equals(value.getUuid()), "Unexpected BLE write reply");
                finish();
            }
        });
    }

    @Override
    public void onCharacteristicChanged(BluetoothGatt link, BluetoothGattCharacteristic value, byte[] bytes) {
        step(() -> {
            if (link != gatt || bytes.length == 0) {
                return;
            }
            UUID id = value.getUuid();
            if (PARAMS.equals(id) && stage == Stage.SCALES && bytes[0] == 0x43) {
                check(bytes.length == 13, "Invalid sensitivity reply length");
                ByteBuffer body = ByteBuffer.wrap(bytes, 1, 12).order(ByteOrder.LITTLE_ENDIAN);
                scales = new float[] {body.getFloat(), body.getFloat(), body.getFloat()};
                enableWhenReady();
            } else if ((stage == Stage.ENABLE || stage == Stage.LIVE) && PARAMS.equals(id) && bytes[0] == 0x21) {
                motorStatus(bytes);
            } else if ((stage == Stage.ENABLE || stage == Stage.LIVE) && RAW.equals(id)) {
                motion(bytes);
            }
        });
    }

    private void enableWhenReady() throws Exception {
        if (scales == null || !scaleWriteDone) {
            return;
        }
        scorer = new LiveScorer(engine, context.getAssets(), scales[0], scales[1]);
        readyAt = SystemClock.elapsedRealtime();
        stage = Stage.ENABLE;
        write(control, streamCommand(true));
    }

    private byte[] streamCommand(boolean active) {
        return new byte[] {(byte) (active ? 1 : 0), 0, 0x32, hand};
    }

    private void motorStatus(byte[] bytes) throws Exception {
        check(bytes.length >= 3 && (bytes[1] == 0 || bytes[1] == 1)
                && (bytes[2] == 0 || bytes[2] == 1) && !(bytes[1] == 0 && bytes[2] == 1),
              "Invalid brush motor status");
        long now = SystemClock.elapsedRealtime();
        Motor next = bytes[2] == 1 ? Motor.RUNNING : bytes[1] == 1 ? Motor.PAUSED
                : state == Motor.RUNNING || state == Motor.PAUSED ? Motor.ENDED : Motor.IDLE;
        if (next == state) {
            return;
        }
        if (state == Motor.UNKNOWN) {
            if (next == Motor.PAUSED && selected != null) {
                show.accept("Start the brush to begin counting motor-on time");
                return;
            }
            check(selected != null || next == Motor.IDLE, "The lab brush did not send its initial idle state");
        }
        if (state == Motor.RUNNING) {
            motorTime += now - runningSince;
            // Settle the clock on a pause or stop without entering another region.
            guide.reachGoal(motorTime, now - readyAt);
        }
        if (next == Motor.RUNNING) {
            runningSince = now;
            watchMotion();
        } else {
            handler.removeCallbacks(motionTimeout);
            handler.removeCallbacks(guideDeadline);
        }
        state = next;
        movingStreak = 0;
        motor.put(new JSONObject().put("state", next.name()).put("elapsed_ms", now - readyAt)
                  .put("motor_on_ms", motorTime));
        switch (next) {
            case RUNNING:
                advanceGuide(now, false);
                scheduleGuide(now);
                showCoach("Brushing", now);
                break;
            case PAUSED:
                showCoach("Paused", now);
                break;
            case ENDED:
                showCoach("Brush stopped", now);
                stage = Stage.DISABLE;
                write(control, streamCommand(false));
                break;
            default:
                break;
        }
    }

    private void motion(byte[] bytes) throws Exception {
        check(bytes.length == 20, "Invalid raw motion packet length");
        receivedPackets++;
        int tick = (bytes[0] & 0xff) | (bytes[1] & 0xff) << 8;
        long arrived = SystemClock.elapsedRealtime();
        if (previousTick >= 0) {
            int difference = (tick - previousTick) & 0xffff;
            if (difference == 0) {
                duplicates++;
                waitForFreshMotion();
                return;
            }
            check(difference <= 250, "The sensor counter jumped beyond the lab continuity limit");
            if (tick < previousTick) {
                wraps++;
            }
            missingTicks += difference - 1;
            sensorTime += difference * 20L;
            if (difference != 1 || arrived - lastMotionArrival > MOTION_TIMEOUT_MS) {
                waitForFreshMotion();
            }
        }
        previousTick = tick;
        lastMotionArrival = arrived;
        if (state != Motor.RUNNING && state != Motor.PAUSED) {
            return;
        }
        boolean paused = state == Motor.PAUSED;
        if (!paused) {
            watchMotion();
            if (advanceGuide(arrived, true)) {
                scheduleGuide(arrived);
            }
        }
        movingStreak = paused ? 0 : movingStreak + 1;
        JSONObject update = scorer.add(sensorTime, guide.zone(), paused, bytes);
        if (update == null) {
            return;
        }
        update.put("prompt_position", guide.position()).put("motor_on_ms", activeTime(arrived))
                .put("received_elapsed_ms", arrived - readyAt)
                .put("active_contiguous_samples", movingStreak);
        if (paused || guide.completed()) {
            return;
        }
        long feedbackTime = SystemClock.elapsedRealtime();
        if (advanceGuide(feedbackTime, true)) {
            // Keep the result under its input prompt, but don't show a cue from
            // a native call that finished after the next prompt became due.
            scheduleGuide(feedbackTime);
            return;
        }
        JSONObject quality = update.optJSONObject("quality");
        String speed = movingStreak < 25 || quality == null ? "" : quality.optString("speed");
        boolean positive = movingStreak >= 25 && update.getBoolean("prompt_credit") && quality != null
                && quality.getBoolean("movement_correct") && "Correct".equals(speed);
        update.put("movement_feedback", positive);
        String cue;
        if (positive) {
            positiveCues++;
            cue = "Good movement";
        } else if ("Underspeed".equals(speed)) {
            cue = "Move the brush";
        } else if ("Overspeed".equals(speed)) {
            cue = "Slow down";
        } else {
            cue = "Keep brushing";
        }
        update.put("cue", cue);
        showCoach(cue, feedbackTime);
    }

    private long activeTime(long now) {
        return motorTime + (state == Motor.RUNNING ? now - runningSince : 0);
    }

    private void showCoach(String status, long now) {
        show.accept(guide.screen(status, activeTime(now)));
    }

    private boolean advanceGuide(long now, boolean announce) throws Exception {
        if (!guide.advance(activeTime(now), now - readyAt)) {
            return false;
        }
        movingStreak = 0;
        if (announce) {
            showCoach("Next area", now);
        }
        return true;
    }

    private void scheduleGuide(long now) {
        handler.removeCallbacks(guideDeadline);
        long next = guide.nextBoundary();
        if (next >= 0 && state == Motor.RUNNING) {
            handler.postDelayed(guideDeadline, Math.max(1, next - activeTime(now)));
        }
    }

    private void guideDeadlineReached() {
        step(() -> {
            if (state == Motor.RUNNING) {
                long now = SystemClock.elapsedRealtime();
                advanceGuide(now, true);
                scheduleGuide(now);
            }
        });
    }

    private void watchMotion() {
        handler.removeCallbacks(motionTimeout);
        handler.postDelayed(motionTimeout, MOTION_TIMEOUT_MS);
    }

    private void motionTimedOut() {
        if (done.getCount() != 0 && state == Motor.RUNNING) {
            motionTimeouts++;
            waitForFreshMotion();
        }
    }

    private void waitForFreshMotion() {
        movingStreak = 0;
        if (state == Motor.RUNNING && !guide.completed()) {
            showCoach("Brushing · waiting for a fresh motion window", SystemClock.elapsedRealtime());
        }
    }

    private void finish() throws Exception {
        result = scorer.report().put("guidance", guide.report())
                .put("motor", motor).put("motor_on_ms", motorTime)
                .put("sensor_packets_received", receivedPackets).put("sensor_tick_wraps", wraps)
                .put("duplicate_ticks", duplicates).put("missing_ticks", missingTicks)
                .put("motion_timeouts", motionTimeouts)
                .put("movement_feedback_count", positiveCues).put("stream_disable_acknowledged", true);
        if (labFixture) {
            result.put("fixture", NAME);
        }
        if (guide.mode().equals("single_area")) {
            result.put("target_zone", guide.zone());
        }
        done.countDown();
    }

    private void close() {
        done.countDown();
        handler.removeCallbacks(motionTimeout);
        handler.removeCallbacks(guideDeadline);
        stopScan();
        if (gatt != null) {
            gatt.disconnect();
            gatt.close();
            gatt = null;
        }
        if (scorer != null) {
            try {
                scorer.close();
            } catch (Exception error) {
                Log.e("HumScoreLab", "Could not release the live scoring session");
            }
        }
    }
}
