import Foundation
import XCTest
@testable import HumCoach

final class MotionCaptureTests: XCTestCase {
    private let started = Date(timeIntervalSince1970: 1_700_000_000.125)
    private let motorOn = Data([0x21, 1, 1, 0xf0])
    private let motorOff = Data([0x21, 1, 0])
    private let beforeWrap = Data([0xff, 0xff, 0x0a] + [UInt8](repeating: 0, count: 17))
    private let afterWrap = Data([0, 0, 0xa5] + [UInt8](repeating: 0, count: 17))

    func testExportRetainsClockOrderRawBytesAndScaleFactors() throws {
        var capture = try MotionCapture(startedAt: started, leftHanded: true, sensitivityReply: reply())
        capture.recordMotor(motorOn, elapsedMS: 4)
        capture.recordMotion(beforeWrap, elapsedMS: 4)
        capture.recordMotor(motorOff, elapsedMS: 23)
        capture.recordMotion(afterWrap, elapsedMS: 24)

        let document = try object(capture.encoded(stopConfirmed: false))
        XCTAssertEqual(document["format"] as? String, "hum-local-motion-capture")
        XCTAssertEqual(document["version"] as? Int, 1)
        XCTAssertEqual(document["brush_model_code"] as? Int, 6)
        XCTAssertEqual(document["started_at_unix_s"] as? Double, started.timeIntervalSince1970)
        XCTAssertEqual(document["left_handed"] as? Bool, true)
        XCTAssertEqual((document["accelerometer_scale"] as? NSNumber)?.floatValue, 0.488296)
        XCTAssertEqual((document["gyroscope_scale"] as? NSNumber)?.floatValue, 61.037018)
        XCTAssertEqual((document["magnetometer_scale"] as? NSNumber)?.floatValue, 0.396741)
        XCTAssertEqual(document["stop_confirmed"] as? Bool, false)
        XCTAssertEqual(capture.sampleCount, 2)
        let events = try XCTUnwrap(document["events"] as? [[String: Any]])
        XCTAssertEqual(events.compactMap { $0["elapsed_ms"] as? Int }, [4, 4, 23, 24])
        XCTAssertEqual(events.compactMap { $0["kind"] as? String }, ["motor", "motion", "motor", "motion"])
        let tail = String(repeating: "00", count: 17)
        XCTAssertEqual(events.compactMap { $0["raw_hex"] as? String },
                       ["210101f0", "ffff0a" + tail, "210100", "0000a5" + tail])
        let confirmed = try object(capture.encoded(stopConfirmed: true))
        XCTAssertEqual(confirmed["stop_confirmed"] as? Bool, true)
    }

    func testInvalidSensitivityIsRejected() throws {
        let invalid = [
            Data([0x42]) + reply().dropFirst(),
            Data(reply().dropLast()),
            reply() + Data([0]),
            reply(accelerometer: 0),
            reply(gyroscope: -1),
            reply(gyroscope: 1_001),
            reply(gyroscope: .infinity),
            reply(magnetometer: .nan),
            reply(magnetometer: -1),
        ]
        for packet in invalid {
            XCTAssertThrowsError(try MotionCapture(startedAt: started, leftHanded: false, sensitivityReply: packet))
        }
        XCTAssertNoThrow(try MotionCapture(startedAt: started, leftHanded: false, sensitivityReply: reply(magnetometer: 0)))
    }

    func testRejectsInvalidEventsAndRequiresAMotionSample() throws {
        var capture = try MotionCapture(startedAt: started, leftHanded: false, sensitivityReply: reply())
        capture.recordMotion(beforeWrap, elapsedMS: -1)
        capture.recordMotor(motorOn, elapsedMS: 8)
        capture.recordMotor(Data([0x22, 1, 1]), elapsedMS: 9)
        capture.recordMotor(Data([0x21, 1]), elapsedMS: 9)
        capture.recordMotor(motorOn + Data(repeating: 0, count: 509), elapsedMS: 9)
        capture.recordMotion(Data(beforeWrap.dropLast()), elapsedMS: 9)
        capture.recordMotion(afterWrap, elapsedMS: 7)
        XCTAssertEqual(capture.sampleCount, 0)
        XCTAssertThrowsError(try capture.encoded(stopConfirmed: false))
        capture.recordMotion(beforeWrap, elapsedMS: 9)
        let document = try object(capture.encoded(stopConfirmed: false))
        let events = try XCTUnwrap(document["events"] as? [[String: Any]])
        XCTAssertEqual(events.compactMap { $0["elapsed_ms"] as? Int }, [8, 9])
    }

    func testBoundsBothMotionSamplesAndCombinedEvents() throws {
        var motionLimited = try MotionCapture(startedAt: started, leftHanded: false, sensitivityReply: reply())
        for time in 0..<MotionCapture.maximumSampleCount {
            motionLimited.recordMotion(beforeWrap, elapsedMS: time)
        }
        XCTAssertTrue(motionLimited.isFull)
        motionLimited.recordMotion(afterWrap, elapsedMS: MotionCapture.maximumSampleCount)
        XCTAssertEqual(motionLimited.sampleCount, MotionCapture.maximumSampleCount)

        var eventLimited = try MotionCapture(startedAt: started, leftHanded: false, sensitivityReply: reply())
        for time in 0..<MotionCapture.maximumEventCount {
            eventLimited.recordMotor(motorOn, elapsedMS: time)
        }
        XCTAssertTrue(eventLimited.isFull)
        eventLimited.recordMotion(beforeWrap, elapsedMS: MotionCapture.maximumEventCount)
        XCTAssertEqual(eventLimited.sampleCount, 0)
    }

    private func reply(accelerometer: Float = 0.488296, gyroscope: Float = 61.037018,
                       magnetometer: Float = 0.396741) -> Data {
        var result = Data([0x43])
        for factor in [accelerometer, gyroscope, magnetometer] {
            let word = factor.bitPattern.littleEndian
            withUnsafeBytes(of: word) { result.append(contentsOf: $0) }
        }
        return result
    }

    private func object(_ data: Data) throws -> [String: Any] {
        try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
    }
}
