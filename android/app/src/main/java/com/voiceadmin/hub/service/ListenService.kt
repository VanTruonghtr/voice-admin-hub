package com.voiceadmin.hub.service

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.net.wifi.WifiManager
import android.os.IBinder
import android.os.PowerManager
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import com.voiceadmin.hub.MainActivity
import com.voiceadmin.hub.R
import com.voiceadmin.hub.core.AlarmPlayer
import com.voiceadmin.hub.core.Hub
import com.voiceadmin.hub.core.HubClient
import com.voiceadmin.hub.core.MicStreamer
import com.voiceadmin.hub.core.Prefs
import com.voiceadmin.hub.core.Speaker
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.launch
import org.json.JSONObject

/** Giữ micro và kết nối trực tiếp tới laptop chạy nền ổn định. */
class ListenService : Service(), HubClient.Listener {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private lateinit var prefs: Prefs
    private lateinit var client: HubClient
    private lateinit var mic: MicStreamer
    private lateinit var speaker: Speaker
    private lateinit var alarm: AlarmPlayer
    private var wakeLock: PowerManager.WakeLock? = null
    private var wifiLock: WifiManager.WifiLock? = null

    @Volatile
    private var ttsSpeaking = false

    override fun onCreate() {
        super.onCreate()
        prefs = Prefs(this)
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(
            NotificationChannel(CHANNEL, getString(R.string.notif_channel), NotificationManager.IMPORTANCE_LOW),
        )
        val open = PendingIntent.getActivity(
            this, 0, Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
        val n: Notification = NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(android.R.drawable.ic_btn_speak_now)
            .setContentTitle(getString(R.string.notif_title))
            .setContentText(getString(R.string.notif_text))
            .setContentIntent(open)
            .setOngoing(true)
            .build()
        ServiceCompat.startForeground(this, 1, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE)

        wakeLock = getSystemService(PowerManager::class.java)
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "voiceadmin:listen").apply { acquire() }
        @Suppress("DEPRECATION")
        wifiLock = applicationContext.getSystemService(WifiManager::class.java)
            ?.createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "voiceadmin:wifi")
            ?.apply { setReferenceCounted(false); acquire() }

        client = HubClient(scope, prefs, this)
        Hub.client = client
        speaker = Speaker(this) { speaking ->
            ttsSpeaking = speaking
            if (speaking) {
                mic.muted = true
            } else {
                scope.launch {
                    delay(450)
                    ttsSpeaking = false
                    mic.muted = !Hub.state.value.mic
                }
            }
            client.sendJson(JSONObject().put("t", "tts").put("playing", speaking))
        }
        alarm = AlarmPlayer(this)
        mic = MicStreamer { buf, len -> client.sendAudio(buf, len) }

        // Giữ trạng thái mute của MicStreamer luôn đồng bộ tức thì khi người dùng bấm Tắt/Bật mic
        scope.launch {
            Hub.state.map { it.mic }.distinctUntilChanged().collect { micOn ->
                mic.muted = !micOn || ttsSpeaking
            }
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            stopSelf()
            return START_NOT_STICKY
        }
        client.start()
        mic.muted = !Hub.state.value.mic || ttsSpeaking
        mic.start()
        return START_STICKY
    }

    override fun onDestroy() {
        client.stop()
        mic.stop()
        speaker.shutdown()
        alarm.stop()
        Hub.client = null
        wakeLock?.takeIf { it.isHeld }?.release()
        wifiLock?.takeIf { it.isHeld }?.release()
        scope.cancel()
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onSpeak(text: String, audioB64: String?) = speaker.speak(text, audioB64)
    override fun onAlarm(id: String, label: String) = alarm.start()
    override fun onAlarmEnd() = alarm.stop()

    companion object {
        private const val CHANNEL = "listen"
        const val ACTION_STOP = "com.voiceadmin.hub.STOP"

        fun start(context: Context) {
            context.startForegroundService(Intent(context, ListenService::class.java))
        }

        fun stop(context: Context) {
            context.stopService(Intent(context, ListenService::class.java))
        }
    }
}
