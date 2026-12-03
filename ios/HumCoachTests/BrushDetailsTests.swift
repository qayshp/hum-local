import Foundation
import XCTest
@testable import HumCoach

final class BrushDetailsTests: XCTestCase {
    func testManufacturerIDAndModelByte() {
        let manufacturer = Data([0x60, 0x04, 1, 0, 0, 0, 0, 6])
        XCTAssertEqual(BrushAdvertisement.modelCode(in: manufacturer), 6)
        XCTAssertEqual(BrushAdvertisement.modelName(for: 6), "hum electric")
        XCTAssertNil(BrushAdvertisement.modelCode(in: manufacturer.dropFirst()))
        XCTAssertNil(BrushAdvertisement.modelCode(in: manufacturer.dropLast()))
        XCTAssertNil(BrushAdvertisement.modelCode(in: Data([0x04, 0x60, 1, 0, 0, 0, 0, 6])))
    }

    func testVersionWordsAndBootloaderAreDistinguished() throws {
        var data = Data([2, 0, 0x12, 0x01, 3, 0, 0x02, 0x01] + Array(repeating: 0, count: 8))
        let normal = try DeviceVersions(bytes: data)
        XCTAssertEqual(normal.mode, .normal)
        XCTAssertEqual(normal.firmware, "2.0.274")
        XCTAssertEqual(normal.hardware, "3.258")
        XCTAssertNil(normal.bootloader)

        data[11] = 0x55
        data.append(1)
        let bootloader = try DeviceVersions(bytes: data)
        XCTAssertEqual(bootloader.mode, .bootloader)
        XCTAssertNil(bootloader.firmware)
        XCTAssertEqual(bootloader.bootloader, "2.0.274")
        data[16] = 2
        XCTAssertThrowsError(try DeviceVersions(bytes: data))
        data[16] = 0
        data[11] = 0x54
        XCTAssertThrowsError(try DeviceVersions(bytes: data))
        XCTAssertThrowsError(try DeviceVersions(bytes: Data([2, 0, 0x12, 0x01])))
    }

    func testBatteryUsesTheLayoutForTheAdvertisedModel() throws {
        let packet = Data([0x22, 88, 0, 0, 1, 0, 0, 0, 0, 4])
        XCTAssertEqual(try BrushBattery(reply: packet, modelCode: 6), .rechargeable(percent: 88, charging: true))
        XCTAssertEqual(try BrushBattery(reply: packet, modelCode: 7), .replaceable(level: 4))
        XCTAssertThrowsError(try BrushBattery(reply: packet, modelCode: 1))
        XCTAssertThrowsError(try BrushBattery(reply: Data([0x22, 88, 0, 0, 0]), modelCode: 7))
        XCTAssertThrowsError(try BrushBattery(reply: Data([0x22, 101, 0, 0, 0]), modelCode: 6))
        XCTAssertThrowsError(try BrushBattery(reply: Data([0x21, 88, 0, 0, 0]), modelCode: 6))
    }

    func testCalibrationPreservesColumnOrderAndZeros() throws {
        let value = try BrushCalibration(
            sensitivityReply: floats([0x43], values: [0.5, 60, 0.25]),
            vectorReplies: [
                floats([0x42, 0], values: [1, 2, 3]),
                floats([0x42, 1], values: [-4, 5, 6]),
                floats([0x42, 2], values: [0, 0, 0]),
                floats([0x42, 3], values: [0.125, 0, -2.5]),
            ]
        )
        XCTAssertEqual(value.sensitivity, [0.5, 60, 0.25])
        XCTAssertEqual(value.matrixColumns, [[1, 2, 3], [-4, 5, 6], [0, 0, 0]])
        XCTAssertEqual(value.magnetometerOffsets, [0.125, 0, -2.5])
    }

    func testCalibrationRejectsWrongSelectorsAndNonfiniteValues() {
        let sensitivity = floats([0x43], values: [0.5, 60, 0.25])
        let vectors = (0...3).map { floats([0x42, UInt8($0)], values: [0, 0, 0]) }
        XCTAssertThrowsError(try BrushCalibration(sensitivityReply: sensitivity, vectorReplies: Array(vectors.reversed())))
        XCTAssertThrowsError(try BrushCalibration(sensitivityReply: sensitivity, vectorReplies: Array(vectors.prefix(3))))
        XCTAssertThrowsError(try BrushCalibration(sensitivityReply: sensitivity.dropLast(), vectorReplies: vectors))
        let invalid = floats([0x43], values: [0.5, .infinity, 0.25])
        XCTAssertThrowsError(try BrushCalibration(sensitivityReply: invalid, vectorReplies: vectors))
    }

    func testClockPacketUsesUTCAndChecksTheRepresentableDateRange() throws {
        let parser = ISO8601DateFormatter()
        let date = try XCTUnwrap(parser.date(from: "2026-12-02T13:08:55-08:00"))
        XCTAssertEqual(try BrushClock.packet(for: date), Data([0x33, 0x1a, 0x0c, 0x02, 0x15, 0x08, 0x37]))
        let upper = try XCTUnwrap(parser.date(from: "2255-12-31T23:59:59Z"))
        XCTAssertEqual(try BrushClock.packet(for: upper), Data([0x33, 255, 12, 31, 23, 59, 59]))
        let invalid = try XCTUnwrap(parser.date(from: "1999-12-31T23:59:59Z"))
        XCTAssertThrowsError(try BrushClock.packet(for: invalid))
        XCTAssertThrowsError(try BrushClock.packet(for: Date(timeIntervalSinceReferenceDate: .infinity)))
    }

    func testClockSyncRequiresTheUnambiguousHumElectricCode() {
        XCTAssertTrue(BrushAdvertisement.supportsClockSync(6))
        for code in [nil, 3, 4, 7, 10, 255] as [UInt8?] {
            XCTAssertFalse(BrushAdvertisement.supportsClockSync(code))
        }
    }

    @MainActor
    func testUnconnectedCoachCannotIssueDetailRequests() async {
        let destination = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
            .appending(path: "brushings.json")
        let model = CoachModel(historyURL: destination)
        XCTAssertFalse(model.canReadBrushDetails)
        XCTAssertFalse(model.canReadBrushCalibration)
        XCTAssertFalse(model.canSyncBrushClock)
        await model.readBrushDetails()
        await model.readBrushCalibration()
        await model.syncBrushClock()
        XCTAssertNil(model.brushDetails)
        XCTAssertNil(model.detailsMessage)
        XCTAssertEqual(model.connection.state, .idle)
    }

    private func floats(_ prefix: [UInt8], values: [Float]) -> Data {
        var result = Data(prefix)
        for number in values {
            for shift in stride(from: 0, to: 32, by: 8) {
                result.append(UInt8(truncatingIfNeeded: number.bitPattern >> shift))
            }
        }
        return result
    }
}
