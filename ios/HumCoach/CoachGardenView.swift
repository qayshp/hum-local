import SwiftUI

struct CoachGardenView: View {
    let timer: CoachTimer

    var body: some View {
        LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible())], spacing: 10) {
            ForEach([MouthArea.upperLeft, .upperRight, .lowerLeft, .lowerRight]) { area in
                GardenPot(area: area, progress: timer.progress(for: area),
                          current: timer.area == area && timer.phase == .running,
                          paused: timer.area == area && timer.phase == .paused)
            }
        }
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("garden-grid")
    }
}

private struct GardenPot: View {
    let area: MouthArea
    let progress: Double
    let current: Bool
    let paused: Bool
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Environment(\.colorScheme) private var scheme

    private var petals: (color: Color, count: Int) {
        switch area {
        case .upperRight: return (Color(red: 0.93, green: 0.63, blue: 0.12), 9)
        case .upperLeft: return (Color(red: 0.88, green: 0.39, blue: 0.56), 5)
        case .lowerLeft: return (Color(red: 0.63, green: 0.46, blue: 0.82), 6)
        case .lowerRight: return (Color(red: 0.32, green: 0.64, blue: 0.82), 7)
        }
    }

    private var stage: (name: String, growth: Double) {
        switch progress {
        case 0: return ("Seed", 0)
        case ..<0.25: return ("Sprouting", 0.15)
        case ..<0.5: return ("Growing leaves", 0.38)
        case ..<0.7: return ("In bud", 0.6)
        case ..<1: return ("Opening", 0.83)
        default: return ("In bloom", 1)
        }
    }

    private var spokenValue: String {
        let prefix = current ? "Current area, " : (paused ? "Paused here, " : "")
        let total = Int(CoachTimer.areaSeconds)
        let seconds = Int(progress * CoachTimer.areaSeconds) / 5 * 5
        return "\(prefix)\(stage.name), \(seconds) of \(total) seconds"
    }

    var body: some View {
        let shape = RoundedRectangle(cornerRadius: 18)
        VStack(spacing: 4) {
            ZStack(alignment: .topTrailing) {
                // The art changes only with motor time. Reduced Motion uses still growth stages.
                GardenPlant(growth: reduceMotion ? stage.growth : floor(progress * 50) / 50,
                            petal: petals.color, count: petals.count, dark: scheme == .dark)
                    .frame(height: 77)
                if current || paused || progress >= 1 {
                    Image(systemName: current ? "arrowtriangle.down.circle.fill" :
                            (paused ? "pause.circle.fill" : "checkmark.circle"))
                        .font(.footnote.bold())
                        .foregroundStyle(.primary)
                }
            }
            Text(area.label)
                .font(.subheadline.weight(current || paused ? .bold : .medium))
                .multilineTextAlignment(.center)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(8)
        .frame(maxWidth: .infinity)
        .background {
            shape.fill(.background)
            shape.fill(LinearGradient(colors: [petals.color.opacity(0.18), petals.color.opacity(0.04)],
                                      startPoint: .top, endPoint: .bottom))
        }
        .overlay {
            shape.strokeBorder(current || paused ? Color.primary : .secondary.opacity(0.25),
                               lineWidth: current || paused ? 2.5 : 1)
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(Text(area.label))
        .accessibilityValue(Text(spokenValue))
        .accessibilityAddTraits(.isStaticText)
        .accessibilityIdentifier("garden-cell-\(area.rawValue)")
    }
}

private struct GardenPlant: View {
    let growth: Double
    let petal: Color
    let count: Int
    let dark: Bool

    var body: some View {
        Canvas { context, size in
            // Draw in a common coordinate system so the four pots share a baseline.
            let scale = min(size.width / 104, size.height / 84)
            var pen = context
            pen.translateBy(x: (size.width - 104 * scale) / 2, y: size.height - 84 * scale)
            pen.scaleBy(x: scale, y: scale)
            let green = dark ? Color(red: 0.54, green: 0.78, blue: 0.54) : Color(red: 0.14, green: 0.43, blue: 0.29)
            let clay = Color(red: 0.79, green: 0.40, blue: 0.27)
            let rim = Color(red: 0.91, green: 0.57, blue: 0.40)
            let soil = Color(red: 0.32, green: 0.21, blue: 0.16)
            pen.fill(Path(ellipseIn: CGRect(x: 27, y: 77, width: 50, height: 5)), with: .color(.primary.opacity(0.12)))

            var pot = Path()
            pot.move(to: CGPoint(x: 36, y: 60))
            pot.addLine(to: CGPoint(x: 40, y: 75))
            pot.addQuadCurve(to: CGPoint(x: 44, y: 79), control: CGPoint(x: 41, y: 79))
            pot.addLine(to: CGPoint(x: 60, y: 79))
            pot.addQuadCurve(to: CGPoint(x: 64, y: 75), control: CGPoint(x: 63, y: 79))
            pot.addLine(to: CGPoint(x: 68, y: 60))
            pot.closeSubpath()
            pen.fill(pot, with: .color(clay))
            pen.fill(Path(roundedRect: CGRect(x: 41, y: 68, width: 22, height: 2), cornerRadius: 1),
                     with: .color(.white.opacity(0.46)))
            pen.fill(Path(roundedRect: CGRect(x: 33, y: 56, width: 38, height: 8), cornerRadius: 3), with: .color(rim))
            pen.fill(Path(ellipseIn: CGRect(x: 35, y: 55.5, width: 34, height: 5)), with: .color(soil))
            guard growth > 0 else {
                pen.fill(Path(ellipseIn: CGRect(x: 49, y: 55, width: 6, height: 3)), with: .color(rim))
                return
            }

            let height = 37 * min(1, growth / 0.68)
            let tip = CGPoint(x: 52 + 2 * min(1, growth / 0.68), y: 58 - height)
            var stem = Path()
            stem.move(to: CGPoint(x: 52, y: 58))
            stem.addQuadCurve(to: tip, control: CGPoint(x: 48, y: 58 - height * 0.62))
            pen.stroke(stem, with: .color(green), style: StrokeStyle(lineWidth: 2.5, lineCap: .round))
            for (direction, level) in [(-1.0, 0.33), (1.0, 0.56)] {
                let base = CGPoint(x: 51, y: 58 - height * level)
                let length = height * 0.45
                let point = CGPoint(x: base.x + direction * length, y: base.y - length * 0.72)
                var leaf = Path()
                leaf.move(to: base)
                leaf.addQuadCurve(to: point, control: CGPoint(x: base.x + direction * 2, y: point.y - length * 0.15))
                leaf.addQuadCurve(to: base, control: CGPoint(x: point.x, y: base.y))
                pen.fill(leaf, with: .color(green))
            }
            if growth >= 0.5 {
                let radius = 3 + 12 * (growth - 0.5) / 0.5
                var flower = pen
                flower.translateBy(x: tip.x, y: tip.y)
                let petalShape = Path(ellipseIn: CGRect(x: -radius * 0.32, y: -radius,
                                                        width: radius * 0.64, height: radius))
                for _ in 0..<count {
                    flower.fill(petalShape, with: .color(petal))
                    flower.rotate(by: .degrees(360 / Double(count)))
                }
                let center = radius * 0.31
                flower.fill(Path(ellipseIn: CGRect(x: -center, y: -center, width: center * 2, height: center * 2)),
                            with: .color(count == 9 ? soil : Color(red: 1, green: 0.88, blue: 0.49)))
            }
        }
        .accessibilityHidden(true)
    }
}
