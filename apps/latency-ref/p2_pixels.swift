import AppKit
import CoreMedia
import CoreVideo
import ScreenCaptureKit

// Observe a small patch of the actual WindowServer image in a separate process.
final class PixelObserver: NSObject, SCStreamOutput {
  let queue = DispatchQueue(label: "p2.visible-transitions")
  let minimal: Bool
  let x: Int
  let y: Int
  var previous = [UInt32]()
  var lastQuad: Bool?
  var complete = [UInt64]()
  var observations = [(UInt64, Int, Int, Int)]()
  var invalid = 0

  init(minimal: Bool, x: Int, y: Int) {
    self.minimal = minimal
    self.x = x
    self.y = y
  }

  func stream(
    _ stream: SCStream, didOutputSampleBuffer buffer: CMSampleBuffer, of type: SCStreamOutputType
  ) {
    guard type == .screen,
      let rows = CMSampleBufferGetSampleAttachmentsArray(buffer, createIfNecessary: false)
        as? [[SCStreamFrameInfo: Any]],
      let row = rows.first, let status = row[.status] as? Int,
      status == SCFrameStatus.complete.rawValue,
      let display = row[.displayTime] as? UInt64, display > 0, let image = buffer.imageBuffer
    else { return }
    CVPixelBufferLockBaseAddress(image, .readOnly)
    defer { CVPixelBufferUnlockBaseAddress(image, .readOnly) }
    guard CVPixelBufferGetWidth(image) == 2400, CVPixelBufferGetHeight(image) == 1600,
      let ptr = CVPixelBufferGetBaseAddress(image)?.assumingMemoryBound(to: UInt32.self)
    else {
      invalid += 1
      return
    }
    complete.append(display)
    let stride = CVPixelBufferGetBytesPerRow(image) / 4
    let left = max(0, x - 24)
    let right = min(2400, x + 24)
    let top = max(0, y - 100)
    let bottom = min(1600, y + 140)
    var pixels = [UInt32]()
    for py in top..<bottom {
      pixels.append(
        contentsOf: UnsafeBufferPointer(
          start: ptr.advanced(by: py * stride + left), count: right - left))
    }
    if minimal {
      let red = pixels.filter { $0 & 0x00ff_ffff == 0x00ff_0000 }.count
      guard red == 0 || red == 160 else {
        invalid += 1
        return
      }
      let visible = red != 0
      if visible != lastQuad {
        observations.append((display, visible ? 1 : 0, red == 0 ? 0 : 4, red == 0 ? 0 : 40))
        lastQuad = visible
      }
    } else if previous.count == pixels.count {
      var loX = right
      var hiX = -1
      var loY = bottom
      var hiY = -1
      for i in pixels.indices where pixels[i] != previous[i] {
        let px = left + i % (right - left)
        let py = top + i / (right - left)
        loX = min(loX, px)
        hiX = max(hiX, px)
        loY = min(loY, py)
        hiY = max(hiY, py)
      }
      if hiX >= loX { observations.append((display, -1, hiX - loX + 1, hiY - loY + 1)) }
    }
    previous = pixels
  }
}

@main struct P2Pixels {
  static func waitFor(_ timeout: Double, _ predicate: () -> Bool) async throws {
    let deadline = Date().addingTimeInterval(timeout)
    while !predicate() {
      guard Date() < deadline else { throw NSError(domain: "P2ObserverTimeout", code: 1) }
      try await Task.sleep(nanoseconds: 25_000_000)
    }
  }

  @MainActor static func main() async throws {
    NSApplication.shared.setActivationPolicy(.prohibited)
    let root = URL(fileURLWithPath: CommandLine.arguments[1])
    let file = root.appendingPathComponent("region")
    try await waitFor(40) { FileManager.default.fileExists(atPath: file.path) }
    let f = try String(contentsOf: file, encoding: .utf8).split(separator: " ")
    guard f.count == 4, let pid = Int32(f[0]), let x = Double(f[1]), let y = Double(f[2]),
      Double(f[3]) == 2,
      CGPreflightScreenCaptureAccess()
    else { throw NSError(domain: "P2WindowOrPermission", code: 1) }
    let content = try await SCShareableContent.excludingDesktopWindows(
      false, onScreenWindowsOnly: true)
    let matches = content.windows.filter {
      $0.owningApplication?.processID == pid && $0.windowLayer == 0 && $0.frame.width >= 1100
    }
    guard matches.count == 1 else {
      throw NSError(domain: "P2AmbiguousWindow", code: matches.count)
    }
    let observer = PixelObserver(
      minimal: CommandLine.arguments[2] == "minimal", x: Int(x), y: Int(y))
    let config = SCStreamConfiguration()
    config.width = 2400
    config.height = 1600
    config.showsCursor = false
    config.queueDepth = 3
    config.ignoreShadowsSingleWindow = true
    config.colorSpaceName = CGColorSpace.sRGB
    config.pixelFormat = kCVPixelFormatType_32BGRA
    config.minimumFrameInterval = CMTime(value: 1, timescale: 120)
    let stream = SCStream(
      filter: SCContentFilter(desktopIndependentWindow: matches[0]), configuration: config,
      delegate: nil)
    try stream.addStreamOutput(observer, type: .screen, sampleHandlerQueue: observer.queue)
    try await stream.startCapture()
    try Data().write(to: root.appendingPathComponent("ready"))
    try await waitFor(100) {
      FileManager.default.fileExists(atPath: root.appendingPathComponent("stop").path)
    }
    try? await stream.stopCapture()
    observer.queue.sync {
      for tick in observer.complete { print("SCK_FRAME \(tick)") }
      for (tick, state, width, height) in observer.observations {
        print("PIXEL \(tick) \(state) \(width) \(height)")
      }
      print("OBSERVER \(pid) \(observer.invalid)")
    }
  }
}
