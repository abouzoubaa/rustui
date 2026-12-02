// Query only the child launched by this probe. An AccessKit test tree cannot
// detect a native window returning itself instead of its focused input.
import AppKit
import ApplicationServices
import Foundation

func attribute(_ element: AXUIElement, _ name: CFString) -> CFTypeRef? {
    var value: CFTypeRef?
    guard AXUIElementCopyAttributeValue(element, name, &value) == .success else { return nil }
    return value
}

func descriptionOf(_ element: AXUIElement) -> String {
    let fields = [kAXRoleAttribute, kAXTitleAttribute, kAXDescriptionAttribute] as [String]
    return fields.map { attribute(element, $0 as CFString) as? String ?? "" }.joined(separator: " | ")
}

func check(_ executable: String, kind: String) throws {
    let child = Process()
    child.executableURL = URL(fileURLWithPath: executable)
    child.arguments = [kind]
    try child.run()
    defer {
        if child.isRunning { child.terminate() }
        child.waitUntilExit()
    }
    let app = AXUIElementCreateApplication(child.processIdentifier)
    let deadline = ProcessInfo.processInfo.systemUptime + 10
    var last = "no focused element"
    while child.isRunning && ProcessInfo.processInfo.systemUptime < deadline {
        if let raw = attribute(app, kAXFocusedUIElementAttribute as CFString),
           CFGetTypeID(raw) == AXUIElementGetTypeID() {
            let field = raw as! AXUIElement
            last = descriptionOf(field)
            let role = attribute(field, kAXRoleAttribute as CFString) as? String
            let names = [kAXTitleAttribute, kAXDescriptionAttribute].compactMap {
                attribute(field, $0 as CFString) as? String
            }
            if [kAXTextFieldRole, kAXTextAreaRole].contains(role ?? ""),
               names.contains("RustUI release focus") {
                print("\(kind): \(last)")
                return
            }
        }
        Thread.sleep(forTimeInterval: 0.1)
    }
    throw NSError(domain: "RustUIRelease", code: 1, userInfo: [
        NSLocalizedDescriptionKey: "\(kind): expected the named focused text input; observed \(last)"
    ])
}

do {
    guard AXIsProcessTrusted(), CommandLine.arguments.count == 2 else {
        throw NSError(domain: "RustUIRelease", code: 2, userInfo: [
            NSLocalizedDescriptionKey: "A trusted accessibility observer and the proof executable are required"
        ])
    }
    var failures = [String]()
    for kind in ["window", "panel"] {
        do { try check(CommandLine.arguments[1], kind: kind) }
        catch { failures.append(error.localizedDescription) }
    }
    if !failures.isEmpty {
        throw NSError(domain: "RustUIRelease", code: 1, userInfo: [
            NSLocalizedDescriptionKey: failures.joined(separator: "\n")
        ])
    }
} catch {
    FileHandle.standardError.write(Data("\(error.localizedDescription)\n".utf8))
    exit(1)
}
