package com.voiceadmin.hub.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.voiceadmin.hub.BuildConfig
import com.voiceadmin.hub.core.Hub
import com.voiceadmin.hub.core.OtaState
import com.voiceadmin.hub.core.OtaUpdater
import com.voiceadmin.hub.core.Prefs
import kotlinx.coroutines.launch

/** Logo vòng hở + 3 vạch xanh lá Apple (khung 96). */
@Composable
fun LogoMark(size: Dp) {
    Canvas(Modifier.size(size)) {
        val k = this.size.width / 96f
        val ring = Path().apply {
            val rect = Rect(Offset(15f * k, 15f * k), Size(66f * k, 66f * k))
            arcTo(rect, -60f, 300f, true)
        }
        drawPath(ring, C.T1, style = Stroke(width = 7f * k, cap = StrokeCap.Round))
        val w = 7f * k
        drawLine(C.Green, Offset(36f * k, 42f * k), Offset(36f * k, 54f * k), strokeWidth = w, cap = StrokeCap.Round)
        drawLine(C.Green, Offset(48f * k, 28f * k), Offset(48f * k, 68f * k), strokeWidth = w, cap = StrokeCap.Round)
        drawLine(C.Green, Offset(60f * k, 38f * k), Offset(60f * k, 58f * k), strokeWidth = w, cap = StrokeCap.Round)
    }
}

/** Hộp Cài đặt Liquid Glass: Né sọc · Kết nối · Cập nhật OTA từ GitHub. */
@Composable
fun SettingsDialog(
    prefs: Prefs,
    onLayoutChange: (BandLayout) -> Unit,
    onAutoDimChange: (Boolean) -> Unit,
    onClose: () -> Unit,
) {
    var tab by remember { mutableStateOf(0) } // 0: Né sọc, 1: Kết nối, 2: OTA
    var topPct by remember { mutableStateOf(prefs.topBandPct) }
    var botPct by remember { mutableStateOf(prefs.bottomBandPct) }
    var sideDp by remember { mutableStateOf(prefs.sideInsetDp) }
    var edgeDp by remember { mutableStateOf(prefs.edgeInsetDp) }
    var host by remember { mutableStateOf(prefs.host) }
    var autoDim by remember { mutableStateOf(prefs.autoDim) }
    val ota by OtaUpdater.state.collectAsStateCompat()
    val scope = rememberCoroutineScope()
    val ctx = LocalContext.current

    fun applyLayout(tp: Float, bp: Float, sd: Float, ed: Float) {
        topPct = tp; botPct = bp; sideDp = sd; edgeDp = ed
        prefs.topBandPct = tp; prefs.bottomBandPct = bp; prefs.sideInsetDp = sd; prefs.edgeInsetDp = ed
        onLayoutChange(BandLayout(tp, bp, sd, ed))
    }

    Dialog(
        onDismissRequest = onClose,
        properties = DialogProperties(usePlatformDefaultWidth = false),
    ) {
        Column(
            Modifier
                .width(460.dp)
                .clip(RoundedCornerShape(24.dp))
                .background(C.S1.copy(alpha = 0.95f))
                .border(BorderStroke(1.dp, C.GlassBorder), RoundedCornerShape(24.dp))
                .padding(20.dp)
                .verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                Text("Cài đặt", color = C.T1, fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
                Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    TabChip("Né sọc", tab == 0) { tab = 0 }
                    TabChip("Kết nối", tab == 1) { tab = 1 }
                    TabChip(if (ota is OtaState.Available) "OTA · Mới" else "OTA", tab == 2) { tab = 2 }
                }
            }

            when (tab) {
                0 -> {
                    Text("Căn 2 khung viền xanh phía sau nằm trên sọc đầu và dưới sọc cuối.", color = C.T3, fontSize = 12.sp)
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        PresetChip("K50 Pro chuẩn", Modifier.weight(1f)) { applyLayout(24f, 22f, 28f, 10f) }
                        PresetChip("Gọn hơn", Modifier.weight(1f)) { applyLayout(21f, 20f, 32f, 8f) }
                        PresetChip("Rộng hơn", Modifier.weight(1f)) { applyLayout(28f, 25f, 24f, 10f) }
                    }
                    SliderRow("Dải trên", topPct, 16f..40f, "%") { applyLayout(it, botPct, sideDp, edgeDp) }
                    SliderRow("Dải dưới", botPct, 16f..38f, "%") { applyLayout(topPct, it, sideDp, edgeDp) }
                    SliderRow("Lề ngang", sideDp, 12f..96f, "dp") { applyLayout(topPct, botPct, it, edgeDp) }
                    SliderRow("Lề mép", edgeDp, 4f..32f, "dp") { applyLayout(topPct, botPct, sideDp, it) }
                }
                1 -> {
                    Text("Mặc định app tự tìm laptop trên Wi-Fi. Chỉ nhập IP khi mạng chặn tự tìm.", color = C.T3, fontSize = 12.sp)
                    OutlinedTextField(
                        value = host,
                        onValueChange = { host = it.trim() },
                        singleLine = true,
                        label = { Text("IP laptop (để trống = tự tìm)") },
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(14.dp),
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedTextColor = C.T1, unfocusedTextColor = C.T1,
                            focusedBorderColor = C.Green, unfocusedBorderColor = C.GlassBorder,
                            focusedLabelColor = C.Green, unfocusedLabelColor = C.T3, cursorColor = C.Green,
                        ),
                    )
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text("Tự giảm sáng OLED khi chờ", color = C.T1, fontSize = 14.sp)
                            Text("Giữ màn hình mát khi bật liên tục", color = C.T3, fontSize = 12.sp)
                        }
                        Switch(
                            checked = autoDim,
                            onCheckedChange = { autoDim = it; prefs.autoDim = it; onAutoDimChange(it) },
                            colors = SwitchDefaults.colors(
                                checkedThumbColor = Color.White, checkedTrackColor = C.Green,
                                uncheckedThumbColor = C.T2, uncheckedTrackColor = C.S3,
                            ),
                        )
                    }
                }
                2 -> {
                    Text("Phiên bản hiện tại: v${BuildConfig.VERSION_NAME} (code ${BuildConfig.VERSION_CODE})", color = C.T1, fontSize = 14.sp, fontWeight = FontWeight.Medium)
                    Text("Nguồn OTA: github.com/VanTruonghtr/voice-admin-hub", color = C.T3, fontSize = 12.sp)
                    when (val st = ota) {
                        OtaState.Idle -> Text("Chạm Kiểm tra để tìm bản cập nhật mới từ GitHub.", color = C.T2, fontSize = 13.sp)
                        OtaState.Checking -> Text("Đang kiểm tra bản mới trên GitHub...", color = C.GreenText, fontSize = 13.sp)
                        OtaState.UpToDate -> Text("Bạn đang dùng phiên bản mới nhất.", color = C.GreenText, fontSize = 13.sp)
                        is OtaState.Downloading -> Text("Đang tải bản cập nhật: ${st.percent}%...", color = C.GreenText, fontSize = 13.sp)
                        is OtaState.Error -> Text(st.message, color = C.RedText, fontSize = 13.sp)
                        is OtaState.Available -> {
                            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                Text("Có bản mới: v${st.info.versionName}", color = C.GreenText, fontSize = 14.sp, fontWeight = FontWeight.SemiBold)
                                if (st.info.notes.isNotBlank()) Text(st.info.notes, color = C.T2, fontSize = 12.sp)
                            }
                        }
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        DialogButton("Kiểm tra", Modifier.weight(1f), primary = false) {
                            scope.launch { OtaUpdater.check(silent = false) }
                        }
                        if (ota is OtaState.Available) {
                            val info = (ota as OtaState.Available).info
                            DialogButton("Tải & Cài ngay", Modifier.weight(1f), primary = true) {
                                scope.launch { OtaUpdater.downloadAndInstall(ctx, info) }
                            }
                        }
                    }
                }
            }

            Spacer(Modifier.height(2.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (tab == 1) {
                    DialogButton("Tự tìm lại", Modifier.weight(1f), primary = false) {
                        host = ""; prefs.host = ""; Hub.retryNow(); onClose()
                    }
                }
                DialogButton("Xong", Modifier.weight(1f), primary = true) {
                    if (tab == 1 && host != prefs.host) {
                        prefs.host = host; Hub.retryNow()
                    }
                    onClose()
                }
            }
        }
    }
}

@Composable
private fun TabChip(label: String, selected: Boolean, onClick: () -> Unit) {
    val shape = RoundedCornerShape(999.dp)
    Box(
        Modifier
            .height(32.dp)
            .clip(shape)
            .background(if (selected) Color(0x33FFFFFF) else Color(0x14FFFFFF))
            .border(BorderStroke(1.dp, if (selected) C.GlassBorder else Color.Transparent), shape)
            .clickable(role = Role.Tab, onClick = onClick)
            .padding(horizontal = 12.dp),
        contentAlignment = Alignment.Center,
    ) { Text(label, color = if (selected) C.T1 else C.T2, fontSize = 12.sp, fontWeight = FontWeight.Medium) }
}

@Composable
private fun PresetChip(label: String, modifier: Modifier, onClick: () -> Unit) {
    val shape = RoundedCornerShape(999.dp)
    Box(
        modifier
            .height(34.dp)
            .clip(shape)
            .background(C.GlassSoftBrush)
            .border(BorderStroke(1.dp, C.GlassSoftBorder), shape)
            .clickable(role = Role.Button, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) { Text(label, color = C.T1, fontSize = 12.sp) }
}

@Composable
private fun SliderRow(label: String, value: Float, range: ClosedFloatingPointRange<Float>, unit: String, onChange: (Float) -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(label, color = C.T2, fontSize = 12.sp, modifier = Modifier.width(62.dp))
        Slider(
            value = value, onValueChange = onChange, valueRange = range, modifier = Modifier.weight(1f),
            colors = SliderDefaults.colors(thumbColor = C.T1, activeTrackColor = C.Green, inactiveTrackColor = C.S3),
        )
        Text("${value.toInt()}$unit", color = C.T2, fontSize = 12.sp, modifier = Modifier.width(38.dp))
    }
}

@Composable
private fun DialogButton(label: String, modifier: Modifier, primary: Boolean, onClick: () -> Unit) {
    val shape = RoundedCornerShape(999.dp)
    Box(
        modifier
            .heightIn(min = 42.dp)
            .clip(shape)
            .background(if (primary) C.T1 else C.S2)
            .border(BorderStroke(1.dp, if (primary) Color.Transparent else C.GlassBorder), shape)
            .clickable(role = Role.Button, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) { Text(label, color = if (primary) Color.Black else C.T1, fontSize = 14.sp, fontWeight = FontWeight.SemiBold) }
}
