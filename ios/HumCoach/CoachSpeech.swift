import AVFAudio
import Foundation

struct CoachSpeechState: Equatable {
    let phase: CoachTimer.Phase
    let area: MouthArea?
    let reachedGoal: Bool
    let enabled: Bool
    let surface: SurfacePrompt?

    init(phase: CoachTimer.Phase, area: MouthArea?, reachedGoal: Bool, enabled: Bool, surface: SurfacePrompt? = nil) {
        self.phase = phase
        self.area = area
        self.reachedGoal = reachedGoal
        self.enabled = enabled
        self.surface = surface
    }
}

@MainActor
final class CoachVoice {
    private let speak: (String) -> Void
    private let cancel: () -> Void
    private var previous: CoachSpeechState?
    private var completionHandled = false
    private var cueIssued = false

    convenience init() {
        let output = SystemCoachSpeech()
        self.init(speak: output.speak, cancel: output.cancel)
    }

    init(speak: @escaping (String) -> Void, cancel: @escaping () -> Void) {
        self.speak = speak
        self.cancel = cancel
    }

    func update(_ state: CoachSpeechState) {
        let last = previous
        guard state != last else { return }
        previous = state
        if !state.reachedGoal { completionHandled = false }
        guard state.enabled else {
            if state.reachedGoal { completionHandled = true }
            silence()
            return
        }
        switch state.phase {
        case .idle, .interrupted, .paused:
            silence()
        case .running, .ended:
            if state.reachedGoal {
                guard !completionHandled else { return }
                completionHandled = true
                // Returning to an already completed screen should be quiet.
                if last?.enabled == true && (last?.phase == .running || last?.phase == .paused) {
                    announce("Two minutes complete.")
                } else { silence() }
            } else if state.phase == .running, let surface = state.surface {
                if last?.surface != surface || last?.phase != .running || last?.enabled != true {
                    announce(surface.label + ".")
                }
            } else if state.phase == .running, let area = state.area {
                announce("Brush your " + area.label.lowercased() + " teeth.")
            } else { silence() }
        }
    }

    func stop() {
        previous = nil
        completionHandled = false
        silence()
    }

    private func announce(_ message: String) {
        silence()
        speak(message)
        cueIssued = true
    }

    private func silence() {
        guard cueIssued else { return }
        cueIssued = false
        cancel()
    }
}

@MainActor
private final class SystemCoachSpeech: NSObject, AVSpeechSynthesizerDelegate {
    private var synthesizer: AVSpeechSynthesizer?
    private var current: ObjectIdentifier?
    private var audioActive = false
    private var interrupted = false

    func speak(_ text: String) {
        guard !interrupted else { return }
        if synthesizer == nil {
            let engine = AVSpeechSynthesizer()
            engine.usesApplicationAudioSession = true
            engine.delegate = self
            synthesizer = engine
            NotificationCenter.default.addObserver(self, selector: #selector(interruption(_:)),
                                                   name: AVAudioSession.interruptionNotification,
                                                   object: AVAudioSession.sharedInstance())
        }
        let voices = AVSpeechSynthesisVoice.speechVoices()
        guard let voice = voices.first(where: { $0.language == "en-US" })
                ?? voices.first(where: { $0.language == "en" || $0.language.hasPrefix("en-") }) else { return }
        let session = AVAudioSession.sharedInstance()
        do {
            // Ambient mixes with other apps and obeys the Silent switch and screen lock.
            // If iOS denies activation, the visual prompt still runs.
            try session.setCategory(.ambient, mode: .default)
            try session.setActive(true)
        } catch { return }
        audioActive = true
        let utterance = AVSpeechUtterance(string: text)
        utterance.voice = voice
        current = ObjectIdentifier(utterance)
        synthesizer?.speak(utterance)
    }

    func cancel() {
        current = nil
        synthesizer?.stopSpeaking(at: .immediate)
        releaseAudio()
    }

    private func releaseAudio() {
        guard audioActive else { return }
        audioActive = false
        try? AVAudioSession.sharedInstance().setActive(false)
    }

    @objc nonisolated private func interruption(_ note: Notification) {
        guard let value = note.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt,
              let type = AVAudioSession.InterruptionType(rawValue: value) else { return }
        let began = type == .began
        Task { @MainActor [weak self] in
            self?.interrupted = began
            if began { self?.cancel() }
        }
    }

    nonisolated func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didFinish utterance: AVSpeechUtterance) {
        finished(ObjectIdentifier(utterance))
    }

    nonisolated func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didCancel utterance: AVSpeechUtterance) {
        finished(ObjectIdentifier(utterance))
    }

    private nonisolated func finished(_ id: ObjectIdentifier) {
        Task { @MainActor [weak self] in
            guard let self, self.current == id else { return }
            self.current = nil
            self.releaseAudio()
        }
    }
}
