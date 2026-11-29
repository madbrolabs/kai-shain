// KAIアカウントの入口（Android・Kotlin）。メール＋パスワードで入り、あとは入りっぱなし。
//
//  ・入る／作るは、アプリの自分の画面で（メールとパスワードの欄）。済んだら Credential Manager にパスワードを覚えさせる。
//    次からは jidou() が「覚えた札 → 更新の札 → Credential Manager のパスワード」の順に、人に打たせずに入る。
//  ・入りっぱなし：短い札（1時間）＋更新の札（端末だけが持つ・使うたびに新しい物に替わる）。fuda() が裏で黙って取り直す。
//    パスワードを打つのは、初めてと、新しいスマホに替えた時だけ（Google のパスワード マネージャーが引き継げばそれも要らない）。
//  ・初めての人だけ（呼び名・承認）は、共通の画面 /kai/hajime を Custom Tab で開く（hajimeNoGamen()）。
//  ・パスワードを忘れた時は、共通の画面を開く（hiraku()）→ メールの番号 → 新しいパスワード → 引換券で戻る（modotta()）。
//
// build.gradle（アプリ）に足す物：
//   implementation("androidx.browser:browser:1.8.0")
//   implementation("androidx.credentials:credentials:1.3.0")
//   implementation("androidx.credentials:credentials-play-services-auth:1.3.0")   // Android 13 以下でも使えるように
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
// 自分の画面の欄（パスワード マネージャーが見つけられるように）：
//   メール   <EditText android:inputType="textEmailAddress" android:autofillHints="username" .../>
//   パスワード <EditText android:inputType="textPassword" android:autofillHints="password" .../>（作る時は "newPassword"）
//
// 決めて入れる物（各アプリの内緒の設定。公開の倉庫には書かない）：
//   KAI_URL … 受け口の住所（例 "https://<受け口の住所>/kai"）
//
// 使い方：
//   val kai = KaiAccount(this, KAI_URL, app = "kotodama")
//   lifecycleScope.launch {
//     val k = kai.jidou()                         // 人に何も打たせずに入れれば Kekka、だめなら null → 自分の入る画面を出す
//     ［入る］  kai.hairu(mail, pw)               // 違えば KaiDame("chigau")・待ちは KaiDame("matsu", ato=秒)
//     ［作る］  kai.tsukuru(mail, pw)             // もうあれば KaiDame("aru")
//     if (!k.hajimeZumi) kai.hajimeNoGamen()      // 初めての人だけ（呼び名・承認）。戻ると KaiModoriActivity へ #kai=ok
//     自分のサーバーへは毎回 "Authorization: Bearer " + kai.fuda() を付ける（切れていれば裏で取り直す）
//   ［パスワードを忘れた］ kai.hiraku()   ［出る］ kai.deru()
//   ［退会］ kai.taikai(pw)   // パスワードを打ち直してもらう。違えば KaiDame("chigau")。済むと台帳からその人が消える
//   class KaiModoriActivity : Activity() {
//     override fun onCreate(b: Bundle?) { super.onCreate(b)
//       lifecycleScope.launch { KaiAccount(this@KaiModoriActivity, KAI_URL, app = "kotodama").modotta(intent.data); finish() } } }
package jp.madbro.kai

import android.app.Activity
import android.content.Context
import android.net.Uri
import android.util.Base64
import androidx.browser.customtabs.CustomTabsIntent
import androidx.credentials.ClearCredentialStateRequest
import androidx.credentials.CreatePasswordRequest
import androidx.credentials.CredentialManager
import androidx.credentials.GetCredentialRequest
import androidx.credentials.GetPasswordOption
import androidx.credentials.PasswordCredential
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.security.SecureRandom
import java.util.Locale

class KaiDame(val err: String, val ato: Int = 0) : Exception(err)

class KaiAccount(
    private val act: Activity,
    private val kaiUrl: String,
    private val app: String,
    private val modori: String = act.packageName + "://kai",   // マニフェストの scheme と同じに
) {
    data class Kekka(val kaiId: String, val kaiFuda: String, val hajimeZumi: Boolean)

    companion object { private val jun = Mutex() }   // 更新の札は1回ずつ使う（2つ同時に使うと「使い回し」と見なされて全部止まる）

    // 端末の中だけ（アプリの外からは読めない所）。もっと固くするなら EncryptedSharedPreferences に替えてよい。
    private val mise = act.getSharedPreferences("kai_account", Context.MODE_PRIVATE)
    private val cm = CredentialManager.create(act)
    private val kotoba = Locale.getDefault().language.let { if (it in listOf("ja", "en", "zh", "ko", "es", "vi")) it else "en" }

    val kaiId: String? get() = mise.getString("kai_id", null)

    /** 人に何も打たせずに入る：覚えた札 → 更新の札 → Credential Manager のパスワード。どれもだめなら null（自分の画面を出す）。 */
    suspend fun jidou(): Kekka? {
        fuda()?.let { f -> return Kekka(kaiId ?: "", f, mise.getBoolean("hajime_zumi", false)) }
        return try {
            val r = cm.getCredential(act, GetCredentialRequest(listOf(GetPasswordOption())))
            val c = r.credential as? PasswordCredential ?: return null
            hairu(c.id, c.password, oboeru = false)
        } catch (e: Exception) { null }   // 覚えたパスワードが無い・人が閉じた・パスワードが替わった
    }

    /** メール＋パスワードで入る。通ったら Credential Manager に覚えさせる（初めての時は「保存しますか」が出る）。 */
    suspend fun hairu(mail: String, pw: String, oboeru: Boolean = true): Kekka =
        uketoru(post("/hairu", JSONObject().put("mail", mail).put("password", pw).put("app", app)), mail, pw, oboeru)

    /** 作る（8字以上）。同じメールがもうあれば KaiDame("aru")。 */
    suspend fun tsukuru(mail: String, pw: String): Kekka =
        uketoru(post("/tsukuru", JSONObject().put("mail", mail).put("password", pw).put("app", app).put("kotoba", kotoba)), mail, pw, true)

    private suspend fun uketoru(r: JSONObject, mail: String, pw: String, oboeru: Boolean): Kekka {
        if (!r.optBoolean("ok")) throw KaiDame(r.optString("err"), r.optInt("ato"))
        val k = oku(r)
        if (oboeru) try { cm.createCredential(act, CreatePasswordRequest(mail.trim().lowercase(), pw)) } catch (_: Exception) {}
        return k
    }

    private fun oku(r: JSONObject): Kekka {
        val k = Kekka(r.getString("kai_id"), r.getString("kai_fuda"), r.optBoolean("hajime_zumi"))
        mise.edit().putString("kai_id", k.kaiId).putString("kai_fuda", k.kaiFuda).putLong("exp", r.getLong("exp"))
            .putString("koushin", r.optString("koushin", mise.getString("koushin", null))).putBoolean("hajime_zumi", k.hajimeZumi).apply()
        return k
    }

    /** 今使える短い札。切れかけなら更新の札で黙って取り直す。更新の札も効かなければ null（パスワードからやり直す）。 */
    suspend fun fuda(): String? = jun.withLock {
        val f = mise.getString("kai_fuda", null)
        if (f != null && mise.getLong("exp", 0) - 60 > System.currentTimeMillis() / 1000) return@withLock f
        val ko = mise.getString("koushin", null) ?: return@withLock null
        val r = try { post("/koushin", JSONObject().put("koushin", ko).put("app", app)) } catch (e: Exception) { return@withLock null }   // 圏外：札は消さない
        if (!r.optBoolean("ok")) {   // 止められた・切れた → 次はパスワードから（jidou() なら Credential Manager が入れてくれる）
            mise.edit().remove("kai_fuda").remove("koushin").remove("exp").apply()
            return@withLock null
        }
        oku(r).kaiFuda
    }

    /** 初めての人だけ：共通の画面で呼び名・承認を1回。済むと modori#kai=ok へ戻る。 */
    suspend fun hajimeNoGamen() {
        val f = fuda() ?: throw KaiDame("fuda_nai")
        val u = Uri.parse("$kaiUrl/hajime").buildUpon().appendQueryParameter("modori", modori)
            .appendQueryParameter("kotoba", kotoba).appendQueryParameter("app", app).encodedFragment("fuda=$f").build()
        CustomTabsIntent.Builder().build().launchUrl(act, u)
    }

    /** 共通の画面を開く（パスワードを忘れた時・アプリに自分の画面が無い時）。合言葉は端末の中だけ、画面へは sha256 だけ。 */
    fun hiraku() {
        val b = ByteArray(32).also { SecureRandom().nextBytes(it) }
        val himitsu = Base64.encodeToString(b, Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING)
        mise.edit().putString("himitsu", himitsu).apply()        // 戻るまでにアプリが落ちても使えるように残す
        val kagi = MessageDigest.getInstance("SHA-256").digest(himitsu.toByteArray()).joinToString("") { "%02x".format(it) }
        val u = Uri.parse("$kaiUrl/hajime").buildUpon()
            .appendQueryParameter("modori", modori).appendQueryParameter("kotoba", kotoba)
            .appendQueryParameter("kagi", kagi).appendQueryParameter("app", app).build()
        CustomTabsIntent.Builder().build().launchUrl(act, u)
    }

    /** 共通の画面から戻った時。#kari= なら引換券と合言葉で札（短い札＋更新の札）に換える。#kai=ok（初めての画面が済んだ）なら null。 */
    suspend fun modotta(data: Uri?): Kekka? {
        val fr = data?.fragment ?: ""
        if (Regex("(?:^|&)kai=ok").containsMatchIn(fr)) { mise.edit().putBoolean("hajime_zumi", true).apply(); return null }
        val kari = Regex("(?:^|&)kari=([^&]+)").find(fr)?.groupValues?.get(1) ?: throw KaiDame("kari_nai")   // 画面を閉じた
        val himitsu = mise.getString("himitsu", null) ?: throw KaiDame("himitsu_nai")                         // hiraku() からやり直す
        val r = post("/kawasu", JSONObject().put("kari", Uri.decode(kari)).put("himitsu", himitsu))
        mise.edit().remove("himitsu").apply()
        if (!r.optBoolean("ok")) throw KaiDame(r.optString("err"))
        return oku(r)
    }

    /** わたしの中身（呼び名・性別・言葉・年代・承認・ベータの印）。 */
    suspend fun watashi(): JSONObject = withContext(Dispatchers.IO) {
        val c = URL("$kaiUrl/watashi").openConnection() as HttpURLConnection
        c.setRequestProperty("Authorization", "Bearer " + (fuda() ?: throw KaiDame("fuda_nai")))
        JSONObject((if (c.responseCode < 400) c.inputStream else c.errorStream).bufferedReader().readText())
    }

    /** 出る：受け口でその人の更新の札を全部止め、端末の札も消す。次に入る時は、覚えたパスワードを選び直す。 */
    suspend fun deru() {
        val ko = mise.getString("koushin", null)
        try { if (ko != null) post("/deru", JSONObject().put("koushin", ko)) } catch (_: Exception) {}
        mise.edit().clear().apply()
        try { cm.clearCredentialState(ClearCredentialStateRequest()) } catch (_: Exception) {}
    }

    /** 退会：パスワードで本人を確かめ、受け口の台帳からその人を消す（更新の札・アプリとの結びも全部）。端末の札も消す。 */
    suspend fun taikai(pw: String) {
        val f = fuda() ?: throw KaiDame("fuda_nai")
        val r = withContext(Dispatchers.IO) {
            val c = URL("$kaiUrl/taikai").openConnection() as HttpURLConnection
            c.requestMethod = "POST"
            c.doOutput = true
            c.connectTimeout = 15000
            c.readTimeout = 30000
            c.setRequestProperty("Content-Type", "application/json")
            c.setRequestProperty("Authorization", "Bearer $f")
            c.outputStream.use { it.write(JSONObject().put("password", pw).toString().toByteArray()) }
            JSONObject((if (c.responseCode < 400) c.inputStream else c.errorStream).bufferedReader().readText())
        }
        if (!r.optBoolean("ok")) throw KaiDame(r.optString("err", "okurenai"), r.optInt("ato", 0))
        mise.edit().clear().apply()
        try { cm.clearCredentialState(ClearCredentialStateRequest()) } catch (_: Exception) {}
    }

    private suspend fun post(michi: String, body: JSONObject): JSONObject = withContext(Dispatchers.IO) {
        val c = URL(kaiUrl + michi).openConnection() as HttpURLConnection
        c.requestMethod = "POST"
        c.doOutput = true
        c.connectTimeout = 15000
        c.readTimeout = 30000
        c.setRequestProperty("Content-Type", "application/json")
        c.outputStream.use { it.write(body.toString().toByteArray()) }
        JSONObject((if (c.responseCode < 400) c.inputStream else c.errorStream).bufferedReader().readText())
    }
}
