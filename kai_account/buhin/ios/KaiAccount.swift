// KAIアカウントの入口（iPhone・Swift）。Apple のボタンと Google のボタン → KAI の札 → 初めての時だけ1画面。
//
// 足す物：
//   ・Xcode の Signing & Capabilities に「Sign in with Apple」
//   ・Google：Swift Package「GoogleSignIn-iOS」（https://github.com/google/GoogleSignIn-iOS）
//     Info.plist に GIDClientID（iOS 用の札の番号）と、URL Types に REVERSED_CLIENT_ID
// 決めて入れる物（各アプリの内緒の設定。公開の倉庫には書かない）：
//   kaiUrl     … 受け口の住所（例 "https://<受け口の住所>/kai"）
//   modori     … 初めての画面から戻る口（例 "jp.madbro.rokuon://kai"）。scheme は URL Types にも足す
// 受け口の設定（settei.json の saki）に、apple の aud＝この bundle ID、google の aud＝iOS 用の札の番号を足しておく。
//
// 使い方：
//   let kai = KaiAccount(kaiUrl: KAI_URL, app: "kotodama", modori: "jp.madbro.rokuon://kai")
//   kai.appleDeHairu(window: view.window!) { kekka in ... }       // Apple のボタン（ASAuthorizationAppleIDButton）から
//   kai.googleDeHairu(presenting: self) { kekka in ... }           // Google のボタン（GIDSignInButton）から
import AuthenticationServices
import CryptoKit
import Foundation
import GoogleSignIn
import UIKit

final class KaiAccount: NSObject, ASAuthorizationControllerDelegate, ASAuthorizationControllerPresentationContextProviding,
                        ASWebAuthenticationPresentationContextProviding {
    struct Kekka { let kaiId: String; let kaiFuda: String; let hajimeZumi: Bool }

    let kaiUrl: String, app: String, modori: String
    private var nonce = ""
    private var owari: ((Result<Kekka, Error>) -> Void)?
    private weak var window: UIWindow?
    private var web: ASWebAuthenticationSession?

    init(kaiUrl: String, app: String, modori: String) { self.kaiUrl = kaiUrl; self.app = app; self.modori = modori }

    /// 覚えている札（Keychain に置き換えてよい）。札は長持ち（1年）。
    var oboeteiru: String? { UserDefaults.standard.string(forKey: "kai_fuda") }

    // MARK: Apple
    func appleDeHairu(window: UIWindow, owari: @escaping (Result<Kekka, Error>) -> Void) {
        self.window = window; self.owari = owari
        nonce = UUID().uuidString + UUID().uuidString
        let req = ASAuthorizationAppleIDProvider().createRequest()
        req.requestedScopes = [.email]
        req.nonce = SHA256.hash(data: Data(nonce.utf8)).map { String(format: "%02x", $0) }.joined()   // Apple へは sha256 を渡す。受け口へは元の字
        let c = ASAuthorizationController(authorizationRequests: [req])
        c.delegate = self; c.presentationContextProvider = self
        c.performRequests()
    }

    func authorizationController(controller: ASAuthorizationController, didCompleteWithAuthorization a: ASAuthorization) {
        guard let c = a.credential as? ASAuthorizationAppleIDCredential, let t = c.identityToken,
              let tok = String(data: t, encoding: .utf8) else { owari?(.failure(KaiErr("Apple の印が無い"))); return }
        okuru(saki: "apple", idToken: tok, nonce: nonce)
    }

    func authorizationController(controller: ASAuthorizationController, didCompleteWithError error: Error) { owari?(.failure(error)) }
    func presentationAnchor(for controller: ASAuthorizationController) -> ASPresentationAnchor { window ?? ASPresentationAnchor() }

    // MARK: Google
    func googleDeHairu(presenting vc: UIViewController, owari: @escaping (Result<Kekka, Error>) -> Void) {
        self.window = vc.view.window; self.owari = owari
        GIDSignIn.sharedInstance.signIn(withPresenting: vc) { r, e in
            guard let tok = r?.user.idToken?.tokenString else { owari(.failure(e ?? KaiErr("Google の印が無い"))); return }
            self.okuru(saki: "google", idToken: tok, nonce: nil)
        }
    }

    // MARK: 受け口へ
    private func okuru(saki: String, idToken: String, nonce: String?) {
        var req = URLRequest(url: URL(string: kaiUrl + "/hairu")!)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        var body: [String: Any] = ["saki": saki, "id_token": idToken, "app": app]
        if let n = nonce { body["nonce"] = n }
        req.httpBody = try? JSONSerialization.data(withJSONObject: body)
        URLSession.shared.dataTask(with: req) { d, _, e in
            guard let d = d, let j = try? JSONSerialization.jsonObject(with: d) as? [String: Any], j["ok"] as? Bool == true,
                  let id = j["kai_id"] as? String, let f = j["kai_fuda"] as? String else {
                DispatchQueue.main.async { self.owari?(.failure(e ?? KaiErr("KAI に入れない"))) }; return
            }
            UserDefaults.standard.set(f, forKey: "kai_fuda")
            let k = Kekka(kaiId: id, kaiFuda: f, hajimeZumi: j["hajime_zumi"] as? Bool ?? false)
            DispatchQueue.main.async {
                if k.hajimeZumi { self.owari?(.success(k)) } else { self.hajime(k) }   // 初めての人だけ1画面
            }
        }.resume()
    }

    /// 初めての1画面（呼び名・性別・言葉・承認）。済むと modori へ戻り、owari が呼ばれる。
    func hajime(_ k: Kekka) {
        var u = URLComponents(string: kaiUrl + "/hajime")!
        let l = Locale.current.language.languageCode?.identifier ?? "en"
        u.queryItems = [URLQueryItem(name: "modori", value: modori),
                        URLQueryItem(name: "kotoba", value: ["ja", "en", "zh", "ko", "es", "vi"].contains(l) ? l : "en")]
        u.fragment = "fuda=" + k.kaiFuda   // 札は # の後ろ＝サーバーの記録に残らない
        let scheme = URL(string: modori)?.scheme
        web = ASWebAuthenticationSession(url: u.url!, callbackURLScheme: scheme) { _, _ in self.owari?(.success(k)) }
        web?.presentationContextProvider = self
        web?.prefersEphemeralWebBrowserSession = true
        web?.start()
    }

    func presentationAnchor(for session: ASWebAuthenticationSession) -> ASPresentationAnchor { window ?? ASPresentationAnchor() }
}

struct KaiErr: Error { let s: String; init(_ s: String) { self.s = s } }
