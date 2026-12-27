package com.voiceadmin.hub.core

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString.Companion.toByteString
import org.json.JSONObject
import java.util.concurrent.TimeUnit

/** Kết nối WebSocket trực tiếp tới laptop, tự dò IP qua UDP khi chưa có hoặc khi đổi IP. */
class HubClient(
    private val scope: CoroutineScope,
    private val prefs: Prefs,
    private val listener: Listener,
) {
    interface Listener {
        fun onSpeak(text: String, audioB64: String? = null)
        fun onAlarm(id: String, label: String)
        fun onAlarmEnd()
    }

    private val http = OkHttpClient.Builder()
        .pingInterval(15, TimeUnit.SECONDS)
        .readTimeout(0, TimeUnit.MILLISECONDS)
        .connectTimeout(4, TimeUnit.SECONDS)
        .build()

    @Volatile
    private var ws: WebSocket? = null

    @Volatile
    var online: Boolean = false
        private set

    private var job: Job? = null
    private var retrySignal: CompletableDeferred<Unit>? = null
    private var resultStamp = 0L

    fun start() {
        stop()
        job = scope.launch {
            var fails = 0
            while (isActive) {
                var targetHost = prefs.host
                var targetPort = prefs.port

                // Chưa có IP hoặc đã lỗi >= 2 lần -> tự quét UDP LAN tìm laptop mới
                if (targetHost.isBlank() || fails >= 2) {
                    Hub.update { it.copy(conn = Conn.SEARCHING, message = null) }
                    val found = withContext(Dispatchers.IO) { LanDiscovery.probe(1800) }
                    if (found != null) {
                        targetHost = found.ip
                        targetPort = found.port
                        prefs.host = targetHost
                        prefs.port = targetPort
                        Hub.update { it.copy(host = found.name, hostIp = targetHost) }
                        fails = 0
                    } else if (targetHost.isBlank()) {
                        Hub.update { it.copy(conn = Conn.OFFLINE) }
                        waitRetry(2500L)
                        continue
                    }
                }

                Hub.update { it.copy(conn = Conn.CONNECTING, hostIp = targetHost) }
                val closed = CompletableDeferred<Boolean>()
                val tokenParam = if (prefs.token.isNotBlank()) "?token=${prefs.token}" else ""
                val req = Request.Builder().url("ws://$targetHost:$targetPort/ws$tokenParam").build()
                ws = http.newWebSocket(req, object : WebSocketListener() {
                    override fun onOpen(webSocket: WebSocket, response: Response) {
                        online = true
                        fails = 0
                        Hub.update { it.copy(conn = Conn.ONLINE, message = null, hostIp = targetHost) }
                        sendJson(JSONObject().put("t", "hello").put("device", android.os.Build.MODEL))
                    }

                    override fun onMessage(webSocket: WebSocket, text: String) {
                        handle(text)
                    }

                    override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                        closed.complete(true)
                    }

                    override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                        if (response?.code == 403 || response?.code == 401) {
                            Hub.update { it.copy(message = "Laptop đang bật yêu cầu PIN, hãy bật Kết nối trực tiếp trên laptop") }
                        }
                        closed.complete(false)
                    }
                })

                val wasClean = closed.await()
                online = false
                Hub.update {
                    it.copy(
                        conn = Conn.OFFLINE,
                        status = "idle",
                        listenNow = false,
                        countdown = null,
                        alarm = null,
                    )
                }
                listener.onAlarmEnd()
                if (!wasClean) fails++
                val backoff = (1200L * (1 + fails.coerceAtMost(4))).coerceAtMost(5000L)
                waitRetry(backoff)
            }
        }
    }

    private suspend fun waitRetry(ms: Long) {
        val sig = CompletableDeferred<Unit>()
        retrySignal = sig
        val timer = scope.launch {
            delay(ms)
            sig.complete(Unit)
        }
        sig.await()
        timer.cancel()
        retrySignal = null
    }

    fun retryNow() {
        retrySignal?.complete(Unit)
        if (online) {
            ws?.close(1000, "reconnect")
        }
    }

    fun stop() {
        job?.cancel()
        job = null
        retrySignal?.complete(Unit)
        ws?.close(1000, null)
        ws = null
        online = false
    }

    fun sendJson(o: JSONObject) {
        if (online) ws?.send(o.toString())
    }

    fun sendAudio(buf: ByteArray, len: Int) {
        val sock = ws ?: return
        // Tránh dồn khung âm thanh làm rớt WebSocket khi Wi-Fi chập chờn
        if (online && sock.queueSize() < 96_000L) {
            sock.send(buf.toByteString(0, len))
        }
    }

    private fun handle(text: String) {
        val o = try {
            JSONObject(text)
        } catch (_: Exception) {
            return
        }
        when (o.optString("t")) {
            "config" -> {
                val arr = o.optJSONArray("tiles")
                val tiles = buildList {
                    if (arr != null) for (i in 0 until arr.length()) {
                        val x = arr.getJSONObject(i)
                        add(Tile(x.getString("id"), x.optString("label"), x.optString("icon", "app"), x.optString("group", "app")))
                    }
                }
                val wakeArr = o.optJSONArray("wake")
                val wakes = buildList {
                    if (wakeArr != null) for (i in 0 until wakeArr.length()) add(wakeArr.getString(i))
                }
                Hub.update {
                    it.copy(
                        tiles = tiles,
                        host = o.optString("host", it.host),
                        freeListen = o.optBoolean("free_listen", it.freeListen),
                        wakeWords = wakes.ifEmpty { it.wakeWords },
                    )
                }
            }
            "state" -> Hub.update {
                it.copy(
                    status = o.optString("status", it.status),
                    locked = o.optBoolean("locked", it.locked),
                    mic = o.optBoolean("mic", it.mic),
                    freeListen = o.optBoolean("free_listen", it.freeListen),
                    listenNow = o.optBoolean("listen_now", false),
                )
            }
            "metrics" -> Hub.update {
                val appsArr = o.optJSONArray("audio_apps")
                val audioApps = buildList {
                    if (appsArr != null) for (i in 0 until appsArr.length()) {
                        val x = appsArr.getJSONObject(i)
                        add(AudioApp(x.optString("name"), x.optInt("vol", 100), x.optBoolean("muted", false)))
                    }
                }
                val procsArr = o.optJSONArray("top_procs")
                val topProcs = buildList {
                    if (procsArr != null) for (i in 0 until procsArr.length()) {
                        val x = procsArr.getJSONObject(i)
                        add(TopProc(x.optString("name"), x.optInt("ram_mb", 0)))
                    }
                }
                it.copy(
                    metrics = Metrics(
                        cpu = o.optInt("cpu", it.metrics.cpu),
                        ram = o.optInt("ram", it.metrics.ram),
                        gpu = if (o.isNull("gpu")) null else o.optInt("gpu"),
                        bat = if (o.isNull("bat")) null else o.optInt("bat"),
                        charging = o.optBoolean("charging", false),
                        netKbps = o.optInt("net_kbps", it.metrics.netKbps),
                        diskFreeGb = o.optInt("disk_free_gb", it.metrics.diskFreeGb),
                        active = o.optString("active", it.metrics.active),
                        alwaysOnTop = o.optBoolean("always_on_top", it.metrics.alwaysOnTop),
                        nowPlaying = o.optString("now_playing", it.metrics.nowPlaying),
                        awake = o.optBoolean("awake", it.metrics.awake),
                        brightness = o.optInt("brightness", it.metrics.brightness),
                        pcMicMuted = o.optBoolean("pc_mic_muted", it.metrics.pcMicMuted),
                        outputDevice = o.optString("output_device", it.metrics.outputDevice),
                        audioApps = audioApps,
                        topProcs = topProcs,
                    ),
                )
            }
            "said" -> {
                resultStamp++
                Hub.update { it.copy(said = o.optString("text"), resultLines = emptyList(), summary = "", resultOk = true) }
            }
            "result" -> {
                val arr = o.optJSONArray("lines")
                val lines = buildList { if (arr != null) for (i in 0 until arr.length()) add(arr.getString(i)) }
                val stamp = ++resultStamp
                Hub.update {
                    it.copy(resultLines = lines, summary = o.optString("summary"), resultOk = o.optBoolean("ok", true))
                }
                scope.launch {
                    delay(10_000)
                    if (stamp == resultStamp) {
                        Hub.update { it.copy(said = "", resultLines = emptyList(), summary = "") }
                    }
                }
            }
            "speak" -> listener.onSpeak(
                o.optString("text"),
                o.optString("audio_b64").takeIf { it.isNotBlank() },
            )
            "countdown" -> {
                val action = o.optString("action", "")
                val cd = if (o.isNull("action") || action.isBlank()) null else
                    Countdown(action, o.optInt("total", 8), o.optInt("remaining", 0))
                Hub.update { it.copy(countdown = cd) }
            }
            "alarm" -> {
                Hub.update { it.copy(alarm = o.optString("label", "Nhắc việc")) }
                listener.onAlarm(o.optString("id"), o.optString("label"))
            }
            "alarm_end" -> {
                Hub.update { it.copy(alarm = null) }
                listener.onAlarmEnd()
            }
            "reminders" -> {
                val arr = o.optJSONArray("items")
                val items = buildList {
                    if (arr != null) for (i in 0 until arr.length()) {
                        val x = arr.getJSONObject(i)
                        add(Reminder(x.optString("id"), x.optString("label"), x.optString("at")))
                    }
                }
                Hub.update { it.copy(reminders = items) }
            }
            "error" -> Hub.update { it.copy(message = o.optString("message")) }
        }
    }
}
