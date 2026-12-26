# Voice Admin Hub — Protocol v1 (APK <-> Laptop server)

Server: Python (aiohttp), plain HTTP/WS (no TLS), port **8765**, LAN only. Runs as Administrator on Windows 11.
Project root: `C:\Users\Home\.gemini\antigravity\scratch\voice-admin-hub`  (server code in `server/`, Android app in `android/`).

## Pairing (HTTP)
- On start the server prints and shows (console) a 6-digit PIN valid 10 min, regenerated on each start and after each use. Also prints LAN IP(s).
- `POST /pair`  body `{"pin":"482906","device":"K50 Pro"}` -> `200 {"token":"<64 hex>"}` or `403`.
- Tokens persisted (sha256 only) in `config/paired_devices.json`. `GET /health` -> `{"ok":true,"name":"<hostname>"}` (no auth, used by app to verify IP).
- Rate-limit: 5 wrong PINs -> 60s lockout.

## WebSocket
`ws://<ip>:8765/ws?token=<token>`  (403 if invalid). One active phone at a time is fine (allow several).

### Phone -> server
- **Binary frames**: raw PCM16 little-endian, mono, 16000 Hz, any chunk size (app sends ~20-40 ms).
- Text JSON:
  - `{"t":"tap","id":"<tile id>"}` run a tile action
  - `{"t":"cancel"}` cancel active countdown / shutdown
  - `{"t":"dismiss"}` dismiss alarm/reminder
  - `{"t":"mic","on":true|false}` pause/resume voice processing
  - `{"t":"tts","playing":true|false}` phone is speaking; server ignores audio while true (+0.5 s after)
  - `{"t":"hello","device":"K50 Pro"}` optional

### Server -> phone (JSON text)
- `{"t":"config","tiles":[{"id":"chrome-johnny","label":"Chrome Johnny","icon":"globe","group":"app"}, ...],"wake":["trợ lý","jarvis"],"host":"MAY-TINH"}`
  `group` is `"app"` or `"power"`. icon in: globe, code, chat, play, app, lock, refresh, power, clock, bell, folder, music.
  Sent on connect and when config changes. Power tiles ids fixed: `power-lock`, `power-restart`, `power-shutdown`.
- `{"t":"state","status":"idle|listening|thinking|done|error","locked":false,"mic":true}`
- `{"t":"said","text":"Mở Chrome Johnny ..."}`  what was understood
- `{"t":"result","ok":true,"lines":["Chrome · Johnny · youtube.com","Antigravity"],"summary":"Đã mở 2 mục"}`
- `{"t":"speak","text":"..."}` phone speaks it (Android TextToSpeech vi-VN)
- `{"t":"countdown","action":"shutdown|restart","total":8,"remaining":5}` sent every second; `{"t":"countdown","action":null}` when cancelled/finished
- `{"t":"alarm","id":"r1","label":"Nghỉ giải lao"}` start ringing; `{"t":"alarm_end","id":"r1"}`
- `{"t":"reminders","items":[{"id":"r1","label":"...","at":"2026-12-24T23:40:00"}]}`
- `{"t":"error","message":"..."}`

## Server behaviour (MVP)
1. **Tiles** from `config/shortcuts.json` (auto-seeded on first run: detect Chrome profiles from `%LOCALAPPDATA%\Google\Chrome\User Data\Local State` (UTF-8!), Cốc Cốc `%LOCALAPPDATA%\CocCoc\Browser`, Antigravity `%LOCALAPPDATA%\Programs\Antigravity\Antigravity.exe`, Gemini via Start Menu `Gemini.lnk`, YouTube via default Chrome profile). Default tiles: Chrome Johnny (Profile 2), Chrome Văn Trường (Profile 1), Cốc Cốc, Antigravity, Gemini, YouTube + power-lock/restart/shutdown. User edits the JSON by hand (hot reload on change).
2. **Power**: `power-shutdown` / `power-restart` tap or voice -> 8 s countdown, cancel by `cancel` msg or voice word (hủy/thôi/dừng/cancel/stop). After countdown run `shutdown /s /t 0` or `/r /t 0`. Env `VAH_DRY_RUN=1` must log instead of executing any power/lock action (used by tests).
3. **Lock detection**: poll every 2 s (ctypes `OpenInputDesktop`); `locked=true` in `state`. While locked, block app/browser/script actions (reply result ok=false "Laptop đang khóa, mở khóa máy để chạy lệnh này"); allow volume/media, reminders, Q&A, shutdown/restart (with countdown).
4. **Voice**: energy VAD (numpy) on 16 kHz PCM -> utterance (end after ~0.9 s silence, max 15 s, 0.4 s pre-roll). Ignore audio while `tts.playing`. Each utterance -> `AIProvider` (Gemini, model from `config/settings.json`, key from env `GEMINI_API_KEY` or `config/secrets.env`) with the WAV + system prompt (wake words, tile list, Chrome profiles) + function declarations. Wake word required in idle ("trợ lý", "jarvis"...); a 15 s follow-up window after a *Q&A answer* only (not after opening apps) needs no wake word; during countdown only cancel words are checked. If the model returns no wake word -> silently ignore (state back to idle, no `said`).
   Tools: `open_app(id)`, `open_browser_profile(browser, profile, url?)`, `open_url(url, browser?, profile?)`, `system_power(action: shutdown|restart|sleep|lock|cancel, delay_seconds?)`, `system_control(action: volume_up|volume_down|mute|play_pause|next|prev|volume_set, value?)`, `close_app(name)` (WM_CLOSE only, no force-kill), `set_reminder(label, delay_seconds)`, `list_timers()`, `cancel_timer(id|all)`, `schedule_action(tool, args, delay_seconds)`. Plus a plain-text `answer` for Q&A (-> `speak` + `said`/`result`). Single API call per utterance.
   No API key => voice disabled with `error` message once; tiles still work.
5. Timers persisted in `config/timers.json`.
6. Logging to `logs/hub.log` (utterance text, tool calls, results).
7. Never expose arbitrary shell execution to the AI.

## Files the server owner must deliver
`server/pyproject.toml` (uv, python 3.12), `server/hub/` package, `server/tests/` (pytest; fake WS client; dry-run), `start-admin.bat` (UAC elevate -> run server in a visible console), `config/settings.example.json`, `README` section in `docs/RUN.md` (Vietnamese: install with `uv sync`, put key in `config/secrets.env`, run start-admin.bat, pair from app, firewall rule via `scripts/allow-firewall.ps1` for Private network TCP 8765 + `scripts/remove-firewall.ps1`).
