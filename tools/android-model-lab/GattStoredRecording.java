package org.humlocal.scorelab;

import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothGatt;
import android.bluetooth.BluetoothGattCallback;
import android.bluetooth.BluetoothGattCharacteristic;
import android.bluetooth.BluetoothGattDescriptor;
import android.bluetooth.BluetoothGattService;
import android.bluetooth.BluetoothProfile;
import android.bluetooth.BluetoothStatusCodes;
import android.content.Context;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.SystemClock;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.Arrays;
import java.util.UUID;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;

/** Read one Classic recording from a selected Hum Electric without sending an erase. */
final class GattStoredRecording extends BluetoothGattCallback {
    private static final UUID DEVICE = UUID.fromString("04000000-a1d0-4989-b640-cfb64e5c34e0");
    private static final UUID VERSION = UUID.fromString("01000004-55d0-4989-b640-cfb64e5c34e0");
    private static final UUID FILES = UUID.fromString("06000000-a1d0-4989-b640-cfb64e5c34e0");
    private static final UUID COMMAND = UUID.fromString("01000006-55d0-4989-b640-cfb64e5c34e0");
    private static final UUID DATA = UUID.fromString("02000006-55d0-4989-b640-cfb64e5c34e0");
    private static final UUID CCCD = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb");
    private static final long CONNECT_TIMEOUT_MS = 15_000;
    private static final long COMMAND_TIMEOUT_MS = 5_000;
    private static final long STREAM_TIMEOUT_MS = 30_000;
    private static final byte[] OPEN = {0x00, 0x00};
    private static final byte[] COUNT = {0x01, 0x01};
    private static final byte[] SELECT = {0x02, 0x01};
    private static final byte[] STREAM = {0x03};
    private static final byte[] CLOSE = {0x00, 0x01};

    @FunctionalInterface
    interface Save {
        void save(byte[] frame, int queueCount) throws IOException;
    }

    static final class Result {
        final int pendingBefore;
        final int pendingAfter;
        final String warning;

        private Result(int pendingBefore, int pendingAfter, String warning) {
            this.pendingBefore = pendingBefore;
            this.pendingAfter = pendingAfter;
            this.warning = warning;
        }
    }

    private enum Kind { CONNECTED, ENDED, SERVICES, READ, SUBSCRIBED, WRITE, REPLY, DATA }

    private static final class Event {
        final Kind kind;
        final int status;
        final UUID characteristic;
        final byte[] bytes;

        Event(Kind kind, int status, UUID characteristic, byte[] bytes) {
            this.kind = kind;
            this.status = status;
            this.characteristic = characteristic;
            this.bytes = bytes;
        }
    }

    private final BlockingQueue<Event> events = new LinkedBlockingQueue<>(StoredScorer.MAX_FRAME_BYTES + 16);
    private volatile boolean overflow;
    private BluetoothGatt gatt;
    private BluetoothGattCharacteristic command;
    private int writeType;
    private boolean synchronizedCommand;

    private GattStoredRecording() {}

    /** Call from a worker. Save receives the verified bytes before the brush is queried again. */
    static Result read(Context context, BluetoothDevice device, Save save) throws Exception {
        GattStoredRecording transfer = new GattStoredRecording();
        HandlerThread callbacks = new HandlerThread("hum-stored-gatt");
        callbacks.start();
        try {
            transfer.connect(context, device, new Handler(callbacks.getLooper()));
            return transfer.fileSession(save);
        } finally {
            try {
                transfer.disconnect();
            } finally {
                callbacks.quitSafely();
            }
        }
    }

    private void connect(Context context, BluetoothDevice device, Handler callbacks)
            throws IOException, InterruptedException {
        gatt = device.connectGatt(context, false, this, BluetoothDevice.TRANSPORT_LE,
                                  BluetoothDevice.PHY_LE_1M_MASK, callbacks);
        check(gatt != null, "Android could not start a connection to the brush.");
        expect(Kind.CONNECTED, null, CONNECT_TIMEOUT_MS);
        check(gatt.discoverServices(), "Could not start brush service discovery.");
        expect(Kind.SERVICES, null, CONNECT_TIMEOUT_MS);

        BluetoothGattCharacteristic versions = characteristic(DEVICE, VERSION);
        check(gatt.readCharacteristic(versions), "Could not read the brush version.");
        byte[] version = expect(Kind.READ, VERSION, COMMAND_TIMEOUT_MS).bytes;
        // The chooser has already seen the HE1 advertisement. Confirm the normal
        // firmware response (mode byte zero, not bootloader) before any GATT writes.
        check((version.length == 16 || version.length == 17) && version[11] == 0
                      && (version.length == 16 || version[16] == 0 || version[16] == 1),
              "The selected brush did not report a supported normal firmware response.");
        command = characteristic(FILES, COMMAND);
        int properties = command.getProperties();
        check((properties & (BluetoothGattCharacteristic.PROPERTY_WRITE
                | BluetoothGattCharacteristic.PROPERTY_WRITE_NO_RESPONSE)) != 0,
              "The file command characteristic is not writable.");
        writeType = (properties & BluetoothGattCharacteristic.PROPERTY_WRITE) != 0
                ? BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT
                : BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE;
        subscribe(command);
    }

    private Result fileSession(Save save) throws Exception {
        write(OPEN, 2, null);
        int before = -1;
        int after = -1;
        boolean saved = false;
        Exception failure = null;
        try {
            before = fileCount();
            if (before != 0) {
                BluetoothGattCharacteristic data = characteristic(FILES, DATA);
                write(SELECT, 2, null);
                subscribe(data);
                Frame frame = new Frame();
                write(STREAM, 2, frame);
                byte[] verified = frame.complete();
                StoredScorer.motorOnMilliseconds(verified);
                save.save(verified, before);
                saved = true;
                after = fileCount();
            }
        } catch (IOException | SecurityException error) {
            failure = error;
        } catch (InterruptedException error) {
            synchronizedCommand = false;
            throw error;
        } finally {
            if (synchronizedCommand) {
                try {
                    write(CLOSE, 0, null);
                } catch (IOException | SecurityException closing) {
                    if (failure == null) {
                        failure = closing;
                    } else {
                        failure.addSuppressed(closing);
                    }
                }
            }
        }
        if (failure != null && !saved) {
            throw failure;
        }
        String warning = null;
        if (failure != null) {
            warning = after == -1 ? "The brush did not confirm its pending count after the read."
                    : "The brush did not confirm that the file session closed.";
        }
        if (after != -1 && before != after) {
            String changed = "The pending count changed from " + before + " to " + after + ".";
            warning = warning == null ? changed : changed + " " + warning;
        }
        return new Result(before, after, warning);
    }

    private int fileCount() throws IOException, InterruptedException {
        byte[] reply = write(COUNT, 4, null);
        int count = ByteBuffer.wrap(reply).order(ByteOrder.LITTLE_ENDIAN).getShort(2);
        check(count >= 0, "The brush reported an invalid pending count.");
        return count;
    }

    private BluetoothGattCharacteristic characteristic(UUID serviceId, UUID valueId) throws IOException {
        BluetoothGattService service = gatt.getService(serviceId);
        BluetoothGattCharacteristic value = service == null ? null : service.getCharacteristic(valueId);
        check(value != null, "This brush is missing a required stored-recording characteristic.");
        return value;
    }

    private void subscribe(BluetoothGattCharacteristic value) throws IOException, InterruptedException {
        BluetoothGattDescriptor descriptor = value.getDescriptor(CCCD);
        int properties = value.getProperties();
        byte[] setting = (properties & BluetoothGattCharacteristic.PROPERTY_NOTIFY) != 0
                ? BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE
                : (properties & BluetoothGattCharacteristic.PROPERTY_INDICATE) != 0
                    ? BluetoothGattDescriptor.ENABLE_INDICATION_VALUE : null;
        check(descriptor != null && setting != null && gatt.setCharacteristicNotification(value, true),
              "The brush does not support the required file notifications.");
        synchronizedCommand = false;
        check(gatt.writeDescriptor(descriptor, setting) == BluetoothStatusCodes.SUCCESS,
              "Could not request the brush's file notifications.");
        expect(Kind.SUBSCRIBED, value.getUuid(), COMMAND_TIMEOUT_MS);
        synchronizedCommand = true;
    }

    private byte[] write(byte[] request, int replyLength, Frame frame) throws IOException, InterruptedException {
        synchronizedCommand = false;
        check(!overflow && events.isEmpty(), "The brush sent an unexpected event between file commands.");
        check(gatt.writeCharacteristic(command, request, writeType) == BluetoothStatusCodes.SUCCESS,
              "Could not start the brush file command.");
        long deadline = SystemClock.elapsedRealtime() + (frame == null ? COMMAND_TIMEOUT_MS : STREAM_TIMEOUT_MS);
        boolean acknowledged = false;
        byte[] reply = null;
        while (!acknowledged || reply == null || (frame != null && !frame.ready() && reply[1] == 0)) {
            Event event = next(deadline);
            switch (event.kind) {
                case WRITE:
                    check(COMMAND.equals(event.characteristic) && !acknowledged
                                  && event.status == BluetoothGatt.GATT_SUCCESS,
                          "The brush did not acknowledge the file command write.");
                    acknowledged = true;
                    break;
                case REPLY:
                    check(reply == null && event.bytes.length >= replyLength,
                          "The brush sent a duplicate or truncated file reply.");
                    reply = event.bytes;
                    break;
                case DATA:
                    check(frame != null, "The brush sent file data outside the requested transfer.");
                    frame.append(event.bytes);
                    break;
                default:
                    throw new IOException("The brush sent an unexpected Bluetooth event.");
            }
        }
        // File replies need not echo the command. A reply and write confirmation
        // are both required before starting another one on this connection.
        if (replyLength != 0 && reply[1] != 0) {
            synchronizedCommand = frame == null;
            throw new IOException("The brush rejected a file command.");
        }
        synchronizedCommand = true;
        return reply;
    }

    private Event expect(Kind kind, UUID characteristic, long timeoutMs) throws IOException, InterruptedException {
        Event event = next(SystemClock.elapsedRealtime() + timeoutMs);
        check(event.kind == kind && event.status == BluetoothGatt.GATT_SUCCESS
                      && (characteristic == null || characteristic.equals(event.characteristic)),
              "The brush did not confirm the Bluetooth operation.");
        return event;
    }

    private Event next(long deadline) throws IOException, InterruptedException {
        check(!overflow, "The brush sent too many Bluetooth notifications.");
        long remain = deadline - SystemClock.elapsedRealtime();
        Event event = remain > 0 ? events.poll(remain, TimeUnit.MILLISECONDS) : null;
        check(event != null, "The brush timed out during the file transfer.");
        if (event.kind == Kind.ENDED) {
            throw new IOException("The Bluetooth connection closed during the file transfer.");
        }
        return event;
    }

    private static final class Frame {
        private final byte[] data = new byte[StoredScorer.MAX_FRAME_BYTES];
        private int length;
        private int expected;

        void append(byte[] chunk) throws IOException {
            check(chunk.length > 0 && chunk.length <= data.length - length,
                  "The brush sent an empty or oversized recording packet.");
            System.arraycopy(chunk, 0, data, length, chunk.length);
            length += chunk.length;
            if (expected == 0 && length >= 6) {
                int payload = ByteBuffer.wrap(data).order(ByteOrder.LITTLE_ENDIAN).getInt(2);
                check(payload >= 9 && payload <= data.length - 10,
                      "The brush reported an invalid recording length.");
                expected = payload + 10;
            }
            check(expected == 0 || length <= expected, "The recording exceeded its declared length.");
        }

        boolean ready() {
            return expected != 0 && length == expected;
        }

        byte[] complete() {
            return Arrays.copyOf(data, length);
        }
    }

    private void receive(Kind kind, int status, UUID value, byte[] bytes) {
        if (!events.offer(new Event(kind, status, value, bytes))) {
            overflow = true;
        }
    }

    @Override
    public void onConnectionStateChange(BluetoothGatt link, int status, int state) {
        receive(state == BluetoothProfile.STATE_CONNECTED ? Kind.CONNECTED : Kind.ENDED, status, null, null);
    }

    @Override
    public void onServicesDiscovered(BluetoothGatt link, int status) {
        receive(Kind.SERVICES, status, null, null);
    }

    @Override
    public void onCharacteristicRead(BluetoothGatt link, BluetoothGattCharacteristic value, byte[] bytes, int status) {
        receive(Kind.READ, status, value.getUuid(), bytes);
    }

    @Override
    public void onDescriptorWrite(BluetoothGatt link, BluetoothGattDescriptor descriptor, int status) {
        if (CCCD.equals(descriptor.getUuid())) {
            receive(Kind.SUBSCRIBED, status, descriptor.getCharacteristic().getUuid(), null);
        }
    }

    @Override
    public void onCharacteristicWrite(BluetoothGatt link, BluetoothGattCharacteristic value, int status) {
        receive(Kind.WRITE, status, value.getUuid(), null);
    }

    @Override
    public void onCharacteristicChanged(BluetoothGatt link, BluetoothGattCharacteristic value, byte[] bytes) {
        UUID id = value.getUuid();
        if (COMMAND.equals(id)) {
            receive(Kind.REPLY, BluetoothGatt.GATT_SUCCESS, id, bytes);
        } else if (DATA.equals(id)) {
            receive(Kind.DATA, BluetoothGatt.GATT_SUCCESS, id, bytes);
        }
    }

    private static void check(boolean condition, String message) throws IOException {
        if (!condition) {
            throw new IOException(message);
        }
    }

    private void disconnect() {
        if (gatt == null) {
            return;
        }
        try {
            gatt.disconnect();
        } catch (SecurityException ignored) {
            // Nearby Devices permission may have been revoked.
        } finally {
            try {
                gatt.close();
            } catch (SecurityException ignored) {
                // Do not replace a completed local save with a cleanup error.
            }
        }
    }
}
