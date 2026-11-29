// KAIアカウントの入口（Android・Kotlin）。KAI の共通の画面（メール → 6桁の番号 → 初めての人だけ1画面）を Custom Tab で開き、
// 戻ってきた引換券を KAI の札に換える。画面は iPhone・ブラウザと同じ物（受け口の /kai/hajime）。パスワードは無い。
//
// build.gradle（アプリ）に足す物：
//   implementation("androidx.browser:browser:1.8.0")
// AndroidManifest.xml（共通の画面から戻る口。scheme はアプリの applicationId にする）：
//   <activity android:name=".KaiModoriActivity" android:exported="true" android:launchMode="singleTask">
//     <intent-filter>
//       <action android:name="android.intent.action.VIEW"/>
//       <category android:name="android.intent.category.DEFAULT"/>
//       <category android:name="android.intent.category.BROWSABLE"/>
//       <data android:scheme="jp.madbro.rokuon" android:host="kai"/>
//     </intent-filter>
//   </activity>
//   受け口の settei.json の modori_ok に "jp.madbro." が入っていれば、jp.madbro.〇〇://kai へ戻れる。
//
// 決めて入れる物（各アプリの内緒の設定。公開の倉庫には書かない）：
//   KAI_URL … 受け口の住所（例 "https://<受け口の住所>/kai"）
//
// 使い方：
//   ［KAI で入る］ボタン → KaiAccount(this, KAI_URL, app = "kotodama").hiraku()
//   class KaiModoriActivity : Activity() {
//     override fun onCreate(b: Bundle?) { super.onCreate(b)
//       lifecycleScope.launch {
//         val r = KaiAccount(this@KaiModoriActivity, KAI_URL, app = "kotodama").modotta(intent.data)
//         // r.kaiId と r.kaiFuda を自分のサーバーへ送り、今の uid と結ぶ（サーバー側は README の「アプリのサーバー」）
//         finish() } } }
package jp.madbro.kai

import android.app.Activity
import android.content.Context
import android.net.Uri
import android.util.Base64
import androidx.browser.customtabs.CustomTabsIntent
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.security.SecureRandom
import java.util.Locale

class KaiAccount(
    private val act: Activity,
    private val kaiUrl: String,
    private val app: String,
    private val modori: String = act.packageName + "://kai",   // マニフェストの scheme と同じに
) {
    data class Kekka(val kaiId: String, val kaiFuda: String, val hajimeZumi: Boolean)

    private val mise = act.getSharedPreferences("kai_account", Context.MODE_PRIVATE)

    /** 覚えている札（無ければ null）。札は長持ち（1年）。切れたら hiraku() し直す。 */
    fun oboeteiru(): String? = mise.getString("kai_fuda", null)

    /** 共通の画面を開く。合言葉（himitsu）は端末の中だけに置き、画面へは sha256 だけを渡す。 */
    fun hiraku() {
        val b = ByteArray(32).also { SecureRandom().nextBytes(it) }
        val himitsu = Base64.encodeToString(b, Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING)
        mise.edit().putString("himitsu", himitsu).apply()        // 戻るまでにアプリが落ちても使えるように残す
        val kagi = MessageDigest.getInstance("SHA-256").digest(himitsu.toByteArray()).joinToString("") { "%02x".format(it) }
        val kotoba = Locale.getDefault().language.let { if (it in listOf("ja", "en", "zh", "ko", "es", "vi")) it else "en" }
        val u = Uri.parse("$kaiUrl/hajime").buildUpon()
            .appendQueryParameter("modori", modori).appendQueryParameter("kotoba", kotoba)
            .appendQueryParameter("kagi", kagi).appendQueryParameter("app", app).build()
        CustomTabsIntent.Builder().build().launchUrl(act, u)
    }

    /** 共通の画面から戻った時（jp.madbro.xxx://kai#kari=...）。引換券と合言葉で KAI の札に換える。 */
    suspend fun modotta(data: Uri?): Kekka {
        val kari = Regex("(?:^|&)kari=([^&]+)").find(data?.fragment ?: "")?.groupValues?.get(1)
            ?: error("引換券が無い（画面を閉じた）")
        val himitsu = mise.getString("himitsu", null) ?: error("合言葉が無い（hiraku() からやり直す）")
        val r = withContext(Dispatchers.IO) {
            post("$kaiUrl/kawasu", JSONObject().put("kari", Uri.decode(kari)).put("himitsu", himitsu))
        }
        mise.edit().remove("himitsu").apply()
        check(r.optBoolean("ok")) { "KAI に入れない: " + r.optString("err") }
        val k = Kekka(r.getString("kai_id"), r.getString("kai_fuda"), r.optBoolean("hajime_zumi"))
        mise.edit().putString("kai_fuda", k.kaiFuda).putString("kai_id", k.kaiId).apply()
        return k
    }

    /** わたしの中身（呼び名・性別・言葉・年代・承認・ベータの印）。 */
    suspend fun watashi(): JSONObject = withContext(Dispatchers.IO) {
        val c = URL("$kaiUrl/watashi").openConnection() as HttpURLConnection
        c.setRequestProperty("Authorization", "Bearer " + (oboeteiru() ?: error("まだ入っていない")))
        JSONObject((if (c.responseCode < 400) c.inputStream else c.errorStream).bufferedReader().readText())
    }

    fun deru() { mise.edit().clear().apply() }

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
