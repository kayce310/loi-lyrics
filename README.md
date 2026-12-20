# Lời — biết bài đang nghe, hiện lời ngay

<p align="center">
  <img src="docs/icon.png" width="96" alt="Lời icon">
</p>

**Lời** là một ứng dụng Windows nhỏ gọn, mã nguồn mở: tự nhận bài bạn đang phát (trên máy này hoặc trên điện thoại / máy khác), tìm lời nhanh và hiển thị thật đẹp — có lời đồng bộ tô sáng từng câu theo nhạc.

Không tài khoản, không quảng cáo, không theo dõi. Chạy hoàn toàn trên máy bạn.

![Giao diện Lời](docs/screenshot.png)

<p align="center">
  <img src="docs/settings.png" width="49%" alt="Cài đặt kết nối từng bước">
  <img src="docs/custom.png" width="49%" alt="Thêm lời của bạn">
</p>

Video dạng **playlist / tổng hợp** trên YouTube: app đọc tracklist có mốc thời gian trong mô tả video và hiện lời của đúng bài đang phát (tự chuyển khi sang bài kế tiếp).

![Video playlist có phân đoạn](docs/playlist.png)

## Tính năng

- **Tự nhận bài đang phát trên Windows** — Spotify, YouTube, Zing MP3, NhacCuaTui, Apple Music, VLC… bất kỳ app/trang nào có media session. Mỗi tab đang phát là một nguồn riêng (Edge (1), Edge (2)…).
- **Nhiều nguồn cùng lúc** — ví dụ vừa mở YouTube trên trình duyệt vừa phát Spotify trên điện thoại/app: ô **Nguồn ưu tiên** liệt kê từng nguồn kèm trạng thái ▶/⏸; mục **Nguồn đang phát** cho bấm chọn nhanh. Nguồn ưu tiên đang phát thì được dùng; khi nó dừng (tạm dừng, đóng app), app **tự chuyển sang nguồn đang phát khác** và tự quay lại khi nguồn ưu tiên phát tiếp. Nguồn không lộ tên bài bị xếp sau các nguồn nhận diện được.
- **Trang không gửi tên bài (như NhacCuaTui)** — một số web player chỉ đưa tiêu đề chung của trang cho Windows. App nhận ra điều đó, **không tra bừa** theo tiêu đề trang, mà báo "Không lấy được tên bài từ NhacCuaTui" kèm 3 lựa chọn: **Nghe trực tiếp từ máy** (thu 8 giây chính âm thanh đang phát trên máy này — không dùng micro), **Nghe bằng micro** (khi âm thanh phát từ điện thoại/loa ngoài) và **Tìm bài thủ công**.
- **Nghe trực tiếp âm thanh máy (WASAPI loopback)** — dành cho nguồn cùng máy không lộ tên bài: app ghi trực tiếp luồng âm thanh hệ thống (loa/tai nghe đang phát) trong 8 giây, không cần bật to loa hay để micro gần loa; phát hiện im lặng để báo "không nghe thấy âm thanh nào đang phát" thay vì gửi đoạn rỗng. Micro (nút topbar / phím `M`) vẫn giữ riêng cho âm thanh từ **thiết bị khác**.
- **Kho lời của bạn** — bài nào kho ngoài chưa có hoặc lời sai? Bấm **Thêm lời của bạn**, dán lời (văn bản thường hoặc LRC có mốc `[00:12.50]` để tô sáng đồng bộ). Lưu trên máy, tự ưu tiên trước mọi kho ngoài, sửa/xoá bất cứ lúc nào; lời đã thêm cho bản thu cũng tự áp dụng khi gặp lại bài đó từ nguồn khác.
- **Nghe nhạc từ điện thoại / máy khác** — kết nối Spotify (qua Web API) hoặc Last.fm để lấy bài đang phát trên thiết bị khác.
- **Nghe loa rồi đoán bài** — bật micro, để loa phát gần máy 8 giây, app nhận diện (AudD) rồi tự tải lời.
- **Lời đồng bộ (synced lyrics)** tự cuộn và tô sáng đúng câu đang hát, lấy từ [LRCLIB](https://lrclib.net). Có thể bật thêm **NetEase Cloud Music** làm nguồn phụ (tuỳ chọn trong Cài đặt, mặc định tắt) cho những bài LRCLIB chưa có.
- **Bản live / concert** — nhận biết video live; nếu LRCLIB có bản live đúng thời lượng thì dùng bản đó. Nếu chỉ có lời bản thu (bản live hay biến tấu, dài – ngắn hơn), app hiện lời **không tô sáng** kèm cảnh báo; khi bật đồng bộ, **bấm vào câu đang hát** để khớp lại nhịp bất cứ lúc nào.
- **Video dạng playlist / tổng hợp trên YouTube** — video dài hàng chục phút không có lời riêng: app tìm đúng video đang phát (khớp tên + kênh + thời lượng), đọc **tracklist có mốc thời gian** trong phần mô tả, chọn bài ứng với vị trí đang phát và hiện lời bài đó (kèm thanh “📺 phân đoạn 2/23: Bài — Ca sĩ · 5:43–10:29”). Khi video sang bài kế tiếp — hoặc khi bạn tua lùi — app **tự chuyển lời** theo phân đoạn mới. Bài trong tracklist có dạng `Tên bài - Ca sĩ` (hoặc chỉ tên bài) đều được thử khớp; bài nào kho chưa có lời thì báo rõ bài đó và vẫn tự chuyển tiếp khi hết phân đoạn.
- **Bấm vào lời để khớp nhịp (tap-to-sync)** — với mọi bài có lời đồng bộ (không chỉ bản live), thay vì chỉnh ±0.5 giây: bấm thẳng vào câu đang hát, lời được khớp lại từ câu đó ngay lập tức. Độ lệch được lưu riêng cho từng bài (và riêng từng bài trong video playlist); các nút `−0.5s` / `+0.5s` vẫn giữ để tinh chỉnh.
- **Hiểu tiêu đề YouTube** đa ngôn ngữ: bỏ rác `(Official MV)`, `[Lyrics]`, `Clip Officiel`, `Ost. ...`, tách `Ca sĩ - Bài hát`, `Bài hát | Ca sĩ`, dấu nháy kiểu K-pop/Nhật/Trung, kênh `VEVO`, `- Topic`, kênh hãng đĩa…
- **Tự xác nhận trước khi hiện lời** — chỉ hiện khi tên bài + nghệ sĩ khớp; nếu thiếu nghệ sĩ hoặc nghệ sĩ lệch thì bắt buộc tên bài gần như trùng khớp, có lời đồng bộ và thời lượng sát bản ghi. Không đủ bằng chứng thì báo "chưa tìm thấy lời" kèm nút **Thêm lời của bạn / Thử lại / Tìm bản khác / Tra trên Google**, thay vì hiện lời bài khác.
- **Giao diện** tối, kính mờ, màu chuyển theo bài; lời đang hát nổi bật với vạch tím – xanh; ảnh bìa làm nền mờ; lịch sử gần đây có ảnh thu nhỏ; chế độ tập trung toàn màn hình; tôn trọng `prefers-reduced-motion`. **Logo mới** (nốt nhạc kép ngọc trai trên nền thuỷ tinh tối, viền tím – xanh) vẽ từ một file SVG duy nhất (`assets/logo.svg`) rồi kết xuất ra favicon, logo trong app, bìa thay thế và bộ biểu tượng cài đặt.
- **Cài như ứng dụng (PWA) & sẵn sàng cho Android** — có `manifest.webmanifest`, service worker (network-first, không đụng `/api/*`), biểu tượng 192/512 + maskable + Apple, safe-area và bố cục điện thoại riêng: trên màn hình hẹp, thẻ bài đang phát gọn lại, **lời nằm ngay bên dưới**, các bảng Nguồn/Gần đây xuống dưới; thanh trên cùng chỉ còn logo + tên + 4 nút tròn. Chi tiết và lộ trình đóng gói APK: [`docs/ANDROID.md`](docs/ANDROID.md).
- **Chỉnh độ lệch lời** ±0.5 giây, nhớ riêng cho từng bài; **tìm bài thủ công**; phím tắt `/`, `M`, `F`, `[`, `]`, `C`, `Esc`.
- **Cài đặt ngay trong app** (bánh răng): kết nối Spotify / AudD / Last.fm theo từng bước, có nút sao chép Redirect URI; công tắc bật nguồn lời phụ NetEase. Cấu hình lưu trong `config.json` trên máy bạn; riêng bản `.exe` lưu ở `%APPDATA%\Loi\config.json`.

## Tải và chạy (Windows)

### Cách 1: dùng bản dựng sẵn

1. Vào mục **Releases** của repo, tải `Loi.exe`.
2. Nhấp đúp để chạy. App mở trong một cửa sổ riêng (dùng Edge/Chrome ở chế độ app), không cần cài đặt.
3. Lần đầu chạy, Windows SmartScreen có thể hỏi vì file chưa ký số — bấm **More info → Run anyway**. (Bạn cũng có thể tự dựng từ mã nguồn bên dưới.)

Muốn app tự khởi động cùng Windows: nhấn `Win + R`, gõ `shell:startup`, rồi kéo lối tắt của `Loi.exe` vào thư mục vừa mở.

Yêu cầu: Windows 10/11. Không cần cài Python khi dùng bản `.exe`.

### Cách 2: chạy từ mã nguồn

Yêu cầu Python 3.9+ (không cần thư viện ngoài):

```bat
python server.py
```

hoặc nhấp đúp `start.bat` để tự mở cửa sổ app. Truy cập http://127.0.0.1:4783

> Cổng mặc định là 4783. Nếu bận, app tự thử cổng kế tiếp. Đổi bằng biến môi trường `PORT`.

## Cài đặt kết nối (không bắt buộc)

Bấm nút **bánh răng** ở góc trên bên phải để mở **Cài đặt kết nối**. Mỗi mục có hướng dẫn từng bước ngay trong hộp thoại:

- **Nghe nhạc từ điện thoại / máy khác (Spotify)** — làm 1 lần theo 3 bước: tạo app miễn phí trên [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard) (chọn Web API), dán Redirect URI mà app hiển thị (có nút Sao chép), dán Client ID rồi bấm **Kết nối Spotify →** và bấm **Agree** trên trang Spotify. Không cần Client Secret (dùng PKCE).
- **Nghe loa rồi đoán bài (AudD)** — mở [dashboard.audd.io](https://dashboard.audd.io/) lấy token (có bản dùng thử), dán vào rồi Lưu.
- **Last.fm** — API key lấy từ [last.fm/api](https://www.last.fm/api/account/create) + username.
- **Nguồn lời phụ NetEase** — bật công tắc trong Cài đặt nếu muốn app thử NetEase Cloud Music khi LRCLIB chưa có lời. Đây là API không chính thức của NetEase (có thể ngừng hoạt động hoặc vướng điều khoản), mặc định tắt; lời tìm được vẫn phải qua bước tự xác nhận.

> Vì sao không chỉ cần đăng nhập Spotify trên web? Spotify không cho app khác đọc phiên đăng nhập trong trình duyệt — mỗi app phải có Client ID riêng. App đã rút gọn tối đa: chỉ dán 1 ô Client ID, mọi thứ còn lại tự làm.

Vẫn có thể cấu hình bằng file: sao chép `config.example.json` thành `config.json`. Biến môi trường `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`, `AUDD_API_TOKEN`, `LASTFM_API_KEY`, `LASTFM_USERNAME` được ưu tiên hơn file.

## Cài như ứng dụng (PWA) trên máy tính & điện thoại

- **Trên máy tính (Edge/Chrome)**: mở http://127.0.0.1:4783 → biểu tượng **Cài đặt ứng dụng / Install app** trên thanh địa chỉ (hoặc menu ⋯ → *Ứng dụng* → *Cài đặt trang này như ứng dụng*). Lời sẽ có biểu tượng riêng, cửa sổ riêng, lối tắt “Tìm bài hát” / “Chế độ tập trung”.
- **Trên Android**: xem hướng dẫn đóng gói APK và những phần cần làm thêm cho bản native trong [`docs/ANDROID.md`](docs/ANDROID.md). Bản web đã tối ưu cho màn hình điện thoại (390 / 360 px, xoay ngang, tai thỏ) — không tràn ngang, lời nằm ngay dưới thẻ bài đang phát, nút bấm ≥ 40 px.
- Service worker chỉ cache vỏ giao diện (HTML/CSS/JS/icon) theo kiểu **network-first**: khi server máy tính đang chạy bạn luôn nhận bản mới nhất; cache chỉ dùng khi không kết nối được. Mọi lời gọi `/api/*`, `/auth/*` đi thẳng, không bị cache.

## Nghe loa và đoán bài (micro) — âm thanh từ thiết bị khác

Dùng khi âm thanh phát từ **thiết bị khác** (điện thoại, loa ngoài, radio…) hoặc từ nguồn không có media session:

1. Vào **Cài đặt** (bánh răng) → dán token AudD → Lưu.
2. Bấm nút micro trên thanh trên cùng (hoặc phím `M`), cho phép quyền micro.
3. Để loa phát gần micro trong 8 giây. Nếu nhận ra bài, lời sẽ tự hiện.
4. Không có token vẫn bấm **Thử micro** trong hộp thoại để cấp quyền và kiểm tra micro.

Quyền micro chỉ được trình duyệt hỏi một lần cho mỗi lần chạy app. Đoạn ghi âm 8 giây được gửi lên AudD để nhận diện và không được lưu lại trên máy bạn.

> **Cùng một máy?** Không cần micro: với nguồn không lộ tên bài (ví dụ NhacCuaTui), bấm **Nghe trực tiếp từ máy** trong màn hình "Không lấy được tên bài…" — app thu thẳng âm thanh hệ thống đang phát (WASAPI loopback) trong 8 giây rồi nhận diện. Chi tiết bên dưới.

## Nghe trực tiếp âm thanh máy (không dùng micro)

Dành cho các trang/app **cùng máy** không gửi tên bài cho Windows:

- Trong màn hình "Không lấy được tên bài từ …" bấm **Nghe trực tiếp từ máy**. App ghi 8 giây âm thanh đang phát ra loa/tai nghe (không cần micro, không cần loa to) vào một file WAV tạm, gửi AudD nhận diện rồi xoá file ngay.
- Nếu máy đang im lặng, app báo "Không nghe thấy âm thanh nào đang phát trên máy…" để bạn thử lại.
- Cần token AudD trong Cài đặt. Nhận ra bài nào, app mở bài đó kèm lời (nút **← Quay lại bài đang phát** để trở về nguồn ban đầu).
- Chỉ chạy trên Windows (dùng WASAPI loopback), thực hiện cục bộ trên máy bạn.

## Phím tắt

| Phím | Tác dụng |
| --- | --- |
| `/` hoặc `Ctrl+K` | Tìm bài hát |
| `M` | Nghe và đoán bài bằng micro |
| `F` | Bật/tắt chế độ tập trung |
| `[` / `]` | Lời hiện sớm/muộn hơn 0.5 giây |
| `C` | Sao chép lời |
| `Esc` | Đóng hộp thoại / thoát chế độ tập trung |

## Mẹo

- Không thấy bài đang phát? Mở app nhạc và bấm phát — nhiều app chỉ đăng ký media session khi đang phát.
- Lời bị lệch? Dùng `[` `]` để chỉnh; độ lệch được nhớ cho từng bài.
- Không tìm thấy lời? Bài mới phát hành có thể chưa có trong LRCLIB. Thử **Thử lại** (bỏ qua cache), **Tìm bản khác** (gõ tên không dấu / tiếng Anh) hoặc **Tra trên Google**. App không tự lấy lời từ nguồn không kiểm chứng được, nên sẽ báo chưa tìm thấy thay vì đoán bừa.
- Lời bị lệch nhịp? Bấm thẳng vào câu đang hát — lời khớp lại từ câu đó ngay (lưu riêng cho bài này). Cần tinh chỉnh nhỏ thì dùng `−0.5s` / `+0.5s` hoặc phím `[` `]`.
- Video playlist/tổng hợp dài hàng chục phút? App tự đọc tracklist trong mô tả video và hiện lời bài đang phát; chưa thấy thanh “📺 phân đoạn…” nghĩa là video không có danh sách bài kèm mốc thời gian (hoặc YouTube không trả về được) — khi đó bạn vẫn có thể bấm **Thêm lời của bạn**. Khi video chuyển sang bài kế tiếp, lời và độ lệch được tính lại từ đầu bài mới (không dùng vị trí cũ của cả video).
- Nguồn cùng máy không lộ tên bài (NhacCuaTui…): dùng **Nghe trực tiếp từ máy** (không cần micro). Nút/phím micro (`M`) để dành cho âm thanh phát từ thiết bị khác.
- Bài chưa có lời hoặc lời sai? Bấm **Thêm lời của bạn** ở chân trang, dán lời (kèm mốc `[00:12.50]` nếu muốn đồng bộ). Lời của bạn được lưu trên máy và luôn được ưu tiên; bấm lại để sửa hoặc xoá.
- NhacCuaTui (hoặc trang không lộ tên bài): app sẽ báo "Không lấy được tên bài từ NhacCuaTui". Bấm **Nghe & đoán bài** (cần token AudD trong Cài đặt) hoặc chọn nguồn khác trong ô **Nguồn ưu tiên**.
- Nhiều tab cùng trình duyệt đang phát? Chúng xuất hiện riêng trong **Nguồn đang phát** (Edge (1), Edge (2)…); nguồn nào không lộ tên bài sẽ bị xếp sau các nguồn nhận diện được khi ở chế độ Tự động.
- Đổi cổng thì nhớ cập nhật Redirect URI trong Spotify Dashboard cho khớp (Cài đặt luôn hiển thị đúng URI hiện tại để sao chép).

## Dựng bản `.exe`

Yêu cầu Python 3.9+, PyInstaller và Pillow (`pip install pyinstaller pillow`; Pillow chỉ dùng khi kết xuất lại biểu tượng từ `assets/logo.svg`, thiếu Pillow/Edge thì script giữ nguyên bộ icon đã commit):

```bat
build.bat
```

hoặc thủ công:

```bat
python tools\make_logo.py
python -m PyInstaller --noconfirm --clean Loi.spec
```

Muốn đổi logo? Sửa `assets/logo.svg` rồi chạy `python tools\make_logo.py` — script tự kết xuất lại `assets/loi.ico`, `assets/loi-256.png`, `docs/icon.png` và toàn bộ `public/icons/` (192/512, maskable, Apple, `logo.svg`).

Kết quả: `dist\Loi.exe` (một file duy nhất, không cần Python khi chạy). Workflow GitHub Actions (`.github/workflows/build.yml`) tự dựng `.exe` và đính kèm vào Release khi bạn đẩy tag `v*`.

Biến môi trường hữu ích khi dựng/chạy thử: `PORT` (cổng), `LOI_NO_OPEN=1` (không mở cửa sổ), `LOI_DEBUG=1` (in log request ra stderr).

## Kiểm thử

```bat
python -m unittest discover -s tests -p "test_*.py"
python tests\qa_live.py
```

- `tests/test_matching.py`: kiểm thử offline (35 test) cho bộ phân tích tiêu đề YouTube, cơ chế tự xác nhận lời (theo nghệ sĩ / tên bài / thời lượng / lời đồng bộ), xử lý bản live, chọn nguồn ưu tiên khi nhiều nguồn cùng phát, nhận diện trang không lộ tên bài, kho lời cá nhân, làm sạch lời NetEase, đọc tracklist video playlist (nhiều định dạng mốc thời gian, tìm phân đoạn theo vị trí, xác nhận bài trong tracklist) và PKCE.
- `tests/test_pwa.py`: 6 test cho lớp PWA / chuẩn bị Android — manifest hợp lệ và đủ icon, service worker cache đúng file vỏ và bỏ qua `/api/`, MIME tĩnh (`.js`, `.webmanifest`), thẻ meta trong `index.html`, đăng ký SW + nút nghe trực tiếp âm thanh máy, bố cục điện thoại (lời ngay dưới thẻ bài, không tràn ngang). Tổng cộng **41 test offline**.
- `tests/qa_live.py` + `tests/corpus.json`: bộ QA thực tế gồm **90 ca** (84 bài hát thuộc 18 ngôn ngữ + 5 ca phải "không khớp" + 1 bài không có dữ liệu), với tiêu đề YouTube, tên kênh và thời lượng như thật. Lần chạy gần nhất: **90/90 đạt**, tất cả bài tìm được đều có lời đồng bộ.

## Quyền riêng tư

- App chỉ lắng nghe `127.0.0.1`. Không có telemetry, không quảng cáo.
- Khi tra lời, chỉ tên bài / ca sĩ / thời lượng được gửi tới LRCLIB; nếu bạn bật nguồn phụ NetEase thì các truy vấn tương tự cũng được gửi tới NetEase. Không gửi thông tin tài khoản.
- Với video dài (từ 10 phút) chưa có lời, app có thể gửi tên video + kênh + thời lượng tới YouTube để tìm video và đọc mô tả công khai (tracklist). Không có dữ liệu nào khác được gửi đi.
- Lời bạn tự thêm nằm trong `data/custom-lyrics.json` (bản `.exe`: `%APPDATA%\Loi\data\custom-lyrics.json`), không rời khỏi máy.
- Token Spotify / AudD / Last.fm chỉ nằm trong `config.json` (hoặc `%APPDATA%\Loi\config.json` với bản `.exe`). Phần cài đặt chỉ mở được từ chính máy đang chạy app (không qua mạng LAN).
- Khi dùng nghe loa đoán bài (micro) hoặc nghe trực tiếp âm thanh máy, đoạn ghi âm 8 giây được gửi tới AudD để nhận diện; app không lưu âm thanh (file WAV tạm của chế độ nghe trực tiếp bị xoá ngay sau khi gửi). Chế độ nghe trực tiếp chỉ chạy được từ chính máy đang chạy app.

## Cấu trúc dự án

```
server.py               máy chủ web nhỏ + API (Python, không dependency)
public/                 giao diện (HTML/CSS/JS thuần)
public/manifest.webmanifest, public/sw.js   PWA: cài như app, cache vỏ giao diện
public/icons/           bộ biểu tượng sinh từ assets/logo.svg (192/512, maskable, Apple, logo.svg)
scripts/now-playing.ps1 đọc media session của Windows
scripts/record-loopback.ps1 thu trực tiếp âm thanh hệ thống (WASAPI loopback)
assets/logo.svg         nguồn duy nhất của logo (favicon, brand mark, bìa thay thế, icon .ico)
assets/                 biểu tượng app (.ico, .png)
tools/make_logo.py      kết xuất logo.svg → .ico, PNG, icon PWA (cần Edge/Chrome + Pillow)
packaging/              metadata file cho Loi.exe
docs/ANDROID.md         lộ trình đóng gói app Android + bảng map chức năng Windows → Android
tests/                  unit test + bộ QA đa ngôn ngữ
.github/workflows/      CI dựng .exe, gắn vào Release khi có tag v*
Loi.spec, build.bat     đóng gói bằng PyInstaller
data/                   cache lời, token Spotify (tự tạo, không commit)
config.json             cấu hình nguồn nhạc (tuỳ chọn, không commit)
```

## Ghi công

- Lời bài hát: [LRCLIB](https://lrclib.net); nguồn phụ tuỳ chọn: NetEase Cloud Music (API web không chính thức)
- Tracklist video playlist: đọc trang YouTube công khai (không dùng API chính thức, không cần key) — có thể ngừng hoạt động nếu YouTube thay đổi hoặc chặn
- Nhận diện âm thanh: [AudD](https://audd.io)
- Dữ liệu nhạc: [Spotify Web API](https://developer.spotify.com/documentation/web-api), [Last.fm API](https://www.last.fm/api)

## Giấy phép

[MIT](LICENSE) — dùng, sửa, chia sẻ tự do.

---

## English summary

**Lời** ("Lyrics" in Vietnamese) is a tiny open-source Windows app that shows synced lyrics for whatever you are listening to: music playing on your PC (every Windows media session — YouTube in a browser, Spotify app, VLC…), on your phone/another device (Spotify Web API or Last.fm), or even sound coming from a speaker (8-second microphone recognition via AudD). When several sources play at once you can pick a preferred source; if it stops, the app automatically falls back to whichever source is still playing. Web players that hide the song title from Windows (e.g. NhacCuaTui) are detected: they offer "listen directly to this PC" — an 8-second capture of the system audio output via WASAPI loopback, no microphone involved — while microphone recognition stays for audio coming from another device. You can add your own lyrics (plain text or LRC timestamps) for any track — stored locally and preferred over every online source — and optionally enable NetEase Cloud Music as a secondary lyrics source. Live recordings are detected: a matching live LRCLIB entry is used when available, otherwise lyrics are shown unsynced with tap-to-realign. For long YouTube playlist/compilation videos the app finds the video (title + channel + duration), reads the timestamped tracklist in its description, shows the lyrics of the song playing at the current position and switches automatically when the video moves to the next song (or when you seek back). With any synced lyrics, tapping the line being sung re-aligns the lyrics from that line instantly (saved per track and per playlist segment) — not just ±0.5s nudges. A strict auto-confirmation (title + artist + duration + synced lyrics) decides whether lyrics are shown at all. Written in pure Python standard library + vanilla HTML/CSS/JS with a polished dark glass UI, ships as a single `Loi.exe` built with PyInstaller. See `tests/qa_live.py` for the 90-case, 18-language live QA corpus. License: MIT.
