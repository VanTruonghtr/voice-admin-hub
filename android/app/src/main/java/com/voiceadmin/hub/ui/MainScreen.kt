package com.voiceadmin.hub.ui

import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.voiceadmin.hub.core.AudioApp
import com.voiceadmin.hub.core.Conn
import com.voiceadmin.hub.core.Hub
import com.voiceadmin.hub.core.OtaState
import com.voiceadmin.hub.core.OtaUpdater
import com.voiceadmin.hub.core.Tile
import com.voiceadmin.hub.core.TopProc
import com.voiceadmin.hub.core.UiState
import com.voiceadmin.hub.core.countdownTitle
import com.voiceadmin.hub.core.statusLabel
import kotlinx.coroutines.delay
import java.time.LocalTime
import java.time.format.DateTimeFormatter

data class BandLayout(
    val topPct: Float = 24f,
    val bottomPct: Float = 22f,
    val sideDp: Float = 28f,
    val edgeDp: Float = 10f,
)

private enum class HubTab { APPS, WINDOW, AUDIO, ADMIN }

private val PillShape = RoundedCornerShape(999.dp)
private val CardShape = RoundedCornerShape(22.dp)
private val TileShape = RoundedCornerShape(20.dp)

@Composable
fun MainScreen(
    s: UiState,
    layout: BandLayout,
    showSafeBorder: Boolean,
    micGranted: Boolean,
    onRequestMic: () -> Unit,
    onOpenSettings: () -> Unit,
) {
    var tab by remember { mutableStateOf(HubTab.APPS) }
    val ota by OtaUpdater.state.collectAsStateCompat()
    val hasOta = ota is OtaState.Available

    BoxWithConstraints(Modifier.fillMaxSize().background(C.Bg)) {
        // Ánh sáng kính mờ cực nhẹ phía sau dải trên và dải dưới (chuẩn Apple Liquid Glass OLED)
        Canvas(Modifier.fillMaxSize()) {
            drawRect(
                Brush.radialGradient(
                    colors = listOf(Color(0x1E9EC8FF), Color.Transparent),
                    center = Offset(size.width * 0.22f, size.height * 0.08f),
                    radius = size.width * 0.42f,
                ),
            )
            drawRect(
                Brush.radialGradient(
                    colors = listOf(Color(0x17B4EED0), Color.Transparent),
                    center = Offset(size.width * 0.78f, size.height * 0.10f),
                    radius = size.width * 0.36f,
                ),
            )
            drawRect(
                Brush.radialGradient(
                    colors = listOf(Color(0x18AFC8F2), Color.Transparent),
                    center = Offset(size.width * 0.50f, size.height * 0.96f),
                    radius = size.width * 0.48f,
                ),
            )
        }

        val totalH = maxHeight
        val topH = (totalH * (layout.topPct / 100f)).coerceAtLeast(74.dp)
        val botH = (totalH * (layout.bottomPct / 100f)).coerceAtLeast(66.dp)
        val side = layout.sideDp.dp
        val edge = layout.edgeDp.dp

        Column(Modifier.fillMaxSize()) {
            // ================= DẢI SẠCH TRÊN (0% - 24%, KHÔNG DÍNH SỌC) =================
            val topMod = Modifier
                .fillMaxWidth()
                .height(topH)
                .padding(start = side, end = side, top = edge, bottom = 4.dp)
                .let { m -> if (showSafeBorder) m.border(1.dp, C.Green, CardShape).padding(4.dp) else m }
            Box(topMod) {
                TopGlassBand(s, tab, micGranted, onRequestMic)
            }

            // ================= VÙNG KHE SẠCH GIỮA 5 SỌC (25% - 77%) =================
            BoxWithConstraints(Modifier.weight(1f).fillMaxWidth()) {
                MiddleGlassLanes(
                    s = s,
                    tab = tab,
                    onTabChange = { tab = it },
                    side = side,
                    midH = maxHeight,
                    showGuide = showSafeBorder,
                )
            }

            // ================= DẢI SẠCH DƯỚI (78% - 100%, FLOATING LIQUID GLASS DOCK) =================
            val botMod = Modifier
                .fillMaxWidth()
                .height(botH)
                .padding(start = side, end = side, top = 4.dp, bottom = edge)
                .let { m -> if (showSafeBorder) m.border(1.dp, C.Green, PillShape).padding(4.dp) else m }
            Box(botMod, contentAlignment = Alignment.Center) {
                BottomGlassDock(s, micGranted, hasOta, onOpenSettings)
            }
        }
    }
}

@Composable
private fun TopGlassBand(
    s: UiState,
    tab: HubTab,
    micGranted: Boolean,
    onRequestMic: () -> Unit,
) {
    val haptic = LocalHapticFeedback.current
    val online = s.conn == Conn.ONLINE
    val apps = s.tiles.filter { it.group != "power" }

    Row(
        Modifier.fillMaxSize(),
        horizontalArrangement = Arrangement.spacedBy(12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        // Thẻ kính mờ Trạng thái / Kết quả / Đếm ngược bên trái
        Column(
            Modifier
                .weight(1.05f)
                .fillMaxHeight()
                .clip(CardShape)
                .background(C.GlassBrush)
                .border(BorderStroke(1.dp, if (s.countdown != null) C.RedBorder else C.GlassBorder), CardShape)
                .padding(horizontal = 15.dp, vertical = 9.dp),
            verticalArrangement = Arrangement.SpaceBetween,
        ) {
            val dot = when {
                s.countdown != null || (tab == HubTab.AUDIO && s.metrics.pcMicMuted) || !s.mic -> C.Red
                online -> C.Green
                else -> C.T3
            }
            val headerText = when {
                s.countdown != null -> if (s.countdown.action == "restart") "Sắp khởi động lại" else "Sắp tắt máy"
                s.alarm != null -> "Nhắc việc"
                !online -> statusLabel(s.status, s.locked, s.conn, s.mic)
                tab == HubTab.WINDOW && s.metrics.active.isNotBlank() -> "Đang chọn · ${s.metrics.active}"
                tab == HubTab.AUDIO -> if (s.metrics.pcMicMuted) "Mic Laptop đang TẮT" else "Mic Laptop đang mở"
                tab == HubTab.ADMIN -> if (s.metrics.awake) "Admin · Giữ máy thức BẬT" else "Admin · ${s.host.ifBlank { "Laptop" }}"
                s.listenNow -> "Đang nghe lệnh"
                else -> statusLabel(s.status, s.locked, s.conn, s.mic)
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    Box(Modifier.size(7.dp).clip(CircleShape).background(dot))
                    Text(headerText, color = C.T2, fontSize = 12.sp, fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
                Text(rememberClock(), color = C.T1, fontSize = 13.sp, fontFamily = FontFamily.Monospace, fontWeight = FontWeight.Medium)
            }

            Box(Modifier.weight(1f).fillMaxWidth(), contentAlignment = Alignment.CenterStart) {
                when {
                    s.countdown != null -> {
                        val cd = s.countdown
                        val frac = if (cd.total > 0) (cd.remaining.toFloat() / cd.total).coerceIn(0f, 1f) else 0f
                        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                Text(countdownTitle(cd.action), color = C.RedText, fontSize = 13.sp)
                                Text("${cd.remaining}s", color = C.T1, fontSize = 20.sp, fontFamily = FontFamily.Monospace, fontWeight = FontWeight.Medium)
                            }
                            Box(Modifier.fillMaxWidth().height(4.dp).clip(PillShape).background(C.S3)) {
                                Box(Modifier.fillMaxWidth(frac).fillMaxHeight().background(C.Red))
                            }
                        }
                    }
                    s.alarm != null -> {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            LineIcon("bell", C.Green, 17.dp)
                            Text(s.alarm, color = C.T1, fontSize = 15.sp, fontWeight = FontWeight.Medium, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        }
                    }
                    !online -> {
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) {
                                Text(
                                    when (s.conn) {
                                        Conn.SEARCHING -> "Đang tự tìm laptop trên Wi-Fi"
                                        Conn.CONNECTING -> "Đang nối tới ${s.hostIp}"
                                        else -> "Chưa thấy laptop trên Wi-Fi"
                                    },
                                    color = C.T1, fontSize = 14.sp, fontWeight = FontWeight.Medium, maxLines = 1,
                                )
                                Text(s.message ?: "Mở start-admin.bat để kết nối thẳng", color = C.T3, fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            }
                            Spacer(Modifier.width(8.dp))
                            WhiteMiniPill("Tìm lại", "refresh") { Hub.retryNow() }
                        }
                    }
                    !micGranted -> {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text("Cấp quyền micro để ra lệnh giọng nói", color = C.T2, fontSize = 13.sp, modifier = Modifier.weight(1f))
                            WhiteMiniPill("Cấp quyền", "mic", onClick = onRequestMic)
                        }
                    }
                    s.hasResult -> {
                        Column(verticalArrangement = Arrangement.spacedBy(1.dp)) {
                            if (s.said.isNotBlank()) Text(s.said, color = C.T2, fontSize = 11.5.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            Text(
                                s.resultLines.joinToString(" \u00B7 ").ifBlank { s.summary },
                                color = if (s.resultOk) C.Green else C.RedText,
                                fontSize = 13.5.sp, fontWeight = FontWeight.Medium, maxLines = 2, overflow = TextOverflow.Ellipsis,
                            )
                        }
                    }
                    s.said.isNotBlank() -> Text(s.said, color = C.T1, fontSize = 14.5.sp, fontWeight = FontWeight.Medium, maxLines = 2, overflow = TextOverflow.Ellipsis)
                    s.status == "thinking" -> Text("Mimi đang nghe hiểu...", color = C.Green, fontSize = 14.sp, fontWeight = FontWeight.Medium)
                    else -> {
                        val m = s.metrics
                        when (tab) {
                            HubTab.AUDIO -> Column(verticalArrangement = Arrangement.spacedBy(1.dp)) {
                                Text("Đang phát: ${m.outputDevice}", color = C.T1, fontSize = 13.5.sp, fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                Text(m.nowPlaying.ifBlank { "Chạm − / + bên dưới để chỉnh âm lượng từng app" }, color = C.T3, fontSize = 11.5.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            }
                            HubTab.ADMIN -> Column(verticalArrangement = Arrangement.spacedBy(1.dp)) {
                                val gpu = if (m.gpu != null) " \u00B7 GPU ${m.gpu}%" else ""
                                val bat = if (m.bat != null) " \u00B7 Pin ${m.bat}%" else ""
                                Text("CPU ${m.cpu}% \u00B7 RAM ${m.ram}%$gpu$bat", color = C.T1, fontSize = 13.sp, fontFamily = FontFamily.Monospace, maxLines = 1)
                                Text("Mạng ${fmtNet(m.netKbps)} \u00B7 Ổ C: còn ${m.diskFreeGb} GB trống", color = C.T3, fontSize = 11.5.sp, fontFamily = FontFamily.Monospace, maxLines = 1)
                            }
                            HubTab.WINDOW -> Column(verticalArrangement = Arrangement.spacedBy(1.dp)) {
                                Text("Quản lý cửa sổ & Không gian làm việc", color = C.T1, fontSize = 14.sp, fontWeight = FontWeight.Medium, maxLines = 1)
                                Text(if (m.alwaysOnTop) "Cửa sổ hiện tại đang được ghim nổi" else "Chia đôi, ghim nổi, đổi màn hình ảo hoặc chụp ảnh", color = C.T3, fontSize = 11.5.sp, maxLines = 1)
                            }
                            HubTab.APPS -> Column(verticalArrangement = Arrangement.spacedBy(1.dp)) {
                                val hint = when {
                                    !s.mic -> "Micro đang tắt"
                                    s.freeListen -> "Mimi đang nghe nè — cứ nói trực tiếp"
                                    else -> "Gọi \u201C${s.wakeWords.firstOrNull() ?: "Mimi ơi"}\u201D hoặc bấm Nói ngay"
                                }
                                Text(hint, color = C.T1, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                val sub = s.reminders.firstOrNull()?.let { "Nhắc việc: ${it.label} lúc ${hhmm(it.at)}" }
                                    ?: s.message
                                    ?: if (s.locked) "Laptop đang khóa (chỉ dùng media, hẹn giờ, nguồn)" else "Chạm Nhìn MH để AI xem lỗi trực tiếp trên laptop"
                                Text(sub, color = if (s.message != null) C.RedText else C.T3, fontSize = 11.5.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            }
                        }
                    }
                }
            }
        }

        // Bên phải dải trên: Dải nút kính mờ thay đổi theo từng Tab
        if (s.countdown != null || s.alarm != null) {
            Box(Modifier.weight(0.8f).fillMaxHeight(), contentAlignment = Alignment.CenterEnd) {
                Text(
                    if (s.countdown != null) "Nói \u201Chủy\u201D hoặc chạm nút đỏ bên dưới" else "Nói \u201Cok rồi\u201D hoặc chạm tắt bên dưới",
                    color = C.T2, fontSize = 13.sp, textAlign = TextAlign.End,
                )
            }
        } else {
            when (tab) {
                HubTab.APPS -> LazyRow(Modifier.weight(1.15f).fillMaxHeight(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    items(apps, key = { it.id }) { t ->
                        GlassTile(t.label, t.icon, enabled = online && !s.locked) {
                            haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                            Hub.tap(t.id)
                        }
                    }
                }
                HubTab.WINDOW -> LazyRow(Modifier.weight(1.15f).fillMaxHeight(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    val itemsList = listOf(
                        Triple("Ẩn\nDesktop", "desktop", "win+d" to false),
                        Triple("Đổi\ncửa sổ", "layers", "alt+tab" to false),
                        Triple("Task\nView", "sliders", "win+tab" to false),
                        Triple("Chụp\nvùng", "camera", "win+shift+s" to false),
                        Triple("Đóng\nAlt+F4", "x", "alt+f4" to true),
                    )
                    items(itemsList, key = { it.first }) { (lbl, ic, pair) ->
                        GlassTile(lbl, ic, enabled = online && !s.locked, danger = pair.second) {
                            haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                            Hub.hotkey(pair.first)
                        }
                    }
                }
                HubTab.AUDIO -> Row(Modifier.weight(1.15f).fillMaxHeight(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    GlassTile(
                        label = if (s.metrics.pcMicMuted) "Mic PC\nĐang tắt" else "Mic PC\nĐang mở",
                        icon = if (s.metrics.pcMicMuted) "mic-off" else "mic",
                        enabled = online,
                        active = !s.metrics.pcMicMuted,
                        danger = s.metrics.pcMicMuted,
                        modifier = Modifier.weight(1f),
                    ) {
                        haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                        Hub.pcMic()
                    }
                    GlassTile("Đổi Loa /\nTai nghe", "headphones", enabled = online, modifier = Modifier.weight(1f)) {
                        haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                        Hub.audioOutput()
                    }
                    GlassTile("Tắt tiếng\ntổng", "vol-mute", enabled = online, modifier = Modifier.weight(1f)) {
                        haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                        Hub.media("mute")
                    }
                }
                HubTab.ADMIN -> LazyRow(Modifier.weight(1.15f).fillMaxHeight(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    item("awake") {
                        GlassTile(if (s.metrics.awake) "Giữ thức\nĐang bật" else "Giữ máy\nthức", "sun", enabled = online, active = s.metrics.awake) {
                            haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                            Hub.awake()
                        }
                    }
                    item("moff") {
                        GlassTile("Tắt màn\nhình", "monitor-off", enabled = online) {
                            haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                            Hub.monitorOff()
                        }
                    }
                    item("explorer") {
                        GlassTile("Restart\nExplorer", "refresh", enabled = online && !s.locked) {
                            haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                            Hub.restartExplorer()
                        }
                    }
                    item("term") {
                        GlassTile("Terminal\nAdmin", "terminal", enabled = online && !s.locked) {
                            haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                            Hub.adminTool("terminal")
                        }
                    }
                    item("tm") {
                        GlassTile("Task\nManager", "sliders", enabled = online && !s.locked) {
                            haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                            Hub.adminTool("taskmgr")
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun MiddleGlassLanes(
    s: UiState,
    tab: HubTab,
    onTabChange: (HubTab) -> Unit,
    side: Dp,
    midH: Dp,
    showGuide: Boolean,
) {
    val haptic = LocalHapticFeedback.current
    val online = s.conn == Conn.ONLINE
    val m = s.metrics

    // Vị trí chính xác từng khe sạch trong mid-band (mid-band = 24%..78% tổng màn hình):
    // Khe 1 (27.5%-36.5% tổng) ≈ top 6% của midH | Khe 3 (52%-61.5% tổng) ≈ top 52% của midH | Khe 4 (65%-75% tổng) ≈ đáy midH
    val l1Top = (midH * 0.06f).coerceAtLeast(8.dp)
    val l3Top = (midH * 0.52f).coerceAtLeast(86.dp)

    Box(Modifier.fillMaxSize()) {
        if (showGuide) {
            Box(Modifier.align(Alignment.Center)) {
                Text("Căn 2 khung xanh trên/dưới né trọn 5 sọc ngang", color = C.T3, fontSize = 12.sp)
            }
        } else {
            when (tab) {
                HubTab.APPS -> {
                    // Khe 1: Thanh kính giám sát phần cứng chi tiết (#22)
                    Box(Modifier.fillMaxWidth().padding(start = side, end = side, top = l1Top), contentAlignment = Alignment.Center) {
                        val gpu = if (m.gpu != null) "  \u00B7  GPU ${m.gpu}%" else ""
                        val bat = if (m.bat != null) "  \u00B7  Pin ${m.bat}%" else ""
                        Row(
                            Modifier
                                .height(28.dp)
                                .clip(PillShape)
                                .background(C.GlassSoftBrush)
                                .border(BorderStroke(1.dp, C.GlassSoftBorder), PillShape)
                                .padding(horizontal = 14.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text(
                                "CPU ${m.cpu}%  \u00B7  RAM ${m.ram}%$gpu$bat  \u00B7  ${fmtNet(m.netKbps)}  \u00B7  Ổ C: ${m.diskFreeGb} GB",
                                color = C.T2, fontSize = 11.sp, fontFamily = FontFamily.Monospace, maxLines = 1, overflow = TextOverflow.Ellipsis,
                            )
                        }
                    }

                    // Tâm màn hình: Sóng giọng nói Apple thanh mảnh + Đang phát (#8)
                    Column(
                        Modifier.align(Alignment.Center).padding(horizontal = side),
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.spacedBy(3.dp),
                    ) {
                        if (online && s.mic && (s.status == "listening" || s.listenNow || s.status == "thinking")) {
                            AppleWave(active = true)
                        } else if (online && s.mic) {
                            AppleWave(active = false)
                        }
                        if (m.nowPlaying.isNotBlank()) {
                            Text("Đang phát: ${m.nowPlaying}", color = C.T3, fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        }
                    }
                }

                HubTab.WINDOW -> {
                    // Khe 1: Chia đôi & Ghim nổi (#2)
                    LaneRow("Bố cục", side, l1Top) {
                        GlassChip("Gắn trái", enabled = online && !s.locked, modifier = Modifier.weight(1f)) { Hub.hotkey("win+left") }
                        GlassChip("Gắn phải", enabled = online && !s.locked, modifier = Modifier.weight(1f)) { Hub.hotkey("win+right") }
                        GlassChip("Phóng to", enabled = online && !s.locked, modifier = Modifier.weight(1f)) { Hub.hotkey("win+up") }
                        GlassChip("Thu nhỏ", enabled = online && !s.locked, modifier = Modifier.weight(1f)) { Hub.hotkey("win+down") }
                        GlassChip(
                            if (m.alwaysOnTop) "Ghim nổi: Bật" else "Ghim nổi",
                            icon = "pin", active = m.alwaysOnTop, enabled = online && !s.locked, modifier = Modifier.weight(1.25f),
                        ) { Hub.alwaysOnTop() }
                    }
                    // Khe 3: Virtual Desktop (#3) + Chụp & Mở ảnh (#21)
                    LaneRow("Màn ảo", side, l3Top) {
                        GlassChip("← Màn ảo trước", enabled = online && !s.locked, modifier = Modifier.weight(1.1f)) { Hub.hotkey("ctrl+win+left") }
                        GlassChip("Màn ảo tiếp →", enabled = online && !s.locked, modifier = Modifier.weight(1.1f)) { Hub.hotkey("ctrl+win+right") }
                        GlassChip("Chụp & Copy", icon = "camera", enabled = online && !s.locked, modifier = Modifier.weight(1f)) { Hub.screenshot() }
                        GlassChip("Mở Ảnh chụp", enabled = online && !s.locked, modifier = Modifier.weight(1f)) { Hub.openFolder("screenshots") }
                    }
                }

                HubTab.AUDIO -> {
                    // Khe 1 & Khe 3: Chỉnh âm lượng từng ứng dụng kiểu EarTrumpet (#5)
                    val row1 = m.audioApps.take(2)
                    val row2 = m.audioApps.drop(2).take(2)
                    LaneRow("App âm 1", side, l1Top) {
                        if (row1.isEmpty()) {
                            GlassChip("Chưa có ứng dụng nào đang phát tiếng", enabled = false, modifier = Modifier.weight(1f)) {}
                        } else {
                            row1.forEach { app -> AppAudioPill(app, enabled = online, modifier = Modifier.weight(1f)) }
                        }
                    }
                    LaneRow("App âm 2", side, l3Top) {
                        if (row2.isEmpty()) {
                            GlassChip(if (row1.isEmpty()) "Mở YouTube, Chrome hoặc Spotify để chỉnh riêng" else "Đang hiện toàn bộ app phát tiếng ở trên", enabled = false, modifier = Modifier.weight(1f)) {}
                        } else {
                            row2.forEach { app -> AppAudioPill(app, enabled = online, modifier = Modifier.weight(1f)) }
                        }
                    }
                }

                HubTab.ADMIN -> {
                    // Khe 1: Độ sáng màn hình laptop (#17)
                    LaneRow("Độ sáng", side, l1Top) {
                        listOf("-15%" to { Hub.brightnessDelta(-15) }, "25%" to { Hub.brightnessLevel(25) }, "50%" to { Hub.brightnessLevel(50) }, "75%" to { Hub.brightnessLevel(75) }, "100%" to { Hub.brightnessLevel(100) }, "+15%" to { Hub.brightnessDelta(15) })
                            .forEach { (lbl, act) ->
                                val isCur = lbl.endsWith("%") && !lbl.startsWith("-") && !lbl.startsWith("+") && lbl.removeSuffix("%").toIntOrNull() == m.brightness
                                GlassChip(lbl, active = isCur, enabled = online, modifier = Modifier.weight(1f)) {
                                    haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                                    act()
                                }
                            }
                    }
                    // Khe 3: Top ứng dụng ngốn RAM/CPU kèm nút Đóng êm (#23)
                    LaneRow("Top RAM", side, l3Top) {
                        val procs = m.topProcs.take(3)
                        if (procs.isEmpty()) {
                            GlassChip("Đang cập nhật tiến trình...", enabled = false, modifier = Modifier.weight(1f)) {}
                        } else {
                            procs.forEach { p -> TopProcPill(p, enabled = online && !s.locked, modifier = Modifier.weight(1f)) }
                        }
                    }
                }
            }
        }

        // Khe 4 (cố định trên mọi tab, giữa sọc 4 & 5): 4 tab Apple Segmented + Nhìn MH (#24) + Chụp+Copy (#21) + Mic PC (#7)
        Row(
            Modifier
                .align(Alignment.BottomCenter)
                .fillMaxWidth()
                .padding(start = side, end = side, bottom = 8.dp)
                .height(32.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Row(
                Modifier
                    .fillMaxHeight()
                    .clip(PillShape)
                    .background(C.GlassSoftBrush)
                    .border(BorderStroke(1.dp, C.GlassSoftBorder), PillShape)
                    .padding(3.dp),
                horizontalArrangement = Arrangement.spacedBy(2.dp),
            ) {
                listOf(HubTab.APPS to "Ứng dụng", HubTab.WINDOW to "Cửa sổ", HubTab.AUDIO to "Âm thanh", HubTab.ADMIN to "Quản trị").forEach { (t, lbl) ->
                    val on = tab == t
                    Box(
                        Modifier
                            .fillMaxHeight()
                            .clip(PillShape)
                            .background(if (on) Color(0x33FFFFFF) else Color.Transparent)
                            .clickable(role = Role.Tab) { onTabChange(t) }
                            .padding(horizontal = 11.dp),
                        contentAlignment = Alignment.Center,
                    ) {
                        Text(lbl, color = if (on) C.T1 else C.T2, fontSize = 11.5.sp, fontWeight = FontWeight.Medium)
                    }
                }
            }

            Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.fillMaxHeight()) {
                MiniGlassAction("Nhìn MH", "eye", active = true, danger = false, enabled = online && !s.locked) {
                    haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                    Hub.vision()
                }
                MiniGlassAction("Chụp+Copy", "camera", active = false, danger = false, enabled = online && !s.locked) {
                    haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                    Hub.screenshot()
                }
                MiniGlassAction(
                    label = if (m.pcMicMuted) "Mic tắt" else "Mic PC",
                    icon = if (m.pcMicMuted) "mic-off" else "mic",
                    active = false,
                    danger = m.pcMicMuted,
                    enabled = online,
                ) {
                    haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                    Hub.pcMic()
                }
            }
        }
    }
}

@Composable
private fun BottomGlassDock(
    s: UiState,
    micGranted: Boolean,
    hasOta: Boolean,
    onOpenSettings: () -> Unit,
) {
    val haptic = LocalHapticFeedback.current
    val online = s.conn == Conn.ONLINE

    if (s.countdown != null) {
        Row(
            Modifier
                .fillMaxSize()
                .clip(PillShape)
                .background(C.Red)
                .clickable(role = Role.Button) {
                    haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                    Hub.cancel()
                },
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.Center,
        ) {
            LineIcon("x", Color(0xFF1F0402), 20.dp)
            Spacer(Modifier.width(8.dp))
            Text("Hủy ngay (${s.countdown.remaining}s)", color = Color(0xFF1F0402), fontSize = 17.sp, fontWeight = FontWeight.SemiBold)
        }
        return
    }

    if (s.alarm != null) {
        Row(
            Modifier
                .fillMaxSize()
                .clip(PillShape)
                .background(C.T1)
                .clickable(role = Role.Button) { Hub.dismiss() },
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.Center,
        ) {
            LineIcon("bell", Color.Black, 20.dp)
            Spacer(Modifier.width(8.dp))
            Text("Tắt báo thức", color = Color.Black, fontSize = 17.sp, fontWeight = FontWeight.SemiBold)
        }
        return
    }

    val power = s.tiles.filter { it.group == "power" }
    val talkActive = s.listenNow || s.status == "listening"

    Row(Modifier.fillMaxSize(), horizontalArrangement = Arrangement.spacedBy(9.dp), verticalAlignment = Alignment.CenterVertically) {
        // Cụm 1: Giọng nói & Cài đặt (Liquid Glass Pill)
        Row(
            Modifier
                .fillMaxHeight()
                .clip(PillShape)
                .background(C.GlassBrush)
                .border(BorderStroke(1.dp, C.GlassBorder), PillShape)
                .padding(4.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(3.dp),
        ) {
            Row(
                Modifier
                    .fillMaxHeight()
                    .clip(PillShape)
                    .background(if (talkActive) C.Green else C.T1)
                    .alpha(if (online && micGranted) 1f else 0.45f)
                    .clickable(enabled = online && micGranted, role = Role.Button) {
                        haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                        Hub.listenNow()
                    }
                    .padding(horizontal = 14.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                val ink = if (talkActive) C.GreenInk else Color.Black
                LineIcon("mic", ink, 16.dp)
                Spacer(Modifier.width(5.dp))
                Text(if (talkActive) "Đang nghe" else "Nói ngay", color = ink, fontSize = 12.5.sp, fontWeight = FontWeight.SemiBold, maxLines = 1)
            }
            Row(
                Modifier
                    .fillMaxHeight()
                    .clip(PillShape)
                    .background(if (s.freeListen) C.GreenBg else Color.Transparent)
                    .alpha(if (online) 1f else 0.4f)
                    .clickable(enabled = online, role = Role.Button) {
                        haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                        Hub.setFreeListen(!s.freeListen)
                    }
                    .padding(horizontal = 10.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                LineIcon("zap", if (s.freeListen) C.GreenText else C.T2, 14.dp)
                Spacer(Modifier.width(4.dp))
                Text(if (s.freeListen) "Tự do" else "Từ khóa", color = if (s.freeListen) C.GreenText else C.T1, fontSize = 12.sp, maxLines = 1)
            }
            Box(
                Modifier
                    .width(38.dp)
                    .fillMaxHeight()
                    .clip(PillShape)
                    .background(if (!s.mic) C.RedBg else Color.Transparent)
                    .clickable(role = Role.Button, onClickLabel = "Micro điện thoại") {
                        haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                        Hub.setMic(!s.mic)
                    },
                contentAlignment = Alignment.Center,
            ) {
                LineIcon(if (s.mic) "mic" else "mic-off", if (s.mic) C.T1 else C.RedText, 17.dp)
            }
            Box(
                Modifier
                    .width(38.dp)
                    .fillMaxHeight()
                    .clip(PillShape)
                    .clickable(role = Role.Button, onClickLabel = "Cài đặt và OTA", onClick = onOpenSettings),
                contentAlignment = Alignment.Center,
            ) {
                LineIcon("sliders", C.T1, 17.dp)
                if (hasOta) {
                    Box(Modifier.align(Alignment.TopEnd).padding(top = 6.dp, end = 6.dp).size(7.dp).clip(CircleShape).background(C.Green))
                }
            }
        }

        // Cụm 2: Media mở rộng ±10s & Âm lượng (#8)
        Row(
            Modifier
                .weight(1f)
                .fillMaxHeight()
                .clip(PillShape)
                .background(C.GlassBrush)
                .border(BorderStroke(1.dp, C.GlassBorder), PillShape)
                .alpha(if (online) 1f else 0.35f)
                .padding(horizontal = 4.dp, vertical = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            DockMediaIcon("prev", "Bài trước", online, Modifier.weight(1f)) { Hub.media("prev") }
            DockMediaText("-10s", online, Modifier.weight(1f)) { Hub.seek(-10) }
            DockMediaIcon("play-pause", "Phát hoặc dừng", online, Modifier.weight(1f)) { Hub.media("play_pause") }
            DockMediaText("+10s", online, Modifier.weight(1f)) { Hub.seek(10) }
            DockMediaIcon("next", "Bài tiếp", online, Modifier.weight(1f)) { Hub.media("next") }
            DockMediaIcon("vol-down", "Giảm tiếng", online, Modifier.weight(1f)) { Hub.media("volume_down") }
            DockMediaIcon("vol-mute", "Tắt tiếng", online, Modifier.weight(1f)) { Hub.media("mute") }
            DockMediaIcon("vol-up", "Tăng tiếng", online, Modifier.weight(1f)) { Hub.media("volume_up") }
        }

        // Cụm 3: Nguồn (Liquid Glass rounded capsule)
        Row(
            Modifier
                .fillMaxHeight()
                .clip(CardShape)
                .background(C.GlassBrush)
                .border(BorderStroke(1.dp, C.GlassBorder), CardShape)
                .alpha(if (online) 1f else 0.35f)
                .padding(4.dp),
            horizontalArrangement = Arrangement.spacedBy(4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            power.forEach { t ->
                val warn = t.id == "power-shutdown" || t.id == "power-restart"
                val lbl = when (t.id) {
                    "power-restart" -> "Khởi động"
                    "power-shutdown" -> "Tắt máy"
                    "power-lock" -> "Khóa"
                    "power-sleep" -> "Ngủ"
                    else -> t.label
                }
                val shape = RoundedCornerShape(17.dp)
                Column(
                    Modifier
                        .width(if (warn) 58.dp else 46.dp)
                        .fillMaxHeight()
                        .clip(shape)
                        .background(if (warn) C.RedBg else Color.Transparent)
                        .let { m -> if (warn) m.border(BorderStroke(1.dp, C.RedBorder), shape) else m }
                        .clickable(enabled = online, role = Role.Button) {
                            haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                            Hub.tap(t.id)
                        },
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.Center,
                ) {
                    LineIcon(t.icon, if (warn) C.RedText else C.T1, 16.dp)
                    Text(lbl, color = if (warn) C.RedText else C.T2, fontSize = 9.5.sp, maxLines = 1)
                }
            }
        }
    }
}

@Composable
private fun LaneRow(label: String, side: Dp, topPad: Dp, content: @Composable androidx.compose.foundation.layout.RowScope.() -> Unit) {
    Row(
        Modifier.fillMaxWidth().padding(start = side, end = side, top = topPad).height(32.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Text(label, color = C.T3, fontSize = 11.5.sp, fontWeight = FontWeight.Medium, modifier = Modifier.width(64.dp), maxLines = 1)
        Row(Modifier.weight(1f).fillMaxHeight(), horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically, content = content)
    }
}

@Composable
private fun GlassTile(
    label: String,
    icon: String,
    enabled: Boolean,
    active: Boolean = false,
    danger: Boolean = false,
    modifier: Modifier = Modifier,
    onClick: () -> Unit,
) {
    val border = when {
        danger -> C.RedBorder
        active -> C.GreenBorder
        else -> C.GlassBorder
    }
    Column(
        modifier
            .width(82.dp)
            .fillMaxHeight()
            .clip(TileShape)
            .let { m ->
                when {
                    danger -> m.background(C.RedBg)
                    active -> m.background(C.GreenBg)
                    else -> m.background(C.GlassBrush)
                }
            }
            .border(BorderStroke(1.dp, border), TileShape)
            .alpha(if (enabled) 1f else 0.34f)
            .clickable(enabled = enabled, role = Role.Button, onClick = onClick)
            .padding(horizontal = 4.dp, vertical = 5.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        val ink = when {
            danger -> C.RedText
            active -> C.GreenText
            else -> C.T1
        }
        LineIcon(icon, ink, 17.dp)
        Spacer(Modifier.height(4.dp))
        Text(label, color = ink, fontSize = 10.5.sp, lineHeight = 12.5.sp, textAlign = TextAlign.Center, maxLines = 2, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
private fun GlassChip(
    label: String,
    icon: String? = null,
    active: Boolean = false,
    enabled: Boolean = true,
    modifier: Modifier = Modifier,
    onClick: () -> Unit,
) {
    Row(
        modifier
            .fillMaxHeight()
            .clip(PillShape)
            .let { m -> if (active) m.background(C.GreenBg) else m.background(C.GlassSoftBrush) }
            .border(BorderStroke(1.dp, if (active) C.GreenBorder else C.GlassSoftBorder), PillShape)
            .alpha(if (enabled) 1f else 0.4f)
            .clickable(enabled = enabled, role = Role.Button, onClick = onClick)
            .padding(horizontal = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.Center,
    ) {
        val ink = if (active) C.GreenText else C.T1
        if (icon != null) {
            LineIcon(icon, ink, 14.dp)
            Spacer(Modifier.width(5.dp))
        }
        Text(label, color = ink, fontSize = 11.5.sp, fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
private fun AppAudioPill(app: AudioApp, enabled: Boolean, modifier: Modifier) {
    val haptic = LocalHapticFeedback.current
    Row(
        modifier
            .fillMaxHeight()
            .clip(PillShape)
            .background(C.GlassSoftBrush)
            .border(BorderStroke(1.dp, if (app.muted) C.RedBorder else C.GlassSoftBorder), PillShape)
            .alpha(if (enabled) 1f else 0.38f)
            .padding(horizontal = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween,
    ) {
        Text(
            "${app.name} \u00B7 ${if (app.muted) "Tắt" else "${app.vol}%"}",
            color = if (app.muted) C.RedText else C.T1,
            fontSize = 11.5.sp,
            fontFamily = FontFamily.Monospace,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.weight(1f),
        )
        Row(horizontalArrangement = Arrangement.spacedBy(5.dp), verticalAlignment = Alignment.CenterVertically) {
            SmallCircleBtn("−", enabled) { haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove); Hub.appVol(app.name, delta = -15) }
            SmallCircleBtn("×", enabled, danger = app.muted) { haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove); Hub.appVol(app.name, mute = true) }
            SmallCircleBtn("+", enabled) { haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove); Hub.appVol(app.name, delta = 15) }
        }
    }
}

@Composable
private fun TopProcPill(proc: TopProc, enabled: Boolean, modifier: Modifier) {
    val haptic = LocalHapticFeedback.current
    val memTxt = if (proc.ramMb >= 1024) String.format("%.1fG", proc.ramMb / 1024f) else "${proc.ramMb}M"
    Row(
        modifier
            .fillMaxHeight()
            .clip(PillShape)
            .background(C.GlassSoftBrush)
            .border(BorderStroke(1.dp, C.GlassSoftBorder), PillShape)
            .alpha(if (enabled) 1f else 0.38f)
            .padding(start = 10.dp, end = 5.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween,
    ) {
        Text(
            "${proc.name} \u00B7 $memTxt",
            color = C.T1, fontSize = 11.sp, fontFamily = FontFamily.Monospace,
            maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f),
        )
        Box(
            Modifier
                .height(22.dp)
                .clip(PillShape)
                .background(C.RedBg)
                .border(BorderStroke(1.dp, C.RedBorder), PillShape)
                .clickable(enabled = enabled, role = Role.Button) {
                    haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                    Hub.closeApp(proc.name)
                }
                .padding(horizontal = 9.dp),
            contentAlignment = Alignment.Center,
        ) {
            Text("Đóng", color = C.RedText, fontSize = 10.5.sp, fontWeight = FontWeight.Medium)
        }
    }
}

@Composable
private fun SmallCircleBtn(label: String, enabled: Boolean, danger: Boolean = false, onClick: () -> Unit) {
    Box(
        Modifier
            .size(22.dp)
            .clip(CircleShape)
            .background(if (danger) C.RedBg else Color(0x1CFFFFFF))
            .clickable(enabled = enabled, role = Role.Button, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        Text(label, color = if (danger) C.RedText else C.T1, fontSize = 12.sp, fontWeight = FontWeight.Medium)
    }
}

@Composable
private fun MiniGlassAction(label: String, icon: String, active: Boolean, danger: Boolean, enabled: Boolean, onClick: () -> Unit) {
    val border = when {
        danger -> C.RedBorder
        active -> C.GreenBorder
        else -> C.GlassSoftBorder
    }
    val ink = when {
        danger -> C.RedText
        active -> C.GreenText
        else -> C.T1
    }
    Row(
        Modifier
            .fillMaxHeight()
            .clip(PillShape)
            .let { m ->
                when {
                    danger -> m.background(C.RedBg)
                    active -> m.background(C.GreenBg)
                    else -> m.background(C.GlassSoftBrush)
                }
            }
            .border(BorderStroke(1.dp, border), PillShape)
            .alpha(if (enabled) 1f else 0.35f)
            .clickable(enabled = enabled, role = Role.Button, onClick = onClick)
            .padding(horizontal = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(5.dp),
    ) {
        LineIcon(icon, ink, 14.dp)
        Text(label, color = ink, fontSize = 11.sp, fontWeight = FontWeight.Medium, maxLines = 1)
    }
}

@Composable
private fun DockMediaIcon(icon: String, desc: String, enabled: Boolean, modifier: Modifier, onClick: () -> Unit) {
    Box(
        modifier.fillMaxHeight().clip(PillShape).clickable(enabled = enabled, role = Role.Button, onClickLabel = desc, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) { LineIcon(icon, C.T1, 16.dp) }
}

@Composable
private fun DockMediaText(label: String, enabled: Boolean, modifier: Modifier, onClick: () -> Unit) {
    Box(
        modifier.fillMaxHeight().clip(PillShape).clickable(enabled = enabled, role = Role.Button, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) { Text(label, color = C.T2, fontSize = 10.sp, fontFamily = FontFamily.Monospace, fontWeight = FontWeight.Medium) }
}

@Composable
private fun WhiteMiniPill(label: String, icon: String, onClick: () -> Unit) {
    Row(
        Modifier.height(34.dp).clip(PillShape).background(C.T1).clickable(role = Role.Button, onClick = onClick).padding(horizontal = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        LineIcon(icon, Color.Black, 14.dp)
        Spacer(Modifier.width(5.dp))
        Text(label, color = Color.Black, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
    }
}

@Composable
private fun AppleWave(active: Boolean) {
    val level by Hub.level.collectAsStateCompat()
    val t = rememberInfiniteTransition(label = "apple-wave")
    val phase by t.animateFloat(
        0f, 6.2832f,
        infiniteRepeatable(tween(1300, easing = LinearEasing), RepeatMode.Restart),
        label = "phase",
    )
    val bars = 18
    Canvas(Modifier.width(170.dp).height(28.dp)) {
        val gap = 5.dp.toPx()
        val w = 3.5.dp.toPx()
        val totalW = bars * w + (bars - 1) * gap
        val startX = ((size.width - totalW) / 2f).coerceAtLeast(0f)
        val brush = Brush.verticalGradient(listOf(C.T1, C.Green))
        for (i in 0 until bars) {
            val x = startX + i * (w + gap)
            val norm = i.toFloat() / (bars - 1)
            val env = kotlin.math.sin(norm * kotlin.math.PI).toFloat()
            val amp = if (active) {
                val shape = 0.35f + 0.65f * kotlin.math.abs(kotlin.math.sin(phase + i * 0.55f))
                (0.18f + 0.82f * level) * shape * (0.35f + 0.65f * env)
            } else {
                (0.08f + 0.45f * level) * (0.3f + 0.7f * env)
            }
            val h = (size.height * amp).coerceAtLeast(3.dp.toPx())
            drawRoundRect(
                brush = brush,
                topLeft = Offset(x, (size.height - h) / 2f),
                size = Size(w, h),
                cornerRadius = CornerRadius(w / 2f, w / 2f),
                alpha = if (active || level > 0.14f) 0.92f else 0.35f,
            )
        }
    }
}

private fun hhmm(iso: String): String = if (iso.length >= 16) iso.substring(11, 16) else iso
private fun fmtNet(kbps: Int): String = if (kbps >= 1024) String.format("%.1f MB/s", kbps / 1024f) else "$kbps KB/s"

@Composable
private fun rememberClock(): String {
    val fmt = DateTimeFormatter.ofPattern("HH:mm")
    val v by produceState(LocalTime.now().format(fmt)) {
        while (true) {
            value = LocalTime.now().format(fmt)
            delay(10_000)
        }
    }
    return v
}
