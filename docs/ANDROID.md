# Lời cho Android

Lời có **app Android thật** (`Loi-android.apk`, Android 7.0+), đóng gói cùng Release với `Loi.exe` — không cần Gradle, không cần máy tính chạy kèm.

- **Tải:** [`Loi-android.apk`](https://github.com/kayce310/loi-lyrics/releases/latest) ở mục Releases (file `.apk`), mở trên điện thoại và cho phép “Cài đặt từ nguồn không xác định” khi được hỏi.
- **Dùng ngay:** mở app → bấm **Nghe & đoán bài** (lần đầu cần dán token AudD miễn phí vào Cài đặt — [dashboard.audd.io](https://dashboard.audd.io/)), hoặc **Tìm bài hát** để tra lời và hát theo; bật **Tự nhận nhạc đang phát** (quyền truy cập thông báo) để Lời tự hiện lời khi bạn phát nhạc trên Spotify, YouTube Music…; bấm **Nổi lời** để đưa lời thành khung nổi trên màn hình khác (livestream, quay video).

## 1. App Android hiện có gì

| Tính năng | Cách hoạt động trên điện thoại |
| --- | --- |
| **Nghe & đoán bài quanh bạn** (quán cà phê, loa ngoài…) | Micro (ghi trực tiếp bằng `AudioRecord` của Android, không phụ thuộc WebView) → 8 giây → AudD → tên bài + ca sĩ → tự tra lời đồng bộ LRCLIB, ưu tiên “Kho của bạn”. Cần token AudD (nhập 1 lần trong Cài đặt). Không nghe thấy âm thanh → báo rõ + nút **Thử lại**; chưa cấp quyền Micro → hướng dẫn bật trong Cài đặt. |
| **Tìm lời nhanh để hát theo** | Ô tìm kiếm → LRCLIB → lời đồng bộ tự cuộn & tô sáng; lịch sử *Gần đây* để mở lại nhanh; phím tắt ngoài màn hình chính: **Tìm lời**, **Hát ngay** (nhấn giữ icon app). |
| **Tự hiện lời khi phát nhạc trên điện thoại** | Sau khi bật **quyền truy cập thông báo** một lần, Lời đọc media session của **app nhạc & trình duyệt** đang phát (Spotify, YouTube Music, YouTube, Zing MP3, trình phát nhạc, Chrome, Cốc Cốc, Edge, Firefox…). **Không đọc tin nhắn, thông báo mạng xã hội** (Facebook, Zalo, Messenger, TikTok, Telegram…) hay bất kỳ app nào khác. Nhiều nguồn cùng lúc → ưu tiên/tự chuyển như bản Windows. |
| **Kho lời của bạn** | Thêm/sửa/xoá lời (văn bản hoặc LRC) cho bất kỳ bài nào; lưu trên điện thoại, luôn ưu tiên hơn LRCLIB — kể cả với bài mở từ kết quả tìm kiếm. |
| **Chế độ hát & livestream** | **Chế độ tập trung**: lời toàn màn hình, giữ màn hình luôn sáng. **Nổi lời**: khung lời nổi trên ứng dụng khác (camera, app livestream…), kéo được, tự chạy theo bài đang phát hoặc chuyển câu bằng tay (‹ Trước / Tiếp ›). Cần cấp quyền “Hiển thị trên ứng dụng khác”. |
| **Sao chép lời** | Nút *Sao chép* chép toàn bộ lời vào bộ nhớ tạm của điện thoại. |
| **Giao diện** | Tối, kính mờ, tối ưu một tay: lời nằm ngay dưới thẻ bài đang phát, nút bấm ≥ 40 px; **Tự xác nhận lời** (tên + nghệ sĩ + thời lượng) giữ nguyên như bản Windows để không hiện lời sai bài. |

## 2. Cách hoạt động (không cần máy chủ)

- **Vỏ app**: một `MainActivity` (Java) chứa `WebView` nạp giao diện `public/` đã đóng gói trong APK qua origin ảo `https://appassets.local` (thay `server.py`). Nhờ origin HTTPS, `localStorage`… hoạt động bình thường. WebView luôn tải tài nguyên ở chế độ không cache (`LOAD_NO_CACHE`, header `no-store`, URL gắn `?v=<versionCode>`) nên bản cập nhật không bao giờ chạy nhầm JS/CSS cũ; origin giữ nguyên nên token và kho lời trên máy còn nguyên.
- **Quyền truy cập thông báo trên Android 11+**: các app nhạc/trình duyệt được nhận diện bằng tên gói + `<queries>` khai báo sẵn (không phụ thuộc việc Android ẩn app khỏi PackageManager), nên Spotify, YouTube Music, YouTube, Zing MP3, Chrome… luôn được đọc dù không nằm trong danh sách hiển thị. Trạng thái “Đã bật” lấy trực tiếp từ cài đặt hệ thống (không chờ service bind xong), nên sau khi cấp quyền app không hỏi lại nữa.
- **Cầu nối**: `LoiBridge` (`window.LoiAndroid`) cung cấp HTTP bất đồng bộ không vướng CORS (`LoiAndroid.http`), media session hiện tại (`getNowPlaying`), clipboard, giữ màn hình sáng, mở cài đặt quyền truy cập thông báo, điều khiển khung nổi và mở liên kết ngoài.
- **Backend trên máy**: `android/web/android.js` được chèn vào `index.html` của bản APK (bản web/Windows không bị ảnh hưởng). Nó chặn `fetch('/api/*')` và cài đặt lại đúng các endpoint quen thuộc: `/api/status`, `/api/config`, `/api/now`, `/api/lyrics`, `/api/search`, `/api/custom`, `/api/custom/delete`, `/api/recognize`, `/api/recognize/system`. Phần tra lời + tự xác nhận là bản port gọn của `server.py` sang JavaScript, gọi thẳng LRCLIB và AudD; cấu hình + kho lời cá nhân lưu trong `localStorage` của WebView.
- **Media session (chỉ app nhạc & trình duyệt)**: `MediaSessionService` là một `NotificationListenerService` nhưng **không bao giờ đọc thông báo** — không ghi đè `onNotificationPosted`, không gọi `getActiveNotifications()`. Nó chỉ nghe media session của các package nằm trong danh sách cho phép: app nhạc đã biết (Spotify, YouTube Music, YouTube, SoundCloud, Zing MP3, VLC, Apple Music, Deezer, Tidal, trình phát nhạc của hãng…), app hệ thống xếp loại âm thanh (`CATEGORY_AUDIO`) hoặc có tên nói về nhạc/radio/podcast/player, và trình duyệt (nhận diện qua khả năng mở liên kết `https` + danh sách trình duyệt phổ biến). Tin nhắn & mạng xã hội (Facebook, Messenger, Zalo, Instagram, TikTok, Telegram, WhatsApp, Gmail…) bị **loại trước khi đọc metadata**. Trong Cài đặt, mục *Tự nhận nhạc đang phát* giải thích rõ điều này và liệt kê đúng các app nhạc + trình duyệt được phép trên máy bạn.
- **Micro gốc**: `MainActivity` ghi bằng `MediaRecorder` (AAC trong file `.m4a`, ~100 KB cho 8 giây) — API ghi âm chuẩn mà mọi app ghi âm Android dùng, ổn định hơn `AudioRecord` đọc thô (vốn trả về im lặng trên một số máy) — sau khi có quyền `RECORD_AUDIO`. Mức âm lượng lấy từ `getMaxAmplitude()` mỗi ~90 ms, gửi lên giao diện theo thời gian thực (24 vạch sóng nhảy theo tiếng) rồi gửi file cho AudD. Giao diện có đồng hồ canh (watchdog) nên luôn có thông báo: im lặng → “Không nghe thấy âm thanh nào…”, không có dữ liệu → “Không nhận được tín hiệu từ micro…”, treo → “Micro không phản hồi…”, chưa cấp quyền → hướng dẫn bật quyền, lỗi máy → kèm mã lỗi ngắn; huỷ giữa chừng an toàn; “Thử micro” 3 giây khi chưa có token.
- **Nhận diện tiêu đề video “bẩn” (YouTube…)**: app YouTube thường đưa cả tiêu đề video làm tên bài, ví dụ “Gấp đôi da diết với 2 bản tình ca Anh Chưa Thương Em Đến Vậy Đâu - Rồi Em...”. Khi tìm thường thất bại, Lời (cả Android lẫn Windows) tách tiêu đề theo dấu phân cách, bỏ đoạn mào đầu (“với 2 bản tình ca”, “liên khúc”, “tuyển tập”…), thử từng cụm với LRCLIB và chỉ nhận bài có **tiêu đề nằm trọn trong cụm**, có lời đồng bộ, ≥ 2 từ có nghĩa và không dài hơn video/phiên đang phát (độ tin cậy “khớp theo tên bài + thời lượng”). Ví dụ trên ra đúng “Anh Chưa Thương Em Đến Vậy Đâu — Myra Trần”.
- **Khung nổi “Nổi lời”**: `WindowManager` overlay (`TYPE_APPLICATION_OVERLAY`) vẽ bằng Java, không cần mạng; JS đẩy danh sách câu + câu đang hát, người dùng có thể chuyển thủ công (chế độ Thủ công) hoặc để tự chạy (Tự động).
- **Quyền**: `INTERNET`; `RECORD_AUDIO` (chỉ hỏi khi bấm micro hoặc *Thử micro*); `SYSTEM_ALERT_WINDOW` (chỉ hỏi khi bấm *Nổi lời*); quyền truy cập thông báo (chỉ hỏi khi bật *Tự nhận nhạc đang phát*, phạm vi đọc giới hạn ở app nhạc & trình duyệt như trên). Không có analytics, không tài khoản, không quảng cáo.

## 3. Dựng APK từ mã nguồn

Không cần Gradle/Node/Android Studio; chỉ cần **JDK 17+** và **Android SDK** (platform `android-35` + build-tools `35.0.0`, cài bằng `sdkmanager`):

```bat
python android\build_apk.py --sdk "%ANDROID_SDK_ROOT%" --jdk "%JAVA_HOME%"
```

Kết quả: `dist\Loi-android.apk` (~1 MB). Script tự động: chép `public/` + chèn `android/web/android.js` vào `index.html`, biên dịch tài nguyên bằng `aapt2`, `javac` → `d8` → đóng gói → `zipalign` → ký bằng `apksigner` (`android/loi-release.keystore`, mật khẩu `loi-lyrics` — **keystore công khai cố ý được commit** để bản cập nhật cài đè lên bản cũ; không dùng cho mục đích bảo mật). Phiên bản Android nằm trong `android/version.properties` (`versionName`, `versionCode`, `minSdk`, `targetSdk`).

- **CI**: workflow `.github/workflows/build.yml` có thêm job `build-android` (Ubuntu, Temurin 17, Android SDK) dựng APK ở mọi lần đẩy và đính kèm `Loi-android.apk` vào GitHub Release khi đẩy tag `v*`.
- **Icon**: sinh từ cùng `assets/logo.svg` bằng `python tools\make_logo.py` (mipmap legacy + adaptive icon foreground 108 dp).
- **Muốn đổi sang hướng Capacitor/Gradle?** Không cần thiết cho phạm vi hiện tại; nếu sau này thêm plugin native phức tạp, có thể chuyển `android/web/android.js` sang cầu nối plugin — giao diện `public/` giữ nguyên.

## 4. Kiểm thử & giới hạn

- **Đã kiểm thử**: 51 unit test offline + bộ live QA 90/90 trên bản Windows; APK được kiểm tra bằng `apksigner verify` + `aapt2 dump badging` (gói `app.loi.lyrics`, phiên bản, quyền, icon, `resources.arsc` không nén). Phần web + backend Android (`android.js`) được chạy end-to-end trong Edge giả lập điện thoại 390×844 với cầu nối native giả: trạng thái chờ, cài đặt (chỉ hiện mục Android + AudD; mục *Tự nhận nhạc đang phát* hiển thị trạng thái, danh sách app nhạc/trình duyệt không chứa mạng xã hội, nút mở cài đặt quyền), tìm lời thật qua LRCLIB, kho lời cá nhân (thêm/xoá), media session tự động + chuyển nguồn khi nguồn ưu tiên dừng, **micro gốc** (ghi → token → AudD giả lập → lời; im lặng → báo lỗi + Thử lại; từ chối quyền → hướng dẫn; watchdog khi native không phản hồi → “Micro không phản hồi…”; *Thử micro* khi chưa có token → “Micro hoạt động tốt”), nút Nổi lời, giữ màn hình sáng, sao chép, nút Back.
- **Chưa kiểm thử trên máy Android thật trong quá trình dựng** (môi trường build không có thiết bị/emulator): lớp Java (chọn tệp trong APK, xin quyền micro, đọc media session, vẽ khung nổi) đã biên dịch và rà soát nhưng bạn là người chạy thử đầu tiên. Nếu gặp lỗi, gửi mô tả thao tác + dòng thời gian để mình sửa nhanh.
- **Chưa có trên bản Android**: Spotify/Last.fm qua Web API, nguồn phụ NetEase, video playlist YouTube nhiều phân đoạn, nghe trực tiếp âm thanh hệ thống (loopback) — điện thoại dùng micro để nghe nhạc phát ra loa.
- **Pháp lý & riêng tư**: không nhúng token AudD vào APK; token do bạn tự dán và chỉ lưu trên máy. Khi nhận diện, đoạn ghi 8 giây được gửi tới AudD; khi tra lời, tên bài/ca sĩ/thời lượng được gửi tới LRCLIB. Không có dữ liệu nào gửi tới máy chủ của Lời (không tồn tại máy chủ nào).
