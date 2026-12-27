package com.voiceadmin.hub.core

import android.content.Context
import android.media.AudioAttributes
import android.media.MediaPlayer
import android.media.Ringtone
import android.media.RingtoneManager
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.util.Base64
import java.io.File
import java.util.Locale

/**
 * Phát giọng nói nữ dễ thương cho trợ lý Mimi:
 * Ưu tiên phát file MP3 neural (vi-VN-HoaiMyNeural) từ laptop gửi sang qua MediaPlayer;
 * nếu mất mạng hoặc không có audio thì tự động dùng giọng nữ tiếng Việt trên máy (pitch nhẹ dễ thương).
 */
class Speaker(context: Context, private val onSpeaking: (Boolean) -> Unit) {
    private val appCtx = context.applicationContext
    private val lock = Any()
    private var ready = false
    private var tts: TextToSpeech? = null
    private var player: MediaPlayer? = null
    private var counter = 0

    init {
        tts = TextToSpeech(appCtx) { status ->
            val t = tts ?: return@TextToSpeech
            if (status == TextToSpeech.SUCCESS) {
                val vi = Locale("vi", "VN")
                val r = t.setLanguage(vi)
                ready = r != TextToSpeech.LANG_MISSING_DATA && r != TextToSpeech.LANG_NOT_SUPPORTED
                // Chọn giọng nữ tiếng Việt mượt nhất và chỉnh pitch hơi cao dễ thương cho Mimi
                runCatching {
                    val viVoices = t.voices?.filter { it.locale.language.equals("vi", ignoreCase = true) }.orEmpty()
                    val preferred = viVoices.firstOrNull { v ->
                        val n = v.name.lowercase(Locale.ROOT)
                        ("gft" in n || "vie" in n || "female" in n || "hoaimy" in n) && !v.isNetworkConnectionRequired
                    } ?: viVoices.firstOrNull { !it.isNetworkConnectionRequired }
                    if (preferred != null) t.voice = preferred
                }
                t.setPitch(1.16f)
                t.setSpeechRate(1.06f)
                t.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                    override fun onStart(utteranceId: String?) = onSpeaking(true)
                    override fun onDone(utteranceId: String?) = onSpeaking(false)

                    @Deprecated("Deprecated in Java")
                    override fun onError(utteranceId: String?) = onSpeaking(false)
                })
            }
        }
    }

    fun speak(text: String, audioB64: String? = null) {
        if (!audioB64.isNullOrBlank()) {
            if (playNeuralBase64(audioB64)) return
        }
        speakLocalTts(text)
    }

    private fun playNeuralBase64(audioB64: String): Boolean {
        return try {
            val bytes = Base64.decode(audioB64, Base64.DEFAULT)
            if (bytes.isEmpty()) return false
            val file = File(appCtx.cacheDir, "mimi_tts_${counter++}.mp3")
            file.writeBytes(bytes)
            // Dọn file tạm cũ
            appCtx.cacheDir.listFiles { f -> f.name.startsWith("mimi_tts_") && f != file }
                ?.forEach { runCatching { it.delete() } }

            synchronized(lock) {
                stopPlayerLocked()
                tts?.stop()
                val mp = MediaPlayer().apply {
                    setAudioAttributes(
                        AudioAttributes.Builder()
                            .setUsage(AudioAttributes.USAGE_ASSISTANT)
                            .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                            .build(),
                    )
                    setDataSource(file.absolutePath)
                    setOnPreparedListener {
                        onSpeaking(true)
                        start()
                    }
                    setOnCompletionListener {
                        synchronized(lock) { stopPlayerLocked() }
                        onSpeaking(false)
                    }
                    setOnErrorListener { _, _, _ ->
                        synchronized(lock) { stopPlayerLocked() }
                        onSpeaking(false)
                        true
                    }
                    prepareAsync()
                }
                player = mp
            }
            true
        } catch (_: Exception) {
            false
        }
    }

    private fun speakLocalTts(text: String) {
        if (!ready || text.isBlank()) return
        synchronized(lock) { stopPlayerLocked() }
        tts?.speak(text, TextToSpeech.QUEUE_FLUSH, null, "u${counter++}")
    }

    private fun stopPlayerLocked() {
        player?.let { mp ->
            runCatching { if (mp.isPlaying) mp.stop() }
            runCatching { mp.release() }
        }
        player = null
    }

    fun shutdown() {
        synchronized(lock) { stopPlayerLocked() }
        tts?.stop()
        tts?.shutdown()
        tts = null
    }
}

/** Chuông báo thức cho nhắc việc, kêu lặp tới khi tắt. */
class AlarmPlayer(private val context: Context) {
    private var ringtone: Ringtone? = null

    fun start() {
        if (ringtone?.isPlaying == true) return
        val uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM)
            ?: RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION)
        ringtone = RingtoneManager.getRingtone(context, uri)?.apply {
            audioAttributes = AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_ALARM)
                .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                .build()
            isLooping = true
            play()
        }
    }

    fun stop() {
        ringtone?.stop()
        ringtone = null
    }
}
