# Hướng dẫn chạy Voice Admin Hub (v1.1)

## 1. Cài đặt môi trường server (chỉ làm 1 lần)

```powershell
cd C:\Users\Home\.gemini\antigravity\scratch\voice-admin-hub\server
uv sync
```

## 2. Chạy server trên laptop (1 chạm)

Nhấp đúp [start-admin.bat](../start-admin.bat) ở thư mục gốc `voice-admin-hub`:
- Tự nâng quyền **Administrator** (hỏi UAC 1 lần duy nhất).
- Tự mở cổng tường lửa Wi-Fi Private (**TCP 8765** + **UDP 8766**) nếu chưa mở.
- Mặc định bật **Kết nối trực tiếp** — không cần nhập IP hay PIN trên điện thoại.
- Mở trình duyệt trên laptop vào **http://127.0.0.1:8765/** để thêm/xóa nút nhanh, đổi từ khóa gọi, bật/tắt nghe tự do và xem nhật ký lệnh.

## 3. Cài APK trên Xiaomi K50 Pro

1. Chép file `release\VoiceAdmin-v1.1.0-release.apk` sang K50 Pro (hoặc chạy `adb install -r release\VoiceAdmin-v1.1.0-release.apk`).
2. Mở app **Voice Admin** → cấp quyền Micro → app **tự quét Wi-Fi tìm laptop và kết nối thẳng trong ~1 giây**.
3. Giao diện đã chia sẵn thành **2 dải sạch Trên – Dưới** để né trọn 5 vệt sọc ngang giữa màn K50 Pro:
   - **Dải trên (0–24%)**: Trạng thái, CPU/RAM/Pin, đồng hồ, câu nói/kết quả + dải nút mở nhanh ứng dụng (vuốt ngang).
   - **Vùng giữa (25–77%)**: Nền đen thuần cho 5 đường sọc, chỉ hiện sóng giọng nói xanh lá khi nghe.
   - **Dải dưới (78–100%)**: `Nói ngay`, `Từ khóa / Tự do`, `Mic`, `Cài đặt`, thanh `Media / Âm lượng`, và `Ngủ / Khóa / Khởi động / Tắt máy`.
4. Chạm nút thanh trượt ở dải dưới để tinh chỉnh chiều cao dải trên/dải dưới (có khung viền xanh xem trực tiếp) hoặc nhập IP thủ công nếu Wi-Fi chặn tự tìm.

## 4. Gỡ sạch hoàn toàn

1. Tắt cửa sổ `start-admin.bat`.
2. Chạy `scripts\remove-firewall.ps1` bằng PowerShell quyền Administrator.
3. Xóa thư mục `voice-admin-hub`.
