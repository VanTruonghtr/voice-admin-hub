package com.voiceadmin.hub.core

import android.annotation.SuppressLint
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.media.audiofx.AcousticEchoCanceler
import android.media.audiofx.NoiseSuppressor
import kotlin.math.sqrt

/** Thu micro 16 kHz mono PCM16, gửi từng khung ~40 ms và cập nhật mức âm cho vạch sóng. */
class MicStreamer(private val onFrame: (ByteArray, Int) -> Unit) {
    @Volatile
    private var running = false

    /** Khi true: vẫn đo mức âm nhưng không gửi lên laptop (đang đọc giọng hoặc tắt mic). */
    @Volatile
    var muted = false

    private var thread: Thread? = null

    fun start() {
        if (running) return
        running = true
        thread = Thread({ loop() }, "mic-streamer").also { it.start() }
    }

    fun stop() {
        running = false
        thread?.join(500)
        thread = null
    }

    @SuppressLint("MissingPermission")
    private fun loop() {
        val rate = 16000
        val minBuf = AudioRecord.getMinBufferSize(rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val rec = AudioRecord(
            MediaRecorder.AudioSource.VOICE_RECOGNITION, rate,
            AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT,
            maxOf(minBuf, rate / 2 * 2),
        )
        if (rec.state != AudioRecord.STATE_INITIALIZED) {
            Hub.update { it.copy(message = "Không mở được micro") }
            running = false
            return
        }
        if (NoiseSuppressor.isAvailable()) runCatching { NoiseSuppressor.create(rec.audioSessionId)?.enabled = true }
        if (AcousticEchoCanceler.isAvailable()) runCatching { AcousticEchoCanceler.create(rec.audioSessionId)?.enabled = true }

        val shorts = ShortArray(640)
        val bytes = ByteArray(1280)
        var smooth = 0f
        rec.startRecording()
        try {
            while (running) {
                val n = rec.read(shorts, 0, shorts.size)
                if (n <= 0) continue
                var sum = 0.0
                for (i in 0 until n) {
                    val v = shorts[i].toInt()
                    sum += (v * v).toDouble()
                    bytes[2 * i] = (v and 0xFF).toByte()
                    bytes[2 * i + 1] = ((v shr 8) and 0xFF).toByte()
                }
                val rms = sqrt(sum / n) / 32768.0
                val target = levelFromRms(rms)
                smooth = if (target > smooth) target else smooth * 0.8f + target * 0.2f
                Hub.level.value = smooth
                if (!muted) onFrame(bytes, n * 2)
            }
        } finally {
            runCatching { rec.stop() }
            rec.release()
            Hub.level.value = 0f
        }
    }
}

/** Đổi RMS (0..1) sang mức hiển thị 0..1 theo thang dB, bỏ nền nhiễu dưới -60 dB. */
fun levelFromRms(rms: Double): Float {
    if (rms <= 0.0) return 0f
    val db = 20 * Math.log10(rms)
    return (((db + 60.0) / 45.0).coerceIn(0.0, 1.0)).toFloat()
}
