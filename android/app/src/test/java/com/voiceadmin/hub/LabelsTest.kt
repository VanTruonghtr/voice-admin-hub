package com.voiceadmin.hub

import com.voiceadmin.hub.core.Conn
import com.voiceadmin.hub.core.countdownTitle
import com.voiceadmin.hub.core.levelFromRms
import com.voiceadmin.hub.core.statusLabel
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class LabelsTest {
    @Test fun connectionStatesWin() {
        assertEquals("Đang tìm laptop", statusLabel("idle", false, Conn.SEARCHING))
        assertEquals("Đang kết nối", statusLabel("idle", false, Conn.CONNECTING))
        assertEquals("Chưa thấy laptop", statusLabel("listening", true, Conn.OFFLINE))
    }

    @Test fun micOffAndLocked() {
        assertEquals("Mic đang tắt", statusLabel("idle", false, Conn.ONLINE, micOn = false))
        assertEquals("Laptop đang khóa", statusLabel("idle", true, Conn.ONLINE))
    }

    @Test fun onlineStatuses() {
        assertEquals("Sẵn sàng", statusLabel("idle", false, Conn.ONLINE))
        assertEquals("Đang nghe", statusLabel("listening", false, Conn.ONLINE))
        assertEquals("Đang xử lý", statusLabel("thinking", false, Conn.ONLINE))
        assertEquals("Đã xong", statusLabel("done", false, Conn.ONLINE))
    }

    @Test fun countdownTitles() {
        assertEquals("Laptop sẽ tắt sau", countdownTitle("shutdown"))
        assertEquals("Laptop sẽ khởi động lại sau", countdownTitle("restart"))
    }

    @Test fun levelIsBoundedAndMonotonic() {
        assertEquals(0f, levelFromRms(0.0), 0f)
        assertEquals(0f, levelFromRms(0.0001), 0f)
        assertEquals(1f, levelFromRms(0.5), 0f)
        assertTrue(levelFromRms(0.02) < levelFromRms(0.1))
    }
}
