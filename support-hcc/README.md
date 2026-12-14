# support-hcc — web support tự động của Trợ lý nhân dân

Web riêng cho người trực hỗ trợ. Hệ thống tự phát hiện, phân loại và gom lỗi, gợi ý câu trả lời; người trực chỉ xem những
nhóm chưa có hướng xử lý. Triển khai theo kế hoạch "Triển khai hệ thống support tự động" (mốc 18/12/2026).

| Mục kế hoạch | Ở đâu |
| --- | --- |
| 1. Snapshot (HTML, ảnh, trạng thái, hành động) | Đọc gói `page_snapshot` mà extension trợ lý đã gửi vào kho. Có sẵn DOM từng frame (đã chép giá trị ô, shadow DOM, CSS-in-JS, `<base>`), steplog, trạng thái trang. Gói có tệp `role: "screenshot"` thì hiện ảnh. Extension **chưa gửi ảnh màn hình**, đó là việc tiếp theo ở extension + `app/page_snapshots` |
| 2. Trang Review lỗi | Màn **Sự cố**: gom theo dấu vân tay, nút kết luận (Lỗi thật / Không phải lỗi / Giấy tờ-OCR / Hạ tầng / Cổng đổi), người xử lý, trạng thái. Màn **Hồ sơ**: dòng thời gian sự cố + bản chụp + báo lỗi, xem DOM trong iframe không chạy script |
| 3. Tự trả lời, tự xử lý | **Lỗi đã biết** (regex trên câu lỗi) → câu trả lời gợi ý; bật "tự trả lời" thì báo lỗi mới khớp được trả lời ngay trên web thống kê. Nút **Gửi Agent tự sửa** mở web `auto-test-hcc` điền sẵn mã lượt + mô tả (vẫn qua bước người duyệt) |
| 4. Giám sát hạ tầng | Màn **Hạ tầng**: `/healthz` từng máy, CPU / RAM / đĩa / GPU / container từ `agent/report_metrics.py`, cảnh báo + Telegram |
| 5. Phân chia xử lý | Ô "Người xử lý" trên từng nhóm, lọc theo trạng thái / kết luận |

## Dữ liệu

- **Kho hcc-vault, chỉ đọc** (`SUPPORT_VAULT_DIR`, cùng thư mục `VAULT_DATA` của `hcc-vault`). Luồng nền quét gói mới theo
  `received_at` mỗi 30 giây. Các loại gói được đọc: `request` / `request_meta` (trace lỗi, span lỗi, LLM / OCR lỗi,
  `report.notFound`), `conversation` (sự kiện `*_error` của sidebar), `page_snapshot` (mốc `error` / `stuck` / `bug_report`,
  các mốc khác dùng cho dòng thời gian).
- **Báo lỗi của xã**: kéo từ `/api/v1/bug-reports` của backend bằng tài khoản admin (`SUPPORT_BE_*`). Trả lời bằng PATCH
  `status` + `notbugNote`, người gửi thấy câu đó trên web thống kê.
- **support.sqlite** (`SUPPORT_STATE_DIR`): tài khoản, phiên, sự cố đã rút (chỉ mã lỗi, câu lỗi cắt ngắn, tên ô, không có giá
  trị ô hay chữ OCR), kết luận, lỗi đã biết, số liệu hạ tầng, cảnh báo, nhật ký.

Snapshot chứa dữ liệu thật của người dân. Web này phải chạy cùng chỗ với kho (Spark) và chỉ mở trong tailnet như viewer, không
mở ra internet. Mỗi lần xem bản chụp đều ghi nhật ký.

## Phân loại và gom nhóm (`app/classify.py`)

- Quy tắc regex trên `mã + câu lỗi` đã bỏ dấu, quy tắc hẹp đứng trước:
  - hạ tầng, mạng, phiên hết hạn, hết lượt, OCR, thao tác người dùng → nhóm "không phải lỗi" hoặc "hạ tầng";
  - cổng đổi, điền, đính kèm, kẹt trang, extension, pipeline → "lỗi thật";
  - không khớp quy tắc nào → "chưa phân loại".
- Dấu vân tay = loại + mã + câu lỗi đã bỏ số / mã req / uuid / url / đoạn trích. Lỗi hạ tầng, mạng, phiên gom chung mọi thủ
  tục; các nhóm còn lại tách theo thủ tục.
- Cùng dấu vân tay ở ≥ `SUPPORT_SPIKE_UNITS` đơn vị trong `SUPPORT_SPIKE_MINUTES` phút → cờ "nhiều nơi" + cảnh báo. Đây thường
  là cổng đổi giao diện hoặc máy chủ có sự cố.

## Chạy

Trên Spark, cạnh `hcc-vault`:

```bash
cp .env.example .env    # đặt VAULT_DATA (đường dẫn tuyệt đối tới kho), SUPPORT_STATE, các biến tuỳ chọn
docker compose up -d --build
docker compose exec support python -m app.cli create-user <tên> --role admin --name "Họ tên"
sudo tailscale serve --bg --https=12120 http://127.0.0.1:12120
curl -s 127.0.0.1:12120/healthz    # {"ok":true,"vault":true}
```

Gửi số liệu máy (chạy trên từng máy chủ, gồm máy dự phòng Lai Châu; cần `nvidia-smi` / `docker` nếu muốn có GPU / container):

```bash
SUPPORT_URL=https://<spark>.<tailnet>.ts.net:12120 SUPPORT_PUSH_TOKEN=<token> \
SUPPORT_WATCH_CONTAINERS=app,mongo,fe python3 agent/report_metrics.py --host asrock --label "BE chính" --every 30
```

### Máy local (kho giả, dữ liệu bịa)

```bash
pip install -r requirements-dev.txt
python scripts/dev_vault.py vault-dev
cd web && npm ci && npm run build && cd .. && cp -r web/dist static
SUPPORT_STATE_DIR=state SUPPORT_VAULT_DIR=vault-dev python -m app.cli create-user thu --role admin
SUPPORT_STATE_DIR=state SUPPORT_VAULT_DIR=vault-dev uvicorn --factory app.main:build --port 12120
```

Sửa giao diện thì chạy `npm run dev` trong `web/` (cổng 5176, chuyển `/api` sang 12120).

## Kiểm tra

```bash
python -m pytest tests -q            # trên Windows thêm PYTHONUTF8=1
cd web && npm run build              # tsc + vite
```

## Việc tiếp theo

1. Extension trợ lý gửi ảnh màn hình (`chrome.tabs.captureVisibleTab`, JPEG ~60) kèm gói `page-snapshots` ở các mốc `error`,
   `stuck`, `bug_report`, `submitted`. BE nhận thêm part `screenshot` và ghi `role: "screenshot"`. Web này đã hiện sẵn.
2. Auto Fill gửi bản chụp trang theo `request_id` (hiện chỉ có trợ lý).
3. Phân loại bằng LLM cho nhóm "chưa phân loại", và tự đề xuất lỗi đã biết từ các báo lỗi đã đóng.
