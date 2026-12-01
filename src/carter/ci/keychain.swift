import Foundation
import Security
import Darwin

// Stable, signed caller identity; private key import is stdin-only. Runtime
// signing explicitly disallows UI and never exports the private key.
// Every Security operation must fail instead of opening a runtime prompt.
SecKeychainSetUserInteractionAllowed(false)
let tagPrefix = "live.yates.carter.ci."
var testDirectory: URL?
var testStorage: SecKeychain?
func cleanupTest() -> Bool {
    var clean = true
    if let storage = testStorage { clean = SecKeychainDelete(storage) == errSecSuccess; testStorage = nil }
    if let directory = testDirectory {
        do { try FileManager.default.removeItem(at:directory) } catch { clean = false }
        testDirectory = nil
    }
    return clean
}
func systemKeychain() -> SecKeychain {
    var value: SecKeychain?
    let status = SecKeychainOpen("/Library/Keychains/System.keychain", &value)
    guard status == errSecSuccess, let keychain = value else { fail("system_keychain_unavailable", status) }
    return keychain
}
func fail(_ code: String, _ status: OSStatus = -1) -> Never {
    _ = cleanupTest()
    let diagnostic = Data("\(code):\(status)\n".utf8)
    FileHandle.standardError.write(diagnostic)
    if CommandLine.arguments.dropFirst().first == "test-create" { FileHandle.standardOutput.write(diagnostic) }
    exit(1)
}
func query(_ tag: String) -> [String: Any] {
    return [kSecClass as String: kSecClassKey, kSecAttrKeyType as String: kSecAttrKeyTypeRSA,
            kSecAttrKeyClass as String: kSecAttrKeyClassPrivate,
            kSecAttrLabel as String: tag,
            kSecMatchSearchList as String: [systemKeychain()],
            kSecUseAuthenticationUI as String: kSecUseAuthenticationUIFail]
}
func load(_ tag: String) -> SecKey {
    var attributes = query(tag)
    attributes[kSecReturnRef as String] = true
    var value: CFTypeRef?
    let status = SecItemCopyMatching(attributes as CFDictionary, &value)
    guard status == errSecSuccess, let key = value else { fail("key_unavailable", status) }
    return (key as! SecKey)
}
func signature(_ key: SecKey, _ message: Data) -> Data {
    var error: Unmanaged<CFError>?
    guard let data = SecKeyCreateSignature(key, .rsaSignatureMessagePKCS1v15SHA256,
                                           message as CFData, &error) else { fail("sign_failed") }
    return data as Data
}
// SecKeyCreateWithData returns a key unsuitable for file-based SecItemAdd on
// current macOS. Use the file-keychain importer with explicit ACL/usage instead.
func importStored(_ input: Data, _ keychain: SecKeychain, _ tag: String) -> SecKey {
    var existing = query(tag)
    existing[kSecMatchSearchList as String] = [keychain]
    let check = SecItemCopyMatching(existing as CFDictionary, nil)
    guard check == errSecItemNotFound else { fail("existing_key_preserved", check) }
    var access: SecAccess?
    guard SecAccessCreate("Carter GitHub CI signing key" as CFString, nil, &access) == errSecSuccess,
          let acl = access else { fail("access_failed") }
    let usages = [kSecAttrCanSign] as CFArray
    // Omit extractable: the persisted private key cannot be exported, even wrapped.
    let attributes = [kSecAttrIsPermanent, kSecAttrIsSensitive] as CFArray
    var parameters = SecItemImportExportKeyParameters()
    parameters.version = UInt32(SEC_KEY_IMPORT_EXPORT_PARAMS_VERSION)
    parameters.flags = SecKeyImportExportFlags(rawValue: 1) // import only one
    parameters.accessRef = Unmanaged.passUnretained(acl)
    parameters.keyUsage = Unmanaged.passUnretained(usages)
    parameters.keyAttributes = Unmanaged.passUnretained(attributes)
    var format = SecExternalFormat.formatUnknown
    var kind = SecExternalItemType.itemTypePrivateKey
    var items: CFArray?
    let status = SecItemImport(input as CFData, "pem" as CFString, &format, &kind, [],
                               &parameters, keychain, &items)
    guard status == errSecSuccess else { fail("import_failed", status) }
    guard let values = items as? [SecKey], values.count == 1 else { fail("import_inventory_invalid") }
    let key = values[0]
    let match: [String: Any] = [kSecClass as String:kSecClassKey, kSecValueRef as String:key,
                               kSecMatchSearchList as String:[keychain]]
    let fields: [String: Any] = [kSecAttrLabel as String:tag]
    let updated = SecItemUpdate(match as CFDictionary, fields as CFDictionary)
    if updated != errSecSuccess {
        // Only the newly imported item, never a pre-existing or unrelated key.
        _ = SecItemDelete(match as CFDictionary)
        fail("import_tag_failed", updated)
    }
    return key
}
func selfTest(_ tag: String) {
    guard tag.hasPrefix(tagPrefix + "test.") else { fail("test_tag_required") }
    let directory = FileManager.default.temporaryDirectory.appendingPathComponent("carter-keychain-" + UUID().uuidString)
    try! FileManager.default.createDirectory(at:directory, withIntermediateDirectories:false,
                                             attributes:[.posixPermissions:0o700])
    testDirectory = directory
    let password = Array(UUID().uuidString.utf8)
    var keychain: SecKeychain?
    let path = directory.appendingPathComponent("test.keychain").path
    let status = password.withUnsafeBytes { bytes in
        SecKeychainCreate(path, UInt32(password.count), bytes.baseAddress, false, nil, &keychain)
    }
    guard status == errSecSuccess, let storage = keychain else { fail("test_keychain_failed", status) }
    testStorage = storage
    var error: Unmanaged<CFError>?
    guard let generated = SecKeyCreateRandomKey([kSecAttrKeyType as String:kSecAttrKeyTypeRSA,
        kSecAttrKeySizeInBits as String:2048] as CFDictionary, &error),
        let data = SecKeyCopyExternalRepresentation(generated, &error) else { fail("test_generate_failed") }
    // Only a freshly generated test key is exported to RAM, never a stored key.
    let key = importStored(data as Data, storage, tag)
    let message = Data("carter-import-test".utf8)
    let proof = signature(key,message)
    guard let pub = SecKeyCopyPublicKey(key), SecKeyVerifySignature(pub,.rsaSignatureMessagePKCS1v15SHA256,
        message as CFData,proof as CFData,nil) else { fail("test_signature_failed") }
    var match = query(tag)
    match[kSecMatchSearchList as String] = [storage]
    match[kSecReturnRef as String] = true
    var found: CFTypeRef?
    let copied = SecItemCopyMatching(match as CFDictionary,&found)
    guard copied == errSecSuccess, let resolved = found else { fail("test_label_lookup_failed",copied) }
    _ = signature(resolved as! SecKey, message)
    let attrs = SecKeyCopyAttributes(key)! as NSDictionary
    guard (attrs[kSecAttrIsExtractable] as? Bool) == false else { fail("test_export_policy_failed") }
    guard cleanupTest() else { fail("test_cleanup_failed") }
    print("{\"passed\":true,\"imported_key_signs\":true,\"label_lookup\":true,\"nonextractable\":true,\"temporary_keychain_removed_on_exit\":true}")
}
func base64url(_ data: Data) -> String {
    return data.base64EncodedString().replacingOccurrences(of: "+", with: "-")
        .replacingOccurrences(of: "/", with: "_").replacingOccurrences(of: "=", with: "")
}
let args = CommandLine.arguments
guard args.count >= 3, ["import", "import-socket", "jwt", "probe", "test-create", "test-delete", "status", "self-test"].contains(args[1]),
      args[2].hasPrefix(tagPrefix), args[2].range(of: "^[a-zA-Z0-9.-]+$", options: .regularExpression) != nil else {
    fail("usage")
}
let action = args[1], tag = args[2]
if action == "self-test" {
    selfTest(tag)
} else if action == "status" {
    var keychain: SecKeychain?
    let copied = SecKeychainCopyDefault(&keychain)
    var state = SecKeychainStatus()
    let checked = keychain == nil ? copied : SecKeychainGetStatus(keychain!, &state)
    var machineState = SecKeychainStatus()
    let machineStatus = SecKeychainGetStatus(systemKeychain(), &machineState)
    print("login:\(checked):\(state);system:\(machineStatus):\(machineState)")
} else if action == "import" || action == "import-socket" || action == "test-create" {
    guard geteuid() == 0 else { fail("administrator_enrollment_required") }
    var key: SecKey
    var error: Unmanaged<CFError>?
    if action == "test-create" {
        guard tag.hasPrefix(tagPrefix + "test.") else { fail("test_tag_required") }
        guard let generated = SecKeyCreateRandomKey([kSecAttrKeyType as String: kSecAttrKeyTypeRSA,
                kSecAttrKeySizeInBits as String: 2048] as CFDictionary, &error) else { fail("generate_failed") }
        key = generated
    } else {
        var input: Data
        if action == "import-socket" {
            guard args.count == 4, args[3].hasPrefix("/Users/taylor/Library/Application Support/carter-ci/enroll-"),
                  args[3].hasSuffix(".sock") else { fail("invalid_enrollment_socket") }
            var address = sockaddr_un()
            address.sun_family = sa_family_t(AF_UNIX)
            let bytes = Array(args[3].utf8CString)
            guard bytes.count < MemoryLayout.size(ofValue: address.sun_path) else { fail("socket_path_too_long") }
            withUnsafeMutableBytes(of: &address.sun_path) { memory in
                for index in bytes.indices { memory[index] = UInt8(bitPattern: bytes[index]) }
            }
            let descriptor = socket(AF_UNIX, SOCK_STREAM, 0)
            guard descriptor >= 0 else { fail("socket_failed") }
            let status = withUnsafePointer(to: &address) { pointer in
                pointer.withMemoryRebound(to: sockaddr.self, capacity: 1) { value in
                    connect(descriptor, value, socklen_t(MemoryLayout<sockaddr_un>.size))
                }
            }
            guard status == 0 else { close(descriptor); fail("enrollment_connect_failed") }
            let handle = FileHandle(fileDescriptor: descriptor, closeOnDealloc: true)
            input = handle.readDataToEndOfFile()
        } else {
            input = FileHandle.standardInput.readDataToEndOfFile()
        }
        guard input.count < 16384 else { fail("invalid_input") }
        _ = importStored(input, systemKeychain(), tag)
        print("stored")
        exit(0)
    }

    var access: SecAccess?
    guard SecAccessCreate("Carter GitHub CI signing key" as CFString, nil, &access) == errSecSuccess,
          let acl = access else { fail("access_failed") }
    var attributes = query(tag)
    attributes.removeValue(forKey: kSecMatchSearchList as String)
    attributes[kSecUseKeychain as String] = systemKeychain()
    attributes[kSecValueRef as String] = key
    attributes[kSecAttrIsPermanent as String] = true
    attributes[kSecAttrLabel as String] = tag
    attributes[kSecAttrAccess as String] = acl
    let status = SecItemAdd(attributes as CFDictionary, nil)
    guard status == errSecSuccess else { fail("import_failed", status) }
    print("stored")
} else if action == "jwt" {
    guard args.count == 4, args[3].range(of: "^[A-Za-z0-9]+$", options: .regularExpression) != nil else { fail("issuer_required") }
    let header = base64url(Data("{\"alg\":\"RS256\",\"typ\":\"JWT\"}".utf8))
    let now = Int(Date().timeIntervalSince1970)
    let payload = try! JSONSerialization.data(withJSONObject: ["iat": now - 60, "exp": now + 540, "iss": args[3]], options: [.sortedKeys])
    let message = header + "." + base64url(payload)
    let proof = signature(load(tag), Data(message.utf8))
    print(message + "." + base64url(proof))
} else if action == "test-delete" {
    guard tag.hasPrefix(tagPrefix + "test.") else { fail("test_tag_required") }
    let status = SecItemDelete(query(tag) as CFDictionary)
    guard status == errSecSuccess || status == errSecItemNotFound else { fail("delete_failed", status) }
    print("deleted")
} else {
    let key = load(tag)
    let message = Data("carter-ci-keychain-probe".utf8)
    let proof = signature(key, message)
    guard let pub = SecKeyCopyPublicKey(key), SecKeyVerifySignature(pub, .rsaSignatureMessagePKCS1v15SHA256,
        message as CFData, proof as CFData, nil) else { fail("verification_failed") }
    print("signing_available_without_UI")
}
