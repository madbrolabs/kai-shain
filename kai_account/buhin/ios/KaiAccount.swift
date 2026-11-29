// KAIアカウントの入口（iPhone・Swift）。メール＋パスワードで入り、あとは入りっぱなし。外の部品は要らない。
//
//  ・入る／作るは、アプリの自分の画面で。欄に textContentType を付けると、iPhone の「パスワード」（iCloud キーチェーン）が
//    入れてくれ、入った後に「保存しますか」を出す（作る時は強いパスワードも出す）。
//      メール：.username　入るパスワード：.password　作る・作り直すパスワード：.newPassword
//    サイト（kailab.co.jp）と同じパスワードを出させるには、Associated Domains に webcredentials:<住所> を足し、
//    その住所の /.well-known/apple-app-site-association に webcredentials.apps（チームID.バンドルID）を置く。
//  ・入りっぱなし：短い札（1時間）＋更新の札（キーチェーンだけに置く・使うたびに新しい物に替わる）。fuda() が裏で黙って取り直す。
//    パスワードを打つのは、初めてと、新しいスマホに替えた時だけ（iCloud キーチェーンが引き継げばそれも選ぶだけ）。
//  ・初めての人だけ（呼び名・承認）は、共通の画面 /kai/hajime を ASWebAuthenticationSession で開く（hajimeNoGamen）。
//  ・パスワードを忘れた時は、共通の画面を開く（hiraku）→ メールの番号 → 新しいパスワード → 引換券で戻る。
//
// 足す物：URL Types に戻る口の scheme（例 jp.madbro.rokuon）。
// 決めて入れる物（各アプリの内緒の設定。公開の倉庫には書かない）：
//   kaiUrl … 受け口の住所（例 "https://<受け口の住所>/kai"）
//   modori … 戻る口（例 "jp.madbro.rokuon://kai"）。受け口の settei.json の modori_ok に "jp.madbro." が入っていれば戻れる
//
// 使い方（SwiftUI）：
//   TextField("メールアドレス", text: $mail).textContentType(.username).keyboardType(.emailAddress).textInputAutocapitalization(.never)
//   SecureField("パスワード", text: $pw).textContentType(.password)          // 作る画面は .newPassword
//   let kai = KaiAccount(kaiUrl: KAI_URL, app: "kotodama", modori: "jp.madbro.rokuon://kai")
//   if let f = try await kai.fuda() { 入っている（自分のサーバーへ "Bearer " + f） } else { 入る画面を出す }
//   ［入る］ try await kai.hairu(mail: mail, pw: pw)    ［作る］ try await kai.tsukuru(mail: mail, pw: pw)
//   if !k.hajimeZumi { try await kai.hajimeNoGamen(window: w) }
//   ［パスワードを忘れた］ try await kai.hiraku(window: w)    ［出る］ await kai.deru()
//   ［退会］ try await kai.taikai(pw: pw)   （パスワードを打ち直してもらう。違えば KaiDame(err: "chigau")）
import AuthenticationServices
import CryptoKit
import Foundation
import Security
import UIKit

struct KaiDame: Error { let err: String; var ato: Int = 0 }

actor KaiAccount {   // actor：更新の札は1回ずつ使う（2つ同時に使うと「使い回し」と見なされて全部止まる）
    struct Kekka { let kaiId: String; let kaiFuda: String; let hajimeZumi: Bool }

    let kaiUrl: String, app: String, modori: String
    private let kotoba: String = {
        let l = Locale.current.language.languageCode?.identifier ?? "en"
        return ["ja", "en", "zh", "ko", "es", "vi"].contains(l) ? l : "en"
    }()

    init(kaiUrl: String, app: String, modori: String) { self.kaiUrl = kaiUrl; self.app = app; self.modori = modori }

    // ── 入る・作る ──
    func hairu(mail: String, pw: String) async throws -> Kekka {
        try oku(await post("/hairu", ["mail": mail, "password": pw, "app": app]))
    }

    func tsukuru(mail: String, pw: String) async throws -> Kekka {
        try oku(await post("/tsukuru", ["mail": mail, "password": pw, "app": app, "kotoba": kotoba]))
    }

    /// 今使える短い札。切れかけなら更新の札で黙って取り直す。更新の札も効かなければ nil（パスワードからやり直す）。
    func fuda() async -> String? {
        if let f = Kagi.yomu("kai_fuda"), let e = Double(Kagi.yomu("exp") ?? ""), e - 60 > Date().timeIntervalSince1970 { return f }
        guard let ko = Kagi.yomu("koushin") else { return nil }
        guard let r = try? await post("/koushin", ["koushin": ko, "app": app]) else { return nil }   // 圏外：札は消さない
        guard (try? oku(r)) != nil else {   // 止められた・切れた → 次はパスワードから（iPhone が覚えていれば選ぶだけ）
            ["kai_fuda", "koushin", "exp"].forEach(Kagi.kesu); return nil
        }
        return Kagi.yomu("kai_fuda")
    }

    var hajimeZumi: Bool { Kagi.yomu("hajime_zumi") == "1" }

    @discardableResult
    private func oku(_ r: [String: Any]) throws -> Kekka {
        guard r["ok"] as? Bool == true, let id = r["kai_id"] as? String, let f = r["kai_fuda"] as? String else {
            throw KaiDame(err: r["err"] as? String ?? "okurenai", ato: r["ato"] as? Int ?? 0)
        }
        let z = r["hajime_zumi"] as? Bool ?? false
        Kagi.oku("kai_id", id); Kagi.oku("kai_fuda", f); Kagi.oku("exp", String(r["exp"] as? Int ?? 0)); Kagi.oku("hajime_zumi", z ? "1" : "0")
        if let ko = r["koushin"] as? String { Kagi.oku("koushin", ko) }
        return Kekka(kaiId: id, kaiFuda: f, hajimeZumi: z)
    }

    // ── 共通の画面 ──
    /// 初めての人だけ：呼び名・承認を1回。済むと modori#kai=ok へ戻る。
    func hajimeNoGamen(window: UIWindow) async throws {
        guard let f = await fuda() else { throw KaiDame(err: "fuda_nai") }
        var u = URLComponents(string: kaiUrl + "/hajime")!
        u.queryItems = [URLQueryItem(name: "modori", value: modori), URLQueryItem(name: "kotoba", value: kotoba), URLQueryItem(name: "app", value: app)]
        u.fragment = "fuda=" + f
        let back = try await akeru(u.url!, window: window)
        if back.fragment?.contains("kai=ok") == true { Kagi.oku("hajime_zumi", "1") }
    }

    /// パスワードを忘れた時（アプリに自分の画面が無い時も）：共通の画面 → メールの番号 → 新しいパスワード → 引換券で札に換える。
    func hiraku(window: UIWindow) async throws -> Kekka {
        var b = [UInt8](repeating: 0, count: 32)
        _ = SecRandomCopyBytes(kSecRandomDefault, b.count, &b)
        let himitsu = Data(b).base64EncodedString().replacingOccurrences(of: "+", with: "-")
            .replacingOccurrences(of: "/", with: "_").replacingOccurrences(of: "=", with: "")
        let kagi = SHA256.hash(data: Data(himitsu.utf8)).map { String(format: "%02x", $0) }.joined()
        var u = URLComponents(string: kaiUrl + "/hajime")!
        u.queryItems = [URLQueryItem(name: "modori", value: modori), URLQueryItem(name: "kotoba", value: kotoba),
                        URLQueryItem(name: "kagi", value: kagi), URLQueryItem(name: "app", value: app)]
        let back = try await akeru(u.url!, window: window)
        guard let kari = back.fragment?.split(separator: "&").first(where: { $0.hasPrefix("kari=") })?.dropFirst(5) else {
            throw KaiDame(err: "kari_nai")   // 画面を閉じた
        }
        return try oku(await post("/kawasu", ["kari": String(kari).removingPercentEncoding ?? String(kari), "himitsu": himitsu]))
    }

    private func akeru(_ url: URL, window: UIWindow) async throws -> URL {
        try await Mado.akeru(url, scheme: URL(string: modori)?.scheme, window: window)
    }

    // ── わたし・出る ──
    func watashi() async throws -> [String: Any] {
        guard let f = await fuda() else { throw KaiDame(err: "fuda_nai") }
        var req = URLRequest(url: URL(string: kaiUrl + "/watashi")!)
        req.setValue("Bearer " + f, forHTTPHeaderField: "Authorization")
        let (d, _) = try await URLSession.shared.data(for: req)
        return (try JSONSerialization.jsonObject(with: d) as? [String: Any]) ?? [:]
    }

    /// 出る：受け口でその人の更新の札を全部止め、端末の札も消す。
    func deru() async {
        if let ko = Kagi.yomu("koushin") { _ = try? await post("/deru", ["koushin": ko]) }
        ["kai_id", "kai_fuda", "koushin", "exp", "hajime_zumi"].forEach(Kagi.kesu)
    }

    /// 退会：パスワードで本人を確かめ、受け口の台帳からその人を消す（更新の札・アプリとの結びも全部）。端末の札も消す。
    func taikai(pw: String) async throws {
        guard let f = await fuda() else { throw KaiDame(err: "fuda_nai") }
        let r = try await post("/taikai", ["password": pw], fuda: f)
        guard r["ok"] as? Bool == true else { throw KaiDame(err: r["err"] as? String ?? "okurenai", ato: r["ato"] as? Int ?? 0) }
        ["kai_id", "kai_fuda", "koushin", "exp", "hajime_zumi"].forEach(Kagi.kesu)
    }

    private func post(_ michi: String, _ body: [String: Any], fuda f: String? = nil) async throws -> [String: Any] {
        var req = URLRequest(url: URL(string: kaiUrl + michi)!)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        if let f = f { req.setValue("Bearer " + f, forHTTPHeaderField: "Authorization") }
        req.httpBody = try JSONSerialization.data(withJSONObject: body)
        let (d, _) = try await URLSession.shared.data(for: req)
        return (try JSONSerialization.jsonObject(with: d) as? [String: Any]) ?? [:]
    }
}

/// ASWebAuthenticationSession を開いて、戻り先の URL を待つ。
@MainActor
private final class Mado: NSObject, ASWebAuthenticationPresentationContextProviding {
    static var ima: Mado?      // 開いている間だけ持っておく
    let window: UIWindow
    var s: ASWebAuthenticationSession?
    init(window: UIWindow) { self.window = window }
    nonisolated func presentationAnchor(for session: ASWebAuthenticationSession) -> ASPresentationAnchor {
        MainActor.assumeIsolated { window }
    }
    static func akeru(_ url: URL, scheme: String?, window: UIWindow) async throws -> URL {
        try await withCheckedThrowingContinuation { c in
            let m = Mado(window: window)
            let s = ASWebAuthenticationSession(url: url, callbackURLScheme: scheme) { u, e in
                Task { @MainActor in Mado.ima = nil }
                if let u = u { c.resume(returning: u) } else { c.resume(throwing: e ?? KaiDame(err: "tojita")) }
            }
            s.presentationContextProvider = m
            s.prefersEphemeralWebBrowserSession = false   // Safari の覚えたパスワードを共通の画面でも使えるように
            m.s = s
            ima = m
            s.start()
        }
    }
}

/// キーチェーン（この端末だけ・iCloud へは送らない）。
enum Kagi {
    private static func q(_ k: String) -> [String: Any] {
        [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: "kai_account", kSecAttrAccount as String: k]
    }
    static func oku(_ k: String, _ v: String) {
        SecItemDelete(q(k) as CFDictionary)
        var a = q(k)
        a[kSecValueData as String] = Data(v.utf8)
        a[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        SecItemAdd(a as CFDictionary, nil)
    }
    static func yomu(_ k: String) -> String? {
        var a = q(k)
        a[kSecReturnData as String] = true
        a[kSecMatchLimit as String] = kSecMatchLimitOne
        var r: AnyObject?
        guard SecItemCopyMatching(a as CFDictionary, &r) == errSecSuccess, let d = r as? Data else { return nil }
        return String(data: d, encoding: .utf8)
    }
    static func kesu(_ k: String) { SecItemDelete(q(k) as CFDictionary) }
}
