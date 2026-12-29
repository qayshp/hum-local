// Optional macOS transcription aid. Recognition does not update the check-up archive.
import AppKit
import Vision

func fail(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(1)
}

let example = "Practice session"
func demoImage() -> CGImage {
    let size = NSSize(width: 800, height: 200)
    guard let pixels = NSBitmapImageRep(
        bitmapDataPlanes: nil, pixelsWide: Int(size.width), pixelsHigh: Int(size.height),
        bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
        colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0
    ), let context = NSGraphicsContext(bitmapImageRep: pixels) else {
        fail("Could not create test image.")
    }
    NSGraphicsContext.saveGraphicsState()
    defer { NSGraphicsContext.restoreGraphicsState() }
    NSGraphicsContext.current = context
    NSColor.white.setFill()
    NSRect(origin: .zero, size: size).fill()
    (example as NSString).draw(at: NSPoint(x: 70, y: 65), withAttributes: [
        .font: NSFont.systemFont(ofSize: 72), .foregroundColor: NSColor.black
    ])
    guard let image = pixels.cgImage else { fail("Could not render test image.") }
    return image
}

let args = Array(CommandLine.arguments.dropFirst())
let handler: VNImageRequestHandler
if args == ["--demo"] {
    handler = VNImageRequestHandler(cgImage: demoImage())
} else if args.count == 2 && args[0] == "--image" {
    handler = VNImageRequestHandler(url: URL(fileURLWithPath: args[1]))
} else {
    fail("Usage: xcrun swift tools/checkup_text.swift --demo | --image PATH")
}

let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
do {
    try handler.perform([request])
} catch {
    fail("Could not recognize text. Check the local image and Vision availability.")
}
var lines = [String]()
for result in request.results ?? [] {
    guard let candidate = result.topCandidates(1).first else { continue }
    lines.append(candidate.string)
    print("\(result.boundingBox.midX)\t\(1 - result.boundingBox.midY)\t\(candidate.string)")
}
if lines.isEmpty { fail("No text recognized.") }
if args == ["--demo"] && !lines.contains(example) { fail("Unexpected demo transcription.") }
