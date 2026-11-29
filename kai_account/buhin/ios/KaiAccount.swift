// KAIアカウントの入口（iPhone・Swift）。KAI の共通の画面（メール → 6桁の番号 → 初めての人だけ1画面）を
// ASWebAuthenticationSession で開き、戻ってきた引換券を KAI の札に換える。画面は Android・ブラウザと同じ物。パスワードは無い。
//
// 足す物：URL Types に戻る口の scheme（例 jp.madbro.rokuon）。外の部品は要らない。
// 決めて入れる物（各アプリの内緒の設定。公開の倉庫には書かない）：
//   kaiUrl … 受け口の住所（例 "https://<受け口の住所>/kai"）
//   modori … 戻る口（例 "jp.madbro.rokuon://kai"）。受け口の settei.json の modori_ok に "jp.madbro." が入っていれば戻れる
//
// 使い方：
//   let kai = KaiAccount(kaiUrl: KAI_URL, app: "kotodama", modori: "jp.madbro.rokuon://kai")
//   kai.hiraku(window: view.window!) { kekka in ... }   // ［KAI で入る］ボタンから
import AuthenticationServices
import CryptoKit
import Foundation
import UIKit

final class KaiAccount: NSObject, ASWebAuthenticationPresentationContextProviding {
    struct Kekka { let kaiId: String; let kaiFuda: String; let hajimeZumi: Bool }

    let kaiUrl: String, app: String, modori: String
    private weak var window: UIWindow?
    private var web: ASWebAuthenticationSession?

    init(kaiUrl: String, app: String, modori: String) { self.kaiUrl = kaiUrl; self.app = app; self.modori = modori }

    /// 覚えている札（Keychain に置き換えてよい）。札は長持ち（1年）。
    var oboeteiru: String? { UserDefaults.standard.string(forKey: "kai_fuda") }

    /// 共通の画面を開く。合言葉（himitsu）は端末の中だけに置き、画面へは sha256 だけを渡す。
    func hiraku(window: UIWindow, owari: @escaping (Result<Kekka, Error>) -> Void) {
        self.window = window
        var b = [UInt8](repeating: 0, count: 32)
        _ = SecRandomCopyBytes(kSecRandomDefault, b.count, &b)
        let himitsu = Data(b).base64EncodedString().replacingOccurrences(of: "+", with: "-")
            .replacingOccurrences(of: "/", with: "_").replacingOccurrences(of: "=", with: "")
        let kagi = SHA256.hash(data: Data(himitsu.utf8)).map { String(format: "%02x", $0) }.joined()
        let l = Locale.current.language.languageCode?.identifier ?? "en"
        var u = URLComponents(string: kaiUrl + "/hajime")!
        u.queryItems = [URLQueryItem(name: "modori", value: modori),
                        URLQueryItem(name: "kotoba", value: ["ja", "en", "zh", "ko", "es", "vi"].contains(l) ? l : "en"),
                        URLQueryItem(name: "kagi", value: kagi), URLQueryItem(name: "app", value: app)]
        web = ASWebAuthenticationSession(url: u.url!, callbackURLScheme: URL(string: modori)?.scheme) { url, e in
            guard let f = url?.fragment, let kari = f.split(separator: "&").first(where: { $0.hasPrefix("kari=") })?.dropFirst(5) else {
                owari(.failure(e ?? KaiErr("引換券が無い（画面を閉じた）"))); return
            }
            self.kawasu(kari: String(kari).removingPercentEncoding ?? String(kari), himitsu: himitsu, owari: owari)
        }
        web?.presentationContextProvider = self
        web?.prefersEphemeralWebBrowserSession = true
        web?.start()
    }

    /// 引換券と合言葉で KAI の札に換える。
    private func kawasu(kari: String, himitsu: String, owari: @escaping (Result<Kekka, Error>) -> Void) {
        var req = URLRequest(url: URL(string: kaiUrl + "/kawasu")!)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = try? JSONSerialization.data(withJSONObject: ["kari": kari, "himitsu": himitsu])
        URLSession.shared.dataTask(with: req) { d, _, e in
            guard let d = d, let j = try? JSONSerialization.jsonObject(with: d) as? [String: Any], j["ok"] as? Bool == true,
                  let id = j["kai_id"] as? String, let f = j["kai_fuda"] as? String else {
                DispatchQueue.main.async { owari(.failure(e ?? KaiErr("KAI に入れない"))) }; return
            }
            UserDefaults.standard.set(f, forKey: "kai_fuda")
            let k = Kekka(kaiId: id, kaiFuda: f, hajimeZumi: j["hajime_zumi"] as? Bool ?? false)
            DispatchQueue.main.async { owari(.success(k)) }
        }.resume()
    }

    func deru() { UserDefaults.standard.removeObject(forKey: "kai_fuda") }

    func presentationAnchor(for session: ASWebAuthenticationSession) -> ASPresentationAnchor { window ?? ASPresentationAnchor() }
}

struct KaiErr: Error { let s: String; init(_ s: String) { self.s = s } }
