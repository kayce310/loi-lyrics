<p align="center">
  <img src="docs/icon.png" width="104" height="104" alt="Logo Lời bài hát">
</p>

<h1 align="center">Lời bài hát</h1>

<p align="center"><b>Biết bài đang nghe, hiện lời ngay.</b></p>

<p align="center">
  Ứng dụng mã nguồn mở cho Windows và Android: hiển thị lời bài hát đồng bộ, tô sáng từng câu cho mọi thứ bạn đang nghe —<br>
  nhạc trên máy, nhạc trong quán cà phê, nhạc từ điện thoại hay phát ra loa.
</p>

<p align="center">
  <a href="https://github.com/kayce310/loi-lyrics/releases/latest"><img src="https://img.shields.io/github/v/release/kayce310/loi-lyrics?style=flat-square&label=release&color=7c5cff" alt="Bản phát hành mới nhất"></a>
  <a href="https://github.com/kayce310/loi-lyrics/actions/workflows/build.yml"><img src="https://github.com/kayce310/loi-lyrics/actions/workflows/build.yml/badge.svg" alt="Trạng thái build"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/kayce310/loi-lyrics?style=flat-square&color=38bdf8" alt="Giấy phép MIT"></a>
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-2563eb?style=flat-square" alt="Windows 10 | 11">
  <img src="https://img.shields.io/badge/Android-7.0%2B-3DDC84?style=flat-square&logo=android&logoColor=white" alt="Android 7.0+">
  <img src="https://img.shields.io/badge/Python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.9+">
</p>

<p align="center">
  <b>Tiếng Việt</b> · <a href="README.en.md">English</a>
</p>

![Giao diện Lời bài hát trên Windows](docs/screenshot.png)

**Lời bài hát** là ứng dụng nhỏ gọn, miễn phí và mã nguồn mở giúp bạn xem lời bài hát đồng bộ cho bất cứ thứ gì đang phát: YouTube hay Spotify trên máy, nhạc trong quán cà phê cần “nghe để đoán bài”, nhạc từ điện thoại, hoặc âm thanh phát ra từ loa ngoài. Không tài khoản, không quảng cáo, không theo dõi.

## Mục lục

- [Tính năng](#tính-năng)
- [Ảnh chụp](#ảnh-chụp)
- [Tải về](#tải-về)
- [Cách hoạt động](#cách-hoạt-động)
- [Cài đặt kết nối (không bắt buộc)](#cài-đặt-kết-nối-không-bắt-buộc)
- [Phím tắt](#phím-tắt)
- [Mẹo và xử lý sự cố](#mẹo-và-xử-lý-sự-cố)
- [Quyền riêng tư](#quyền-riêng-tư)
- [Dựng và kiểm thử](#dựng-và-kiểm-thử)
- [Cấu trúc dự án](#cấu-trúc-dự-án)
- [Android](#android)
- [Đóng góp](#đóng-góp)
- [Ghi công](#ghi-công)
- [Giấy phép](#giấy-phép)

## Tính năng

### Nhận diện nguồn đang phát

- **Mọi media session trên Windows** — Spotify, YouTube, Zing MP3, NhacCuaTui, Apple Music, VLC… bất kỳ app hoặc trang nào có media session. Mỗi tab đang phát là một nguồn riêng (`Edge (1)`, `Edge (2)`…).
- **Nhiều nguồn cùng lúc** — chọn *nguồn ưu tiên* trong danh sách; khi nguồn đó dừng (tạm dừng, đóng app), Lời bài hát tự chuyển sang nguồn đang phát khác và tự quay lại khi nguồn ưu tiên phát tiếp. Nguồn không lộ tên bài được xếp sau các nguồn nhận diện được.
- **Trang chỉ gửi tiêu đề chung (NhacCuaTui, TikTok, Facebook, Instagram…)** — nhiều web player và mạng xã hội không gửi tên bài cho Windows. Lời bài hát nhận ra tiêu đề trang, **không tra bừa** theo tiêu đề đó, mà gợi ý *Nghe trực tiếp từ máy* (đoán đúng bài đang phát), *Nghe bằng micro* hoặc *Tìm bài thủ công*.
- **Điện thoại hoặc máy khác** — kết nối Spotify (Web API, PKCE) hoặc Last.fm để lấy bài đang phát từ thiết bị khác (bản Windows).

### Lời đồng bộ và độ chính xác

- **Lời đồng bộ từ [LRCLIB](https://lrclib.net)** — tự cuộn và tô sáng đúng câu đang hát; màu giao diện chuyển theo ảnh bìa.
- **Tự xác nhận trước khi hiện lời** — chỉ hiển thị khi tên bài, nghệ sĩ và thời lượng khớp; thiếu căn cứ thì báo “chưa tìm thấy lời” kèm các lựa chọn thay thế (nghe trực tiếp để đoán lại bài, tự thêm lời, tìm bản khác…), thay vì hiện lời của bài khác. Nếu bản lời khớp tên bài + nghệ sĩ nhưng lệch thời lượng nhiều (video cắt ghép, bản sped-up, live không có bản tương ứng), app mở lời ở dạng văn bản kèm cảnh báo và nút **Vẫn bật đồng bộ** thay vì tự động tô sáng sai nhịp.
- **Chọn đúng bản lời, không lấy bản đầu tiên** (Windows và Android) — LRCLIB có thể có nhiều bản ghi cho cùng một bài (bản gốc, bản live, remix, bản cắt cụt). Lời bài hát chấm điểm từng bản theo độ phủ thời lượng, khoảng trống bất thường, mật độ câu, nhãn phiên bản (live/remix/cover) và độ khớp thời lượng để chọn bản đầy đủ, tin cậy nhất. Nút **Đổi bản lời (N)** mở danh sách các phiên bản; lựa chọn được ghi nhớ theo bài, và bản đang dùng có vẻ thiếu hoặc lệch nhịp sẽ hiện cảnh báo rõ.
- **Hiểu tiêu đề YouTube đa ngôn ngữ** (bản Windows) — bóc `(Official MV)`, `[Lyrics]`, `Clip Officiel`, `Ost. …`, tách `Ca sĩ - Bài hát` / `Bài hát | Ca sĩ`, dấu nháy kiểu K-pop/Nhật/Trung, kênh `VEVO`, `- Topic`… Kể cả tiêu đề video dài kiểu “Gấp đôi da diết với 2 bản tình ca Anh Chưa Thương Em Đến Vậy Đâu - Rồi Em...”: app tách cụm, bỏ đoạn mào đầu và tìm đúng bài có lời đồng bộ nằm trong tiêu đề (kèm ghi chú “khớp theo tên bài + thời lượng”).
- **Video playlist hoặc tổng hợp** (bản Windows) — với video dài không có lời riêng, Lời tìm đúng video (tên + kênh + thời lượng), đọc tracklist có mốc thời gian trong phần mô tả, hiện lời của bài đang phát và tự chuyển khi video sang bài kế tiếp (kể cả khi tua lùi).
- **Bản live và concert** (bản Windows) — dùng bản live nếu LRCLIB có bản khớp thời lượng; nếu không, lời được hiện ở dạng văn bản kèm cảnh báo và có thể khớp nhịp lại từ câu đang hát.
- **Tap-to-sync** — bấm thẳng vào câu đang hát để khớp lại lời từ câu đó; độ lệch được lưu riêng cho từng bài (và từng phân đoạn playlist). Nút `−0.5s` / `+0.5s` để tinh chỉnh.
- **Nguồn lời phụ NetEase** (tuỳ chọn, mặc định tắt, bản Windows) — dùng khi LRCLIB chưa có lời. Chỉ mục lời NetEase cũng được dùng cho ô tìm kiếm ở cả Windows và Android (kể cả khi công tắc tắt); bấm vào kết quả chỉ có trên NetEase sẽ tải lời từ NetEase.
- **Tìm theo tên bài, ca sĩ hoặc lời bài hát** — ô tìm kiếm nhận cả một cụm trong lời (gõ không dấu vẫn tìm được): ưu tiên **kho lời của bạn**, lời đã từng tra trên máy (Windows: lời đã cache; Android: tối đa 120 bài gần nhất), rồi tới chỉ mục lời của NetEase Cloud Music và mục lục tên bài/ca sĩ của LRCLIB. Kết quả hiện kèm câu lời khớp; bấm vào sẽ mở lời đồng bộ từ LRCLIB (hoặc lời NetEase nếu LRCLIB chưa có bài đó).
- **Sao chép lời**.

### Kho lời của bạn

- **Tự thêm lời cho bất kỳ bài nào** — văn bản thường hoặc LRC có mốc `[00:12.50]` để tô sáng đồng bộ. Lời của bạn được lưu trên máy, luôn ưu tiên hơn kho ngoài (kể cả với bài mở từ kết quả tìm kiếm), sửa hoặc xoá bất cứ lúc nào và tự áp dụng khi gặp lại bài đó từ nguồn khác.

### Nghe và nhận diện bằng âm thanh (AudD)

- **Nghe trực tiếp âm thanh máy** (Windows) — thu 8 giây âm thanh hệ thống đang phát (WASAPI loopback, không dùng micro) cho nguồn cùng máy ẩn tên bài; phát hiện im lặng để nhắc bạn thay vì gửi đoạn rỗng.
- **Nghe bằng micro** — cho mọi âm thanh phát ra loa: trên điện thoại, đưa máy lại gần loa (quán cà phê, quán ăn, buổi tiệc…); trên Windows, dùng khi âm thanh phát từ thiết bị khác (điện thoại, loa ngoài…).

### Ứng dụng Android thật (`LoiBaiHat-android.apk`)

- **Nghe & đoán bài quanh bạn** — bấm micro, ghi 8 giây, Lời bài hát đoán tên bài + ca sĩ rồi tự tìm lời đồng bộ.
- **Tìm lời nhanh để hát theo** — gõ tên bài hoặc ca sĩ là có lời đồng bộ; lịch sử *Gần đây* mở lại nhanh; phím tắt ngoài màn hình chính **Tìm lời** và **Hát ngay**.
- **Tự hiện lời khi phát nhạc trên điện thoại** — sau khi bật quyền truy cập thông báo một lần, Lời bài hát đọc media session của **app nhạc & trình duyệt** đang phát (Spotify, YouTube Music, YouTube, Zing MP3, trình phát nhạc, Chrome, Cốc Cốc…). App **không đọc nội dung thông báo** và bỏ qua tin nhắn/mạng xã hội (Facebook, Zalo, Messenger, TikTok, Telegram, Gmail…) trước khi đọc dữ liệu. Nhiều nguồn cùng lúc có ưu tiên và tự chuyển nguồn; Cài đặt hiển thị các app nhạc & trình duyệt nhận diện được trên máy và ghi rõ phạm vi này.
- **Chế độ hát & livestream** — chế độ tập trung toàn màn hình (giữ màn hình luôn sáng) và **Nổi lời**: khung lời nổi trên ứng dụng khác, kéo được, tự chạy theo bài đang phát hoặc chuyển câu bằng tay — tiện cho livestream, quay video, hát karaoke.
- **Chọn bản lời thông minh** — cùng cơ chế chấm điểm độ tin cậy và nút **Đổi bản lời** như bản Windows; bản đang dùng và lựa chọn của bạn được ghi nhớ trên điện thoại.
- **Kho lời của bạn**, **sao chép lời**, giao diện tối tối ưu một tay. Chi tiết: [`docs/ANDROID.md`](docs/ANDROID.md).

### Giao diện và nền tảng

- Giao diện tối, kính mờ, màu chuyển theo bài; lịch sử *Gần đây* có ảnh thu nhỏ; chế độ **tập trung** toàn màn hình; tôn trọng `prefers-reduced-motion`.
- **Một file `LoiBaiHat.exe`** cho Windows — không cần cài đặt hay Python; hoặc chạy trực tiếp từ mã nguồn.
- **Tự cập nhật ngay trong app (Windows và Android)** — khi mở app, Lời bài hát tự kiểm tra bản mới trên GitHub Releases và hiện nút **Cập nhật ngay** (đồng thời có mục *Cập nhật ứng dụng* trong Cài đặt). Bản Windows tải `LoiBaiHat.exe`, kiểm tra dung lượng + SHA-256 rồi thay file đang chạy và tự khởi động lại. Bản Android tải `LoiBaiHat-android.apk` (hỗ trợ tải tiếp nếu bị ngắt), kiểm tra SHA-256 + đúng gói + chữ ký trùng bản đang cài + phiên bản mới hơn rồi cài qua **PackageInstaller** — cơ chế các app store dùng: lần đầu app giải thích rồi mở trang bật “Cho phép cài đặt ứng dụng không rõ nguồn gốc” cho Lời bài hát (bắt buộc với mọi app tự cài APK trên Android 8+); sau đó trên Android 12+ bản mới được cài ngầm, không hỏi lại và app tự mở lại. Trên **Xiaomi (MIUI/HyperOS)** hệ thống chặn cài ngầm nên app chủ động hiện màn hình xác nhận của hãng (bấm Cập nhật/Cài đặt); máy/ROM khác vẫn yêu cầu xác nhận cũng hiện hộp thoại của Android, còn nếu ROM từ chối phiên cài ngầm thì app tự thử lại một lần qua màn hình xác nhận với đúng APK đã tải (không tải lại). Dữ liệu, kho lời và các quyền đã cấp được giữ nguyên; bản chạy từ mã nguồn chỉ mở trang Releases.
- **Cài như ứng dụng (PWA)** trên Edge/Chrome, kèm lối tắt “Tìm bài hát” và “Chế độ tập trung”.

## Ảnh chụp

| Chọn bản lời (Windows) | Điện thoại (Android) |
| :---: | :---: |
| ![Chọn bản lời trên Windows](docs/versions.png) | <img src="docs/mobile.png" width="260" alt="Giao diện Lời bài hát trên điện thoại"> |
| Danh sách phiên bản lời (bản gốc, bản live, bản thiếu lời…) kèm thời lượng, số câu và độ phủ | Lời nằm ngay dưới thẻ bài đang phát, có nút **Đổi bản lời** và **Nổi lời** cho livestream |

## Tải về

### Windows — `LoiBaiHat.exe`

**[Tải `LoiBaiHat.exe` mới nhất](https://github.com/kayce310/loi-lyrics/releases/latest)** từ trang Releases.

1. Nhấp đúp để chạy — app mở trong cửa sổ riêng (Edge/Chrome ở chế độ app), không cần cài đặt.
2. Yêu cầu Windows 10/11. Không cần cài Python khi dùng bản `.exe`.
3. Lần đầu chạy, Windows SmartScreen có thể cảnh báo vì file chưa ký số — bấm **More info → Run anyway**.
4. Khi có bản mới, app tự báo và cập nhật ngay trong app (tải `LoiBaiHat.exe` từ GitHub Releases, kiểm tra SHA-256, thay file rồi tự khởi động lại — không cần tải/cài thủ công); mục *Cập nhật ứng dụng* trong Cài đặt cũng có nút kiểm tra/cập nhật.

Muốn app tự khởi động cùng Windows: nhấn `Win + R`, gõ `shell:startup`, rồi kéo lối tắt của `LoiBaiHat.exe` vào thư mục vừa mở.

### Android — `LoiBaiHat-android.apk`

**[Tải `LoiBaiHat-android.apk` mới nhất](https://github.com/kayce310/loi-lyrics/releases/latest)** (cùng trang Releases, khoảng 1 MB), yêu cầu Android 7.0 trở lên.

1. Mở file `.apk` trên điện thoại; lần đầu Android sẽ hỏi cho phép **cài đặt từ nguồn không xác định** — bật cho trình quản lý tệp/trình duyệt đang mở file rồi bấm **Cài đặt**.
2. Mở **Lời bài hát**. Muốn *Nghe & đoán bài*: vào **Cài đặt** (bánh răng) dán token AudD (lấy miễn phí, có bản dùng thử tại [dashboard.audd.io](https://dashboard.audd.io/)) rồi bấm **Lưu cài đặt**.
3. Khi được hỏi, cấp quyền **Micro** (cho nút nghe & đoán bài), **Hiển thị trên ứng dụng khác** (cho nút *Nổi lời*) và **Truy cập thông báo** (cho *Tự nhận nhạc đang phát*). Không bật cũng dùng được tìm lời, kho lời của bạn và chế độ tập trung.

> **Cập nhật & cài đè:** các bản Android từ 1.6.0 dùng cùng tên gói (`app.loi.lyrics`) và cùng khoá ký nên cài đè lên bản cũ sẽ giữ nguyên token AudD, kho lời, lịch sử *Gần đây* và các quyền đã cấp. Từ bản 1.8.0, app tự kiểm tra bản mới và có nút **Cập nhật ngay** (hoặc Cài đặt → *Cập nhật ứng dụng*). Từ bản 1.8.2, bản Android cài qua `PackageInstaller` giống app store: chỉ lần đầu cần bật “Cho phép cài đặt ứng dụng không rõ nguồn gốc” cho **Lời bài hát** (app hiện hộp giải thích rồi mở đúng trang cài đặt); sau đó trên Android 12+ bấm **Cập nhật ngay** là app tải – kiểm tra chữ ký – cài ngầm – tự mở lại bản mới, không còn màn hình trình cài đặt. **Xiaomi/Redmi/POCO (MIUI/HyperOS)** không cho cài ngầm: app chủ động hiện màn hình xác nhận của hệ thống, bấm **Cập nhật/Cài đặt** là xong — vẫn là cập nhật đè, giữ nguyên dữ liệu và quyền đã cấp. Android 11 trở xuống hoặc ROM vẫn yêu cầu xác nhận cũng hiện hộp thoại của Android. Bạn vẫn có thể tải thủ công trên trang Releases nếu muốn. Tên hiển thị là **Lời bài hát** (file cài đặt `LoiBaiHat-android.apk`). Nếu sau khi cập nhật màn hình chính hiện **“Cấp lại quyền tự nhận nhạc”**, hãy bấm vào đó rồi tắt–bật lại **Lời bài hát** trong danh sách Truy cập thông báo — không cần gỡ app.

### Chạy từ mã nguồn (Windows)

Yêu cầu Python 3.9+ (chỉ dùng thư viện chuẩn, không cần cài thêm gói):

```bat
python server.py
```

hoặc nhấp đúp `start.bat` để tự mở cửa sổ app. Sau đó truy cập <http://127.0.0.1:4783>.

Cổng mặc định là `4783`; nếu bận, app tự thử cổng kế tiếp. Đổi bằng biến môi trường `PORT`.

### Cài như ứng dụng (PWA) trên máy tính

Mở <http://127.0.0.1:4783>, bấm biểu tượng **Cài đặt ứng dụng / Install app** trên thanh địa chỉ (hoặc menu ⋯ → *Ứng dụng* → *Cài đặt trang này như ứng dụng*). Lời bài hát sẽ có biểu tượng riêng, cửa sổ riêng và lối tắt “Tìm bài hát” / “Chế độ tập trung”. Service worker chỉ cache vỏ giao diện theo kiểu **network-first**; mọi lời gọi `/api/*` đi thẳng, không bị cache.

## Cách hoạt động

1. **Phát hiện nguồn phát** — trên Windows, `scripts/now-playing.ps1` đọc mọi media session qua SMTC (nguồn khác đến từ Spotify/Last.fm); trên Android, `MediaSessionService` đọc media session của hệ thống. Nguồn ẩn tên bài hoặc âm thanh ngoài đời được xử lý bằng nhận diện AudD (loopback trên Windows, micro trên điện thoại).
2. **Tra cứu lời** — làm sạch tiêu đề, tìm trên LRCLIB (và NetEase nếu bật ở bản Windows), ưu tiên tuyệt đối kho lời của bạn. Với video dài chưa có lời trên YouTube, bản Windows đọc tracklist trong mô tả công khai.
3. **Tự xác nhận và chọn bản lời** — chấm điểm khớp theo tên bài, nghệ sĩ, thời lượng; chấm điểm tin cậy nội dung lời (độ phủ thời lượng, khoảng trống bất thường, mật độ câu, nhãn live/remix/cover) để chọn bản đầy đủ nhất; xử lý riêng bản live và phân đoạn playlist ở bản Windows.
4. **Hiển thị** — đồng bộ câu đang hát theo thời gian thực; độ lệch và thao tác tap-to-sync được lưu riêng cho từng bài.

Bản Windows là một máy chủ HTTP nhỏ viết bằng Python (chỉ thư viện chuẩn) phục vụ giao diện HTML/CSS/JS thuần, đóng gói bằng PyInstaller thành một file `LoiBaiHat.exe`. Bản Android là một `WebView` chứa đúng giao diện đó, `android/web/android.js` cài đặt lại các endpoint `/api/*` ngay trên máy (LRCLIB, AudD, kho lời cá nhân), còn `LoiBridge` + `MediaSessionService` cung cấp mạng, media session, micro, khung lời nổi — không cần máy chủ, không cần Gradle.

## Cài đặt kết nối (không bắt buộc)

Trên **Windows**, mở **Cài đặt** (nút bánh răng) để nhập — mỗi mục có hướng dẫn từng bước ngay trong app. Trên **Android**, Cài đặt chỉ cần token AudD.

| Dịch vụ | Dùng để | Cần gì | Bản |
| --- | --- | --- | --- |
| **AudD** | Nhận diện âm thanh 8 giây (nghe trực tiếp từ máy hoặc qua micro) | API token tại [dashboard.audd.io](https://dashboard.audd.io/) (có bản dùng thử) | Windows, Android |
| **Spotify Web API** | Lấy bài đang phát trên điện thoại hoặc máy khác | Client ID miễn phí tại [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard) (chọn Web API); PKCE nên không cần Client Secret | Windows |
| **Last.fm** | Thay thế Spotify nếu bạn scrobble từ điện thoại | API key tại [last.fm/api/account/create](https://www.last.fm/api/account/create) và username | Windows |
| **NetEase Cloud Music** | Nguồn lời phụ khi LRCLIB chưa có lời (mặc định tắt) | Chỉ cần bật công tắc — API web không chính thức của NetEase nên có thể ngừng hoạt động | Windows |

Vì sao Spotify cần Client ID riêng? Spotify không cho ứng dụng khác đọc phiên đăng nhập trong trình duyệt — mỗi app phải tự đăng ký. Lời bài hát giữ thao tác ở mức tối thiểu: dán Redirect URI app hiển thị (có nút Sao chép), dán Client ID, bấm **Kết nối Spotify →** rồi **Agree** trên trang Spotify.

Cấu hình bản Windows lưu trong `config.json` (bản `.exe`: `%APPDATA%\Loi\config.json` — thư mục dữ liệu giữ tên `Loi` để tương thích bản cũ); token AudD trên Android lưu trong bộ nhớ riêng của app trên điện thoại. Biến môi trường (Windows) được ưu tiên hơn file:

| Biến | Tác dụng |
| --- | --- |
| `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`, `SPOTIFY_REDIRECT_URI` | Thông tin ứng dụng Spotify |
| `LASTFM_API_KEY`, `LASTFM_USERNAME` | Tài khoản Last.fm |
| `AUDD_API_TOKEN` | Token AudD |
| `NETEASE_ENABLED=1` | Bật nguồn lời phụ NetEase |
| `PORT`, `HOST` | Cổng (mặc định `4783`) và địa chỉ lắng nghe (mặc định `127.0.0.1`) |
| `LOI_NO_OPEN=1`, `LOI_DEBUG=1`, `OPEN_BROWSER=1` | Không mở cửa sổ app, in log request, mở bằng trình duyệt mặc định |

<details>
<summary>Mẫu <code>config.json</code> (<code>config.example.json</code>)</summary>

```json
{
  "spotify": {
    "clientId": "",
    "clientSecret": "",
    "redirectUri": ""
  },
  "lastfm": {
    "apiKey": "",
    "username": ""
  },
  "audd": {
    "apiToken": ""
  },
  "netease": {
    "enabled": false
  }
}
```

</details>

## Phím tắt

| Phím | Tác dụng |
| --- | --- |
| `/` hoặc `Ctrl+K` | Tìm bài hát |
| `M` | Nghe và đoán bài bằng micro |
| `F` | Bật/tắt chế độ tập trung |
| `[` / `]` | Lời hiện sớm/muộn hơn 0,5 giây |
| `C` | Sao chép lời |
| `Esc` | Đóng hộp thoại / thoát chế độ tập trung |

Trên Android, nút **Back** của hệ thống đóng hộp thoại đang mở trước, sau đó mới đưa app về nền; nhấn giữ biểu tượng **Lời bài hát** ngoài màn hình chính để dùng phím tắt **Tìm lời** / **Hát ngay**.

## Mẹo và xử lý sự cố

| Hiện tượng | Cách xử lý |
| --- | --- |
| Không thấy bài đang phát | Mở app nhạc và bấm phát — nhiều app chỉ đăng ký media session khi đang phát. Trên Android, bật **Tự nhận nhạc đang phát** (quyền truy cập thông báo). |
| Nhạc trong video TikTok, Facebook, Instagram… không tìm ra lời | Các trang này thường chỉ gửi tiêu đề trang hoặc mô tả video cho hệ điều hành. Lời bài hát nhận ra điều đó và mời **Nghe trực tiếp từ máy** (Windows) / **Nghe bằng micro** (điện thoại) để đoán đúng bài đang phát; nếu màn hình “Chưa tìm thấy lời” hiện ra, nút nghe cũng nằm ngay đó. |
| Lời bị lệch nhịp | Bấm thẳng vào câu đang hát để khớp lại từ câu đó; tinh chỉnh nhỏ bằng `−0.5s` / `+0.5s` hoặc `[` `]`. Độ lệch được nhớ riêng cho từng bài. |
| Lời hiện thiếu hoặc sai đoạn so với bài đang nghe | Bấm **Đổi bản lời (N)** ở chân khung lời để chọn bản khác (bản đầy đủ, bản live…). Bản bị thiếu hoặc lệch nhịp sẽ có cảnh báo vàng; lựa chọn của bạn được ghi nhớ theo bài. |
| Không tìm thấy lời | Bài mới phát hành có thể chưa có trên LRCLIB. Thử **Thử lại** (bỏ qua cache), **Tìm bản khác** (gõ tên không dấu hoặc tiếng Anh), **Tra trên Google**, hoặc tự thêm lời bằng **Thêm lời của bạn**. |
| Video playlist không hiện thanh “phân đoạn” | Video không có danh sách bài kèm mốc thời gian trong mô tả (hoặc YouTube không trả về được). Bạn vẫn có thể dùng **Thêm lời của bạn**. |
| Nghe bằng micro không nhận ra bài | Đưa máy/loa gần micro hơn, tăng âm lượng, tránh ồn; bấm **Thử lại**. Trên Android, kiểm tra quyền Micro trong Cài đặt điện thoại → Ứng dụng → **Lời bài hát** → Quyền. |
| Nghe trực tiếp báo “không nghe thấy âm thanh nào” (Windows) | Kiểm tra loa/tai nghe đang bật và âm thanh đang phát to, rõ rồi bấm **Thử lại**. |
| Không bấm được “Nổi lời” (Android) | Lần đầu bấm sẽ mở trang cài đặt của hệ thống: bật **Hiển thị trên ứng dụng khác** cho **Lời bài hát** rồi quay lại — khung lời sẽ tự hiện. |
| Nhiều tab cùng trình duyệt đang phát (Windows) | Mỗi tab xuất hiện riêng trong **Nguồn đang phát** (`Edge (1)`, `Edge (2)`…); nguồn ẩn tên bài bị xếp sau khi ở chế độ Tự động. |
| Sau khi cài đè bản Android mới, màn hình chính hiện “Cấp lại quyền tự nhận nhạc” | Bấm nút đó rồi tắt–bật lại **Lời bài hát** trong danh sách Truy cập thông báo — không cần gỡ app. |
| Cập nhật trong app báo lỗi hoặc không tải được | Kiểm tra mạng rồi bấm **Thử lại** (phần đã tải được giữ để tải tiếp; nếu APK đã tải xong thì không tải lại). Trên Android, lần đầu app mời bật “Cho phép cài đặt ứng dụng không rõ nguồn gốc” — bấm **Mở Cài đặt**, bật cho **Lời bài hát** rồi quay lại app để cài tiếp. Trên Xiaomi/Redmi/POCO (MIUI/HyperOS), sau đó hệ thống sẽ hiện màn hình xác nhận — bấm **Cập nhật/Cài đặt** (không phải cài mới, dữ liệu vẫn còn). Nếu vẫn không được, tải file mới thủ công trên trang Releases — dữ liệu và quyền đã cấp vẫn được giữ nguyên. |
| Spotify báo lỗi Redirect URI (Windows) | Kiểm tra Redirect URI trong Spotify Dashboard trùng với URI hiện tại trong Cài đặt (bấm **Sao chép**). Nếu đổi cổng, cần cập nhật lại URI trong Dashboard. |

## Quyền riêng tư

- **Cục bộ trước tiên** — bản Windows chỉ lắng nghe `127.0.0.1`; bản Android không có máy chủ nào. Không telemetry, không quảng cáo, không tài khoản.
- **Dữ liệu gửi ra ngoài chỉ khi cần** — tên bài, ca sĩ và thời lượng tới LRCLIB (và NetEase nếu bạn bật ở bản Windows); từ khoá trong ô tìm kiếm tới LRCLIB và tới chỉ mục lời của NetEase Cloud Music (API web không chính thức — kể cả khi công tắc NetEase tắt, chỉ để tìm bài; bấm vào kết quả NetEase sẽ tải lời từ NetEase); tên video, kênh và thời lượng tới YouTube với video từ 10 phút chưa có lời để đọc mô tả công khai (bản Windows); đoạn âm thanh 8 giây tới AudD khi bạn chủ động nhận diện; dữ liệu tới Spotify/Last.fm khi bạn kết nối các dịch vụ đó; yêu cầu tới GitHub Releases khi kiểm tra hoặc tải bản cập nhật (không gửi dữ liệu bài hát hay token).
- **Dữ liệu trên máy** — bản Windows: lời của bạn trong `data/custom-lyrics.json`, token trong `config.json`, cache lời trong `data/` (bản `.exe` lưu trong `%APPDATA%\Loi`); lựa chọn bản lời lưu trong `localStorage` của trình duyệt. Bản Android: token, kho lời, lịch sử gần đây và lựa chọn bản lời nằm trong bộ nhớ riêng của app trên điện thoại. Token không được gửi đi đâu ngoài chính dịch vụ tương ứng và không được nhúng vào APK.
- **Riêng tư trên Android** — quyền “Truy cập thông báo” của Android là công tắc chung cho mọi ứng dụng, nhưng Lời bài hát **không đọc nội dung thông báo**: app không lắng nghe thông báo và chỉ đọc media session (tên bài, ca sĩ, ảnh bìa, trạng thái phát) của app nhạc & trình duyệt; tin nhắn và mạng xã hội (Facebook, Zalo, Messenger, TikTok, Telegram, Gmail…) bị bỏ qua trước khi đọc dữ liệu. Micro được ghi trực tiếp bằng `MediaRecorder` của Android và chỉ gửi lên AudD khi bạn bấm nghe & đoán bài.
- **Âm thanh** — đoạn thu 8 giây chỉ gửi tới AudD để nhận diện và không được lưu lại; file ghi tạm (WAV trên Windows, `.m4a` trên Android) bị xoá ngay sau khi gửi.

## Dựng và kiểm thử

### Windows — `LoiBaiHat.exe`

Yêu cầu Python 3.9+, PyInstaller và Pillow (`pip install pyinstaller pillow` — Pillow chỉ dùng khi kết xuất lại biểu tượng từ `assets/logo.svg`; thiếu Pillow hoặc Edge/Chrome, script giữ nguyên bộ icon đã commit).

```bat
build.bat
```

hoặc thủ công:

```bat
python tools\make_logo.py
python -m PyInstaller --noconfirm --clean Loi.spec
```

Kết quả là `dist\LoiBaiHat.exe` — một file duy nhất, không cần Python khi chạy. Muốn đổi logo, sửa `assets/logo.svg` rồi chạy `python tools\make_logo.py`: script tự kết xuất lại `assets/loi.ico`, `assets/loi-256.png`, `docs/icon.png`, toàn bộ `public/icons/` (192/512, maskable, Apple, `logo.svg`) và mipmap Android (`android/res/mipmap-*/`).

### Android — `LoiBaiHat-android.apk`

Không cần Gradle, Node hay Android Studio; cần **JDK 17+** và **Android SDK** với platform `android-35`, build-tools `35.0.0` (cài bằng `sdkmanager`):

```bat
python android\build_apk.py --sdk "%ANDROID_SDK_ROOT%" --jdk "%JAVA_HOME%"
```

Kết quả: `dist\LoiBaiHat-android.apk` (~1 MB), được ký bằng `android/loi-release.keystore` (keystore công khai cố ý commit để bản cập nhật cài đè lên bản cũ). Phiên bản Android nằm trong `android/version.properties`. Chi tiết kiến trúc và giới hạn: [`docs/ANDROID.md`](docs/ANDROID.md).

### Kiểm thử

```bat
python -m unittest discover -s tests -p "test_*.py"
python tests\qa_live.py
```

- **107 unit test offline** (`tests/test_matching.py`, `tests/test_search.py`, `tests/test_pwa.py`, `tests/test_update.py`): phân tích tiêu đề, tự xác nhận lời, chọn phiên bản lời theo độ tin cậy (độ phủ, khoảng trống, biến thể live/remix, cảnh báo bản thiếu lời), xử lý bản live, chọn nguồn ưu tiên, nhận diện trang chỉ gửi tiêu đề chung (NhacCuaTui, TikTok, Facebook…), kho lời cá nhân (kể cả bài mở theo `id`), NetEase, tracklist playlist, PKCE, tìm kiếm theo lời (cắt câu lời khớp, kho lời của bạn, lời đã cache, chỉ mục lời NetEase, gộp/dedupe kết quả, mở lời NetEase theo id, nối UI/Android), lớp PWA (manifest, service worker, MIME, bố cục điện thoại), gói Android (manifest, tệp dự án, hợp đồng `/api/*` của `android.js`, phiên bản) và tự cập nhật trong app (so sánh phiên bản, xác minh dung lượng/SHA-256 gói tải, quy trình cài đặt Windows/Android, kết nối UI với endpoint cập nhật).
- **Bộ live QA 90 ca** (`tests/qa_live.py` + `tests/corpus.json`): 84 bài hát thuộc 18 ngôn ngữ, 5 ca phải “không khớp” và 1 bài không có dữ liệu, với tiêu đề YouTube, tên kênh và thời lượng như thật. Lần chạy gần nhất: **90/90 đạt**. Bộ 24 ca “metadata thật” kiểu YouTube/Spotify cũng đạt **24/24** trên cả backend Windows lẫn Android. Bộ QA ngẫu nhiên trên dữ liệu YouTube/Spotify thật (3 seed × 40 mẫu mỗi nguồn, `random_qa.py`) không có ca ghép sai bài nào; các ca trượt còn lại là video tổng hợp/karaoke/cover không có lời trên LRCLIB.
- **CI** — workflow [`.github/workflows/build.yml`](.github/workflows/build.yml) có hai job: `build` (Windows: unit test, dựng `LoiBaiHat.exe`) và `build-android` (Ubuntu + JDK 17 + Android SDK: dựng `LoiBaiHat-android.apk`); khi đẩy tag `v*`, cả hai file được đính kèm vào GitHub Release.

## Cấu trúc dự án

```text
loi/
├─ server.py                      máy chủ HTTP + API cho Windows (Python, chỉ thư viện chuẩn)
├─ public/                        giao diện HTML/CSS/JS thuần (dùng chung Windows, PWA, Android)
│  ├─ manifest.webmanifest, sw.js PWA: cài như ứng dụng, cache vỏ giao diện
│  └─ icons/                      biểu tượng sinh từ assets/logo.svg
├─ scripts/
│  ├─ now-playing.ps1             đọc media session của Windows (SMTC)
│  └─ record-loopback.ps1         thu trực tiếp âm thanh hệ thống (WASAPI loopback)
├─ android/
│  ├─ AndroidManifest.xml         app.loi.lyrics, Android 7.0+ (minSdk 24, targetSdk 35)
│  ├─ build_apk.py                dựng APK không cần Gradle (aapt2, javac, d8, zipalign, apksigner)
│  ├─ version.properties          versionName / versionCode / SDK
│  ├─ loi-release.keystore        khoá ký công khai để cập nhật cài đè
│  ├─ java/app/loi/lyrics/        MainActivity (WebView, quyền, khung lời nổi), LoiBridge, MediaSessionService
│  ├─ web/android.js              backend trên máy: /api/now, /api/lyrics, /api/search, /api/custom, /api/recognize…
│  └─ res/                        giao diện hệ thống, icon adaptive, phím tắt ngoài màn hình chính
├─ assets/
│  ├─ logo.svg                    nguồn duy nhất của logo
│  └─ loi.ico, loi-256.png        biểu tượng app
├─ tools/make_logo.py             kết xuất logo.svg → .ico, PNG, icon PWA, mipmap Android
├─ packaging/version_info.txt     metadata file cho LoiBaiHat.exe
├─ docs/
│  ├─ ANDROID.md                  app Android: tính năng, kiến trúc, cách dựng, giới hạn
│  └─ *.png                       ảnh chụp cho README
├─ tests/                         unit test + bộ QA đa ngôn ngữ
├─ .github/workflows/build.yml    CI dựng LoiBaiHat.exe + LoiBaiHat-android.apk, gắn vào Release khi có tag v*
├─ Loi.spec, build.bat, start.bat đóng gói và chạy nhanh
├─ config.example.json            mẫu cấu hình
├─ data/, config.json, loi.log    tự tạo khi chạy (không commit)
└─ LICENSE                        MIT
```

## Android

**Đã có APK dùng ngay** (`LoiBaiHat-android.apk`, Android 7.0+, ~1 MB) trong Releases. Bản Android gồm: nghe & đoán bài quanh bạn bằng micro (AudD) → tên bài + lời đồng bộ; tìm lời nhanh để hát theo; tự hiện lời khi phát nhạc trên Spotify, YouTube Music, trình duyệt…; chọn bản lời theo độ tin cậy với nút **Đổi bản lời**; kho lời của bạn; **Nổi lời** — khung lời nổi cho livestream/quay video; phím tắt ngoài màn hình chính *Tìm lời* / *Hát ngay*.

Chưa có trên Android: Spotify/Last.fm qua Web API, nguồn phụ NetEase tự động khi LRCLIB chưa có lời (Android chỉ dùng chỉ mục lời NetEase cho ô tìm kiếm và mở lời từ kết quả NetEase), video playlist YouTube nhiều phân đoạn, nghe trực tiếp âm thanh hệ thống. Kiến trúc, quyền, cách dựng APK và ghi chú kiểm thử nằm trong [`docs/ANDROID.md`](docs/ANDROID.md).

## Đóng góp

Mọi đóng góp đều được hoan nghênh — báo lỗi, đề xuất tính năng hoặc gửi pull request.

- **Báo lỗi / đề xuất** — mở [Issue](https://github.com/kayce310/loi-lyrics/issues) kèm phiên bản đang dùng, thiết bị/hệ điều hành, app hoặc trang đang phát và (trên Windows) log `loi.log` (`%APPDATA%\Loi\loi.log`).
- **Pull request** — giữ `server.py` chỉ dùng thư viện chuẩn của Python, giao diện không thêm bước build, chạy lại toàn bộ test trước khi gửi; thay đổi giao diện nên kèm ảnh chụp trước/sau.
- **Ngôn ngữ** — mã nguồn và giao diện dùng tiếng Việt; issue và pull request có thể viết bằng tiếng Việt hoặc tiếng Anh.

## Ghi công

- [LRCLIB](https://lrclib.net) — nguồn lời đồng bộ
- [AudD](https://audd.io) — nhận diện âm thanh
- [Spotify Web API](https://developer.spotify.com/documentation/web-api), [Last.fm API](https://www.last.fm/api) — dữ liệu bài đang phát
- NetEase Cloud Music — nguồn lời phụ tuỳ chọn (API web không chính thức)
- Tracklist video playlist được đọc từ trang YouTube công khai (không dùng API chính thức, không cần key) — có thể ngừng hoạt động nếu YouTube thay đổi hoặc chặn

Nội dung lời bài hát thuộc về tác giả và đơn vị nắm bản quyền. Ứng dụng hiển thị lời từ LRCLIB hoặc từ kho lời do chính bạn thêm và không liên kết với các dịch vụ nêu trên.

## Giấy phép

[MIT](LICENSE) — dùng, sửa, chia sẻ tự do.

---

<sub>English documentation: [README.en.md](README.en.md)</sub>
