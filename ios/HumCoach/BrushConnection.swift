import CoreBluetooth
import Foundation
import Observation
import UIKit

struct DiscoveredBrush: Identifiable, Equatable {
    let id: UUID
    let name: String
    let rssi: Int
}

enum BrushConnectionState: Equatable {
    case idle
    case scanning
    case connecting
    case ready
    case unavailable(String)
}

@MainActor
@Observable
final class BrushConnection: NSObject, @preconcurrency CBCentralManagerDelegate, StoredFileTransport {
    private static let deviceService = CBUUID(string: "04000000-a1d0-4989-b640-cfb64e5c34e0")
    private static let parameters = CBUUID(string: "02000004-55d0-4989-b640-cfb64e5c34e0")

    private(set) var brushes: [DiscoveredBrush] = []
    private(set) var state: BrushConnectionState = .idle
    private(set) var connectedBrush: DiscoveredBrush?
    @ObservationIgnored var onPacket: ((Data) -> Void)?
    @ObservationIgnored var onDisconnect: (() -> Void)?

    @ObservationIgnored private var central: CBCentralManager?
    @ObservationIgnored private var selected: DiscoveredBrush?
    @ObservationIgnored private var peer: CBPeripheral?
    @ObservationIgnored private var receiver: BrushReceiver?
    @ObservationIgnored private var service: CBService?
    @ObservationIgnored private var channel: CBCharacteristic?
    @ObservationIgnored private var timeout: Task<Void, Never>?
    @ObservationIgnored private var advertisedNames: [UUID: String] = [:]
    @ObservationIgnored private var files: BrushFileTransfer?

    override init() {
        super.init()
        NotificationCenter.default.addObserver(self, selector: #selector(enteredBackground),
                                               name: UIApplication.didEnterBackgroundNotification, object: nil)
    }

    func scan() {
        finish(.idle)
        brushes.removeAll()
        advertisedNames.removeAll()
        state = .scanning
        openCentral()
    }

    func connect(_ id: UUID) {
        guard let brush = brushes.first(where: { $0.id == id }) else { return }
        guard selected?.id != id else { return }
        finish(.idle)
        selected = brush
        state = .connecting
        openCentral()
    }

    func disconnect() {
        finish(.idle)
    }

    @objc private func enteredBackground() {
        if state == .scanning || files?.active == true { finish(.idle) }
    }

    var fileLinkAvailable: Bool { state == .ready && files?.prepared == true && files?.active == true }

    func prepareFileTransfer() async throws {
        guard state == .ready, let peer, peer.state == .connected, files == nil else {
            throw FileLinkError("Connect to a brush before opening its stored brushings.")
        }
        let transfer = BrushFileTransfer(peer: peer)
        files = transfer
        transfer.onFailure = { [weak self, weak transfer] error in
            guard let self, let transfer, self.files === transfer else { return }
            self.finish(.unavailable(error.localizedDescription), fileError: error)
        }
        do {
            try await transfer.prepare()
        } catch {
            if transfer.active { transfer.fail(error) }
            throw error
        }
    }

    func command(_ request: StoredFileRequest) async throws -> Data {
        guard let files, fileLinkAvailable else { throw FileLinkError("The brush file connection has ended.") }
        return try await files.command(request)
    }

    func subscribeFileData() async throws -> AsyncThrowingStream<Data, Error> {
        guard let files, fileLinkAvailable else { throw FileLinkError("The brush file connection has ended.") }
        return try await files.subscribe()
    }

    func finishFileTransfer() {
        guard let transfer = files else { return }
        // The reader can unwind after a disconnect and a new brush selection.
        if transfer.active { finish(.idle) }
        files = nil
    }

    // A fresh central isolates callbacks from a cancelled attempt, even for the same brush UUID.
    private func openCentral() {
        let manager = CBCentralManager(delegate: self, queue: .main,
                                       options: [CBCentralManagerOptionShowPowerAlertKey: false])
        central = manager
        scheduleTimeout(for: manager, seconds: 20,
                        result: .unavailable("Bluetooth did not become ready. Try scanning again."))
    }

    private func scheduleTimeout(for manager: CBCentralManager, seconds: Int, result: BrushConnectionState) {
        timeout?.cancel()
        timeout = Task { @MainActor [weak self, weak manager] in
            do {
                try await Task.sleep(for: .seconds(seconds))
            } catch { return }
            guard let self, let manager, self.central === manager else { return }
            self.finish(result)
        }
    }

    private func finish(_ result: BrushConnectionState, fileError: Error? = nil) {
        let hadSelection = selected != nil
        if case let .unavailable(message) = result {
            files?.end(fileError ?? FileLinkError(message))
        } else {
            files?.end(fileError ?? CancellationError())
        }
        timeout?.cancel()
        timeout = nil
        let manager = central
        central = nil
        manager?.delegate = nil
        if manager?.isScanning == true { manager?.stopScan() }
        peer?.delegate = nil
        if let peer, manager?.state == .poweredOn {
            manager?.cancelPeripheralConnection(peer)
        }
        receiver = nil
        peer = nil
        service = nil
        channel = nil
        selected = nil
        connectedBrush = nil
        state = result
        if hadSelection { onDisconnect?() }
    }

    func centralManagerDidUpdateState(_ central: CBCentralManager) {
        guard self.central === central else { return }
        switch central.state {
        case .poweredOn:
            if state == .scanning, !central.isScanning {
                central.scanForPeripherals(withServices: [Self.deviceService],
                                           options: [CBCentralManagerScanOptionAllowDuplicatesKey: true])
                scheduleTimeout(for: central, seconds: 10, result: .idle)
            } else if state == .connecting, let selected, peer == nil {
                guard let peripheral = central.retrievePeripherals(withIdentifiers: [selected.id]).first else {
                    finish(.unavailable("This brush is no longer available. Scan again."))
                    return
                }
                peer = peripheral
                let delegate = BrushReceiver(owner: self)
                receiver = delegate
                peripheral.delegate = delegate
                central.connect(peripheral, options: nil)
                scheduleTimeout(for: central, seconds: 15,
                                result: .unavailable("The brush did not connect or enable notifications in time."))
            }
        case .unknown:
            // The initial state is asynchronous. A later loss of state ends the current link.
            if peer != nil { finish(.unavailable("Bluetooth is unavailable. Try scanning again.")) }
        case .resetting:
            finish(.unavailable("Bluetooth is restarting. Try scanning again."))
        case .poweredOff:
            finish(.unavailable("Turn on Bluetooth, then scan again."))
        case .unauthorized:
            finish(.unavailable("Allow Bluetooth access for Hum Coach in Settings."))
        case .unsupported:
            finish(.unavailable("This device does not support Bluetooth Low Energy."))
        @unknown default:
            finish(.unavailable("Bluetooth is unavailable."))
        }
    }

    func centralManager(_ central: CBCentralManager, didDiscover peripheral: CBPeripheral,
                        advertisementData: [String: Any], rssi RSSI: NSNumber) {
        guard self.central === central, state == .scanning else { return }
        let advertised = (advertisementData[CBAdvertisementDataServiceUUIDsKey] as? [CBUUID] ?? [])
            + (advertisementData[CBAdvertisementDataOverflowServiceUUIDsKey] as? [CBUUID] ?? [])
        let id = peripheral.identifier
        let index = brushes.firstIndex { $0.id == id }
        let localName = (advertisementData[CBAdvertisementDataLocalNameKey] as? String)?
            .trimmingCharacters(in: .whitespacesAndNewlines)
        if let localName, !localName.isEmpty { advertisedNames[id] = localName }
        // A scan-response name and the service list can arrive in different discovery callbacks.
        guard index != nil || advertised.contains(Self.deviceService) else { return }
        let previous = index.map { brushes[$0] }
        let name = advertisedNames[id] ?? "Unnamed brush"
        let rssi = RSSI.intValue == 127 ? previous?.rssi ?? 127 : RSSI.intValue
        let brush = DiscoveredBrush(id: id, name: name, rssi: rssi)
        if let index {
            if brush != brushes[index] { brushes[index] = brush }
        } else {
            brushes.append(brush)
        }
    }

    func centralManager(_ central: CBCentralManager, didConnect peripheral: CBPeripheral) {
        guard self.central === central, peripheral === peer, state == .connecting else { return }
        peripheral.discoverServices([Self.deviceService])
    }

    func centralManager(_ central: CBCentralManager, didFailToConnect peripheral: CBPeripheral, error: Error?) {
        guard self.central === central, peripheral === peer else { return }
        finish(.unavailable(error?.localizedDescription ?? "Could not connect to the brush."))
    }

    func centralManager(_ central: CBCentralManager, didDisconnectPeripheral peripheral: CBPeripheral, error: Error?) {
        guard self.central === central, peripheral === peer else { return }
        finish(.unavailable(error?.localizedDescription ?? "The brush disconnected."))
    }

    fileprivate func foundServices(_ sender: BrushReceiver, _ peripheral: CBPeripheral, error: Error?) {
        guard receiver === sender, peer === peripheral else { return }
        if state == .ready { files?.foundServices(error); return }
        guard state == .connecting, service == nil else { return }
        guard error == nil, let device = peripheral.services?.first(where: { $0.uuid == Self.deviceService }) else {
            finish(.unavailable(error?.localizedDescription ?? "The brush has no device service."))
            return
        }
        service = device
        peripheral.discoverCharacteristics([Self.parameters], for: device)
    }

    fileprivate func foundCharacteristics(_ sender: BrushReceiver, _ peripheral: CBPeripheral,
                                          _ device: CBService, error: Error?) {
        guard receiver === sender, peer === peripheral else { return }
        if state == .ready { files?.foundCharacteristics(device, error); return }
        guard service === device, state == .connecting, channel == nil else { return }
        guard error == nil, let parameters = device.characteristics?.first(where: { $0.uuid == Self.parameters }),
              !parameters.properties.intersection([.notify, .indicate]).isEmpty else {
            finish(.unavailable(error?.localizedDescription ?? "This brush has no device parameter notifications."))
            return
        }
        channel = parameters
        peripheral.setNotifyValue(true, for: parameters)
    }

    fileprivate func notificationChanged(_ sender: BrushReceiver, _ peripheral: CBPeripheral,
                                         _ characteristic: CBCharacteristic, error: Error?) {
        guard receiver === sender, peer === peripheral else { return }
        if channel !== characteristic { files?.notificationChanged(characteristic, error); return }
        guard error == nil, characteristic.isNotifying else {
            finish(.unavailable(error?.localizedDescription ?? "Brush notifications are unavailable."))
            return
        }
        timeout?.cancel()
        timeout = nil
        connectedBrush = selected
        state = .ready
    }

    fileprivate func received(_ sender: BrushReceiver, _ peripheral: CBPeripheral,
                              _ characteristic: CBCharacteristic, error: Error?) {
        guard receiver === sender, peer === peripheral, state == .ready else { return }
        if channel !== characteristic { files?.received(characteristic, error); return }
        if let error {
            finish(.unavailable(error.localizedDescription))
        } else if let data = characteristic.value {
            onPacket?(data)
        }
    }

    fileprivate func invalidated(_ sender: BrushReceiver, _ peripheral: CBPeripheral, _ services: [CBService]) {
        guard receiver === sender, peer === peripheral else { return }
        if services.contains(where: { $0.uuid == Self.deviceService || (files?.active == true && $0.uuid == BrushFileTransfer.uuid) }) {
            finish(.unavailable("The brush service changed. Connect again."))
        }
    }

    fileprivate func wrote(_ sender: BrushReceiver, _ peripheral: CBPeripheral,
                           _ characteristic: CBCharacteristic, error: Error?) {
        guard receiver === sender, peer === peripheral else { return }
        files?.wrote(characteristic, error)
    }
}

private struct FileLinkError: LocalizedError {
    let errorDescription: String?
    init(_ message: String) { errorDescription = message }
}

// One explicit history read on one peripheral. CC01 replies have no reliable request identifier.
@MainActor
private final class BrushFileTransfer {
    static let uuid = CBUUID(string: "06000000-a1d0-4989-b640-cfb64e5c34e0")
    private static let commandID = CBUUID(string: "01000006-55d0-4989-b640-cfb64e5c34e0")
    private static let dataID = CBUUID(string: "02000006-55d0-4989-b640-cfb64e5c34e0")
    private static let maxFrameBytes = 10_250 // 6-byte header, 10,240-byte payload, 4-byte CRC.

    private enum Step: Equatable {
        case discoverService, discoverCharacteristics, enableCommand, enableData, command(StoredFileRequest)
    }

    private let peer: CBPeripheral
    private var service: CBService?
    private var control: CBCharacteristic?
    private var data: CBCharacteristic?
    private(set) var prepared = false
    private(set) var active = true
    var onFailure: ((Error) -> Void)?

    private var step: Step?
    private var ticket: UUID?
    private var pending: CheckedContinuation<Data, Error>?
    private var deadline: Task<Void, Never>?
    private var confirmedWrite = false
    private var reply: Data?
    private var chunks: AsyncThrowingStream<Data, Error>.Continuation?
    private var downloadIssued = false
    private var receivedBytes = 0
    private var dataDeadline: Task<Void, Never>?

    init(peer: CBPeripheral) { self.peer = peer }

    func prepare() async throws {
        _ = try await wait(.discoverService) { peer.discoverServices([Self.uuid]) }
        guard let service else { throw FileLinkError("This brush has no stored-file service.") }
        _ = try await wait(.discoverCharacteristics) {
            peer.discoverCharacteristics([Self.commandID, Self.dataID], for: service)
        }
        guard let control else { throw FileLinkError("This brush has no file-command characteristic.") }
        _ = try await wait(.enableCommand) { peer.setNotifyValue(true, for: control) }
        try Task.checkCancellation()
        guard active else { throw FileLinkError("The brush disconnected during file setup.") }
        prepared = true
    }

    func command(_ request: StoredFileRequest) async throws -> Data {
        guard let control, prepared, control.isNotifying else { throw FileLinkError("File commands are unavailable.") }
        if request == .download && (chunks == nil || data?.isNotifying != true) {
            throw FileLinkError("Subscribe to file data before requesting a download.")
        }
        return try await wait(.command(request)) {
            if request == .close { endData() }
            confirmedWrite = false
            reply = nil
            if request == .download { downloadIssued = true }
            peer.writeValue(request.bytes, for: control, type: .withResponse)
        }
    }

    func subscribe() async throws -> AsyncThrowingStream<Data, Error> {
        guard let data, prepared, chunks == nil, step == nil else {
            throw FileLinkError("File data is unavailable or another operation is in progress.")
        }
        // A whole file can arrive before the download ACK. Both bytes and buffered entries have a limit.
        let (stream, continuation) = AsyncThrowingStream<Data, Error>.makeStream(
            bufferingPolicy: .bufferingOldest(Self.maxFrameBytes))
        chunks = continuation
        _ = try await wait(.enableData) { peer.setNotifyValue(true, for: data) }
        try Task.checkCancellation()
        guard active else { throw FileLinkError("The brush disconnected during file setup.") }
        dataDeadline = Task { [weak self] in
            do { try await Task.sleep(for: .seconds(30)) } catch { return }
            self?.fail(FileLinkError("The brush did not finish sending its file within 30 seconds."))
        }
        return stream
    }

    // Install the waiter before calling Core Bluetooth. A reply and a write-complete callback
    // can arrive in either order. A timeout or cancellation retires this entire connection.
    private func wait(_ next: Step, start: () -> Void) async throws -> Data {
        guard active, step == nil else { throw FileLinkError("The file connection is closed or busy.") }
        let id = UUID()
        return try await withTaskCancellationHandler {
            try await withCheckedThrowingContinuation { continuation in
                guard !Task.isCancelled else {
                    fail(CancellationError())
                    continuation.resume(throwing: CancellationError())
                    return
                }
                step = next
                ticket = id
                pending = continuation
                deadline = Task { [weak self] in
                    do { try await Task.sleep(for: .seconds(5)) } catch { return }
                    guard let self, self.ticket == id else { return }
                    self.fail(FileLinkError("The brush did not complete the file operation within 5 seconds."))
                }
                start()
            }
        } onCancel: {
            Task { @MainActor [weak self] in
                guard let self, self.ticket == id else { return }
                self.fail(CancellationError())
            }
        }
    }

    private func complete(_ result: Result<Data, Error> = .success(Data())) {
        deadline?.cancel()
        deadline = nil
        let continuation = pending
        pending = nil
        step = nil
        ticket = nil
        reply = nil
        continuation?.resume(with: result)
    }

    private func endData(_ error: Error? = nil) {
        downloadIssued = false
        dataDeadline?.cancel()
        dataDeadline = nil
        chunks?.finish(throwing: error)
        chunks = nil
    }

    func end(_ error: Error) {
        guard active else { return }
        active = false
        prepared = false
        onFailure = nil
        endData(error)
        complete(.failure(error))
    }

    func fail(_ error: Error) {
        guard active else { return }
        let notify = onFailure
        end(error)
        notify?(error)
    }

    func foundServices(_ error: Error?) {
        guard step == .discoverService else { return }
        if let error { fail(error); return }
        guard let found = peer.services?.first(where: { $0.uuid == Self.uuid }) else {
            fail(FileLinkError("This brush has no stored-file service."))
            return
        }
        service = found
        complete()
    }

    func foundCharacteristics(_ found: CBService, _ error: Error?) {
        guard step == .discoverCharacteristics, service === found else { return }
        if let error { fail(error); return }
        let chars = found.characteristics ?? []
        guard let control = chars.first(where: { $0.uuid == Self.commandID }),
              control.properties.contains(.write), !control.properties.intersection([.notify, .indicate]).isEmpty,
              let data = chars.first(where: { $0.uuid == Self.dataID }),
              !data.properties.intersection([.notify, .indicate]).isEmpty else {
            fail(FileLinkError("This brush lacks the required file notifications or acknowledged writes."))
            return
        }
        self.control = control
        self.data = data
        complete()
    }

    func notificationChanged(_ characteristic: CBCharacteristic, _ error: Error?) {
        guard active, characteristic === control || characteristic === data else { return }
        if let error { fail(error); return }
        guard characteristic.isNotifying else { fail(FileLinkError("Brush file notifications stopped.")); return }
        if (characteristic === control && step == .enableCommand) || (characteristic === data && step == .enableData) {
            complete()
        }
    }

    func received(_ characteristic: CBCharacteristic, _ error: Error?) {
        guard active, characteristic === control || characteristic === data else { return }
        if let error { fail(error); return }
        guard let value = characteristic.value else { fail(FileLinkError("The brush sent no file value.")); return }
        if characteristic === control {
            guard case let .command(request) = step, reply == nil else {
                fail(FileLinkError("An unexpected file acknowledgment arrived. Connect again."))
                return
            }
            guard request == .close || value.count >= 2 else {
                fail(FileLinkError("The brush sent an incomplete file-command acknowledgment."))
                return
            }
            reply = value
            if confirmedWrite { complete(.success(value)) }
        } else if downloadIssued, let chunks, !value.isEmpty {
            guard value.count <= Self.maxFrameBytes - receivedBytes else {
                fail(FileLinkError("The received file exceeds the maximum frame size."))
                return
            }
            receivedBytes += value.count
            if case .dropped = chunks.yield(value) { fail(FileLinkError("The file-data buffer overflowed.")) }
        }
    }

    func wrote(_ characteristic: CBCharacteristic, _ error: Error?) {
        guard active, characteristic === control else { return }
        if let error { fail(error); return }
        guard case .command = step, !confirmedWrite else {
            fail(FileLinkError("An unexpected file-write confirmation arrived. Connect again."))
            return
        }
        confirmedWrite = true
        if let reply { complete(.success(reply)) }
    }
}

// Each connection has its own delegate so a late peripheral callback can be identified after reconnecting.
@MainActor
private final class BrushReceiver: NSObject, @preconcurrency CBPeripheralDelegate {
    private weak var owner: BrushConnection?
    init(owner: BrushConnection) { self.owner = owner }

    func peripheral(_ peripheral: CBPeripheral, didDiscoverServices error: Error?) {
        owner?.foundServices(self, peripheral, error: error)
    }
    func peripheral(_ peripheral: CBPeripheral, didDiscoverCharacteristicsFor service: CBService, error: Error?) {
        owner?.foundCharacteristics(self, peripheral, service, error: error)
    }
    func peripheral(_ peripheral: CBPeripheral, didUpdateNotificationStateFor characteristic: CBCharacteristic,
                    error: Error?) {
        owner?.notificationChanged(self, peripheral, characteristic, error: error)
    }
    func peripheral(_ peripheral: CBPeripheral, didUpdateValueFor characteristic: CBCharacteristic, error: Error?) {
        owner?.received(self, peripheral, characteristic, error: error)
    }
    func peripheral(_ peripheral: CBPeripheral, didWriteValueFor characteristic: CBCharacteristic, error: Error?) {
        owner?.wrote(self, peripheral, characteristic, error: error)
    }
    func peripheral(_ peripheral: CBPeripheral, didModifyServices invalidatedServices: [CBService]) {
        owner?.invalidated(self, peripheral, invalidatedServices)
    }
}
