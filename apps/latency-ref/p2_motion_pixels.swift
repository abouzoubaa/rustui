import AppKit
import CoreMedia
import CoreVideo
import Darwin
import ImageIO
import ScreenCaptureKit
import UniformTypeIdentifiers

// Validate the window image on arrival so any failure retains the original
// pixels and the WindowServer timestamp. Repeated positions are observations too.
final class MotionObserver: NSObject, SCStreamOutput {
  let directory: URL
  let ledger: Data
  let idle = ProcessInfo.processInfo.environment["RUSTUI_P2_SCENE"] == "idle"
  let scroll: Bool
  let queue = DispatchQueue(label: "p2.motion.pixels")
  var origin: (Int, Int)?
  var previous = 0
  var frames: [(UInt64, Int, Int, Int, String)] = []
  var statuses: [Int: Int] = [:]
  var measuredStatuses: [Int: Int] = [:]
  var ready = false
  var saved = 0
  let ci = CIContext()
  init(_ directory: URL, _ ledger: Data, _ scroll: Bool) {
    self.directory = directory
    self.ledger = ledger
    self.scroll = scroll
    frames.reserveCapacity(10000)
  }
  func card(_ ptr: UnsafePointer<UInt32>, _ stride: Int) -> (Int, Int)? {
    func blue(_ x: Int, _ y: Int) -> Bool {
      let v = ptr[y * stride + x]
      let r = Int((v >> 16) & 255)
      let g = Int((v >> 8) & 255)
      let b = Int(v & 255)
      return b - r > 80 && b - g > 40 && g - r > 35
    }
    for y in Swift.stride(from: 40, to: 1400, by: 16) {
      for x in Swift.stride(from: 40, to: 2340, by: 16) where blue(x, y) {
        // Sample well inside the solid fill, away from the card label.
        var left = min(x + 230, 2399)
        var top = min(y + 85, 1599)
        guard blue(left, top) else { continue }
        let column = left
        let row = top
        while left > 0 && blue(left - 1, row) { left -= 1 }
        while top > 0 && blue(column, top - 1) { top -= 1 }
        guard left + 399 < 2400, top + 239 < 1600, blue(left + 398, row), blue(column, top + 238)
        else { continue }
        return (left, top)
      }
    }
    return nil
  }
  func rowOffset(_ ptr: UnsafePointer<UInt32>, _ stride: Int) -> Int? {
    // A full row boundary at the fixed sampling column identifies both
    // the document row (colour) and the amount scrolled into that row.
    let x = 1700
    func decode(_ y: Int) -> Int? {
      let v = ptr[y * stride + x]
      var id = 0
      for (shift, bits) in [(16, 0), (8, 3), (0, 6)] {
        let c = Int((v >> shift) & 255)
        let n = Int((Double(c - 16) / 32).rounded())
        guard (0..<8).contains(n), abs(c - (16 + 32 * n)) <= 5 else { return nil }
        id |= n << bits
      }
      return id
    }
    for y in 205..<330 {
      if let r = decode(y), let p = decode(y - 1), r == (p + 1) % 512,
        decode(y + 46) == r, decode(y + 49) == (r + 1) % 512
      {
        return r * 48 - y
      }
    }
    return nil
  }
  func saveFailure(_ image: CVPixelBuffer, _ tick: UInt64) {
    let file = directory.appendingPathComponent("failure-\(tick).png")
    guard
      let cg = ci.createCGImage(
        CIImage(cvPixelBuffer: image), from: CGRect(x: 0, y: 0, width: 2400, height: 1600)),
      let writer = CGImageDestinationCreateWithURL(
        file as CFURL, UTType.png.identifier as CFString, 1, nil)
    else { fatalError("cannot save failing frame") }
    CGImageDestinationAddImage(writer, cg, nil)
    precondition(CGImageDestinationFinalize(writer))
    saved += 1
  }
  func stream(
    _ s: SCStream, didOutputSampleBuffer sample: CMSampleBuffer, of type: SCStreamOutputType
  ) {
    guard type == .screen,
      let info =
        (CMSampleBufferGetSampleAttachmentsArray(sample, createIfNecessary: false)
        as? [[SCStreamFrameInfo: Any]])?.first,
      let status = info[.status] as? Int
    else { return }
    statuses[status, default: 0] += 1
    guard let tick = info[.displayTime] as? UInt64 else { return }
    ledger.withUnsafeBytes { raw in
      let w = raw.bindMemory(to: UInt64.self)
      if w[4] > 0 && tick >= w[4] && tick < w[5] { measuredStatuses[status, default: 0] += 1 }
    }
    guard status == SCFrameStatus.complete.rawValue, let img = sample.imageBuffer else { return }
    precondition(CVPixelBufferGetWidth(img) == 2400 && CVPixelBufferGetHeight(img) == 1600)
    if idle {
      if !ready {
        ready = true
        try! Data().write(to: directory.appendingPathComponent("ready"))
      }
      return
    }
    CVPixelBufferLockBaseAddress(img, .readOnly)
    let ptr = CVPixelBufferGetBaseAddress(img)!.assumingMemoryBound(to: UInt32.self)
    let stride = CVPixelBufferGetBytesPerRow(img) / 4
    let pos = scroll ? rowOffset(ptr, stride).map { ($0, 0) } : card(ptr, stride)
    CVPixelBufferUnlockBaseAddress(img, .readOnly)
    ledger.withUnsafeBytes { raw in
      let w = raw.bindMemory(to: UInt64.self)
      if w[4] == 0 || tick < w[4] {
        if let pos {
          origin = pos
          if !ready {
            ready = true
            try! Data().write(to: directory.appendingPathComponent("ready"))
          }
        } else if !ready && saved == 0 {
          saveFailure(img, 0)
        }
        return
      }
      guard tick < w[5], let origin else { return }
      var index = -1
      var error = ""
      if let pos {
        let dx = pos.0 - origin.0
        let dy = pos.1 - origin.1
        if scroll {
          // Every native wheel post adds exactly one point. AppKit
          // may combine consecutive deltas into a single callback.
          if dx >= 0 && dx % 2 == 0 { index = dx / 2 }
          if index < 0 || index > Int(w[6])
            || (index > 0 && (w[12 + index * 5 + 1] == 0 || w[12 + index * 5 + 1] > tick))
          {
            error = "offset_without_input"
          }
        } else if dx >= 0 && dx % 6 == 0 {
          let step = dx / 6
          let lane4 = dy - 3 * step
          if lane4 >= 0 && lane4 % 4 == 0 && step <= 240 {
            let lane = lane4 / 4
            index = lane * 240 + (lane % 2 == 0 ? step : 240 - step)
          }
          if index < 0 || index > Int(w[6])
            || (index > 0 && (w[12 + index * 5 + 1] == 0 || w[12 + index * 5 + 1] > tick))
          {
            error = "position_without_input"
          }
        } else {
          error = "position_off_script"
        }
        if error.isEmpty && index < previous { error = "backward" }
      } else {
        error = scroll ? "missing_row" : "missing_card"
      }
      if !error.isEmpty { saveFailure(img, tick) }
      if index >= 0 { previous = max(previous, index) }
      frames.append((tick, index, pos?.0 ?? -1, pos?.1 ?? -1, error.isEmpty ? "ok" : error))
    }
  }
}

@main struct MotionPixels {
  @MainActor static func main() async throws {
    NSApplication.shared.setActivationPolicy(.prohibited)
    let dir = URL(fileURLWithPath: CommandLine.arguments[1])
    let file = dir.appendingPathComponent("inputs.bin")
    let limit = Date().addingTimeInterval(45)
    var ledger: Data?
    while ledger == nil && Date() < limit {
      let bytes = (12 + 5 * 9000) * 8
      let fd = open(file.path, O_RDONLY)
      if fd >= 0 {
        var statbuf = stat()
        if fstat(fd, &statbuf) == 0 && statbuf.st_size == bytes,
          let ptr = mmap(nil, bytes, PROT_READ, MAP_SHARED, fd, 0), ptr != MAP_FAILED
        {
          let data = Data(
            bytesNoCopy: ptr, count: bytes, deallocator: .custom { p, n in munmap(p, n) })
          if data.withUnsafeBytes({ $0.load(as: UInt64.self) }) == 0x503232 { ledger = data }
        }
        close(fd)
      }
      if ledger == nil { try await Task.sleep(nanoseconds: 25_000_000) }
    }
    guard let ledger else { fatalError("input ledger unavailable") }
    let header = ledger.withUnsafeBytes { Array($0.bindMemory(to: UInt64.self).prefix(12)) }
    let content = try await SCShareableContent.excludingDesktopWindows(
      false, onScreenWindowsOnly: true)
    guard
      let win = content.windows.first(where: {
        $0.windowID == UInt32(header[8]) && $0.owningApplication?.processID == Int32(header[1])
      })
    else { fatalError("target window unavailable") }
    precondition(header[11] == 2 && win.frame.width == 1200 && win.frame.height >= 800)
    let o = MotionObserver(dir, ledger, header[9] == 1)
    let c = SCStreamConfiguration()
    c.width = 2400
    c.height = 1600
    c.sourceRect = CGRect(x: 0, y: win.frame.height - 800, width: 1200, height: 800)
    c.queueDepth = 6
    c.showsCursor = false
    c.ignoreShadowsSingleWindow = true
    c.colorSpaceName = CGColorSpace.sRGB
    c.pixelFormat = kCVPixelFormatType_32BGRA
    c.minimumFrameInterval = CMTime(value: 1, timescale: 120)
    let stream = SCStream(
      filter: SCContentFilter(desktopIndependentWindow: win), configuration: c, delegate: nil)
    try stream.addStreamOutput(o, type: .screen, sampleHandlerQueue: o.queue)
    try await stream.startCapture()
    let end = Date().addingTimeInterval(90)
    while Date() < end
      && !FileManager.default.fileExists(atPath: dir.appendingPathComponent("stop").path)
    {
      try await Task.sleep(nanoseconds: 50_000_000)
    }
    try? await stream.stopCapture()
    o.queue.sync {
      for f in o.frames { print(f.0, f.1, f.2, f.3, f.4) }
      for (status, count) in o.measuredStatuses.sorted(by: { $0.key < $1.key }) {
        print("STATUS", status, count)
      }
      print(
        "SCK", o.frames.count, o.saved, "origin", String(describing: o.origin), "statuses",
        o.statuses)
    }
  }
}
