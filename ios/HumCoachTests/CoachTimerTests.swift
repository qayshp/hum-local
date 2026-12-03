import Foundation
import XCTest
@testable import HumCoach

final class CoachTimerTests: XCTestCase {
    func testGardenProgressUsesOnlyElapsedMotorTimeAndStartsFresh() {
        let running = MotorStatus(sessionActive: true, motorOn: true)
        let paused = MotorStatus(sessionActive: true, motorOn: false)
        let ended = MotorStatus(sessionActive: false, motorOn: false)
        var timer = CoachTimer()
        timer.receive(running, at: 0)
        timer.tick(at: 35)
        XCTAssertEqual(timer.progress(for: .upperRight), 1)
        XCTAssertEqual(timer.progress(for: .upperLeft), 1.0 / 6.0, accuracy: 1e-12)
        XCTAssertEqual(timer.progress(for: .lowerLeft), 0)
        timer.receive(paused, at: 35)
        timer.tick(at: 100)
        XCTAssertEqual(timer.progress(for: .upperLeft), 1.0 / 6.0, accuracy: 1e-12)
        timer.receive(running, at: 100)
        timer.tick(at: 185)
        timer.receive(ended, at: 187)
        XCTAssertTrue(timer.reachedGoal)
        XCTAssertTrue(MouthArea.allCases.allSatisfy { timer.progress(for: $0) == 1 })
        timer.receive(running, at: 200)
        XCTAssertTrue(MouthArea.allCases.allSatisfy { timer.progress(for: $0) == 0 })
    }

    private let on = MotorStatus(sessionActive: true, motorOn: true)
    private let paused = MotorStatus(sessionActive: true, motorOn: false)
    private let off = MotorStatus(sessionActive: false, motorOn: false)

    func testPacketDiscriminatorLengthFlagsAndSlicedData() {
        for bytes: [UInt8] in [[], [0x21], [0x21, 1], [0x20, 1, 1]] {
            XCTAssertNil(MotorStatus.decode(Data(bytes)))
        }
        XCTAssertEqual(MotorStatus.decode(Data([0x21, 1, 0])), paused)
        let data = Data([0xff, 0x21, 0x7f, 2, 0xff])
        XCTAssertEqual(MotorStatus.decode(data.dropFirst()), on)
        let motorOnly = MotorStatus(sessionActive: false, motorOn: true)
        XCTAssertEqual(MotorStatus.decode(Data([0x21, 0, 1])), motorOnly)
        var timer = CoachTimer()
        timer.receive(motorOnly, at: 9)
        XCTAssertEqual(timer.phase, .running)
        XCTAssertEqual(timer.elapsed, 0)
    }

    func testAreaTransitionsAndTargetUseObservedMotorTime() {
        var timer = CoachTimer()
        timer.receive(paused, at: 4)
        timer.tick(at: 8)
        XCTAssertEqual(timer.phase, .idle)
        XCTAssertNil(timer.area)
        timer.receive(on, at: 10)
        XCTAssertEqual(timer.elapsed, 0)
        XCTAssertEqual(timer.area, .upperRight)
        timer.tick(at: 39.999)
        XCTAssertEqual(timer.area, .upperRight)
        timer.tick(at: 40)
        XCTAssertEqual(timer.area, .upperLeft)
        timer.receive(on, at: 70)
        XCTAssertEqual(timer.area, .lowerLeft)
        timer.tick(at: 100)
        XCTAssertEqual(timer.area, .lowerRight)
        XCTAssertFalse(timer.reachedGoal)
        timer.tick(at: 130)
        XCTAssertEqual(timer.elapsed, 120)
        XCTAssertTrue(timer.reachedGoal)
        XCTAssertNil(timer.area)
        timer.receive(off, at: 135)
        XCTAssertEqual(timer.phase, .ended)
        XCTAssertEqual(timer.elapsed, 125)
    }

    func testSurfacePromptsFollowEverySevenAndAHalfSecondBoundary() {
        let zones = ["UpMolLeExt", "UpIncExt", "UpMolRiExt", "UpMolRiOcc", "UpMolRiInt", "UpIncInt",
                     "UpMolLeInt", "UpMolLeOcc", "LoMolLeExt", "LoIncExt", "LoMolRiExt", "LoMolRiOcc",
                     "LoMolRiInt", "LoIncInt", "LoMolLeInt", "LoMolLeOcc"]
        XCTAssertEqual(SurfacePrompt.sequence.map(\.zone), zones)
        XCTAssertEqual(Double(zones.count) * SurfacePrompt.seconds, CoachTimer.goalSeconds)

        var timer = CoachTimer()
        XCTAssertNil(timer.surfacePrompt)
        timer.receive(on, at: 60)
        for (index, zone) in zones.enumerated() {
            let boundary = 60 + Double(index) * 7.5
            timer.tick(at: boundary)
            XCTAssertEqual(timer.surfacePrompt?.zone, zone)
            timer.tick(at: boundary + 7.49)
            XCTAssertEqual(timer.surfacePrompt?.zone, zone)
        }
        timer.tick(at: 180)
        XCTAssertTrue(timer.reachedGoal)
        XCTAssertNil(timer.surfacePrompt)
    }

    func testSurfacePauseKeepsLastShownPromptUntilResume() {
        var timer = CoachTimer()
        timer.receive(on, at: 10)
        timer.receive(paused, at: 17.5)
        XCTAssertEqual(timer.elapsed, 7.5)
        XCTAssertEqual(timer.surfacePrompt?.zone, "UpMolLeExt")
        timer.tick(at: 100)
        XCTAssertEqual(timer.surfacePrompt?.zone, "UpMolLeExt")

        timer.receive(on, at: 110)
        XCTAssertEqual(timer.surfacePrompt?.zone, "UpIncExt")
        timer.disconnect(at: 111)
        XCTAssertNil(timer.surfacePrompt)

        timer.receive(on, at: 115)
        XCTAssertEqual(timer.surfacePrompt?.zone, "UpMolLeExt")
        timer.receive(off, at: 116)
        XCTAssertNil(timer.surfacePrompt)
    }

    func testPauseAtBoundaryDefersNewPromptUntilResume() {
        var timer = CoachTimer()
        timer.receive(on, at: 3)
        timer.receive(paused, at: 33)
        XCTAssertEqual(timer.phase, .paused)
        XCTAssertEqual(timer.area, .upperRight)
        timer.tick(at: 200)
        timer.receive(paused, at: 205)
        XCTAssertEqual(timer.elapsed, 30)
        timer.receive(on, at: 210)
        XCTAssertEqual(timer.area, .upperLeft)
        XCTAssertEqual(timer.elapsed, 30)
        timer.receive(paused, at: 300)
        XCTAssertTrue(timer.reachedGoal)
        XCTAssertNil(timer.area)
        timer.receive(off, at: 301)
        XCTAssertEqual(timer.elapsed, 120)
        timer.receive(on, at: 400)
        XCTAssertEqual(timer.elapsed, 0)
        XCTAssertEqual(timer.area, .upperRight)
        XCTAssertFalse(timer.reachedGoal)
    }

    func testDisconnectFreezesResultAndNextMotorOnStartsFresh() {
        var timer = CoachTimer()
        timer.disconnect(at: 1)
        XCTAssertEqual(timer.phase, .idle)
        timer.receive(on, at: 20)
        timer.disconnect(at: 25)
        XCTAssertEqual(timer.phase, .interrupted)
        XCTAssertEqual(timer.elapsed, 5)
        XCTAssertNil(timer.area)
        timer.receive(off, at: 26)
        timer.tick(at: 200)
        XCTAssertEqual(timer.phase, .interrupted)
        timer.receive(on, at: 201)
        XCTAssertEqual(timer.elapsed, 0)
        timer.receive(paused, at: 211)
        timer.disconnect(at: 219)
        XCTAssertEqual(timer.phase, .interrupted)
        XCTAssertEqual(timer.elapsed, 10)
        timer.disconnect(at: 500)
        XCTAssertEqual(timer.elapsed, 10)
    }

    func testOutOfOrderOrNonfiniteEventsLeaveSessionIntact() {
        var timer = CoachTimer()
        timer.receive(on, at: 10)
        timer.tick(at: 20)
        timer.disconnect(at: 19)
        timer.receive(off, at: .nan)
        timer.receive(paused, at: .infinity)
        timer.tick(at: -.infinity)
        XCTAssertEqual(timer.phase, .running)
        XCTAssertEqual(timer.elapsed, 10)
        timer.receive(off, at: 131)
        XCTAssertEqual(timer.phase, .ended)
        XCTAssertEqual(timer.elapsed, 121)
        XCTAssertTrue(timer.reachedGoal)
        timer.receive(on, at: 129)
        timer.tick(at: 131)
        XCTAssertEqual(timer.phase, .ended)
        XCTAssertEqual(timer.elapsed, 121)
    }
}
