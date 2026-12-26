package com.voiceadmin.hub.ui

import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ColorFilter
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.addPathNodes
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp

/** Hệ màu Apple Liquid Glass trên nền đen OLED (#000000) — dịu mắt, kính mờ bắt sáng tinh tế. */
object C {
    val Bg = Color(0xFF000000)
    val S1 = Color(0xFF101114)
    val S2 = Color(0xFF18191D)
    val S3 = Color(0xFF25262B)

    val T1 = Color(0xFFF5F5F7)
    val T2 = Color(0xBAEBEBF5)
    val T3 = Color(0x7AEBEBF5)

    // Bề mặt kính mờ (specular glass sheen)
    val GlassBrush = Brush.verticalGradient(listOf(Color(0x23FFFFFF), Color(0x0EFFFFFF)))
    val GlassSoftBrush = Brush.verticalGradient(listOf(Color(0x18FFFFFF), Color(0x0AFFFFFF)))
    val GlassBorder = Color(0x2EFFFFFF)
    val GlassSoftBorder = Color(0x24FFFFFF)
    val Line = Color(0x1EFFFFFF)

    // Hệ màu Apple System (chỉ dùng cho trạng thái có nghĩa)
    val Green = Color(0xFF30D158)
    val GreenBg = Color(0x3330D158)
    val GreenBorder = Color(0x7830D158)
    val GreenInk = Color(0xFF021A08)
    val GreenText = Color(0xFF7BF29A)

    val Red = Color(0xFFFF453A)
    val RedBg = Color(0x29FF453A)
    val RedBorder = Color(0x66FF453A)
    val RedText = Color(0xFFFF7D75)

    val Accent = Green
    val AccentInk = GreenInk
}

private val PATHS = mapOf(
    "globe" to "M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0 -18|M3 12h18|M12 3a14 14 0 0 1 0 18|M12 3a14 14 0 0 0 0 18",
    "code" to "M8 7l-5 5 5 5|M16 7l5 5 -5 5|M14 4l-4 16",
    "chat" to "M4 5h16v11H9l-5 4z",
    "play" to "M7 5h10a4 4 0 0 1 4 4v6a4 4 0 0 1 -4 4H7a4 4 0 0 1 -4 -4V9a4 4 0 0 1 4 -4z|M10 9.5v5l4.5 -2.5z",
    "app" to "M6 4h12a3 3 0 0 1 3 3v10a3 3 0 0 1 -3 3H6a3 3 0 0 1 -3 -3V7a3 3 0 0 1 3 -3z|M3 9h18",
    "lock" to "M7 11h10a2 2 0 0 1 2 2v5a2 2 0 0 1 -2 2H7a2 2 0 0 1 -2 -2v-5a2 2 0 0 1 2 -2z|M8 11V8a4 4 0 0 1 8 0v3",
    "refresh" to "M20 12a8 8 0 1 1 -2.6 -5.9|M20 4v5h-5",
    "power" to "M12 3v8|M6.3 6.8a8 8 0 1 0 11.4 0",
    "moon" to "M19 14.5A7.5 7.5 0 1 1 9.5 5a6 6 0 0 0 9.5 9.5z",
    "layers" to "M12 3l9 4.5 -9 4.5 -9 -4.5z|M3 12l9 4.5 9 -4.5|M3 16.5l9 4.5 9 -4.5",
    "camera" to "M4 8a2 2 0 0 1 2 -2h2l1.5 -2h5L16 6h2a2 2 0 0 1 2 2v9a2 2 0 0 1 -2 2H6a2 2 0 0 1 -2 -2z|M12 10a3 3 0 1 0 0 6 3 3 0 1 0 0 -6",
    "eye" to "M2 12s3.5 -6 10 -6 10 6 10 6 -3.5 6 -10 6 -10 -6 -10 -6z|M12 9.2a2.8 2.8 0 1 0 0 5.6 2.8 2.8 0 1 0 0 -5.6",
    "pin" to "M12 17v5|M7 3h10l-1.5 6 2.5 3H6l2.5 -3z",
    "headphones" to "M4 14v-2a8 8 0 0 1 16 0v2|M3 13h4v7H3z|M17 13h4v7h-4z",
    "clock" to "M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0 -18|M12 7v5l3 2",
    "bell" to "M6 17v-6a6 6 0 0 1 12 0v6l2 2H4z|M10 21h4",
    "mic" to "M12 3a3 3 0 0 0 -3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0 -3 -3z|M5 11a7 7 0 0 0 14 0|M12 18v3",
    "mic-off" to "M12 3a3 3 0 0 0 -3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0 -3 -3z|M5 11a7 7 0 0 0 14 0|M12 18v3|M4 4l16 16",
    "sliders" to "M4 6h10|M18 6h2|M4 12h4|M12 12h8|M4 18h12|M16 4a2 2 0 1 0 0 4 2 2 0 1 0 0 -4|M10 10a2 2 0 1 0 0 4 2 2 0 1 0 0 -4|M18 16a2 2 0 1 0 0 4 2 2 0 1 0 0 -4",
    "x" to "M6 6l12 12|M18 6L6 18",
    "folder" to "M3 7a2 2 0 0 1 2 -2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1 -2 2H5a2 2 0 0 1 -2 -2z",
    "music" to "M9 18V5l12 -2v13|M9 18a3 3 0 1 1 -6 0 3 3 0 0 1 6 0|M21 16a3 3 0 1 1 -6 0 3 3 0 0 1 6 0",
    "prev" to "M18 6l-8 6 8 6z|M6 6v12",
    "play-pause" to "M6 6l6 6 -6 6z|M15 6v12|M19 6v12",
    "next" to "M6 6l8 6 -8 6z|M18 6v12",
    "vol-down" to "M11 5L6 9H3v6h3l5 4z|M15.5 9.5a3.5 3.5 0 0 1 0 5",
    "vol-mute" to "M11 5L6 9H3v6h3l5 4z|M22 9l-6 6|M16 9l6 6",
    "vol-up" to "M11 5L6 9H3v6h3l5 4z|M15.5 9.5a3.5 3.5 0 0 1 0 5|M18.5 7a7 7 0 0 1 0 10",
    "wifi" to "M5 12.5a10 10 0 0 1 14 0|M8.5 16a5.5 5.5 0 0 1 7 0|M12 19.5h.01",
    "zap" to "M13 3L4 14h7l-1 7 9 -11h-7z",
    "sun" to "M12 8a4 4 0 1 0 0 8 4 4 0 1 0 0 -8|M12 2v2|M12 20v2|M4.9 4.9l1.4 1.4|M17.7 17.7l1.4 1.4|M2 12h2|M20 12h2|M4.9 19.1l1.4 -1.4|M17.7 6.3l1.4 -1.4",
    "monitor-off" to "M3 5h18v11H3z|M8 20h8|M12 16v4|M4 4l16 16",
    "desktop" to "M3 5h18v11H3z|M8 20h8|M12 16v4",
    "terminal" to "M4 6l6 6 -6 6|M12 18h8",
    "download" to "M12 3v12|M7 10l5 5 5 -5|M5 20h14",
)

private val cache = HashMap<String, ImageVector>()

fun lineIcon(name: String): ImageVector = cache.getOrPut(name) {
    val data = PATHS[name] ?: PATHS.getValue("app")
    ImageVector.Builder(name, 24.dp, 24.dp, 24f, 24f).apply {
        for (p in data.split("|")) {
            addPath(
                pathData = addPathNodes(p),
                stroke = SolidColor(Color.White),
                strokeLineWidth = 1.65f,
                strokeLineCap = StrokeCap.Round,
                strokeLineJoin = StrokeJoin.Round,
            )
        }
    }.build()
}

@Composable
fun LineIcon(name: String, tint: Color, size: Dp = 18.dp, modifier: Modifier = Modifier) {
    Image(
        imageVector = lineIcon(name),
        contentDescription = null,
        colorFilter = ColorFilter.tint(tint),
        modifier = modifier.size(size),
    )
}
