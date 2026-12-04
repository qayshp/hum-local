import Foundation
import XCTest
@testable import HumCoach

final class SurfaceEstimateTests: XCTestCase {
    private let firstZone = "LoIncExt"
    private let secondZone = "UpIncExt"

    func testFeaturesUsePopulationDeviationAndLinearPercentiles() throws {
        let samples: [[Double]] = (0..<50).map { index in
            let value = Double(index)
            return [value, -value, 2, 2 * value, 3, 4]
        }
        let result = try SurfaceEstimateModel.features(for: samples)
        let deviation = Float(sqrt(208.25))
        let expected: [Float] = [24.5, -24.5, 2, 49, 3, 4,
                                 deviation, deviation, 0, 2 * deviation, 0, 0,
                                 4.9, -44.1, 2, 9.8, 3, 4,
                                 44.1, -4.9, 2, 88.2, 3, 4]
        XCTAssertEqual(result.count, expected.count)
        for (actual, target) in zip(result, expected) {
            XCTAssertEqual(actual, target, accuracy: 0.00001)
        }
        XCTAssertThrowsError(try SurfaceEstimateModel.features(for: Array(samples.dropLast())))
    }

    func testForestRoundsFeaturesToFloat32AndAveragesLeafVotes() throws {
        let spacing = Double(Float(1).nextUp) - 1
        let firstTree = [branch(threshold: 1 + spacing * 0.25), leaf([0.8, 0.2]), leaf([0, 1])]
        let stump = [leaf([0.4, 0.6])]
        let model = try load(trees: [firstTree, stump], share: 0.55, margin: 0.15)
        let left = try model.estimate(constantWindow(firstAxis: 1 + spacing * 0.4))
        XCTAssertEqual(left.zone, firstZone)
        XCTAssertEqual(left.voteShare, 0.6, accuracy: 1e-12)
        XCTAssertEqual(left.voteMargin, 0.2, accuracy: 1e-12)
        XCTAssertEqual(left.votes[1], 0.4, accuracy: 1e-12)
        let right = try model.estimate(constantWindow(firstAxis: 1 + spacing * 0.75))
        XCTAssertEqual(right.zone, secondZone)
        XCTAssertEqual(right.voteShare, 0.8, accuracy: 1e-12)
        XCTAssertEqual(right.voteMargin, 0.6, accuracy: 1e-12)
    }

    func testAbstainsOnTiesAndOnEachThreshold() throws {
        let tree = [branch(), leaf([0.5, 0.5]), leaf([0.6, 0.4])]
        let open = try load(trees: [tree], share: 0, margin: 0)
        let tie = try open.estimate(constantWindow(firstAxis: -1))
        XCTAssertNil(tie.zone)
        XCTAssertEqual(tie.votes, [0.5, 0.5])
        XCTAssertEqual(tie.voteMargin, 0)
        XCTAssertEqual(try open.estimate(constantWindow(firstAxis: 1)).zone, firstZone)
        let stricterShare = try load(trees: [tree], share: 0.65, margin: 0)
        let stricterMargin = try load(trees: [tree], share: 0, margin: 0.25)
        XCTAssertNil(try stricterShare.estimate(constantWindow(firstAxis: 1)).zone)
        XCTAssertNil(try stricterMargin.estimate(constantWindow(firstAxis: 1)).zone)
    }

    func testRejectsInvalidGraphAndLeafShapesBeforeInference() throws {
        let left = leaf([1, 0])
        let right = leaf([0, 1])
        let valid = [branch(), left, right]
        let invalidTrees = [
            [branch(left: 0), left, right],                   // Cycle through the root.
            [branch(left: 2), left, right],                   // The same node has two parents.
            [branch(), left, right, branch(left: 3)],         // Unreachable node.
            [branch(feature: 24), left, right],
            [branch(right: 10), left, right],
            [branch(), leaf([0.1, 0.2]), right],              // Shares do not sum to one.
            [branch(), leaf([1.1, -0.1]), right],
            [branch(), leaf([1, 0, 0]), right],
            [branch(), ["votes": [1, 0], "feature": 0], right],
        ]
        for tree in invalidTrees { XCTAssertThrowsError(try load(trees: [tree])) }
        XCTAssertThrowsError(try load(trees: [valid, []]))
        XCTAssertThrowsError(try load(trees: [valid], share: 1.1))
        XCTAssertThrowsError(try load(trees: [valid], classes: [secondZone, firstZone]))
        XCTAssertThrowsError(try load(trees: [valid], classes: [firstZone, firstZone]))
        XCTAssertThrowsError(try load(trees: [valid], classes: [firstZone, "invented"]))
        XCTAssertThrowsError(try load(trees: [valid], hand: "unknown"))
        XCTAssertThrowsError(try load(trees: Array(repeating: valid, count: 129)))
        XCTAssertThrowsError(try SurfaceEstimateModel.decode(Data(repeating: 0, count: 8 * 1024 * 1024 + 1)))
    }

    func testContinuousWindowKeepsTickWrapAndDecodesSignedAxesWithScale() throws {
        let model = try load(trees: [[branch(feature: 3, threshold: -4), leaf([1, 0]), leaf([0, 1])]])
        var window = SurfaceEstimateWindow(model: model, accelerometerScale: 0.25, gyroscopeScale: 0.5)
        for index in 0..<49 {
            let tick = UInt16(65_523) &+ UInt16(index)
            // A repeated host time is normal when callbacks arrive together.
            XCTAssertNil(window.feed(packet(tick), at: index / 2 * 40, prompt: firstZone))
        }
        let update = window.feed(packet(UInt16(65_523) &+ 49), at: 980, prompt: firstZone)
        XCTAssertEqual(update, .result(SurfaceEstimate(zone: firstZone, voteShare: 1, voteMargin: 1, votes: [1, 0])))
        XCTAssertNil(window.feed(packet(UInt16(65_523) &+ 50), at: 1000, prompt: firstZone))
    }

    func testIncompleteWindowsResetOnTransportPromptOrExplicitInterruption() throws {
        let model = try load(trees: [[branch(), leaf([1, 0]), leaf([0, 1])]])
        var window = SurfaceEstimateWindow(model: model, accelerometerScale: 1, gyroscopeScale: 1)
        XCTAssertNil(window.feed(packet(10), at: 20, prompt: firstZone))
        XCTAssertEqual(window.feed(packet(12), at: 40, prompt: firstZone), .reset)
        XCTAssertNil(window.feed(packet(13), at: 290, prompt: firstZone))
        XCTAssertEqual(window.feed(packet(14), at: 541, prompt: firstZone), .reset)
        XCTAssertEqual(window.feed(packet(15), at: 561, prompt: secondZone), .reset)
        XCTAssertEqual(window.feed(Data([0x10]), at: 581, prompt: secondZone), .reset)
        XCTAssertNil(window.feed(packet(16), at: 601, prompt: secondZone))
        XCTAssertEqual(window.feed(packet(17), at: 600, prompt: secondZone), .reset)

        for index in 0..<49 {
            XCTAssertNil(window.feed(packet(UInt16(18 + index)), at: 620 + index * 20, prompt: secondZone))
        }
        window.reset()
        XCTAssertNil(window.feed(packet(67), at: 1600, prompt: secondZone))
        for index in 1..<49 {
            XCTAssertNil(window.feed(packet(UInt16(67 + index)), at: 1600 + index * 20, prompt: secondZone))
        }
        XCTAssertEqual(window.feed(packet(116), at: 2580, prompt: secondZone),
                       .result(SurfaceEstimate(zone: firstZone, voteShare: 1, voteMargin: 1, votes: [1, 0])))
    }

    private func load(trees: [[[String: Any]]], share: Double = 0.65, margin: Double = 0.15,
                      classes: [String]? = nil, hand: String = "left") throws -> SurfaceEstimateModel {
        let data = try JSONSerialization.data(withJSONObject: [
            "format": "hum-local-iphone-zone-model", "version": 1, "brush_model": "HE1", "hand": hand,
            "classes": classes ?? [firstZone, secondZone], "min_vote_share": share, "min_vote_margin": margin,
            "trees": trees,
        ])
        return try SurfaceEstimateModel.decode(data)
    }

    private func branch(feature: Int = 0, threshold: Double = 0, left: Int = 1, right: Int = 2) -> [String: Any] {
        ["feature": feature, "threshold": threshold, "left": left, "right": right]
    }

    private func leaf(_ votes: [Double]) -> [String: Any] { ["votes": votes] }

    private func constantWindow(firstAxis: Double) -> [[Double]] {
        Array(repeating: [firstAxis, 0, 0, 0, 0, 0], count: 50)
    }

    private func packet(_ tick: UInt16) -> Data {
        let axes: [Int16] = [-20, 2, -3, -10, 20, -30, 0, 0, 0]
        return Data(([tick] + axes.map(UInt16.init(bitPattern:))).flatMap {
            [UInt8(truncatingIfNeeded: $0), UInt8(truncatingIfNeeded: $0 >> 8)]
        })
    }
}
