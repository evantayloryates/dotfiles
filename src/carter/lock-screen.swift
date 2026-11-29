// Run once per Aqua login. No password, Accessibility grant or GUI scripting.
// login.framework is private: --check and runtime verification catch OS changes.
import Foundation
import CoreGraphics
import Darwin

func locked() -> Bool {
    let session = CGSessionCopyCurrentDictionary() as? [String: Any]
    return session?["CGSSessionScreenIsLocked"] as? Bool == true
}
let path = "/System/Library/PrivateFrameworks/login.framework/Versions/A/login"
guard let library = dlopen(path, RTLD_NOW),
      let symbol = dlsym(library, "SACLockScreenImmediate") else {
    fputs("Carter: macOS screen-lock API unavailable; check login protection.\n", stderr)
    exit(1)
}
if CommandLine.arguments.dropFirst() == ["--check"] {
    print("screen-lock API available")
    exit(0)
}
if CommandLine.arguments.dropFirst() == ["--status"] {
    print(locked() ? "locked" : "unlocked")
    exit(0)
}
guard CommandLine.arguments.count == 1 else { exit(2) }
let lock = unsafeBitCast(symbol, to: (@convention(c) () -> Int32).self)
guard lock() == 0 else { exit(1) }
for _ in 0..<50 {
    if locked() { exit(0) }
    Thread.sleep(forTimeInterval: 0.1)
}
fputs("Carter: screen-lock request not confirmed; will retry.\n", stderr)
exit(1)
