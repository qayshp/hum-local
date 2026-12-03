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
final class BrushConnection: NSObject, @preconcurrency CBCentralManagerDelegate {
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
        if state == .scanning { finish(.idle) }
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

    private func finish(_ result: BrushConnectionState) {
        let hadSelection = selected != nil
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
        guard receiver === sender, peer === peripheral, state == .connecting, service == nil else { return }
        guard error == nil, let device = peripheral.services?.first(where: { $0.uuid == Self.deviceService }) else {
            finish(.unavailable(error?.localizedDescription ?? "The brush has no device service."))
            return
        }
        service = device
        peripheral.discoverCharacteristics([Self.parameters], for: device)
    }

    fileprivate func foundCharacteristics(_ sender: BrushReceiver, _ peripheral: CBPeripheral,
                                          _ device: CBService, error: Error?) {
        guard receiver === sender, peer === peripheral, service === device, state == .connecting,
              channel == nil else { return }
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
        guard receiver === sender, peer === peripheral, channel === characteristic else { return }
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
        guard receiver === sender, peer === peripheral, channel === characteristic, state == .ready else { return }
        if let error {
            finish(.unavailable(error.localizedDescription))
        } else if let data = characteristic.value {
            onPacket?(data)
        }
    }

    fileprivate func invalidated(_ sender: BrushReceiver, _ peripheral: CBPeripheral, _ services: [CBService]) {
        guard receiver === sender, peer === peripheral, services.contains(where: { $0.uuid == Self.deviceService })
        else { return }
        finish(.unavailable("The brush service changed. Connect again."))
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
    func peripheral(_ peripheral: CBPeripheral, didModifyServices invalidatedServices: [CBService]) {
        owner?.invalidated(self, peripheral, invalidatedServices)
    }
}
