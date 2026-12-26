package com.voiceadmin.hub.core

import android.content.Context
import android.content.Intent
import androidx.core.content.FileProvider
import com.voiceadmin.hub.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.util.concurrent.TimeUnit

data class ReleaseInfo(
    val versionCode: Int,
    val versionName: String,
    val notes: String,
    val apkUrl: String,
)

sealed interface OtaState {
    data object Idle : OtaState
    data object Checking : OtaState
    data object UpToDate : OtaState
    data class Available(val info: ReleaseInfo) : OtaState
    data class Downloading(val percent: Int) : OtaState
    data class Error(val message: String) : OtaState
}

/** Tự kiểm tra và tải cài đặt APK mới trực tiếp từ GitHub (VanTruonghtr/voice-admin-hub). */
object OtaUpdater {
    const val MANIFEST_URL =
        "https://raw.githubusercontent.com/VanTruonghtr/voice-admin-hub/main/ota/version.json"

    val state = MutableStateFlow<OtaState>(OtaState.Idle)

    private val http = OkHttpClient.Builder()
        .connectTimeout(8, TimeUnit.SECONDS)
        .readTimeout(45, TimeUnit.SECONDS)
        .followRedirects(true)
        .build()

    suspend fun check(silent: Boolean = false) {
        if (!silent) state.value = OtaState.Checking
        val res = withContext(Dispatchers.IO) {
            try {
                val req = Request.Builder()
                    .url("$MANIFEST_URL?t=${System.currentTimeMillis() / 60000}")
                    .header("Cache-Control", "no-cache")
                    .build()
                http.newCall(req).execute().use { r ->
                    if (!r.isSuccessful) return@withContext OtaState.Error("HTTP ${r.code}")
                    val body = r.body?.string() ?: return@withContext OtaState.Error("Dữ liệu rỗng")
                    val o = JSONObject(body)
                    val code = o.optInt("versionCode", 0)
                    val name = o.optString("versionName", "")
                    val url = o.optString("apkUrl", "")
                    val notes = o.optString("notes", "")
                    if (code > BuildConfig.VERSION_CODE && url.startsWith("https://")) {
                        OtaState.Available(ReleaseInfo(code, name, notes, url))
                    } else {
                        OtaState.UpToDate
                    }
                }
            } catch (e: Exception) {
                OtaState.Error("Không kiểm tra được OTA (${e.javaClass.simpleName})")
            }
        }
        if (silent && res is OtaState.Error) return
        if (silent && res is OtaState.UpToDate) return
        state.value = res
    }

    suspend fun downloadAndInstall(context: Context, info: ReleaseInfo) {
        state.value = OtaState.Downloading(0)
        val apkFile = withContext(Dispatchers.IO) {
            try {
                val dir = File(context.cacheDir, "ota").apply { mkdirs() }
                val out = File(dir, "VoiceAdmin-${info.versionName}.apk")
                val req = Request.Builder().url(info.apkUrl).build()
                http.newCall(req).execute().use { r ->
                    if (!r.isSuccessful) {
                        state.value = OtaState.Error("Tải thất bại (HTTP ${r.code})")
                        return@withContext null
                    }
                    val body = r.body ?: return@withContext null
                    val total = body.contentLength()
                    var downloaded = 0L
                    body.byteStream().use { input ->
                        FileOutputStream(out).use { output ->
                            val buf = ByteArray(16 * 1024)
                            var read: Int
                            while (input.read(buf).also { read = it } != -1) {
                                output.write(buf, 0, read)
                                downloaded += read
                                if (total > 0) {
                                    val pct = ((downloaded * 100) / total).toInt().coerceIn(0, 100)
                                    state.value = OtaState.Downloading(pct)
                                }
                            }
                        }
                    }
                }
                out
            } catch (e: Exception) {
                state.value = OtaState.Error("Lỗi tải bản cập nhật")
                null
            }
        } ?: return

        state.value = OtaState.Available(info)
        val uri = FileProvider.getUriForFile(context, "${BuildConfig.APPLICATION_ID}.fileprovider", apkFile)
        val intent = Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(uri, "application/vnd.android.package-archive")
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        context.startActivity(intent)
    }
}
