package com.voiceadmin.hub.core

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.update
import org.json.JSONObject

data class Tile(val id: String, val label: String, val icon: String, val group: String)
data class Countdown(val action: String, val total: Int, val remaining: Int)
data class Reminder(val id: String, val label: String, val at: String)
data class AudioApp(val name: String, val vol: Int, val muted: Boolean)
data class TopProc(val name: String, val ramMb: Int)

data class Metrics(
    val cpu: Int = 0,
    val ram: Int = 0,
    val gpu: Int? = null,
    val bat: Int? = null,
    val charging: Boolean = false,
    val netKbps: Int = 0,
    val diskFreeGb: Int = 0,
    val active: String = "",
    val alwaysOnTop: Boolean = false,
    val nowPlaying: String = "",
    val awake: Boolean = false,
    val brightness: Int = 70,
    val pcMicMuted: Boolean = false,
    val outputDevice: String = "Loa Laptop",
    val audioApps: List<AudioApp> = emptyList(),
    val topProcs: List<TopProc> = emptyList(),
)

enum class Conn { SEARCHING, CONNECTING, ONLINE, OFFLINE }

data class UiState(
    val conn: Conn = Conn.SEARCHING,
    val status: String = "idle",
    val locked: Boolean = false,
    val mic: Boolean = true,
    val freeListen: Boolean = true,
    val listenNow: Boolean = false,
    val said: String = "",
    val resultLines: List<String> = emptyList(),
    val summary: String = "",
    val resultOk: Boolean = true,
    val tiles: List<Tile> = emptyList(),
    val host: String = "",
    val hostIp: String = "",
    val wakeWords: List<String> = listOf("mimi", "mi mi", "mimi ơi", "trợ lý"),
    val metrics: Metrics = Metrics(),
    val countdown: Countdown? = null,
    val alarm: String? = null,
    val reminders: List<Reminder> = emptyList(),
    val message: String? = null,
) {
    val hasResult: Boolean get() = resultLines.isNotEmpty() || summary.isNotBlank()
    val isActiveUi: Boolean
        get() = status != "idle" || hasResult || countdown != null || alarm != null || listenNow
}

/** Trạng thái dùng chung giữa Service (kết nối, micro) và giao diện Apple Liquid Glass. */
object Hub {
    val state = MutableStateFlow(UiState())
    val level = MutableStateFlow(0f)

    @Volatile
    var client: HubClient? = null

    fun update(f: (UiState) -> UiState) = state.update(f)

    fun tap(id: String) = send(JSONObject().put("t", "tap").put("id", id))
    fun media(action: String) = send(JSONObject().put("t", "media").put("action", action))
    fun seek(seconds: Int) = send(JSONObject().put("t", "seek").put("seconds", seconds))
    fun hotkey(keys: String) = send(JSONObject().put("t", "hotkey").put("keys", keys))
    fun alwaysOnTop() = send(JSONObject().put("t", "always_on_top"))
    fun appVol(name: String, delta: Int? = null, mute: Boolean = false) {
        val o = JSONObject().put("t", "app_vol").put("name", name).put("mute", mute)
        if (delta != null) o.put("delta", delta)
        send(o)
    }
    fun audioOutput() = send(JSONObject().put("t", "audio_output"))
    fun pcMic() = send(JSONObject().put("t", "pc_mic"))
    fun restartExplorer() = send(JSONObject().put("t", "restart_explorer"))
    fun awake() = send(JSONObject().put("t", "awake"))
    fun closeApp(name: String) = send(JSONObject().put("t", "close_app").put("name", name))
    fun adminTool(tool: String) = send(JSONObject().put("t", "admin_tool").put("tool", tool))
    fun openFolder(target: String) = send(JSONObject().put("t", "open_folder").put("target", target))
    fun brightnessLevel(level: Int) = send(JSONObject().put("t", "brightness").put("level", level))
    fun brightnessDelta(delta: Int) = send(JSONObject().put("t", "brightness").put("delta", delta))
    fun monitorOff() = send(JSONObject().put("t", "monitor_off"))
    fun screenshot() = send(JSONObject().put("t", "screenshot"))
    fun vision(question: String = "") = send(JSONObject().put("t", "vision").put("question", question))
    fun cancel() = send(JSONObject().put("t", "cancel"))
    fun dismiss() = send(JSONObject().put("t", "dismiss"))

    fun listenNow() {
        update { it.copy(mic = true, listenNow = true, status = "listening") }
        send(JSONObject().put("t", "listen_now"))
    }

    fun setFreeListen(on: Boolean) {
        update { it.copy(freeListen = on) }
        send(JSONObject().put("t", "free_listen").put("on", on))
    }

    fun setMic(on: Boolean) {
        update { it.copy(mic = on) }
        send(JSONObject().put("t", "mic").put("on", on))
    }

    fun retryNow() {
        client?.retryNow()
    }

    private fun send(o: JSONObject) {
        client?.sendJson(o)
    }
}
