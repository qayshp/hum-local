// Synthetic peripheral only. See docs/bluetooth-lab.md before a radio trial.
import CoreBluetooth
import CryptoKit
import Foundation

@MainActor
private final class HumLab: NSObject, @preconcurrency CBPeripheralManagerDelegate {
    static let markerText = Data("Hum Lab S4F2".utf8)
    private let classic: Data
    private let device = CBMutableService(type: CBUUID(string: "04000000-a1d0-4989-b640-cfb64e5c34e0"), primary: true)
    private let files = CBMutableService(type: CBUUID(string: "06000000-a1d0-4989-b640-cfb64e5c34e0"), primary: true)
    private let lab = CBMutableService(type: CBUUID(string: "c24721d0-f15d-4a35-bf80-65d0786894cc"), primary: true)
    private let marker = CBMutableCharacteristic(type: CBUUID(string: "c24721d1-f15d-4a35-bf80-65d0786894cc"),
                                                 properties: [.read], value: nil, permissions: [.readable])
    private let motor = CBMutableCharacteristic(type: CBUUID(string: "02000004-55d0-4989-b640-cfb64e5c34e0"),
                                                properties: [.notify], value: nil, permissions: [])
    private let command = CBMutableCharacteristic(type: CBUUID(string: "01000006-55d0-4989-b640-cfb64e5c34e0"),
                                                  properties: [.write, .notify], value: nil, permissions: [.writeable])
    private let fileData = CBMutableCharacteristic(type: CBUUID(string: "02000006-55d0-4989-b640-cfb64e5c34e0"),
                                                   properties: [.notify], value: nil, permissions: [])
    private var manager: CBPeripheralManager!
    private var servicesAdded = Set<CBUUID>()
    // A central can drop all subscriptions between the count and motor steps.
    // Remember the marker for this bounded run. The client checks it on each link.
    private var marked = Set<UUID>()
    private enum FileState { case open, selected }
    private var fileState: [UUID: FileState] = [:]
    private var simulatedSessionStarted = false
    private var lastMotorStatus = Data([0x21,0,0])
    private var recordPending = false
    private var pending: [(Data, CBMutableCharacteristic, CBCentral)] = []
    private let report: FileHandle

    init(report: FileHandle, classic: Data) { self.report = report; self.classic = classic }

    func log(_ text: String) {
        let time = ISO8601DateFormatter().string(from: Date())
        try? report.write(contentsOf: Data("\(time) \(text)\n".utf8))
    }

    func start() {
        // The system controls Bluetooth access. No Central Manager is created anywhere in this fixture.
        let authorization = CBPeripheralManager.authorization
        switch authorization {
        case .allowedAlways: log("authorization allowed")
        case .notDetermined: log("authorization not determined; macOS may request Bluetooth access")
        case .denied: log("authorization denied"); exit(4)
        case .restricted: log("authorization restricted"); exit(4)
        @unknown default: log("authorization unknown"); exit(4)
        }
        manager = CBPeripheralManager(delegate: self, queue: .main,
                                      options: [CBPeripheralManagerOptionShowPowerAlertKey: false])
    }

    func stop() {
        if manager?.isAdvertising == true { manager.stopAdvertising() }
        if manager?.state == .poweredOn { manager.removeAllServices() }
        log("stopped")
    }

    func peripheralManagerDidUpdateState(_ peripheral: CBPeripheralManager) {
        switch peripheral.state {
        case .poweredOn:
            log("state poweredOn")
            device.characteristics = [motor]
            files.characteristics = [command, fileData]
            lab.characteristics = [marker]
            for service in [device, files, lab] { peripheral.add(service) }
        case .unknown: log("state unknown")
        case .resetting: log("state resetting"); exit(4)
        case .poweredOff: log("state poweredOff"); exit(4)
        case .unsupported: log("state unsupported"); exit(4)
        case .unauthorized: log("state unauthorized"); exit(4)
        @unknown default: log("state unrecognized"); exit(4)
        }
    }

    func peripheralManager(_ peripheral: CBPeripheralManager, didAdd service: CBService, error: Error?) {
        if let error { log("service registration failed: \(error.localizedDescription)"); exit(5) }
        servicesAdded.insert(service.uuid)
        if servicesAdded.count == 3 {
            peripheral.startAdvertising([CBAdvertisementDataLocalNameKey: "HMS4F2",
                                         CBAdvertisementDataServiceUUIDsKey: [device.uuid]])
        }
    }

    func peripheralManagerDidStartAdvertising(_ peripheral: CBPeripheralManager, error: Error?) {
        if let error { log("advertising failed: \(error.localizedDescription)"); exit(5) }
        log("advertising HMS4F2, service 04; file service and test marker registered")
    }

    func peripheralManager(_ peripheral: CBPeripheralManager, didReceiveRead request: CBATTRequest) {
        guard request.characteristic.uuid == marker.uuid else {
            peripheral.respond(to: request, withResult: .readNotPermitted); return
        }
        guard request.offset <= Self.markerText.count else {
            peripheral.respond(to: request, withResult: .invalidOffset); return
        }
        request.value = Self.markerText.subdata(in: request.offset..<Self.markerText.count)
        if request.offset == 0 { marked.insert(request.central.identifier) }
        peripheral.respond(to: request, withResult: .success)
        log("synthetic marker read")
    }

    func peripheralManager(_ peripheral: CBPeripheralManager, central: CBCentral,
                           didSubscribeTo characteristic: CBCharacteristic) {
        guard marked.contains(central.identifier) else { log("subscription without lab marker ignored"); return }
        if characteristic.uuid == motor.uuid {
            if simulatedSessionStarted { enqueue(lastMotorStatus, motor, central); return }
            simulatedSessionStarted = true
            let events: [(Double, String, UInt8, UInt8)] = [
                (0.25,"idle",0,0), (1,"running",1,1), (33,"paused",1,0), (34,"resumed",1,1), (37,"ended",0,0)]
            for (seconds, label, session, running) in events {
                DispatchQueue.main.asyncAfter(deadline: .now() + seconds) { [weak self] in
                    guard let self else { return }
                    if label == "ended" { self.recordPending = true }
                    self.lastMotorStatus = Data([0x21,session,running])
                    for subscriber in self.motor.subscribedCentrals ?? [] where self.marked.contains(subscriber.identifier) {
                        self.enqueue(self.lastMotorStatus, self.motor, subscriber)
                    }
                    self.log("motor " + label)
                }
            }
        } else { log(characteristic.uuid == command.uuid ? "CC01 subscribed" : "CC02 subscribed") }
    }

    func peripheralManager(_ peripheral: CBPeripheralManager, central: CBCentral,
                           didUnsubscribeFrom characteristic: CBCharacteristic) {
        if characteristic.uuid == command.uuid { fileState.removeValue(forKey: central.identifier) }
        pending.removeAll { $0.2.identifier == central.identifier && $0.1.uuid == characteristic.uuid }
    }

    func peripheralManager(_ peripheral: CBPeripheralManager, didReceiveWrite requests: [CBATTRequest]) {
        guard let request = requests.first else { return }
        let central = request.central
        let id = central.identifier
        guard requests.count == 1, request.characteristic.uuid == command.uuid, request.offset == 0,
              let data = request.value, marked.contains(id),
              command.subscribedCentrals?.contains(where: { $0.identifier == id }) == true else {
            peripheral.respond(to: request, withResult: .writeNotPermitted); return
        }
        var reply: [UInt8] = [0xff, 0]
        var download = false
        let name: String
        switch [UInt8](data) {
        case [0,0]: fileState[id] = .open; name = "open"
        case [1,1] where fileState[id] != nil: reply += [recordPending ? 1 : 0,0]; name = "count"
        case [2,1] where fileState[id] != nil && recordPending: fileState[id] = .selected; name = "select"
        case [3] where fileState[id] == .selected && fileData.subscribedCentrals?.contains(where: { $0.identifier == id }) == true:
            name = "download"; download = true
        case [0,1] where fileState[id] != nil: fileState.removeValue(forKey: id); name = "close"
        default: peripheral.respond(to: request, withResult: .requestNotSupported); log("unsupported request rejected"); return
        }
        peripheral.respond(to: request, withResult: .success)
        if download {
            let strideSize = min(100, max(1, central.maximumUpdateValueLength))
            for first in stride(from: 0, to: classic.count, by: strideSize) {
                enqueue(classic.subdata(in: first..<min(first + strideSize, classic.count)), fileData, central)
            }
        }
        enqueue(Data(reply), command, central)
        log("file " + name)
    }

    private func enqueue(_ data: Data, _ characteristic: CBMutableCharacteristic, _ central: CBCentral) {
        guard pending.count < 64 else { log("notification queue full"); stop(); exit(6) }
        pending.append((data,characteristic,central))
        flush()
    }
    private func flush() {
        while let (data, characteristic, central) = pending.first {
            guard manager.updateValue(data, for: characteristic, onSubscribedCentrals: [central]) else { return }
            pending.removeFirst()
        }
    }
    func peripheralManagerIsReady(toUpdateSubscribers peripheral: CBPeripheralManager) { flush() }
}

@main
private enum Program {
    @MainActor static func main() throws {
        let args = CommandLine.arguments
        guard args.count == 4, args[1] == "--advertise", let seconds = Int(args[3]),
              (10...600).contains(seconds) else { exit(2) }
        guard let url = Bundle.main.url(forResource: "classic-s4f2", withExtension: "brush") else { exit(3) }
        let fixture = try Data(contentsOf: url)
        let digest = SHA256.hash(data: fixture).map { String(format: "%02x", $0) }.joined()
        guard digest == "41e2cbe0d3c8274eb7e5f98cc633bc6c74132f7559e93a886168e38ef7db47a4" else { exit(3) }
        let output = URL(fileURLWithPath: args[2])
        try Data().write(to: output, options: .withoutOverwriting)
        let report = try FileHandle(forWritingTo: output)
        let lab = HumLab(report: report, classic: fixture)
        lab.log("started pid \(ProcessInfo.processInfo.processIdentifier), lifetime \(seconds)s")
        lab.start()
        DispatchQueue.main.asyncAfter(deadline: .now() + .seconds(seconds)) { lab.stop(); exit(0) }
        RunLoop.main.run()
    }
}
