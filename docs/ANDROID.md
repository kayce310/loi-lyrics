# Chuẩn bị cho app Android

Tài liệu này ghi lại: (1) những gì **đã làm sẵn trong repo** để giao diện Lời sẵn sàng thành app di động, (2) vì sao chưa thể chỉ “đóng gói” bản Windows thành APK, và (3) lộ trình + lệnh cụ thể để dựng app Android thật bằng Capacitor.

> Trạng thái: máy hiện tại **chưa cài Node.js và Android SDK** nên chưa có project Gradle/APK trong repo. Phần web (PWA + giao diện điện thoại) đã xong và được kiểm thử; phần native là kế hoạch kỹ thuật bên dưới.

## 1. Đã có sẵn trong repo

| Hạng mục | Tệp | Ghi chú |
| --- | --- | --- |
| Logo & bộ biểu tượng | `assets/logo.svg` → `tools/make_logo.py` → `public/icons/` | `icon-192.png`, `icon-512.png` (any), `icon-maskable-192.png`, `icon-maskable-512.png` (maskable, an toàn trong vùng tròn của Android), `apple-touch-icon.png`, `logo.svg`. Chạy `python tools\make_logo.py` sau khi sửa logo. |
| Web App Manifest | `public/manifest.webmanifest` | `display: standalone`, `start_url: /`, `theme_color/background_color: #070810`, đủ icon `any` + `maskable`, 2 lối tắt: **Tìm bài hát** (`/?action=search`) và **Chế độ tập trung** (`/?action=focus`). |
| Service worker | `public/sw.js` | Network-first cho vỏ giao diện; **không đụng** `/api/*`, `/auth/*`. Chỉ dùng cache khi server không phản hồi. Đổi `CACHE_VERSION` khi sửa vỏ. |
| Meta cho điện thoại | `public/index.html` | `viewport-fit=cover`, `theme-color`, `color-scheme`, `apple-mobile-web-app-*`, `manifest`, favicon SVG/PNG, `apple-touch-icon`. |
| MIME chuẩn | `server.py` (`STATIC_MIME`) | `.js` → `text/javascript` (bắt buộc để service worker đăng ký được), `.webmanifest` → `application/manifest+json`. |
| Giao diện điện thoại | `public/style.css` | ≤ 980 px: một cột, **lời nằm ngay dưới thẻ bài đang phát** (`.side { display: contents }` + `order`), các bảng Nguồn/Gần đây xuống dưới; `minmax(0, 1fr)` để không tràn ngang. ≤ 560 px: thanh trên chỉ còn logo + “Lời” + 4 nút tròn 40 px (ô chọn nguồn ưu tiên ẩn — bấm trực tiếp vào nguồn trong bảng “Nguồn đang phát”), vùng an toàn tai thỏ/thanh cử chỉ (`env(safe-area-inset-*)`), chặn kéo-làm-mới, chống zoom khi chạm nút. |
| Test hồi quy | `tests/test_pwa.py` | 6 test: manifest + icon tồn tại, danh sách cache của SW, MIME, meta trong `index.html`, đăng ký SW + nghe trực tiếp âm thanh máy, bố cục điện thoại. |

Đã kiểm thử bằng Edge giả lập thiết bị (CDP, mobile + touch): **390×844**, **360×740**, xoay ngang **844×380** — không tràn ngang (`scrollWidth == innerWidth`), lời hiện ngay trong màn hình đầu tiên cùng thẻ bài, hộp Cài đặt cuộn được, trạng thái “Không lấy được tên bài từ NhacCuaTui” vừa khung. Không có test nào chạy trên APK thật (chưa có APK).

## 2. Vì sao chưa thể chỉ đóng gói web thành APK

Giao diện `public/` là HTML/CSS/JS thuần nên chạy tốt trong WebView. Nhưng mọi dữ liệu hiện do `server.py` (Python, chỉ Windows) cung cấp:

| Chức năng | Hiện tại (Windows) | Trên Android cần |
| --- | --- | --- |
| Bài đang phát trên máy | `scripts/now-playing.ps1` đọc Windows SMTC (mọi media session) | `NotificationListenerService` + `MediaSessionManager.getActiveSessions()` (quyền **Notification access**). Trả cùng cấu trúc JSON `sessions[]` như `now-playing.ps1` để giao diện không phải đổi. |
| Nghe âm thanh máy cho trang ẩn tên bài | `scripts/record-loopback.ps1` (WASAPI loopback) | `AudioPlaybackCapture` (Android 10+, cần `MediaProjection` + foreground service). Lưu ý: chỉ bắt được app **cho phép** ghi âm thanh; app DRM/Spotify có thể chặn → phải có thông báo và fallback sang micro. |
| Nghe bằng micro (thiết bị khác) | `getUserMedia` trong WebView + `POST /api/recognize` | `RECORD_AUDIO` + `getUserMedia` (WebView) hoặc plugin micro; upload WAV thẳng tới AudD. |
| Tìm & xác nhận lời | `server.py`: LRCLIB, `verify_match` (nghệ sĩ/tên/thời lượng/đồng bộ), live, playlist YouTube (`yt_search_video`, `parse_chapter_segments`…), NetEase, kho lời cá nhân | **Phần lớn công việc**: hoặc gọi LRCLIB trực tiếp từ app (kiểm tra CORS; không thì dùng HTTP native) và **port bộ logic xác nhận** sang Kotlin/TypeScript, hoặc giữ `server.py` trên PC và cho app nói chuyện qua LAN (mở `0.0.0.0` + mã ghép đôi, chỉ khi ở cùng Wi-Fi). |
| Kho lời của bạn | `data/custom-lyrics.json` | `@capacitor/preferences` (hoặc SQLite/Room). |
| Token Spotify/AudD/Last.fm | `config.json` / `%APPDATA%\Loi\config.json` | `EncryptedSharedPreferences`; **không nhúng token AudD vào APK phát hành công khai** — giữ cách “người dùng tự dán token” như bản Windows hoặc dựng proxy. |
| Kết nối Spotify | PKCE, redirect `http://127.0.0.1:4783/auth/spotify/callback` | Custom Tabs + deep link `app.loi.lyrics://callback` (thêm Redirect URI mới trong Spotify Dashboard). |

## 3. Hai cách đóng gói

- **A. PWA → TWA (Bubblewrap / PWABuilder)**: nhanh, nhưng cần một origin HTTPS và backend chạy ở đâu đó. Ở giai đoạn này PWA đã dùng được để **cài trên máy tính** (Edge/Chrome → *Cài đặt trang này như ứng dụng*) và để kiểm thử giao diện điện thoại; đóng TWA chỉ hợp lý sau khi có máy chủ công khai.
- **B. Capacitor (khuyến nghị cho app thật)**: nhúng thẳng `public/` vào APK, viết plugin Kotlin cho media session + âm thanh hệ thống, không cần máy chủ.

## 4. Lộ trình Capacitor (làm trên máy có Node + Android Studio)

### Chuẩn bị một lần

1. Cài **Node.js LTS**, **Android Studio** (kèm Android SDK, JDK).
2. Trong thư mục repo:
   ```bat
   npm init -y
   npm i @capacitor/core @capacitor/cli @capacitor/android @capacitor/app @capacitor/preferences @capacitor/status-bar
   npx cap init "Lời" app.loi.lyrics --web-dir=public
   npx cap add android
   npx cap sync android
   npx cap open android
   ```
3. `capacitor.config.json` nên đặt `appId: "app.loi.lyrics"`, `appName: "Lời"`, `webDir: "public"`, `backgroundColor: "#070810"`, `android.allowMixedContent: false`.
4. Icon/splash Android: xuất `assets/logo.svg` ra PNG 1024 px (hoặc dùng `public/icons/icon-maskable-512.png`) rồi `npx @capacitor/assets generate --android`.
5. Tạo keystore để ký bản phát hành (giữ file + mật khẩu cẩn thận, không commit):
   ```bat
   keytool -genkeypair -v -keystore loi-release.keystore -alias loi -keyalg RSA -keysize 2048 -validity 10000
   ```

### Giai đoạn 1 — “Lời trên điện thoại” dùng được ngay (nên làm trước)

- Thêm lớp cầu nối nhỏ trong `public/app.js`: `window.LoiNative` (nếu có) thay cho `fetch('/api/...')`; khi chạy trên web giữ nguyên như hiện tại.
- Plugin Kotlin `LoiMediaSession` (NotificationListenerService) trả JSON giống `/api/now` → app tự nhận bài từ Spotify, YouTube Music, NhacCuaTui, Zing MP3, VLC… mà không cần máy tính.
- Tìm lời: gọi LRCLIB từ app + port `verify_match` / làm sạch tiêu đề sang TypeScript (có thể đối chiếu 41 test trong `tests/`). Kho lời cá nhân chuyển sang `@capacitor/preferences`; token lưu bằng `EncryptedSharedPreferences`.
- Micro: xin `RECORD_AUDIO`, dùng `getUserMedia` trong WebView hoặc plugin ghi WAV 8 giây → gửi AudD (người dùng tự nhập token trong Cài đặt).
- Kết quả: APK nội bộ cài được, có lời đồng bộ, giao diện đúng như bản mobile đã QA.

### Giai đoạn 2 — Ngang bản Windows

- `LoiSystemAudio` bằng `MediaProjection` + `AudioPlaybackCapture` cho nút **Nghe trực tiếp từ máy** (thay `record-loopback.ps1`), kèm foreground service và thông báo trạng thái.
- Spotify OAuth qua Custom Tabs + deep link; Last.fm; bật/tắt NetEase.
- Video playlist YouTube (đọc tracklist trong mô tả) — có thể gọi API công khai từ app.
- Nút chia sẻ lời (`@capacitor/share`), thông báo/lock screen hiện lời đang hát (tuỳ chọn).

### Giai đoạn 3 — Phát hành

- Ký bản release (AAB), kiểm thử trên máy thật với từng app nhạc (Spotify, YouTube Music, NhacCuaTui, Zing MP3, VLC), rà soát quyền riêng tư (không gửi dữ liệu ngoài LRCLIB/AudD/Spotify khi người dùng bật).
- Google Play Console (phí một lần) hoặc phân phối APK qua GitHub Releases cạnh `Loi.exe`.

## 5. Lưu ý kỹ thuật & pháp lý

- `MediaSessionManager.getActiveSessions()` yêu cầu quyền **Notification access** do người dùng bật thủ công; hướng dẫn trong màn hình chào lần đầu.
- `AudioPlaybackCapture` chỉ hoạt động với app nguồn cho phép capture (mặc định bật cho app target Android 10+, nhưng app phát nhạc có DRM thường tắt). Khi bị chặn, báo rõ và gợi ý dùng micro.
- Không nhúng token AudD của nhà phát triển vào APK công khai; giữ mô hình “tự nhập token”.
- NetEase là API không chính thức — giữ mặc định tắt như bản Windows.
- Logo/icon Android sinh từ cùng `assets/logo.svg` để đồng bộ với bản Windows và web.
