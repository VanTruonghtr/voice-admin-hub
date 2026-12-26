# Voice Admin Hub

Trạm điều khiển giọng nói AI & tiện ích quản trị **Windows 11 Pro (quyền Admin)** chạy trên điện thoại phụ **Xiaomi K50 Pro** qua mạng Wi-Fi nội bộ — thiết kế theo phong cách **Apple Liquid Glass (OLED Dark)** tối ưu né 5 đường sọc ngang, kết nối trực tiếp không cần PIN và hỗ trợ tự cập nhật **OTA qua GitHub Releases**.

## Tính năng chính (v3.0.0)
- **Kết nối trực tiếp qua Wi-Fi**: Tự tìm laptop bằng UDP broadcast (`port 8766`), không cần gõ IP hay mã PIN.
- **Giọng nói AI (Gemini)**: Luôn lắng nghe (từ khóa / nghe tự do / bấm Nói ngay), hỗ trợ lệnh tự nhiên và **AI Nhìn màn hình laptop** (`Nhìn MH`) để đọc lỗi và giải đáp trực tiếp.
- **4 tab Apple Liquid Glass**:
  1. **Ứng dụng**: Mở nhanh Chrome theo từng profile, Cốc Cốc, Antigravity, Gemini, YouTube, Combo Làm việc + giám sát phần cứng (`CPU · RAM · GPU · Pin · Mạng · Ổ C:`) + tên bài đang phát.
  2. **Cửa sổ**: `Ẩn Desktop`, `Đổi cửa sổ`, `Task View`, `Chia đôi trái/phải`, **Ghim cửa sổ nổi (Always on Top)**, chuyển **Virtual Desktop** và **Chụp màn hình lưu + copy clipboard / Chụp vùng**.
  3. **Âm thanh**: Chỉnh âm lượng **từng ứng dụng** (kiểu EarTrumpet), **Đổi nhanh Loa ↔ Tai nghe**, **Tắt Micro laptop toàn cục** (kiểu MuteDeck) và thanh Media mở rộng `±10s`.
  4. **Quản trị**: **Restart Explorer**, **Giữ máy thức (Awake)**, **Độ sáng & Tắt riêng màn hình**, `Terminal Admin`, `Task Manager` và **Top ứng dụng ngốn RAM kèm nút Đóng êm**.
- **An toàn quyền Admin**: Tắt máy / Khởi động lại luôn đếm ngược 8 giây (hủy bằng giọng nói hoặc chạm); tự chặn mở app/lệnh nhạy cảm khi Windows đang khóa (`Win+L`).
- **Tự cập nhật OTA**: App kiểm tra `ota/version.json` trên GitHub và tải/cài bản APK mới trực tiếp.

## Chạy nhanh
1. Cài môi trường server (1 lần): `cd server && uv sync`
2. Tạo `config/secrets.env` chứa `GEMINI_API_KEY=<key>` (file này đã được `.gitignore`, không đẩy lên Git).
3. Chạy [start-admin.bat](start-admin.bat) trên laptop (tự nâng quyền Admin và tự mở tường lửa LAN Private). Trang quản trị cục bộ: `http://127.0.0.1:8765/`.
4. Cài APK từ mục **Releases** lên điện thoại → mở app là tự kết nối.

## Phát hành bản cập nhật OTA mới
```powershell
.\scripts\publish-ota.ps1 -VersionName "3.1.0" -VersionCode 5 -Notes "Mo ta thay doi"
```
