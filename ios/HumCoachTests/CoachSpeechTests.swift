import XCTest
@testable import HumCoach

@MainActor
final class CoachSpeechTests: XCTestCase {
    private var words: [String] = []
    private var cancellations = 0
    private lazy var voice = CoachVoice(speak: { [weak self] in self?.words.append($0) },
                                        cancel: { [weak self] in self?.cancellations += 1 })

    private func update(_ phase: CoachTimer.Phase, _ area: MouthArea? = nil, goal: Bool = false, enabled: Bool = true) {
        voice.update(CoachSpeechState(phase: phase, area: area, reachedGoal: goal, enabled: enabled))
    }

    func testPollingAndPauseResumeSpeakEachCurrentAreaOnce() {
        update(.idle)
        update(.running, .upperRight)
        for _ in 0..<50 { update(.running, .upperRight) }
        XCTAssertEqual(words, ["Brush your upper right teeth."])
        XCTAssertEqual(cancellations, 0)
        update(.paused, .upperRight)
        update(.paused, .upperRight)
        XCTAssertEqual(cancellations, 1)
        update(.running, .upperRight)
        update(.running, .upperLeft)
        update(.running, .upperLeft)
        update(.running, .lowerLeft)
        update(.running, .lowerRight)
        XCTAssertEqual(words, ["Brush your upper right teeth.", "Brush your upper right teeth.",
                               "Brush your upper left teeth.", "Brush your lower left teeth.", "Brush your lower right teeth."])
    }

    func testExactlyTwoMinutesCompletesOnceOnTickOrTerminalPacket() {
        let on = MotorStatus(sessionActive: true, motorOn: true)
        let off = MotorStatus(sessionActive: false, motorOn: false)
        for tickFirst in [true, false] {
            var timer = CoachTimer()
            func feed() { update(timer.phase, timer.area, goal: timer.reachedGoal) }
            timer.receive(on, at: 10)
            feed()
            timer.tick(at: 129.9)
            feed()
            if tickFirst { timer.tick(at: 130); feed() }
            timer.receive(off, at: 130)
            feed()
            feed()
            XCTAssertEqual(words, ["Brush your upper right teeth.", "Brush your lower right teeth.", "Two minutes complete."])
            words.removeAll()
        }
    }

    func testPauseAtGoalDefersCompletionAndInterruptedOrShortSessionsStayQuiet() {
        update(.running, .lowerRight)
        update(.paused, goal: true)
        XCTAssertEqual(words.count, 1)
        update(.ended, goal: true)
        XCTAssertEqual(words.last, "Two minutes complete.")
        update(.running, .upperRight)
        update(.ended)
        update(.running, .upperRight)
        update(.interrupted, goal: true)
        XCTAssertEqual(words.filter { $0 == "Two minutes complete." }.count, 1)
    }

    func testDisableAndBackgroundCancelWithoutReplayingFinishedCues() {
        update(.running, .upperLeft)
        update(.running, .upperLeft, enabled: false)
        let afterDisable = cancellations
        update(.running, .upperLeft, enabled: false)
        update(.running, .lowerLeft, enabled: false)
        XCTAssertEqual(afterDisable, 1)
        XCTAssertEqual(cancellations, afterDisable)
        update(.running, .lowerLeft)
        XCTAssertEqual(words, ["Brush your upper left teeth.", "Brush your lower left teeth."])
        update(.interrupted, goal: true, enabled: false)
        update(.ended, goal: true)
        voice.stop()
        update(.ended, goal: true)
        XCTAssertEqual(words.count, 2)
        update(.running, .upperRight)
        voice.stop()
        let afterStop = cancellations
        voice.stop()
        XCTAssertEqual(cancellations, afterStop)
        update(.running, .upperRight, enabled: false)
        update(.ended, goal: true, enabled: false)
        update(.ended, goal: true)
        XCTAssertEqual(words.count, 3)
    }
}
