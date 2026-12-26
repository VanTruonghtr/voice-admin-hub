# Thiết Kế Hệ Thống: Voice Admin Hub (Xiaomi K50 Pro → Windows 11 Pro)

- **Ngày**: 2026-12-24
- **Trạng thái**: Hoàn chỉnh — Chờ người dùng duyệt
- **Phạm vi**: Dự án độc lập chạy gọn trong 1 thư mục portable tại `C:\Users\Home\.gemini\antigravity\scratch\voice-admin-hub`

---

## 1. Mục đích & Lý do (Intent & Why)

Tận dụng chiếc điện thoại phụ **Xiaomi K50 Pro (8GB/128GB, Android, màn OLED bị sọc)** đặt cạnh laptop làm một **trạm trợ lý giọng nói rảnh tay (always-listening)** kết nối qua **Wi-Fi**, giúp người dùng:

- Ra lệnh bằng giọng nói tự nhiên (tiếng Việt pha thuật ngữ/tên app tiếng Anh) để điều khiển **laptop Windows 11 Pro** với **quyền Administrator** mà không bị giới hạn tính năng hay vướng bảng hỏi UAC lặp đi lặp lại.
- Tích hợp **AI API** để hiểu câu nói linh hoạt, đa dạng yêu cầu (gộp nhiều thao tác trong một câu, lệnh có tham số, hỏi đáp thông thường) thay vì các câu lệnh cứng nhắc.
- Giữ **cả hai thiết bị sạch sẽ**: **không root, không cài app/APK lên K50 Pro**; **không cài phần mềm hệ thống nặng hay ghi rác vào laptop** (chạy gọn dạng portable, gỡ sạch trong 1 bước).

Hiện tại người dùng chưa có thiết bị smart home trong nhà nên phiên bản đầu tập trung hoàn toàn vào quản trị laptop, nhưng kiến trúc mở sẵn điểm cắm để sau này bổ sung thiết bị thông minh mà không phải viết lại lõi.

---

## 2. Mục tiêu, Không thuộc phạm vi & Điều tối kỵ

### Mục tiêu (Goals)
1. **Luôn lắng nghe rảnh tay trên K50 Pro qua Wi-Fi** bằng trình duyệt Chrome mặc định, không bị tiếng bíp lặp lại của Android Chrome và không tốn chi phí API khi phòng yên tĩnh.
2. **Hiểu ngôn ngữ tự nhiên qua AI API** (mặc định **Gemini API** nhận trực tiếp âm thanh + gọi công cụ; hỗ trợ cấu hình **OpenAI-compatible API**): xử lý câu lệnh tự do, nhiều hành động trong 1 câu, lệnh hẹn giờ và hỏi đáp kiến thức (phản hồi bằng giọng đọc + chữ lớn trên màn hình).
3. **Thực thi quyền Admin đầy đủ trên Windows 11 Pro** cho:
   - Nguồn & hệ thống: tắt máy, khởi động lại, ngủ, khóa màn hình, điều chỉnh âm lượng/media, đóng ứng dụng an toàn.
   - Trình duyệt & profile động: tự đọc danh sách profile của **Chrome** (`Trường`, `Văn Trường`, `Johnny` và các profile tạo thêm sau này) và **Cốc Cốc**, mở đúng profile kèm trang web/tìm kiếm (YouTube, Gemini...).
   - Ứng dụng & lối tắt mở rộng: mở **Antigravity**, **Gemini** (`Gemini.lnk`), cùng khả năng tự thêm ứng dụng, trang web, chuỗi nhiều thao tác (macro) hoặc script Admin mới mà không cần sửa code.
   - **Hẹn giờ & nhắc việc đầy đủ**: đếm ngược nhắc việc đọc thành tiếng trên K50 Pro, hẹn giờ tắt/khởi động lại máy, và hẹn giờ chạy bất kỳ lối tắt/hành động hợp lệ nào kèm hiển thị đồng hồ đếm ngược trong vùng né sọc.
   - **An toàn theo ngữ cảnh khi laptop khóa (`Win+L`)**: tự động thu hẹp quyền thực thi khi Windows đang khóa màn hình.
4. **Giao diện OLED né sọc màn trên K50 Pro**: nền đen thuần `#000000` (tiết kiệm điện, hạn chế nóng và burn-in OLED), cho phép người dùng tự chỉnh vùng an toàn (safe-zone) để toàn bộ chữ và nút tránh vệt sọc.
5. **Gọn sạch & dễ gỡ**: toàn bộ mã nguồn, môi trường Python `.venv`, model cục bộ và cấu hình nằm trong 1 thư mục duy nhất.

### Không thuộc phạm vi bản đầu (Non-goals — v1)
- Kết nối thực tế tới thiết bị nhà thông minh (Home Assistant, Mi Home, Tuya...) — chỉ thiết kế sẵn giao diện plugin để gắn về sau.
- Điều khiển từ xa ngoài mạng Wi-Fi nội bộ (không mở port Internet, không dựng cloud relay trong v1).
- Viết app Android native/APK hay yêu cầu root K50 Pro.
- Quản lý nhiều laptop cùng lúc (v1 phục vụ 1 laptop kết nối với 1 hoặc nhiều trình duyệt đã ghép nối trong LAN).

### Điều tối kỵ (Anti-goals — coi là thất bại kể cả khi code chạy được)
- **Tắt máy / khởi động lại ngoài ý muốn** do máy nghe nhầm tiếng YouTube, tiếng nói chuyện hoặc AI hiểu sai ý.
- **Tiếng "tinh/bíp" lặp lại liên tục** hoặc trình duyệt tự đóng băng micro khi đặt nghe cả ngày trên K50 Pro.
- **Mở cổng thực thi quyền Admin không xác thực** trên Wi-Fi nội bộ (ai dùng chung Wi-Fi cũng gửi được lệnh vào laptop).
- **Lộ API key hoặc cho phép sửa cấu hình/lối tắt từ thiết bị ngoài LAN** (sửa cấu hình chỉ thực hiện trên chính laptop).
- **Giao diện bị vệt sọc che mất chữ/nút hủy** hoặc làm máy phụ quá nóng do sáng trắng toàn màn hình OLED.

---

## 3. Ràng buộc thực tế (Constraints — Đã khảo sát trên máy)

- **Máy phụ**: Xiaomi K50 Pro (8GB RAM / 128GB, Android, màn OLED bị sọc), chạy qua **Wi-Fi**, không root, không cài thêm app ngoài trình duyệt Chrome.
- **Laptop**: Microsoft Windows 11 Pro, CPU 16 luồng; đã có sẵn `Python 3.12.10`, `Node.js v26.13.1`, `uv`, `ffmpeg`, `git`. Chưa có `openssl` trong PATH → chứng chỉ TLS cục bộ sẽ được tự sinh bằng thư viện Python `cryptography` bên trong `.venv`.
- **Ứng dụng đã xác nhận sẵn trên laptop**:
  - Google Chrome: `C:\Program Files\Google\Chrome\Application\chrome.exe` với 3 profile trong `%LOCALAPPDATA%\Google\Chrome\User Data\Local State`: `Default` (`Trường`), `Profile 1` (`Văn Trường`), `Profile 2` (`Johnny`).
  - Cốc Cốc: `%LOCALAPPDATA%\CocCoc\Browser\Application\browser.exe` (profile `Default` / `Your Cốc Cốc`).
  - Antigravity: `%LOCALAPPDATA%\Programs\Antigravity\Antigravity.exe` và Start Menu `Antigravity.lnk`.
  - Gemini: Start Menu `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Gemini.lnk`.
- **Yêu cầu bảo mật của trình duyệt di động**: Chrome trên Android **bắt buộc HTTPS** mới cho phép mở micro (`getUserMedia`) và giữ sáng màn hình (`Screen Wake Lock`) khi truy cập máy chủ trong mạng Wi-Fi. Vì vậy máy chủ trên laptop chạy HTTPS tự ký cục bộ ưu tiên địa chỉ mDNS ổn định (`https://<tên-máy>.local:8443`, kèm SAN IP LAN dự phòng); lần đầu mở trên K50 Pro người dùng bấm *"Nâng cao → Tiếp tục"* 1 lần duy nhất mà không bị hỏng khi DHCP đổi IP.

---

## 4. Các phương án đã cân nhắc & Lựa chọn (Approaches)

| Phương án | Cơ chế chính | Ưu điểm | Đánh đổi | Kết luận |
| :--- | :--- | :--- | :--- | :--- |
| **1. Truyền âm thanh Wi-Fi → Lọc im lặng & từ khóa trên Laptop → AI API** | K50 Pro truyền luồng micro qua `HTTPS/WSS`; laptop chạy VAD + lọc từ khóa cục bộ; chỉ gửi đoạn câu có lệnh lên AI API (Gemini nhận trực tiếp audio hoặc OpenAI-compatible). | Không bị tiếng bíp trên Chrome Android; phòng im lặng = 0 chi phí API; nhận diện tiếng Việt pha tên app tiếng Anh chính xác cao; dễ đổi nhà cung cấp AI. | Cần bấm đồng ý chứng chỉ HTTPS tự ký 1 lần trên Chrome K50 Pro; dùng thêm ~150MB ổ cứng trong thư mục portable cho model lọc từ khóa cục bộ. | **Người dùng chọn** |
| **2. Nhận diện giọng nói ngay trên Chrome K50 Pro (Web Speech API) → gửi chữ về Laptop** | Chrome Android chuyển giọng nói thành text rồi gửi JSON text qua Wi-Fi cho AI API text xử lý. | Nhẹ nhất cho laptop; tương thích mọi text LLM. | Chrome Android phát tiếng bíp mỗi lần mic tự khởi động lại khi nghe liên tục; hay bị chặn Web Speech trên HTTPS tự ký (phải bật `chrome://flags`). | Không chọn |
| **3. Hội thoại 2 chiều thời gian thực bằng Gemini Live API** | Luồng audio thời gian thực thẳng tới Gemini Live + laptop làm cầu nối tool Admin. | Phản hồi thoại gần như tức thì, ngắt lời tự nhiên. | Tốn hạn mức/chi phí API liên tục theo phút nếu mở luôn lắng nghe cả ngày; phụ thuộc chặt vào Gemini Live. | Không chọn |

---

## 5. Thiết kế chi tiết

> **Quy ước đánh dấu**: Những mục ghi **[Quyết định của người dùng]** là yêu cầu trực tiếp từ trao đổi; những mục ghi **[Đề xuất thiết kế]** là quyết định kỹ thuật do mình bổ sung để hệ thống an toàn và vận hành ổn định.

### 5.1 Kiến trúc tổng thể & Luồng dữ liệu

```
┌──────────────────────────────────────────────┐
│     XIAOMI K50 PRO (Chrome — Không cài app)  │
│  • Giao diện nền đen OLED + Vùng né sọc màn  │
│  • Screen Wake Lock giữ màn hình không tắt   │
│  • Thu micro 16kHz PCM → truyền qua WSS      │
│  • Phát giọng phản hồi TTS + hiện chữ lớn    │
│  • Nút HỦY khẩn cấp khi đếm ngược tắt máy    │
└──────────────────────┬───────────────────────┘
                       │ Wi-Fi nội bộ (HTTPS / WSS + Bearer Token)
                       ▼
┌──────────────────────────────────────────────┐
│  LAPTOP WINDOWS 11 PRO (1 thư mục portable)  │
│  Chạy với quyền Administrator (Interactive)  │
│                                              │
│  1. Máy chủ cục bộ (Python FastAPI + TLS)    │
│     • LAN :8443 → Giao diện K50 Pro + WS     │
│     • 127.0.0.1 :8443/settings → Trang cài   │
│       đặt, QR ghép nối, API key, lối tắt     │
│                                              │
│  2. Bộ lọc âm thanh tại chỗ (0 chi phí API)  │
│     • Silero VAD (ONNX): bỏ qua lúc im lặng  │
│     • Ring buffer 0.5s: không mất đầu câu    │
│     • faster-whisper tiny (CPU int8):        │
│       - Kiểm tra từ khóa gọi ("Trợ lý ơi"...)│
│       - Bắt lệnh "Hủy/Thôi/Dừng" tức thì khi │
│         đang đếm ngược tắt máy               │
│                                              │
│  3. Tầng AI API (Gemini mặc định / OpenAI)   │
│     • Nhận đoạn WAV câu lệnh (hoặc text)     │
│     • Kèm danh mục công cụ & profile thực tế │
│     • Trả về 1 hoặc nhiều tool calls + câu   │
│       trả lời ngắn gọn bằng tiếng Việt       │
│                                              │
│  4. Bộ thực thi quyền Admin & ActionRegistry │
│     • Mở App / .lnk / Chrome & Cốc Cốc       │
│       profile / URL / Macro / Nguồn / Media  │
│     • Cổng kiểm tra khóa màn hình Windows    │
│       (Win+L: chỉ cho Q&A/Media/Hẹn giờ/Tắt) │
│     • TimerScheduler bền vững (nhắc việc,    │
│       hẹn giờ chạy lệnh & tắt máy)           │
│     • Lớp bảo vệ đếm ngược 8s cho tắt/khởi   │
│       động lại + TTS (edge-tts) phản hồi     │
│     • Điểm cắm plugin Smart Home cho sau này │
└──────────────────────────────────────────────┘
```

### 5.2 Luồng thu âm & Chế độ luôn lắng nghe

- **[Quyết định của người dùng]** Chế độ mặc định là **luôn lắng nghe** qua Wi-Fi trên Xiaomi K50 Pro.
- **[Đề xuất thiết kế — Pipeline thu âm trên trình duyệt K50 Pro]**:
  - Người dùng bấm nút **"Bắt đầu nghe"** 1 lần khi mở trang (yêu cầu bắt buộc của trình duyệt di động để mở khóa quyền micro, `AudioContext` và `Screen Wake Lock`).
  - Dùng `getUserMedia` (bật `echoCancellation`, `noiseSuppression`, `autoGainControl`) + `AudioWorklet` (fallback `ScriptProcessorNode`) lấy mẫu 16 kHz mono PCM16 gửi từng khung 32ms qua WebSocket (`wss://`).
  - Tự động kết nối lại (exponential backoff) nếu Wi-Fi chập chờn và tự xin lại `Screen Wake Lock` khi tab quay lại foreground.
  - **Chống vọng tiếng (Echo guard)**: Khi K50 Pro đang phát âm thanh phản hồi TTS của trợ lý, trình duyệt tạm gắn cờ `tts_playing=true` để máy chủ không nghe lại chính giọng trợ lý — **ngoại lệ**: trong trạng thái đếm ngược tắt máy, thông báo đọc ngắn (~1.5s) rồi mở nghe ngay để người dùng hô *"hủy"* bất cứ lúc nào.
- **[Đề xuất thiết kế — Bộ lọc 2 tầng trên Laptop để tiết kiệm 100% API khi im lặng]**:
  1. **Tầng 1 — Silero VAD (ONNX, ~2MB, <1% CPU)**: Giữ vòng đệm 0.5 giây trước khi có tiếng nói; chỉ gom thành một đoạn câu (`utterance`) khi có giọng nói thật và kết thúc sau khoảng lặng ~0.9 giây (giới hạn tối đa 15 giây/câu).
  2. **Tầng 2 — Cổng từ khóa bằng `faster-whisper` bản `tiny` (CPU int8, lưu gọn trong `models/` thuộc thư mục dự án)**:
     - **Ở trạng thái nghỉ (Idle)**: Chuyển nhanh đoạn nói cục bộ (~150–350ms trên CPU 16 luồng) và đối chiếu mờ (fuzzy match, bỏ dấu/chấp nhận cách nghe gần âm) với danh sách **từ khóa gọi** do người dùng tùy chỉnh (mặc định: `"trợ lý"`, `"trợ lý ơi"`, `"jarvis"`, `"ra vít"`, `"hey pc"`). Nếu không có từ khóa → hủy bỏ ngay tại chỗ (**0 lượt gọi AI API**).
     - **Cửa sổ hội thoại tiếp nối (Follow-up window — 15 giây) [Đề xuất kỹ thuật đã chốt]**:
       - Chỉ tự mở 15 giây nghe trực tiếp không cần từ khóa sau **lượt hỏi đáp AI thông thường** (không gọi tool mở app/trình duyệt/media) hoặc khi trợ lý vừa đặt câu hỏi xác nhận lại người dùng — **không mở** ngay sau khi vừa mở YouTube/app/media để tránh vòng lặp âm thanh loa laptop.
       - Kiểm tra thêm trạng thái phát âm thanh thực tế của Windows qua `pycaw`/CoreAudio: nếu loa laptop đang phát nhạc/video thì tự động bỏ qua cửa sổ nghe tự do (yêu cầu gọi lại từ khóa) nhằm đảm bảo phòng phát YouTube không kích hoạt nhầm API. Hỗ trợ tùy chọn *"Tự hạ nhỏ âm lượng laptop khi đang nghe lệnh"* (auto-duck) trong trang cài đặt.
     - **Chế độ nghe tự do (tùy chọn bật/tắt trên màn hình K50 Pro)**: Cho phép bỏ qua từ khóa gọi khi người dùng ngồi một mình trong phòng yên tĩnh (cũng tự tạm dừng nếu bật bảo vệ loa phát).
     - **Chế độ khẩn cấp khi đếm ngược tắt máy / khởi động lại & báo thức**: Trong 8 giây đếm ngược tắt máy, mỗi đoạn 0.7s có tiếng nói được `faster-whisper` kiểm tra ngay lập tức các từ hủy (`"hủy"`, `"thôi"`, `"dừng"`, `"không"`, `"cancel"`, `"stop"`) tại chỗ (**không chờ AI API**) để hủy lệnh trong <300ms; tương tự hỗ trợ hô *"tắt báo thức"* / *"ok rồi"* để dừng chuông nhắc việc tức thì.

### 5.3 Tích hợp AI API & Xử lý ngôn ngữ tự nhiên

- **[Quyết định của người dùng]** Tích hợp AI API để hiểu đa dạng câu hỏi và yêu cầu tự nhiên, không bị bó buộc bởi vài câu lệnh cứng nhắc.
- **[Đề xuất thiết kế — Lớp trừu tượng `AIProvider`]**:
  - **Nhà cung cấp mặc định: Google Gemini API** (`google-genai`, mặc định `gemini-2.5-flash` — có thể đổi model trong cấu hình):
    - Gửi thẳng **file WAV gốc của câu nói** + system prompt chứa danh sách ứng dụng/lối tắt/profile hiện có + định nghĩa các tool (Function Calling).
    - Lý do gửi thẳng WAV: kể cả khi `faster-whisper tiny` chỉ bắt đúng từ khóa đầu câu còn chữ tiếng Anh phía sau như *"Antigravity"*, *"Cốc Cốc"*, *"Chrome profile Johnny"* bị nhận nhầm, **Gemini Flash nghe trực tiếp giọng gốc** nên hiểu cực chính xác tiếng Việt pha tiếng Anh chỉ trong **1 lượt gọi API duy nhất**.
  - **Nhà cung cấp thay thế: Chuẩn OpenAI-compatible** (OpenAI, Groq, DeepSeek, OpenRouter hoặc Ollama cục bộ):
    - Dùng `faster-whisper` cục bộ (có thể nâng lên `base`/`small` trong cấu hình) chuyển âm thanh sang văn bản rồi gửi kèm tool schema qua chuẩn `chat.completions` + function calling.
  - **Hỗ trợ đa hành động & hỏi đáp**:
    - 1 câu nói có thể sinh nhiều tool call tuần tự (ví dụ: *"Mở Chrome profile Johnny vào YouTube rồi mở luôn Antigravity"* → gọi `open_browser_profile` + `open_app`).
    - Nếu là câu hỏi thông thường (không cần đụng vào laptop) → không gọi tool, chỉ trả về câu trả lời ngắn gọn, súc tích bằng tiếng Việt để đọc qua loa K50 Pro (`edge-tts`, giọng `vi-VN-HoaiMyNeural` hoặc `vi-VN-NamMinhNeural`, gửi MP3 về trình duyệt phát) và hiển thị chữ lớn né sọc màn.
  - **Phản hồi kết quả thực thi & luồng gọi API [Đề xuất kỹ thuật đã chốt]**:
    - Mặc định mọi lệnh thông thường (mở app, profile, URL, nguồn, media, hẹn giờ) hoàn thành trong **1 lượt gọi AI API duy nhất**: server thực thi tool rồi tự tạo câu xác nhận hoặc báo lỗi ngắn gọn bằng tiếng Việt (tối ưu tốc độ phản hồi ~1s và tiết kiệm chi phí).
    - Riêng với `run_admin_script`, hỗ trợ cờ tùy chọn `summarize_output: true` trong `config/shortcuts.json`: khi bật (cho script kiểm tra hệ thống/chẩn đoán), server chạy đồng bộ có giới hạn (timeout 15s, thu tối đa 2 KB stdout/stderr) rồi gửi thêm **1 lượt text AI ngắn** để tóm tắt kết quả bằng tiếng Việt tự nhiên.
  - **Fallback cục bộ khi mất mạng hoặc chưa nhập API key**:
    - Khớp trực tiếp theo tên/bí danh các lối tắt đã lưu bằng bản phiên âm cục bộ của `faster-whisper`, để các lệnh mở app cơ bản vẫn dùng được ngay cả khi rớt mạng.

### 5.4 Bộ thực thi quyền Admin & Danh mục hành động mở rộng

- **[Quyết định của người dùng]** Chạy các ứng dụng và lối tắt với **quyền Admin** để không bị hạn chế tính năng; hỗ trợ tắt máy, khởi động lại, mở YouTube, Cốc Cốc, Chrome theo profile cụ thể, Antigravity, Gemini và dễ dàng mở rộng nhiều thứ khác nữa.
- **[Đề xuất thiết kế — Cơ chế quyền Admin sạch, không cài đặt nặng]**:
  - Mọi tệp nằm trong 1 thư mục duy nhất (`voice-admin-hub`), dùng `.venv` cô lập (tạo bằng `uv`), không chạm Python hệ thống và không cài Windows Service chạy ở Session 0 (vì Session 0 không hiển thị được cửa sổ GUI của Chrome/Antigravity).
  - Hai cách chạy linh hoạt:
    1. **Chạy thủ công 100% portable**: Nhấp đúp `start-admin.bat` (chỉ hiện UAC 1 lần duy nhất lúc bật server; toàn bộ phiên làm việc sau đó mở app/lệnh Admin không bao giờ hỏi lại UAC).
    2. **Tùy chọn tự chạy khi mở máy (1-click)**: `install-autostart.ps1` đăng ký duy nhất 1 tác vụ trong Windows Task Scheduler (`VoiceAdminHub`, `RunLevel: Highest`, chạy trong phiên đăng nhập tương tác của người dùng → mở máy lên là tự chạy quyền Admin, không hiện UAC, hiện đầy đủ giao diện app). Kèm `uninstall-autostart.ps1` gỡ sạch tác vụ + luật tường lửa trong 1 giây.
  - **Tường lửa Windows**: Tự tạo duy nhất 1 rule nhận kết nối TCP cổng `8443` **chỉ áp dụng cho mạng Private (Wi-Fi nhà)**; tự xóa khi gỡ.
  - **Quyền từng lối tắt**: Mặc định mọi lối tắt kế thừa **quyền Admin (`elevated: true`)** đúng như yêu cầu người dùng. Có thêm cờ tùy chọn `de_elevate: true` (khởi chạy qua Shell Explorer) trong cấu hình từng lối tắt phòng trường hợp có ứng dụng cụ thể nào không thích chạy dưới quyền Admin (ví dụ lỗi kéo-thả file).
- **[Đề xuất thiết kế — Bộ công cụ có cấu trúc (`ActionRegistry`)]**:
  1. `open_app(app_id)` — Mở ứng dụng/lối tắt trong `config/shortcuts.json` (hỗ trợ `.exe`, `.lnk`, `.bat`, `.ps1`, URI). Tự gieo sẵn khi khởi chạy lần đầu: `antigravity`, `gemini` (`Gemini.lnk`), `coccoc`, `chrome`.
  2. `open_browser_profile(browser, profile_query?, url?)` — Tự động quét lại `Local State` của Chrome và Cốc Cốc (UTF-8) để ánh xạ tên profile (`Trường`, `Văn Trường`, `Johnny`, `Your Cốc Cốc`, hoặc profile mới tạo sau này) sang `--profile-directory="..."`, có thể mở kèm URL cụ thể.
  3. `open_url(url_or_query, site?, browser?, profile_query?)` — Mở trang web trực tiếp hoặc tìm kiếm nhanh trên YouTube (`https://www.youtube.com/results?search_query=...`), Google, Gemini web.
  4. `system_power(action, delay_seconds?)` — Hỗ trợ `shutdown`, `restart`, `sleep`, `lock`, `cancel_shutdown`:
     - Với `shutdown` / `restart` ngay lập tức (`delay_seconds < 60`): **bắt buộc vào đếm ngược an toàn 8 giây** (hiện cảnh báo đỏ + nút `HỦY` to trên K50 Pro + đọc cảnh báo + nghe lệnh *"hủy"* tại chỗ); hết 8 giây không bị hủy mới chạy `shutdown /s /t 0` hoặc `/r /t 0`.
     - Với `shutdown` / `restart` hẹn giờ (`delay_seconds >= 60`): đăng ký vào `TimerScheduler` (hiển thị đếm ngược thống nhất trên K50 Pro và dễ hủy bằng *"hủy hẹn giờ tắt máy"*; khi đến giờ vẫn chạy cảnh báo cuối 8 giây để phòng quên).
  5. `system_control(action, value?)` — Chỉnh âm lượng (`volume_set`, `volume_up`, `volume_down`, `mute`), điều khiển media (`play_pause`, `next`, `prev`), và đóng ứng dụng (`close_app`, `force_close_app`):
     - **[Đề xuất kỹ thuật đã chốt — Phạm vi & an toàn khi đóng ứng dụng]**: Cho phép đóng mọi cửa sổ ứng dụng người dùng đang mở theo tên app hoặc tiêu đề cửa sổ (`EnumWindows`), kèm danh sách chặn bảo vệ tiến trình hệ thống (`explorer.exe`, `dwm.exe`, `csrss.exe`, tiến trình của chính `voice-admin-hub`...). Ưu tiên khớp theo **tiêu đề cửa sổ trước** để đóng cửa sổ PWA như `Gemini` không làm tắt toàn bộ các profile Chrome khác.
     - **Luôn đóng êm (`WM_CLOSE`) trước — tuyệt đối không tự ép đóng (`TerminateProcess`)** để tránh mất tài liệu chưa lưu. Nếu sau 2 giây ứng dụng vẫn còn mở (ví dụ đang hiện bảng hỏi lưu file), trợ lý thông báo rõ và chỉ chạy `force_close_app` khi người dùng chủ động ra lệnh *"ép đóng [tên app]"* kèm xác nhận.
  6. **Hệ thống hẹn giờ & nhắc việc (`TimerScheduler`) [Quyết định của người dùng — 2.B]**:
     - Lưu bền vững trong `config/timers.json` (tự khôi phục các lịch còn hạn khi mở lại server; ghi nhận các lịch đã quá hạn lúc tắt máy để tránh báo động cũ bất ngờ).
     - Cung cấp 4 tool cho AI:
       - `set_reminder(label, delay_seconds | target_time)`: đếm ngược/nhắc việc — đến giờ phát âm báo + đọc lời nhắc bằng TTS trên K50 Pro, hiện thẻ báo thức lớn trong vùng né sọc kèm nút **"Tắt báo thức"** (hoặc hô *"tắt báo thức / ok rồi"*).
       - `schedule_action(tool_name, args, delay_seconds | target_time)`: hẹn giờ chạy bất kỳ hành động/lối tắt hợp lệ nào (ví dụ *"10 phút nữa mở YouTube"*, *"15 phút nữa mở Antigravity"*, *"30 phút nữa ngủ máy"*). Khi đến giờ tự kiểm tra lại chính sách khóa màn hình (`allow_when_locked`).
       - `list_timers()`: đọc/hiển thị danh sách hẹn giờ & nhắc việc đang chạy.
       - `cancel_timer(timer_id | query | all)`: hủy một hoặc toàn bộ hẹn giờ/nhắc việc theo tên hoặc loại.
  7. `run_macro(macro_id)` — Chạy chuỗi nhiều hành động nối tiếp do người dùng định nghĩa trong `config/shortcuts.json` (ví dụ: *"Bật chế độ làm việc"* = mở Chrome `Văn Trường` + mở `Antigravity` + mở `Gemini`).
  8. `run_admin_script(shortcut_id)` — Chỉ chạy các script/lệnh Admin **đã được người dùng tạo và lưu sẵn** trong `config/shortcuts.json` (AI **tuyệt đối không** được tự bịa và chạy lệnh shell tùy ý từ giọng nói). Hỗ trợ cờ tùy chọn `summarize_output: true` (timeout 15s, giới hạn 2 KB stdout) cho script chẩn đoán.
  9. **Chính sách khi Windows đang khóa màn hình (`Win+L`) [Quyết định của người dùng — 1.A]**:
     - Máy chủ theo dõi trạng thái khóa/mở khóa phiên Windows (`WTSRegisterSessionNotification` + kiểm tra desktop đầu vào) và gắn cờ `allow_when_locked` cho từng tool trong `ActionRegistry`:
       - **Được phép khi đang khóa**: Hỏi đáp AI thông thường, điều khiển âm lượng/media (`volume_*`, `play_pause`, `next`, `prev`), tạo/xem/hủy nhắc việc & hẹn giờ (`set_reminder`, `list_timers`, `cancel_timer`), và tắt máy/khởi động lại (vẫn qua đếm ngược an toàn 8s).
       - **Tạm chặn khi đang khóa**: Mở ứng dụng (`open_app`), mở trình duyệt/URL (`open_browser_profile`, `open_url`), đóng ứng dụng (`close_app`), chạy script Admin (`run_admin_script`), và các macro/hẹn giờ có chứa hành động bị chặn. Khi bị chặn, trợ lý trả lời rõ *"Laptop đang khóa, mở khóa máy để chạy lệnh này"* và trên K50 Pro hiện nhãn trạng thái `Laptop đang khóa`.
  10. **Điểm mở rộng Smart Home (`ActionPlugin`)**: Giao diện chuẩn `register_tools()` + `execute(tool_name, args)` để sau này cắm thêm module Home Assistant / Webhook / Mi Home chỉ bằng cách thêm 1 file plugin.

### 5.5 Giao diện K50 Pro (OLED Né Sọc) & Trang Quản Trị Laptop

#### Phác thảo màn hình Xiaomi K50 Pro (nền đen thuần `#000000`)

```
┌──────────────────────────────┐  ← Toàn bộ màn OLED nền đen #000000
│         ║                    │     (║ minh họa vệt sọc màn hình)
│         ║  ┌───────────────┐ │  ← Khung Vùng An Toàn (Safe-Zone)
│  Vùng   ║  │ 23:05  ● Đang │ │     Người dùng kéo/chỉnh vị trí
│  trống  ║  │        nghe   │ │     (Trái / Phải / Trên / Dưới /
│  né sọc ║  │ ⏱ Nghỉ 18:42  │ │      Tùy chỉnh lề %) → lưu cả trên
│         ║  │               │ │     trình duyệt lẫn server để không
│         ║  │ "Mở Chrome    │ │     mất khi đổi IP.
│         ║  │  profile      │ │
│         ║  │  Johnny"      │ │  ← Chữ lớn, tương phản cao
│         ║  │               │ │     (Khi laptop khóa hiện nhãn nhỏ
│         ║  │ ✓ Đã mở       │ │      "🔒 Laptop đang khóa")
│         ║  │ Chrome Johnny │ │  ← Khi tắt máy / báo thức nhắc việc:
│         ║  │               │ │     hiện thanh đỏ/vàng lớn + nút to
│         ║  ├───────────────┤ │     [ HỦY NGAY ] / [ TẮT BÁO THỨC ]
│         ║  │[Mic][Nói][Né] │ │  ← 3 nút gọn trong vùng an toàn:
│         ║  └───────────────┘ │     Tắt mic / Bấm nói ngay / Chỉnh né sọc
└──────────────────────────────┘
```

- **Chế độ nghỉ OLED (Idle dim mode)**: Khi không có lệnh sau 10 giây, độ sáng chữ tự hạ xuống xám dịu trên nền đen tuyệt đối, chỉ giữ đồng hồ nhỏ + chấm trạng thái nhẹ để tránh nóng máy và tránh lưu ảnh OLED.
- **Chế độ Đếm ngược nguy hiểm**: Tự bật sáng rõ vùng an toàn, hiện thanh tiến trình đỏ lớn `TẮT MÁY SAU 8s...`, phát âm báo ngắn và nút chạm `HỦY NGAY` chiếm nửa dưới khung an toàn.

#### Trang cấu hình trên Laptop (`https://127.0.0.1:8443/settings` — chỉ mở từ chính Laptop)
- **Ghép nối K50 Pro**: Hiện mã QR chứa link ghép nối 1 lần + mã PIN 6 số + danh sách thiết bị đang kết nối + nút thu hồi quyền truy cập.
- **Cấu hình AI API**: Chọn nhà cung cấp (Gemini / OpenAI-compatible), nhập API key (lưu cục bộ trong `config/secrets.env`, không bao giờ gửi ra LAN), chọn model, nút kiểm tra kết nối.
- **Giọng nói & An toàn**: Chỉnh từ khóa gọi, bật/tắt giọng đọc phản hồi TTS, thời gian đếm ngược an toàn (mặc định 8 giây), thời gian cửa sổ hội thoại tiếp nối (mặc định 15 giây).
- **Quản lý Lối tắt, Ứng dụng & Macro**: Tự động hiện danh sách Chrome/Cốc Cốc profile và lối tắt Start Menu quét được; giao diện thêm/sửa/xóa ứng dụng, URL, chuỗi macro và script Admin ngay trên web (ghi vào `config/shortcuts.json`).
- **Nhật ký lệnh trực tiếp**: Xem từng lần kích hoạt, câu AI nghe được, công cụ đã gọi và kết quả thực thi.

### 5.6 Bảo mật & Mạng Wi-Fi nội bộ

- **HTTPS cục bộ ổn định qua mDNS & đồng bộ vùng né sọc [Đề xuất kỹ thuật đã chốt]**:
  - Máy chủ ưu tiên phát địa chỉ **mDNS ổn định** `https://<tên-máy>.local:8443` (quảng bá qua `zeroconf` kết hợp Windows 11 mDNS sẵn có) và sinh chứng chỉ TLS tự ký chứa SAN gồm cả `<tên-máy>.local`, `localhost`, `127.0.0.1` lẫn IP LAN hiện tại.
  - Nhờ dùng origin `.local` cố định, khi router đổi IP DHCP của laptop, K50 Pro **không phải bấm lại cảnh báo HTTPS và không mất phiên ghép nối**.
  - Nếu router mạng nào chặn mDNS, người dùng có thể mở qua URL IP LAN dự phòng (server tự kiểm tra và cập nhật SAN IP mới nếu đổi IP); đồng thời cấu hình **vùng né sọc OLED (Safe-Zone)** được lưu phía server theo từng thiết bị trong `config/paired_devices.json` và tự khôi phục khi ghép nối lại qua QR, không gây trùng rác thiết bị cũ.
- **Xác thực thiết bị (Pairing)**: Quét QR hoặc nhập PIN 6 số 1 lần trên K50 Pro → máy chủ cấp token ngẫu nhiên 256-bit lưu vào `localStorage` của Chrome K50 Pro (máy chủ chỉ lưu bản băm SHA-256 trong `config/paired_devices.json`). Mọi request WebSocket và API điều khiển từ LAN bắt buộc mang token hợp lệ.
- **Tách vùng quản trị**: Toàn bộ endpoint `/settings` và `/api/admin-config/*` kiểm tra IP nguồn bắt buộc là loopback (`127.0.0.1` / `::1`), trả HTTP 403 cho mọi thiết bị khác trong Wi-Fi.
- **Nguyên tắc quyền tối thiểu cho AI**: AI chỉ được gọi danh sách tool cố định và các lối tắt đã đăng ký sẵn trong `config/shortcuts.json` — không có tool chạy shell tự do từ prompt.

---

## 6. Phần để lại cho bước lập kế hoạch & triển khai (Left to the Builder)

- Cấu trúc thư mục cụ thể và phân tách module Python/Frontend bên trong `C:\Users\Home\.gemini\antigravity\scratch\voice-admin-hub`.
- Đặc tả chi tiết schema thông điệp WebSocket (`audio` binary frames + JSON control/state events) và REST endpoints.
- Cách triển khai chi tiết `AudioWorklet` resampling 48kHz → 16kHz PCM16 trên trình duyệt di động.
- Chi tiết hệ thống màu sắc, khoảng cách, typography và khả năng truy cập cho 2 giao diện (K50 Pro OLED Console & Laptop Settings UI).
- Bộ test tự động (unit test cho parser profile, bộ lọc từ khóa, đếm ngược/hủy an toàn, kiểm soát phân quyền loopback vs LAN, mock AI tool dispatcher).
- Khóa phiên bản phụ thuộc bằng `uv` và đóng gói các script `.bat` / `.ps1` khởi động & gỡ sạch.
