# Auto Fill — bản clone theo dõi ca sửa (thử nghiệm nội bộ)

Chép từ `auto-fill-hcc-extension/` ngày 14/12/2026 theo yêu cầu người dùng, nối thêm thư mục `theo-doi/`. Cán bộ tự làm hồ sơ
trên cổng bằng Chrome (Edge, Cốc Cốc cũng được), extension gửi từng bước về ca sửa lỗi trên web Agent tự sửa
(`POST /agent-api/watch/steps`, mã theo dõi web cấp). Cùng giao thức với bản clone trợ lý `tro-ly-nguoi-dan-extension-theo-doi/`.

Thay đổi chỉ làm ở đây, KHÔNG đưa vào bản chính khi người dùng chưa bảo.

## Dùng

1. Trình duyệt: tắt Auto Fill bản chính, "Tải tiện ích đã giải nén" → thư mục này (tên "Auto Fill (theo dõi ca sửa)").
2. Trang chi tiết ca trên web Agent tự sửa → khối "Theo dõi trên Chrome" → "Cấp mã theo dõi".
3. Panel Auto Fill → nút ⚙ → khối "Theo dõi ca sửa (bản thử nghiệm)": dán mã, kiểm địa chỉ web Agent tự sửa, bật công tắc.
4. Làm hồ sơ như bình thường. Các bước hiện trong ca, agent đọc khi hội đồng họp.

## Gửi gì

Mỗi bước: trigger (`step` tải trang cổng, `fill` / `attach` lệnh điền / đính xong, `error` lỗi trên panel hoặc lệnh hỏng,
`submit` / `submitted` bấm nộp / cổng báo đã nộp, `stuck` đứng yên 90 giây sau thao tác cuối), url (bỏ query), tiêu đề tab, nhật ký
80 thao tác gần nhất, ảnh màn hình tab (chỉ khi tab đang hiện), HTML từng khung cổng (gzip). Nhật ký không chép giá trị ô, chỉ đếm
số ô / tệp; dòng trạng thái panel và mã req của lượt gọi backend có trong nhật ký.

## Chỗ nối (giữ khi kéo bản chính mới về)

- `theo-doi/theo-doi.js`: lõi (cài đặt `hcc_theo_doi`, gửi bước); chạy cả ở service worker lẫn trang Cài đặt.
- `theo-doi/recorder.js`: bộ ghi ở background (tab cổng tải xong, tin `hccTheoDoi` từ panel, `dossierSubmitClicked/Seen`).
- `theo-doi/panel-hook.js`: nạp SAU `popup.js` trong `popup.html`, bọc `sendToContent`, `setStatus`, `fetch` — không sửa popup.js.
- `background.js`: dòng `importScripts("theo-doi/theo-doi.js", "theo-doi/recorder.js")`.
- `manifest.json`: tên / mô tả / tiêu đề nút, `<all_urls>` trong host_permissions (chụp ảnh tab, gửi về web agent),
  `background.scripts` thêm hai file theo-doi.
- `settings.html` + `settings.css`: khối "Theo dõi ca sửa".
- Test: `tests/theo-doi.test.js`, `tests/firefox-manifest.test.js` (danh sách background.scripts).

Hạn chế: service worker có thể bị trình duyệt tắt khi rảnh nên bước "stuck" không chắc lần nào cũng có.
