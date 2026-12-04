import CryptoKit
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
        capture.recordMotion(beforeWrap, elapsedMS: 4, targetZone: "UpIncExt")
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
        XCTAssertNil(document["surface_estimates"])
        XCTAssertEqual(capture.sampleCount, 2)
        let events = try XCTUnwrap(document["events"] as? [[String: Any]])
        XCTAssertEqual(events.compactMap { $0["elapsed_ms"] as? Int }, [4, 4, 23, 24])
        XCTAssertEqual(events.compactMap { $0["kind"] as? String }, ["motor", "motion", "motor", "motion"])
        let tail = String(repeating: "00", count: 17)
        XCTAssertEqual(events.compactMap { $0["raw_hex"] as? String },
                       ["210101f0", "ffff0a" + tail, "210100", "0000a5" + tail])
        XCTAssertTrue(events.allSatisfy { $0["target_zone"] == nil })
        let confirmed = try object(capture.encoded(stopConfirmed: true))
        XCTAssertEqual(confirmed["stop_confirmed"] as? Bool, true)
    }

    func testGuidedExportLabelsTheShownSurfaceAndKeepsUnlabeledMotion() throws {
        var timer = CoachTimer()
        var capture = try MotionCapture(startedAt: started, leftHanded: false, sensitivityReply: reply(),
                                        guidedSurfaces: true)
        func motion(tick: UInt16) -> Data {
            Data([UInt8(truncatingIfNeeded: tick), UInt8(tick >> 8)] + [UInt8](repeating: 0, count: 18))
        }

        capture.recordMotion(motion(tick: 0xFFFE), elapsedMS: 0, targetZone: timer.surfacePrompt?.zone)
        timer.receive(try XCTUnwrap(MotorStatus.decode(motorOn)), at: 1)
        capture.recordMotor(motorOn, elapsedMS: 1000)
        capture.recordMotion(motion(tick: 0xFFFF), elapsedMS: 1000, targetZone: timer.surfacePrompt?.zone)
        timer.tick(at: 8.5)
        capture.recordMotion(motion(tick: 0), elapsedMS: 8500, targetZone: timer.surfacePrompt?.zone)
        timer.receive(try XCTUnwrap(MotorStatus.decode(motorOff)), at: 8.5)
        capture.recordMotor(motorOff, elapsedMS: 8500)
        capture.recordMotion(motion(tick: 1), elapsedMS: 8520, targetZone: timer.surfacePrompt?.zone)
        timer.receive(try XCTUnwrap(MotorStatus.decode(motorOn)), at: 20)
        capture.recordMotor(motorOn, elapsedMS: 20000)
        timer.tick(at: 132.5)
        capture.recordMotion(motion(tick: 2), elapsedMS: 132500, targetZone: timer.surfacePrompt?.zone)

        let document = try object(capture.encoded(stopConfirmed: true))
        XCTAssertEqual(document["version"] as? Int, 2)
        XCTAssertNil(document["surface_estimates"])
        let events = try XCTUnwrap(document["events"] as? [[String: Any]])
        XCTAssertEqual(events.compactMap { $0["elapsed_ms"] as? Int }, [0, 1000, 1000, 8500, 8500, 8520, 20000, 132500])
        let motionEvents = events.filter { $0["kind"] as? String == "motion" }
        XCTAssertEqual(motionEvents.map { $0["target_zone"] as? String },
                       [nil, "UpMolLeExt", "UpIncExt", "UpIncExt", nil])
        XCTAssertTrue(events.filter { $0["kind"] as? String == "motor" }.allSatisfy { $0["target_zone"] == nil })
        let tail = String(repeating: "00", count: 18)
        XCTAssertEqual(motionEvents.compactMap { $0["raw_hex"] as? String },
                       ["feff", "ffff", "0000", "0100", "0200"].map { $0 + tail })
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

    func testExperimentalExportLinksResultsToRawEventsAndRecordsExplicitAbstention() throws {
        let model = try SurfaceEstimateModel.decode(modelData)
        var capture = try MotionCapture(startedAt: started, leftHanded: false, sensitivityReply: reply(),
                                        guidedSurfaces: true, surfaceModel: model)
        var trial = GuidedSurfaceEstimateTrial(model: model, accelerometerScale: 0.5, gyroscopeScale: 0.25)
        let prompt = "UpIncExt"
        capture.recordMotion(beforeWrap, elapsedMS: 0)
        capture.recordMotor(motorOn, elapsedMS: 0)
        trial.updateMotor(active: true)
        for index in 0..<100 {
            let time = index * 20
            let tick = UInt16(truncatingIfNeeded: index)
            let axis = UInt16(bitPattern: index < 50 ? -20 : 20)
            let packet = Data([UInt8(truncatingIfNeeded: tick), UInt8(tick >> 8),
                               UInt8(truncatingIfNeeded: axis), UInt8(axis >> 8)]
                              + [UInt8](repeating: 0, count: 16))
            if index == 67 { capture.recordMotor(motorOn, elapsedMS: time) }
            let rawIndex = try XCTUnwrap(capture.recordMotion(packet, elapsedMS: time, targetZone: prompt))
            if let estimate = trial.feed(packet, at: time, prompt: prompt) {
                capture.recordSurfaceEstimate(estimate, endingAt: rawIndex - 1)
                capture.recordSurfaceEstimate(estimate, endingAt: rawIndex)
                capture.recordSurfaceEstimate(estimate, endingAt: rawIndex)
            }
        }

        let document = try object(capture.encoded(stopConfirmed: true))
        XCTAssertEqual(document["version"] as? Int, 2)
        let evidence = try XCTUnwrap(document["surface_estimates"] as? [String: Any])
        XCTAssertEqual(evidence["version"] as? Int, 1)
        let expectedDigest = SHA256.hash(data: modelData).map { String(format: "%02x", $0) }.joined()
        XCTAssertEqual(evidence["model_sha256"] as? String, expectedDigest)
        XCTAssertEqual(evidence["classes"] as? [String], ["LoIncExt", "UpIncExt"])
        XCTAssertEqual(evidence["min_vote_share"] as? Double, 0.65)
        XCTAssertEqual(evidence["min_vote_margin"] as? Double, 0.15)
        let windows = try XCTUnwrap(evidence["windows"] as? [[String: Any]])
        XCTAssertEqual(windows.compactMap { $0["end_event_index"] as? Int }, [51, 102])
        XCTAssertEqual(windows[0]["estimated_zone"] as? String, "LoIncExt")
        XCTAssertEqual(windows[0]["votes"] as? [Double], [0.8, 0.2])
        XCTAssertTrue(windows[1]["estimated_zone"] is NSNull)
        XCTAssertEqual(windows[1]["votes"] as? [Double], [0.5, 0.5])
        let events = try XCTUnwrap(document["events"] as? [[String: Any]])
        XCTAssertEqual(events.count, 103)
        XCTAssertEqual(events[51]["elapsed_ms"] as? Int, 980)
        XCTAssertEqual(events[102]["elapsed_ms"] as? Int, 1980)
        XCTAssertEqual(events[69]["kind"] as? String, "motor")
    }

    func testShortExperimentalTrialKeepsEmptyEvidence() throws {
        let model = try SurfaceEstimateModel.decode(modelData)
        var capture = try MotionCapture(startedAt: started, leftHanded: false, sensitivityReply: reply(),
                                        guidedSurfaces: true, surfaceModel: model)
        capture.recordMotion(beforeWrap, elapsedMS: 0)
        let document = try object(capture.encoded(stopConfirmed: false))
        let evidence = try XCTUnwrap(document["surface_estimates"] as? [String: Any])
        XCTAssertEqual((evidence["windows"] as? [Any])?.count, 0)
    }

    private var modelData: Data {
        Data(#"""
        {"format":"hum-local-iphone-zone-model","version":1,"brush_model":"HE1","hand":"right",
         "classes":["LoIncExt","UpIncExt"],"min_vote_share":0.65,"min_vote_margin":0.15,
         "trees":[[{"feature":0,"threshold":0,"left":1,"right":2},{"votes":[0.8,0.2]},{"votes":[0.5,0.5]}]]}
        """#.utf8)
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
