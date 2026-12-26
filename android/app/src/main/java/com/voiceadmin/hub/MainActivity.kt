package com.voiceadmin.hub

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.core.content.ContextCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import com.voiceadmin.hub.core.Conn
import com.voiceadmin.hub.core.Hub
import com.voiceadmin.hub.core.OtaUpdater
import com.voiceadmin.hub.core.Prefs
import com.voiceadmin.hub.service.ListenService
import com.voiceadmin.hub.ui.BandLayout
import com.voiceadmin.hub.ui.MainScreen
import com.voiceadmin.hub.ui.SettingsDialog
import com.voiceadmin.hub.ui.collectAsStateCompat
import kotlinx.coroutines.delay

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        WindowCompat.setDecorFitsSystemWindows(window, false)
        hideSystemBars()
        val prefs = Prefs(this)
        setContent { App(prefs) }
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) hideSystemBars()
    }

    private fun hideSystemBars() {
        WindowInsetsControllerCompat(window, window.decorView).apply {
            systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            hide(WindowInsetsCompat.Type.systemBars())
        }
    }

    private fun setBrightness(dim: Boolean) {
        val lp = window.attributes
        val target = if (dim) 0.08f else WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE
        if (lp.screenBrightness != target) {
            lp.screenBrightness = target
            window.attributes = lp
        }
    }

    @Composable
    private fun App(prefs: Prefs) {
        var bandLayout by remember {
            mutableStateOf(
                BandLayout(
                    topPct = prefs.topBandPct,
                    bottomPct = prefs.bottomBandPct,
                    sideDp = prefs.sideInsetDp,
                    edgeDp = prefs.edgeInsetDp,
                ),
            )
        }
        var autoDim by remember { mutableStateOf(prefs.autoDim) }
        var showSettings by remember { mutableStateOf(false) }
        var micGranted by remember {
            mutableStateOf(
                ContextCompat.checkSelfPermission(this@MainActivity, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED,
            )
        }
        val state by Hub.state.collectAsStateCompat()

        val perms = buildList {
            add(Manifest.permission.RECORD_AUDIO)
            if (Build.VERSION.SDK_INT >= 33) add(Manifest.permission.POST_NOTIFICATIONS)
        }.toTypedArray()

        val launcher = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { r ->
            val ok = r[Manifest.permission.RECORD_AUDIO] == true ||
                ContextCompat.checkSelfPermission(this@MainActivity, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
            micGranted = ok
            if (ok) ListenService.start(this@MainActivity)
        }

        // Mở app là tự quét tìm laptop & nghe luôn, đồng thời kiểm tra OTA ngầm từ GitHub
        LaunchedEffect(Unit) {
            OtaUpdater.check(silent = true)
        }
        LaunchedEffect(micGranted) {
            if (micGranted) {
                ListenService.start(this@MainActivity)
            } else {
                launcher.launch(perms)
            }
        }

        // Tự hạ độ sáng màn OLED khi đứng chờ > 20s, sáng lại tức thì khi có tương tác/kết quả/báo thức
        LaunchedEffect(autoDim, state.isActiveUi, state.conn, showSettings) {
            if (!autoDim || showSettings || state.isActiveUi || state.conn != Conn.ONLINE) {
                setBrightness(false)
            } else {
                delay(20_000)
                setBrightness(true)
            }
        }

        MainScreen(
            s = state,
            layout = bandLayout,
            showSafeBorder = showSettings,
            micGranted = micGranted,
            onRequestMic = { launcher.launch(perms) },
            onOpenSettings = { showSettings = true },
        )

        if (showSettings) {
            SettingsDialog(
                prefs = prefs,
                onLayoutChange = { bandLayout = it },
                onAutoDimChange = { autoDim = it },
                onClose = { showSettings = false },
            )
        }
    }
}
