// Read exactly one new, shape-checked copy into a private pipe. Never read old content.
import AppKit
import Foundation
import Darwin
let args = CommandLine.arguments
guard args.count == 3, (3...12).contains(args[1].utf8.count), isatty(STDOUT_FILENO) == 0,
      let length = Int(args[2]), (16...4096).contains(length) else { exit(2) }
let board = NSPasteboard.general
let old = board.changeCount
let deadline = ProcessInfo.processInfo.systemUptime + 60
FileHandle.standardError.write(Data("armed\n".utf8))
while ProcessInfo.processInfo.systemUptime < deadline {
    Thread.sleep(forTimeInterval: 0.08)
    let current = board.changeCount
    if current == old { continue }
    guard let text = board.string(forType:.string),
          text.utf8.count == length, text.hasPrefix(args[1]),
          text.utf8.allSatisfy({ $0 >= 33 && $0 <= 126 }),
          board.changeCount == current else { exit(4) }
    board.clearContents()
    FileHandle.standardOutput.write(Data(text.utf8))
    exit(0)
}
exit(3)
