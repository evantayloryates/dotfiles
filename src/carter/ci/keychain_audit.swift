import Foundation
import Security
SecKeychainSetUserInteractionAllowed(false)
var store:SecKeychain?
guard SecKeychainOpen("/Library/Keychains/System.keychain",&store)==0, let keychain=store else {exit(1)}
var query:[String:Any]=[kSecClass as String:kSecClassKey,kSecAttrLabel as String:"live.yates.carter.ci.github-app",kSecAttrKeyClass as String:kSecAttrKeyClassPrivate,kSecAttrKeyType as String:kSecAttrKeyTypeRSA,kSecMatchSearchList as String:[keychain],kSecUseAuthenticationUI as String:kSecUseAuthenticationUIFail,kSecReturnAttributes as String:true]
var found:CFTypeRef?
let status=SecItemCopyMatching(query as CFDictionary,&found)
guard status==0, let attrs=found as? [String:Any] else {print("metadata_unavailable",status);exit(1)}
var extractable=attrs[kSecAttrIsExtractable as String] as? Bool
let canSign=attrs[kSecAttrCanSign as String] as? Bool
query.removeValue(forKey:kSecReturnAttributes as String)
query[kSecReturnRef as String]=true
var reference:CFTypeRef?
let copied=SecItemCopyMatching(query as CFDictionary,&reference)
var signed=false
var code:Int=Int(copied)
if copied==0,let key=reference {
 let keyAttrs=SecKeyCopyAttributes(key as! SecKey)! as NSDictionary
 extractable=keyAttrs[kSecAttrIsExtractable] as? Bool
 var error:Unmanaged<CFError>?
 signed=SecKeyCreateSignature(key as! SecKey,.rsaSignatureMessagePKCS1v15SHA256,Data("carter-ci-untrusted-caller-probe".utf8) as CFData,&error) != nil
 if let value=error {code=CFErrorGetCode(value.takeRetainedValue())}
}
let result:[String:Any]=["persisted_nonextractable":extractable == false,"persisted_signing_allowed":canSign == true,"untrusted_caller_denied":!signed,"untrusted_status":code]
print(String(data:try! JSONSerialization.data(withJSONObject:result,options:.sortedKeys),encoding:.utf8)!)
exit(!signed && extractable == false && canSign == true ? 0 : 1)
