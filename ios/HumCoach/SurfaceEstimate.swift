import CryptoKit
import Foundation

struct SurfaceEstimate: Equatable, Sendable {
    let zone: String?
    let voteShare: Double
    let voteMargin: Double
    let votes: [Double]
}

struct SurfaceEstimateModel: Sendable {
    static let maximumBytes = 8 * 1024 * 1024
    fileprivate static let samplesPerWindow = 50
    fileprivate static let zones = Set(SurfacePrompt.sequence.map(\.zone))
    private static let axisCount = 6
    private static let featureCount = 4 * axisCount
    private static let maximumTrees = 128
    private static let maximumNodes = 65_536

    let hand: String
    let classes: [String]
    let sha256: String
    let minimumShare: Double
    let minimumMargin: Double
    private let trees: [[Node]]

    private enum Node: Decodable, Sendable {
        case branch(feature: Int, threshold: Double, left: Int, right: Int)
        case leaf([Double])

        enum CodingKeys: String, CodingKey { case feature, threshold, left, right, votes }

        init(from decoder: any Decoder) throws {
            let fields = try decoder.container(keyedBy: CodingKeys.self)
            if fields.contains(.votes) {
                guard fields.allKeys.count == 1 else { throw SurfaceEstimateError.invalidModel }
                self = .leaf(try fields.decode([Double].self, forKey: .votes))
            } else {
                self = .branch(feature: try fields.decode(Int.self, forKey: .feature),
                               threshold: try fields.decode(Double.self, forKey: .threshold),
                               left: try fields.decode(Int.self, forKey: .left),
                               right: try fields.decode(Int.self, forKey: .right))
            }
        }
    }

    private struct Document: Decodable {
        let format: String
        let version: Int
        let brushModel: String
        let hand: String
        let classes: [String]
        let minimumShare: Double
        let minimumMargin: Double
        let trees: [[Node]]

        enum CodingKeys: String, CodingKey {
            case format, version, brushModel = "brush_model", hand, classes, trees
            case minimumShare = "min_vote_share", minimumMargin = "min_vote_margin"
        }
    }

    static func decode(_ data: Data) throws -> Self {
        guard data.count <= maximumBytes else { throw SurfaceEstimateError.tooLarge }
        guard let document = try? JSONDecoder().decode(Document.self, from: data),
              document.format == "hum-local-iphone-zone-model", document.version == 1,
              document.brushModel == "HE1", ["left", "right"].contains(document.hand),
              (2...zones.count).contains(document.classes.count),
              document.classes == document.classes.sorted(),
              Set(document.classes).count == document.classes.count,
              document.classes.allSatisfy(zones.contains),
              (0...1).contains(document.minimumShare), (0...1).contains(document.minimumMargin),
              (1...maximumTrees).contains(document.trees.count),
              document.trees.contains(where: { $0.count > 1 }),
              document.trees.reduce(0, { $0 + $1.count }) <= maximumNodes else {
            throw SurfaceEstimateError.invalidModel
        }
        for tree in document.trees {
            try validate(tree, classCount: document.classes.count)
        }
        let fingerprint = SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
        return Self(hand: document.hand, classes: document.classes, sha256: fingerprint,
                    minimumShare: document.minimumShare, minimumMargin: document.minimumMargin, trees: document.trees)
    }

    private static func validate(_ tree: [Node], classCount: Int) throws {
        guard !tree.isEmpty else { throw SurfaceEstimateError.invalidModel }
        var visited = [Bool](repeating: false, count: tree.count)
        var reached = 0
        var pending = [0]
        while let index = pending.popLast() {
            guard !visited[index] else { throw SurfaceEstimateError.invalidModel }
            visited[index] = true
            reached += 1
            switch tree[index] {
            case let .branch(feature, threshold, left, right):
                guard (0..<featureCount).contains(feature), threshold.isFinite,
                      tree.indices.contains(left), tree.indices.contains(right) else {
                    throw SurfaceEstimateError.invalidModel
                }
                pending.append(left)
                pending.append(right)
            case .leaf(let votes):
                guard votes.count == classCount, votes.allSatisfy({ (0...1).contains($0) }),
                      abs(votes.reduce(0, +) - 1) <= 1e-10 else {
                    throw SurfaceEstimateError.invalidModel
                }
            }
        }
        guard reached == tree.count else { throw SurfaceEstimateError.invalidModel }
    }

    func estimate(_ samples: [[Double]]) throws -> SurfaceEstimate {
        let features = try Self.features(for: samples)
        var votes = [Double](repeating: 0, count: classes.count)
        for tree in trees {
            let shares = Self.leafVotes(in: tree, features: features)
            for index in votes.indices { votes[index] += shares[index] }
        }
        for index in votes.indices { votes[index] /= Double(trees.count) }

        // Keep the first class on ties, as NumPy's argmax does. Ties always abstain.
        var winner = 0
        var runnerUp = 0.0
        for index in votes.indices.dropFirst() {
            if votes[index] > votes[winner] {
                runnerUp = votes[winner]
                winner = index
            } else {
                runnerUp = max(runnerUp, votes[index])
            }
        }
        let share = votes[winner]
        let margin = share - runnerUp
        let accepted = margin > 0 && share >= minimumShare && margin >= minimumMargin
        return SurfaceEstimate(zone: accepted ? classes[winner] : nil, voteShare: share, voteMargin: margin,
                               votes: votes)
    }

    private static func leafVotes(in tree: [Node], features: [Float]) -> [Double] {
        var index = 0
        while true {
            switch tree[index] {
            case let .branch(feature, threshold, left, right):
                index = Double(features[feature]) <= threshold ? left : right
            case .leaf(let votes): return votes
            }
        }
    }

    static func features(for samples: [[Double]]) throws -> [Float] {
        guard samples.count == samplesPerWindow,
              samples.allSatisfy({ $0.count == axisCount && $0.allSatisfy(\.isFinite) }) else {
            throw SurfaceEstimateError.invalidMotion
        }
        let count = Double(samplesPerWindow)
        var features = [Float](repeating: 0, count: featureCount)
        for axis in 0..<axisCount {
            let column = samples.map { $0[axis] }
            let mean = column.reduce(0, +) / count
            let variance = column.reduce(0.0) { total, value in
                let difference = value - mean
                return total + difference * difference
            } / count
            let sorted = column.sorted()
            features[axis] = Float(mean)
            features[axis + axisCount] = Float(sqrt(variance))
            features[axis + 2 * axisCount] = Float(percentile(sorted, at: 0.1))
            features[axis + 3 * axisCount] = Float(percentile(sorted, at: 0.9))
        }
        guard features.allSatisfy(\.isFinite) else { throw SurfaceEstimateError.invalidMotion }
        return features
    }

    private static func percentile(_ values: [Double], at fraction: Double) -> Double {
        let position = Double(values.count - 1) * fraction
        let lower = Int(position)
        let weight = position - Double(lower)
        let low = values[lower]
        let high = values[lower + 1]
        // NumPy's linear interpolation uses the nearer endpoint.
        return weight < 0.5 ? low + (high - low) * weight : high - (high - low) * (1 - weight)
    }
}

enum SurfaceEstimateUpdate: Equatable {
    case reset
    case result(SurfaceEstimate)
}

struct SurfaceEstimateWindow {
    private let model: SurfaceEstimateModel
    private let accelerometerScale: Double
    private let gyroscopeScale: Double
    private let validScales: Bool
    private var samples: [[Double]] = []
    private var previousTick: UInt16?
    private var previousArrival: Int?
    private var previousPrompt: String?

    init(model: SurfaceEstimateModel, accelerometerScale: Double, gyroscopeScale: Double) {
        self.model = model
        self.accelerometerScale = accelerometerScale
        self.gyroscopeScale = gyroscopeScale
        validScales = accelerometerScale > 0 && accelerometerScale <= 1_000 &&
            gyroscopeScale > 0 && gyroscopeScale <= 1_000
        samples.reserveCapacity(SurfaceEstimateModel.samplesPerWindow)
    }

    mutating func reset() {
        samples.removeAll(keepingCapacity: true)
        previousTick = nil
        previousArrival = nil
        previousPrompt = nil
    }

    mutating func feed(_ data: Data, at elapsedMS: Int, prompt: String) -> SurfaceEstimateUpdate? {
        guard validScales, data.count == 20, elapsedMS >= (previousArrival ?? 0),
              SurfaceEstimateModel.zones.contains(prompt) else {
            reset()
            return .reset
        }
        let (tick, axes) = decode(data)
        let interrupted = previousTick.map { tick != $0 &+ 1 } == true ||
            previousArrival.map { elapsedMS - $0 > 250 } == true ||
            previousPrompt.map { prompt != $0 } == true
        if interrupted { reset() }
        previousTick = tick
        previousArrival = elapsedMS
        previousPrompt = prompt
        samples.append(axes)
        if samples.count == SurfaceEstimateModel.samplesPerWindow {
            guard let result = try? model.estimate(samples) else {
                reset()
                return .reset
            }
            samples.removeAll(keepingCapacity: true)
            return .result(result)
        }
        return interrupted ? .reset : nil
    }

    private func decode(_ data: Data) -> (UInt16, [Double]) {
        data.withUnsafeBytes { raw in
            let bytes = raw.bindMemory(to: UInt8.self)
            func word(at offset: Int) -> UInt16 {
                UInt16(bytes[offset]) | (UInt16(bytes[offset + 1]) << 8)
            }
            let axes = (0..<6).map { axis in
                let count = Int16(bitPattern: word(at: (axis + 1) * 2))
                return Double(count) * (axis < 3 ? accelerometerScale : gyroscopeScale)
            }
            return (word(at: 0), axes)
        }
    }
}

private enum SurfaceEstimateError: LocalizedError {
    case tooLarge, invalidModel, invalidMotion

    var errorDescription: String? {
        switch self {
        case .tooLarge: return "The surface model exceeds 8 MiB."
        case .invalidModel: return "Choose a valid Hum Local surface model for Hum Electric HE1."
        case .invalidMotion: return "Surface estimation requires 50 finite six-axis motion samples."
        }
    }
}
