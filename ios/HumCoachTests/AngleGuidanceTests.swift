import CryptoKit
import Foundation
import XCTest
@testable import HumCoach

final class AngleGuidanceTests: XCTestCase {
    private let prompt = "UpIncInt"

    private func packet(_ index: Int, gravity: [Int] = [0, 0, 1000], rate: Int? = nil) -> Data {
        // A small alternating yaw rate leaves roll and pitch at zero.
        let words = [index & 65535] + gravity + [0, 0, rate ?? (index.isMultiple(of: 2) ? 60 : -60), 0, 0, 0]
        return Data(words.flatMap { [UInt8(truncatingIfNeeded: $0), UInt8(truncatingIfNeeded: $0 >> 8)] })
    }

    private func running() -> GuidedAngleTrial {
        var trial = GuidedAngleTrial(accelerometerScale: 1, gyroscopeScale: 100)
        trial.updateMotor(active: true)
        return trial
    }

    private func feed(_ range: Range<Int>, into trial: inout GuidedAngleTrial, zone: String? = nil) {
        for i in range { trial.feed(packet(i), at: 20 * i, prompt: zone ?? prompt) }
    }

    func testTwoWindowsMatchPortableReferenceAcrossTickWrap() throws {
        var filter = HandleOrientation()
        // hum_local.live_orientation.LiveOrientation on these same signed counts.
        let reference = [
            SIMD3(29.8817662828, -4.9083913296, 4.0510596579),
            SIMD3(29.1093803375, -4.2260546566, 11.6149170199)
        ]
        for (window, expected) in reference.enumerated() {
            var samples: [MotionReading] = []
            for i in (25 * window)..<(25 * (window + 1)) {
                let words = [(65521 + i) % 65536, 180 - 4 * i, 960 + i, 1640 - 2 * i,
                             i.isMultiple(of: 2) ? -350 : 300, 100 + i, 240 - i, 0, 0, 0]
                let raw = Data(words.flatMap { [UInt8(truncatingIfNeeded: $0), UInt8(truncatingIfNeeded: $0 >> 8)] })
                samples.append(try XCTUnwrap(MotionReading(raw, accelerometerScale: 0.488296, gyroscopeScale: 61.037018)))
            }
            let actual = try XCTUnwrap(filter.process(samples))
            for axis in 0..<3 { XCTAssertEqual(actual[axis], expected[axis], accuracy: 1e-8) }
        }
    }

    func testSameMotionCanFitOnePromptAndFailAnotherWithoutIdentifyingASurface() {
        var trial = running()
        feed(65520..<65544, into: &trial)
        XCTAssertEqual(trial.feedback, .waiting)
        feed(65544..<65545, into: &trial)
        XCTAssertEqual(trial.feedback, .fits)
        trial.advance(to: 65545 * 20, prompt: "LoMolRiExt")
        XCTAssertEqual(trial.feedback, .waiting)
        feed(65545..<65570, into: &trial, zone: "LoMolRiExt")
        XCTAssertEqual(trial.feedback, .check)
    }

    func testMovementGateRejectsStillConstantWeakOrIsolatedRotation() {
        for rate in [0, 1, 2, 3] {
            var trial = running()
            for i in 0..<25 {
                let value: Int
                switch rate {
                case 0: value = 0
                case 1: value = 90
                case 2: value = i.isMultiple(of: 2) ? 10 : -10
                default: value = i == 5 ? 200 : 0
                }
                trial.feed(packet(i, rate: value), at: 20 * i, prompt: prompt)
            }
            XCTAssertEqual(trial.feedback, .still)
        }
    }

    func testAtLeastFiveSamplesMustShowMotionEvenWhenRMSIsLarge() {
        for count in [4, 5] {
            var trial = running()
            for i in 0..<25 {
                trial.feed(packet(i, rate: i < count ? 200 : 0), at: 20 * i, prompt: prompt)
            }
            XCTAssertEqual(trial.feedback, count < 5 ? .still : .fits)
        }
    }

    func testNoGravityOrUnknownTargetCannotReturnACorrection() {
        var trial = running()
        for i in 0..<25 {
            trial.feed(packet(i, gravity: [0, 0, 0]), at: 20 * i, prompt: prompt)
        }
        XCTAssertEqual(trial.feedback, .uncertain)
        feed(25..<50, into: &trial)
        XCTAssertEqual(trial.feedback, .fits)
        for i in 50..<75 {
            trial.feed(packet(i, gravity: [0, 0, 0]), at: 20 * i, prompt: prompt)
        }
        XCTAssertEqual(trial.feedback, .uncertain)
        feed(75..<100, into: &trial, zone: "unknown")
        XCTAssertEqual(trial.feedback, .waiting)
    }

    func testMapAbstainsNearBordersAndOutsideItsSupportedPitch() {
        XCTAssertNil(AngleMap.accepts(prompt, roll: -96, pitch: 0))
        XCTAssertNil(AngleMap.accepts("LoMolRiInt", roll: -179.85, pitch: -72))
        XCTAssertNil(AngleMap.accepts(prompt, roll: 0, pitch: 88))
        XCTAssertNil(AngleMap.accepts(prompt, roll: 0, pitch: -88))
        XCTAssertNil(AngleMap.accepts(prompt, roll: .nan, pitch: 0))
        XCTAssertNil(AngleMap.accepts("unknown", roll: 0, pitch: 0))
        for area in SurfacePrompt.sequence {
            XCTAssertEqual(AngleMap.accepts(area.zone, roll: -180, pitch: 0),
                           AngleMap.accepts(area.zone, roll: 180, pitch: 0))
        }
    }

    func testSweepMatchesDesktopIncludingUncertainDecisions() {
        // hum_local.angle_guidance.angle_fit in guided order, then pitch and roll.
        var outcomes = Data()
        for area in SurfacePrompt.sequence {
            for pitch in stride(from: -87, to: 88, by: 6) {
                for roll in stride(from: -179, to: 180, by: 6) {
                    let match = AngleMap.accepts(area.zone, roll: Double(roll), pitch: Double(pitch))
                    outcomes.append(match.map { $0 ? 2 : 1 } ?? 0)
                }
            }
        }
        XCTAssertEqual(outcomes.count, 28_800)
        let digest = SHA256.hash(data: outcomes).map { String(format: "%02x", $0) }.joined()
        XCTAssertEqual(digest, "0eed1557209782d2cf47739f255f909cbcb67566c63274f1ffd95dddf331b5c4")
    }

    func testPausesStaleMotionAndPromptLossImmediatelyClearFeedback() {
        var trial = running()
        feed(0..<25, into: &trial)
        XCTAssertEqual(trial.feedback, .fits)
        trial.updateMotor(active: false)
        feed(25..<50, into: &trial)
        XCTAssertEqual(trial.feedback, .waiting)
        trial.updateMotor(active: true)
        feed(50..<75, into: &trial)
        XCTAssertEqual(trial.feedback, .fits)
        trial.advance(to: 74 * 20 + 250, prompt: prompt)
        XCTAssertEqual(trial.feedback, .fits)
        trial.advance(to: 74 * 20 + 251, prompt: prompt)
        XCTAssertEqual(trial.feedback, .waiting)
        feed(90..<115, into: &trial)
        XCTAssertEqual(trial.feedback, .fits)
        trial.advance(to: 115 * 20, prompt: nil)
        XCTAssertEqual(trial.feedback, .waiting)
    }

    func testBadPacketsAndClockDiscontinuitiesInvalidatePartialWindows() {
        for (data, time) in [(Data(), 480), (packet(24), 400), (packet(23), 480), (packet(25), 480),
                             (packet(0), 480), (packet(24), 711)] {
            var trial = running()
            feed(0..<24, into: &trial)
            trial.feed(data, at: time, prompt: prompt)
            XCTAssertEqual(trial.feedback, .waiting)
        }
    }

    func testReversedArrivalClockCannotSeedTheNextWindow() {
        var trial = running()
        feed(0..<24, into: &trial)
        trial.feed(packet(24), at: 400, prompt: prompt)
        feed(25..<49, into: &trial)
        XCTAssertEqual(trial.feedback, .waiting)
        feed(49..<50, into: &trial)
        XCTAssertEqual(trial.feedback, .fits)
    }

    func testInvalidScalesCannotOfferFeedback() {
        for scale in [0.0, -1, .infinity, .nan, 1001] {
            var trial = GuidedAngleTrial(accelerometerScale: 1, gyroscopeScale: scale)
            trial.updateMotor(active: true)
            feed(0..<25, into: &trial)
            XCTAssertEqual(trial.feedback, .waiting)
        }
    }
}
