// KAIアカウントの入口（Android・Kotlin）。Google のボタン（Credential Manager）→ KAI の札 → 初めての時だけ1画面。
//
// build.gradle（アプリ）に足す物：
//   implementation("androidx.credentials:credentials:1.3.0")
//   implementation("androidx.credentials:credentials-play-services-auth:1.3.0")
//   implementation("com.google.android.libraries.identity.googleid:googleid:1.1.1")
//   implementation("androidx.browser:browser:1.8.0")          // 初めての画面を Custom Tab で開く
// AndroidManifest.xml（初めての画面から戻る口。scheme はアプリの applicationId にする）：
//   <activity android:name=".KaiModoriActivity" android:exported="true">
//     <intent-filter>
//       <action android:name="android.intent.action.VIEW"/>
//       <category android:name="android.intent.category.DEFAULT"/>
//       <category android:name="android.intent.category.BROWSABLE"/>
//       <data android:scheme="jp.madbro.rokuon" android:host="kai"/>
//     </intent-filter>
//   </activity>
//
// 決めて入れる物（各アプリの内緒の設定。公開の倉庫には書かない）：
//   KAI_URL        … 受け口の住所（例 "https://<受け口の住所>/kai"）
//   WEB_CLIENT_ID  … KAI の Google の Web 用の札の番号（Android 用の札は Google Cloud に指紋を登録するだけで、ここには書かない）
//
// 使い方（画面の［Google で入る］ボタンから）：
//   lifecycleScope.launch {
//     val r = KaiAccount(this@MainActivity, KAI_URL, WEB_CLIENT_ID, app = "kotodama").hairu()
//     // r.kaiId を自分のサーバーへ送り、今の uid と結ぶ（サーバー側は README の「アプリのサーバー」）
//   }
package jp.madbro.kai

import android.app.Activity
import android.content.Context
import android.net.Uri
import androidx.browser.customtabs.CustomTabsIntent
import androidx.credentials.CredentialManager
import androidx.credentials.CustomCredential
import androidx.credentials.GetCredentialRequest
import com.google.android.libraries.identity.googleid.GetSignInWithGoogleOption
import com.google.android.libraries.identity.googleid.GoogleIdTokenCredential
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.security.SecureRandom
import java.util.Locale

class KaiAccount(
    private val act: Activity,
    private val kaiUrl: String,
    private val webClientId: String,
    private val app: String,
    private val modori: String = act.packageName + "://kai",   // マニフェストの scheme と同じに
) {
    data class Kekka(val kaiId: String, val kaiFuda: String, val hajimeZumi: Boolean)

    private val mise = act.getSharedPreferences("kai_account", Context.MODE_PRIVATE)

    /** 覚えている札（無ければ null）。札は長持ち（1年）。切れたら hairu() し直す。 */
    fun oboeteiru(): String? = mise.getString("kai_fuda", null)

    suspend fun hairu(): Kekka {
        val nonce = ByteArray(16).also { SecureRandom().nextBytes(it) }.joinToString("") { "%02x".format(it) }
        val opt = GetSignInWithGoogleOption.Builder(webClientId).setNonce(nonce).build()
        val req = GetCredentialRequest.Builder().addCredentialOption(opt).build()
        val cred = CredentialManager.create(act).getCredential(act, req).credential
        require(cred is CustomCredential && cred.type == GoogleIdTokenCredential.TYPE_GOOGLE_ID_TOKEN_CREDENTIAL) { "Google の印ではない" }
        val idToken = GoogleIdTokenCredential.createFrom(cred.data).idToken

        val r = withContext(Dispatchers.IO) {
            post("$kaiUrl/hairu", JSONObject().put("saki", "google").put("id_token", idToken).put("nonce", nonce).put("app", app))
        }
        check(r.optBoolean("ok")) { "KAI に入れない: " + r.optString("err") }
        val k = Kekka(r.getString("kai_id"), r.getString("kai_fuda"), r.optBoolean("hajime_zumi"))
        mise.edit().putString("kai_fuda", k.kaiFuda).putString("kai_id", k.kaiId).apply()
        if (!k.hajimeZumi) hajime(k.kaiFuda)          // 初めての人だけ「呼び名・性別・言葉・承認」の1画面
        return k
    }

    /** 初めての1画面を開く。済むと modori（jp.madbro.xxx://kai#kai=ok）へ戻る。 */
    fun hajime(fuda: String) {
        val kotoba = Locale.getDefault().language.let { if (it in listOf("ja", "en", "zh", "ko", "es", "vi")) it else "en" }
        val u = Uri.parse("$kaiUrl/hajime").buildUpon()
            .appendQueryParameter("modori", modori).appendQueryParameter("kotoba", kotoba)
            .encodedFragment("fuda=$fuda").build()   // 札は # の後ろ＝サーバーの記録に残らない
        CustomTabsIntent.Builder().build().launchUrl(act, u)
    }

    /** わたしの中身（呼び名・性別・言葉・年代・承認・ベータの印）。 */
    suspend fun watashi(): JSONObject = withContext(Dispatchers.IO) {
        val c = URL("$kaiUrl/watashi").openConnection() as HttpURLConnection
        c.setRequestProperty("Authorization", "Bearer " + (oboeteiru() ?: error("まだ入っていない")))
        JSONObject((if (c.responseCode < 400) c.inputStream else c.errorStream).bufferedReader().readText())
    }

    private fun post(u: String, body: JSONObject): JSONObject {
        val c = URL(u).openConnection() as HttpURLConnection
        c.requestMethod = "POST"
        c.doOutput = true
        c.connectTimeout = 15000
        c.readTimeout = 30000
        c.setRequestProperty("Content-Type", "application/json")
        c.outputStream.use { it.write(body.toString().toByteArray()) }
        return JSONObject((if (c.responseCode < 400) c.inputStream else c.errorStream).bufferedReader().readText())
    }
}
