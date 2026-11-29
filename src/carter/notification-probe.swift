// A silent application probe: reads its OWN notification authorization only.
// Never asks permission or posts a notification.
import AppKit
import UserNotifications
import Foundation

_ = NSApplication.shared
let args = CommandLine.arguments
guard args.count == 3, args[1] == "--output" else { exit(2) }
let destination = URL(fileURLWithPath: args[2])
UNUserNotificationCenter.current().getNotificationSettings { settings in
    let result: [String: Any] = [
        "authorization": settings.authorizationStatus.rawValue,
        "alerts": settings.alertSetting.rawValue,
        "sounds": settings.soundSetting.rawValue,
        "badges": settings.badgeSetting.rawValue,
        "denied": settings.authorizationStatus == .denied,
        "alerts_disabled": settings.alertSetting == .disabled,
        "sounds_disabled": settings.soundSetting == .disabled,
        "badges_disabled": settings.badgeSetting == .disabled
    ]
    do {
        let data = try JSONSerialization.data(withJSONObject: result, options: [.sortedKeys])
        try data.write(to: destination, options: .atomic)
        try FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: destination.path)
        exit(0)
    } catch { exit(1) }
}
RunLoop.main.run()
