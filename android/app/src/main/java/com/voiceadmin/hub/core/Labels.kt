package com.voiceadmin.hub.core

/** Nhãn hiển thị cho trạng thái. Tách riêng để test được. */
fun statusLabel(status: String, locked: Boolean, conn: Conn, micOn: Boolean = true): String = when {
    conn == Conn.SEARCHING -> "Đang tìm laptop"
    conn == Conn.CONNECTING -> "Đang kết nối"
    conn == Conn.OFFLINE -> "Chưa thấy laptop"
    !micOn -> "Mic đang tắt"
    locked -> "Laptop đang khóa"
    else -> when (status) {
        "listening" -> "Đang nghe"
        "thinking" -> "Đang xử lý"
        "done" -> "Đã xong"
        "error" -> "Có lỗi"
        else -> "Sẵn sàng"
    }
}

fun countdownTitle(action: String): String = when (action) {
    "restart" -> "Laptop sẽ khởi động lại sau"
    else -> "Laptop sẽ tắt sau"
}
