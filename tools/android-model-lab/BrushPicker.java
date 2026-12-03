package org.humlocal.scorelab;

import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothManager;
import android.bluetooth.le.BluetoothLeScanner;
import android.bluetooth.le.ScanCallback;
import android.bluetooth.le.ScanRecord;
import android.bluetooth.le.ScanResult;
import android.bluetooth.le.ScanSettings;
import android.content.Context;
import android.os.Handler;
import android.os.Looper;
import android.os.ParcelUuid;
import java.io.IOException;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;

/** Discover selected HE1 candidates without connecting or making GATT writes. */
final class BrushPicker {
    private static final int COMPANY = 0x0460;
    private static final ParcelUuid DEVICE_SERVICE =
            ParcelUuid.fromString("04000000-a1d0-4989-b640-cfb64e5c34e0");
    private final Handler main = new Handler(Looper.getMainLooper());
    private final BluetoothLeScanner scanner;
    private final Map<String, Candidate> candidates = new LinkedHashMap<>();
    private final Consumer<List<Brush>> onDevices;
    private final Consumer<String> onFinished;
    private boolean scanning;
    private final Runnable timeout = () -> finish(null);

    static final class Brush {
        final BluetoothDevice device;
        final String name;

        Brush(BluetoothDevice device, String name) {
            this.device = device;
            this.name = name;
        }

        String label() {
            String address = device.getAddress();
            return name + " · " + address.substring(address.length() - 5);
        }
    }

    private static final class Candidate {
        boolean he1;
        boolean normalService;
        String name = "Hum Electric";
    }

    BrushPicker(Context context, Consumer<List<Brush>> onDevices, Consumer<String> onFinished) throws IOException {
        BluetoothManager manager = context.getSystemService(BluetoothManager.class);
        BluetoothAdapter adapter = manager == null ? null : manager.getAdapter();
        if (adapter == null || !adapter.isEnabled() || adapter.getBluetoothLeScanner() == null) {
            throw new IOException("Turn on Bluetooth to find a brush.");
        }
        scanner = adapter.getBluetoothLeScanner();
        this.onDevices = onDevices;
        this.onFinished = onFinished;
    }

    private final ScanCallback callback = new ScanCallback() {
        @Override
        public void onScanResult(int type, ScanResult result) {
            main.post(() -> accept(result));
        }

        @Override
        public void onScanFailed(int errorCode) {
            main.post(() -> finish("Could not scan for brushes. Try again."));
        }
    };

    void start() {
        scanning = true;
        ScanSettings settings = new ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build();
        try {
            scanner.startScan(null, settings, callback);
        } catch (RuntimeException error) {
            scanning = false;
            throw error;
        }
        main.postDelayed(timeout, 9000);
    }

    void stop() {
        main.removeCallbacks(timeout);
        if (scanning) {
            scanning = false;
            scanner.stopScan(callback);
        }
    }

    // Scan and scan-response data can reach the app in separate callbacks.
    private final Map<String, Brush> matches = new LinkedHashMap<>();

    private void accept(ScanResult result) {
        ScanRecord record = result.getScanRecord();
        if (!scanning || record == null) {
            return;
        }
        BluetoothDevice device = result.getDevice();
        String address = device.getAddress();
        byte[] manufacturer = record.getManufacturerSpecificData(COMPANY);
        List<ParcelUuid> services = record.getServiceUuids();
        if (manufacturer != null && manufacturer.length >= 6 && manufacturer[5] != 6) {
            candidates.remove(address);
            if (matches.remove(address) != null) {
                onDevices.accept(new ArrayList<>(matches.values()));
            }
            return;
        }
        boolean he1 = manufacturer != null && manufacturer.length >= 6 && manufacturer[5] == 6;
        boolean normalService = services != null && services.contains(DEVICE_SERVICE);
        if (!he1 && !normalService && !candidates.containsKey(address)) {
            return;
        }
        Candidate candidate = candidates.computeIfAbsent(address, unused -> new Candidate());
        candidate.he1 |= he1;
        candidate.normalService |= normalService;
        String name = record.getDeviceName();
        if (name != null && !name.trim().isEmpty()) {
            candidate.name = name.trim();
        }
        Brush old = matches.get(address);
        if (candidate.he1 && candidate.normalService && (old == null || !old.name.equals(candidate.name))) {
            matches.put(address, new Brush(device, candidate.name));
            onDevices.accept(new ArrayList<>(matches.values()));
        }
    }

    private void finish(String error) {
        if (scanning) {
            stop();
            onFinished.accept(error);
        }
    }
}
