package com.voiceadmin.hub.core

import android.content.Context
import android.content.SharedPreferences

/** Lưu IP gần nhất (tự tìm được hoặc nhập tay), cấu hình vùng né sọc ngang K50 Pro và tự giảm sáng OLED. */
class Prefs(context: Context) {
    private val sp: SharedPreferences =
        context.applicationContext.getSharedPreferences("hub", Context.MODE_PRIVATE)

    var host: String
        get() = sp.getString("host", "") ?: ""
        set(v) = sp.edit().putString("host", v.trim()).apply()

    var port: Int
        get() = sp.getInt("port", 8765)
        set(v) = sp.edit().putInt("port", v).apply()

    var token: String
        get() = sp.getString("token", "") ?: ""
        set(v) = sp.edit().putString("token", v).apply()

    var autoDim: Boolean
        get() = sp.getBoolean("auto_dim", true)
        set(v) = sp.edit().putBoolean("auto_dim", v).apply()

    /** Phần trăm chiều cao dải sạch phía trên (trên vệt sọc #1, mặc định 24%). */
    var topBandPct: Float
        get() = sp.getFloat("top_pct", 24f)
        set(v) = sp.edit().putFloat("top_pct", v.coerceIn(16f, 45f)).apply()

    /** Phần trăm chiều cao dải sạch phía dưới (dưới vệt sọc #5, mặc định 22%). */
    var bottomBandPct: Float
        get() = sp.getFloat("bot_pct", 22f)
        set(v) = sp.edit().putFloat("bot_pct", v.coerceIn(16f, 40f)).apply()

    /** Lề ngang tránh bo góc màn hình K50 Pro (dp). */
    var sideInsetDp: Float
        get() = sp.getFloat("side_dp", 28f)
        set(v) = sp.edit().putFloat("side_dp", v.coerceIn(8f, 120f)).apply()

    /** Lề mép trên/dưới nhỏ (dp). */
    var edgeInsetDp: Float
        get() = sp.getFloat("edge_dp", 10f)
        set(v) = sp.edit().putFloat("edge_dp", v.coerceIn(4f, 48f)).apply()
}
