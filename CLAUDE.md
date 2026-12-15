# auto-fill-hcc

Monorepo 4 phần:

- `auto-fill-hcc-backend/` — FastAPI + các pipeline thủ tục hành chính, chạy bằng Docker.
- `auto-fill-hcc-extension/` — extension Chrome điền form, trỏ về `http://localhost:12105` (stack riêng của repo này, xem mục Cổng).
- `tro-ly-nguoi-dan-extension-main/` — extension trợ lý người dân.
- `auto-test-hcc/` — web Agent tự sửa + dịch vụ agent, tách riêng khỏi backend (xem mục Web Agent tự sửa).
- `tro-ly-nhan-dan-thong-ke/` — web bảng thống kê `/thong-ke/dashboard` bản đang chạy trên server (Tổng quan, Đánh giá
  công dân, Tổng hợp báo cáo, Lỗi đã báo…). Là bản clone RIÊNG của repo `dev-f19/tro-ly-nhan-dan-thong-ke` (có `.git`
  riêng, clone vào đây ngày 03/12/2026 theo yêu cầu người dùng), KHÔNG phải `auto-fill-hcc-backend/fe/src/dashboard`
  (bản cũ 4 tab, đang chạy ở 12106 local). Kiểm tra: `npm run build` (tsc + vite). Không chạy Docker local cho web này.
- `tro-ly-nguoi-dan-extension-theo-doi/` — BẢN CLONE THỬ NGHIỆM của extension trợ lý (14/12/2026, người dùng yêu cầu), chép từ
  `tro-ly-nguoi-dan-extension-main/` rồi nối thư mục `theo-doi/`: cán bộ tự làm trên Chrome, clone gửi từng bước (bản chụp trang
  + ảnh màn hình, cả câu nói / gõ) về ca sửa trên web Agent tự sửa (`POST /agent-api/watch/steps`, mã theo dõi web cấp). Manifest
  có `<all_urls>` để chụp ảnh không cần bấm biểu tượng. Thay đổi chỉ làm ở clone, KHÔNG đưa vào bản chính khi người dùng chưa
  bảo; kéo bản chính mới về clone thì giữ các chỗ nối (manifest, `sidebar.html`, `sidebar.js` `watch:`, `lib/pageSnapshot.js`
  nhánh `watching()`, test `tests/theo-doi.test.js` + `settings-screen-layout`). Hai extension cùng bật thì cổng có hai panel:
  tắt bản chính khi dùng clone. Ngày 14/12/2026 từng đưa `theo-doi/` lên trợ lý chính 1.22.5 rồi người dùng bảo BỎ: thai_dev
  136b6500 trả về đúng cây 1.22.4. Thay vào đó extension chính luôn gửi bản chụp HTML từng bước về backend (`lib/pageSnapshot.js`,
  cờ BE `HANDFREE_PAGE_SNAPSHOT_ENABLED` mặc định bật, cần kho `VAULT_URL`), không ảnh màn hình; Agent tự sửa lấy các bản chụp
  đó từ kho theo mã hội thoại / mã hồ sơ của req (`evidence.fetch_page_snapshots`). Clone giữ ảnh màn hình khi đang theo dõi.
- `auto-fill-hcc-extension-theo-doi/` — BẢN CLONE THỬ NGHIỆM của Auto Fill (14/12/2026, người dùng yêu cầu), chép từ
  `auto-fill-hcc-extension/` rồi nối thư mục `theo-doi/` cùng giao thức với clone trợ lý (bộ ghi ở background, móc panel nạp sau
  `popup.js`, khối "Theo dõi ca sửa" ở `settings.html`). Ngày 14/12/2026 người dùng bảo đưa phần này lên Auto Fill CHÍNH: bản
  1.32.3 (thai_dev 5cace1be) có `theo-doi/` y hệt clone, mặc định tắt, quyền `<all_urls>` ở `optional_host_permissions` (xin lúc
  bật, bản clone vẫn khai thẳng), panel chỉ báo khi đang bật, khối Cài đặt đặt trước thẻ "Sửa lỗi đăng nhập" (test bắt thẻ đó
  cuối trang). Cùng ngày người dùng bảo BỎ khối này khỏi bản chính: thai_dev 5c246ece vẫn 1.32.3 nhưng không còn `theo-doi/`;
  bản chụp HTML đi qua `background/page-snapshot.js` về backend → kho như trợ lý. `theo-doi/` chỉ còn ở hai clone, sửa thì
  sửa cả hai clone cho giống nhau.

## BẮT BUỘC: sửa xong code backend là deploy Docker ngay

Mỗi khi sửa bất kỳ file nào trong `auto-fill-hcc-backend/` (trừ file test và tài liệu), sau khi
sửa xong phải tự chạy tuần tự, không cần hỏi lại. Khi người dùng nói "chạy code mới lên docker"
cũng làm đúng quy trình này (máy là Windows, lệnh dưới đây chạy được trong PowerShell):

```powershell
cd auto-fill-hcc-backend

# 1. Test riêng pipeline vừa sửa — bắt buộc pass hết
python -m pytest tests/unit/test_<ten_pipeline>.py -q -p no:cacheprovider

# 2. Test toàn bộ để so với baseline (cần plugin win_socketpair + UTF-8, xem ghi chú bước 2)
$env:PYTHONUTF8="1"; $env:PYTHONPATH="<thu-muc-chua-win_socketpair.py>"
python -m pytest tests/unit tests/integration -q --continue-on-collection-errors -p no:cacheprovider -p win_socketpair --tb=native

# 3. Build + restart (chọn service theo bảng bên dưới)
docker compose -f compose.prod.yml up -d --build --remove-orphans app

# 4. Kiểm tra container đã Up
docker compose -f compose.prod.yml ps

# 5. Kiểm tra backend sống — phải trả về {"ok":true,...}
curl.exe -s http://localhost:12105/healthz
```

Ghi chú từng bước:

- Bước 1: nếu test của pipeline vừa sửa đỏ thì sửa tiếp, KHÔNG build Docker.
- Bước 2: bắt buộc có `--continue-on-collection-errors` (máy local thiếu `mongomock` → 3 file lỗi collect;
  thiếu cờ này pytest dừng ngay).
- Bước 2: từ bản BE 2026-10-12, `tests/conftest.py` chặn mọi `socket.connect` trừ `AF_UNIX` — Windows
  không có `AF_UNIX`, asyncio lại tạo socketpair qua 127.0.0.1 → chạy trơn ra ~440 errors và pytest có thể
  INTERNALERROR (`AST constructor recursion depth mismatch`, tránh bằng `--tb=native`). KHÔNG sửa
  conftest (bản BE dán đè lại). Tạo file `win_socketpair.py` trong scratchpad, trỏ `PYTHONPATH` tới đó:
  ```python
  import socket
  _connect_goc = socket.socket.connect
  if not hasattr(socket, "AF_UNIX"):
      socket.AF_UNIX = -1  # conftest vẫn chặn kết nối mạng thật
  _pair_goc = socket.socketpair
  def _pair(*a, **k):
      cur = socket.socket.connect
      socket.socket.connect = _connect_goc
      try:
          return _pair_goc(*a, **k)
      finally:
          socket.socket.connect = cur
  socket.socketpair = _pair
  ```
  `PYTHONUTF8=1` để test chạy node (vd `test_mobile_send_queue.py`) không vỡ vì cp1252.
- Bước 2: so số fail với baseline ở mục "Test". Số fail tăng, hoặc có test fail thuộc pipeline vừa
  sửa, thì phải xem lại trước khi build.
- Bước 3: Docker Compose v5 build qua bake và có thể dừng ở "additional privileges requested: pass
  --allow=fs.read=Dockerfile" mà KHÔNG build (container cũ vẫn Up, healthz vẫn ok — dễ tưởng đã lên). Khi đó build thẳng
  `docker build -t autofill-hcc-be:kiem-thu .` rồi `docker compose -f compose.prod.yml up -d --no-build --remove-orphans app`.
- Bước 5: trong PowerShell phải gõ `curl.exe`. `curl` trơn là alias của `Invoke-WebRequest`.

Chỉ báo "xong" khi container đã `Up` và `/healthz` trả về `{"ok":true}`. Nếu build hoặc healthz
lỗi thì sửa tiếp, không được bỏ qua bước này. Khi báo cáo cho người dùng, ghi rõ: kết quả test của
pipeline vừa sửa, số pass/fail toàn bộ so với baseline, trạng thái container, kết quả healthz.

Chọn service để build theo chỗ đã sửa:

| Sửa ở | Lệnh build |
| --- | --- |
| `app/`, `scripts/`, `requirements.txt`, `Dockerfile` | `up -d --build --remove-orphans app` |
| `fe/` | `up -d --build fe` |
| `monitor-fe/` | `up -d --build monitor-fe` |

Sửa file trong hai thư mục extension thì KHÔNG cần đụng Docker. Sửa `auto-test-hcc/` thì không build backend (xem mục Web Agent tự sửa).

## TUYỆT ĐỐI dùng compose.prod.yml

Luôn truyền `-f compose.prod.yml` cho mọi lệnh `docker compose`. Chạy `docker compose up` trơn sẽ
lấy `docker-compose.yml` mặc định, đá container app sang network `callbot-hcc-base_call_bot` và làm
web trace trả 502. Phần hướng dẫn Docker trong `auto-fill-hcc-backend/README.md` đã cũ, đừng làm theo.

## Cổng

Từ 01/12/2026, theo yêu cầu người dùng, Docker của repo này (`auto-fill-hcc-web-kiem-thu`) là một stack RIÊNG, tách khỏi
stack của repo `auto-fill-hcc-v1_6`. Stack v1_6 giữ cổng 12004–12007 và chạy toàn bộ auto-test (12008, 12009, BE thử
12025, stack toàn trình 12015). Cả hai repo cùng tên thư mục `auto-fill-hcc-backend`, nên thiếu cấu hình tách thì
`docker compose` của bên này ĐÈ container app 12005 của bên kia. Cấu hình tách nằm trong `auto-fill-hcc-backend/.env`
(gitignore): `COMPOSE_PROJECT_NAME=autofill-kiem-thu`, `IMAGE_TAG=kiem-thu`, cổng 121xx, mạng `autofill_kiem_thu_net`,
volume `autofill_kiem_thu_mongo_data`. `compose.prod.yml` đọc các biến đó, không đặt thì giữ giá trị cũ. Mongo riêng
được chép từ Mongo 12004 một lần (01/12/2026), sau đó hai bên không dùng chung dữ liệu.

- Trước khi build, kiểm tra `docker compose -f compose.prod.yml config` ra `name: autofill-kiem-thu`. Nếu ra
  `auto-fill-hcc-backend` (vd bản BE dán đè `compose.prod.yml` làm mất các biến `${...}`) thì DỪNG, thêm lại các biến
  trước: build lúc đó là đè stack v1_6.
- KHÔNG chạy lệnh `docker compose` trong thư mục `auto-fill-hcc-v1_6` khi chưa được người dùng yêu cầu.

| Dịch vụ | Repo này | Stack v1_6 (auto-test dùng) |
| --- | --- | --- |
| Backend API (trong container vẫn nghe 12005) | 12105 | 12005 |
| Web quản lý (fe) | 12106 | 12006 |
| Web Monitor (monitor-fe) | 12107 | 12007 |
| Mongo | 12104 | 12004 |
| Web Agent tự sửa (test-fe) | — | 12008 |
| Dịch vụ agent (chạy trên host, chỉ nghe 127.0.0.1) | — | 12009 |

## Deploy sang server khác

Chỉ chạy khi người dùng yêu cầu rõ ràng, không tự động:

```bash
TARGET=user@server-dich ./scripts/deploy_to_server.sh
```

Script build image, `docker save` rồi `scp` sang đích. Sau đó phải vào server đích chạy
`cd /opt/autofill-hcc && ./server_up.sh` thì mới thực sự lên.

## Web Agent tự sửa (auto-test-hcc, cổng 12008)

Tách riêng khỏi backend theo yêu cầu người dùng, mã nằm ở `auto-test-hcc/`, ĐỪNG đưa lại vào `monitor-fe`. Compose riêng, nối vào
mạng `autofill_hcc_net`, nên `docker compose` của phần này dùng `-f auto-test-hcc/compose.yml` chứ không phải `compose.prod.yml`.
Người sửa code đọc `auto-test-hcc/README.md`, đội tester đọc `auto-test-hcc/KE-HOACH.md`, team F19 cài máy mới theo `auto-test-hcc/HUONG-DAN-F19.md`.

- Chỉ super_admin. Nhận mã req + mô tả lỗi; hội đồng agent họp, trọng tài quyết định; lỗi OCR thì bỏ qua và báo cáo; lỗi code thì sửa
  BE hoặc extension, chạy test, rồi DỪNG CHỜ NGƯỜI DUYỆT patch trên web (đồng ý / làm lại theo góp ý / dừng); có đồng ý mới build và
  chạy lại 5 lần để chấm. Không thêm cờ bỏ qua bước duyệt. Bản sửa đạt nằm trong thư mục làm việc, chưa commit. Hết vòng mà
  chưa đạt (Cần người xem) thì để lại code của vòng trượt gần nhất cho người xem, không build, có nút hoàn tác.
- Giấy tờ chỉ lấy từ req nội bộ trong Mongo local. Mỗi lần chạy phải OCR mới: dịch vụ tự xoá cache OCR của đúng các tệp trong req rồi
  kiểm lại `trace_steps.ocr[].cache`, không cần cờ trong BE.
- Chạy trên cổng thật: người dùng chỉ đăng nhập VNeID, bot tự vào thủ tục qua panel như Auto Fill, tự xác nhận, tải lại trang và điền
  5 lần, chấm trên giá trị đọc từ form. Bot KHÔNG được nộp hồ sơ: không gỡ lớp chặn nộp trong `agents/browser.py`, không thêm cờ tắt.
- Tab "Thêm thủ tục mới" (`agents/devjob.py`) đã gỡ ngày 2026-11-09 theo yêu cầu người dùng; web chỉ còn job sửa lỗi một ca.
- Req của trolysoao (người dùng chốt lại 17/11/2026): Agent tự sửa CHẠY TRÊN MÁY LOCAL, chỉ đọc req của server `nlp@<ip-trolysoao>`
  qua SSH (khoá bị giới hạn: đường hầm tới Mongo 12004 + `deploy/read-uploads.sh`, tài khoản Mongo `autotest_ro` role read), xem
  mục A của `auto-test-hcc/HUONG-DAN-SERVER.md`. Backend thử vẫn là Docker local 12005. KHÔNG chạy `deploy_to_server.sh` cho việc
  này: script đó đẩy BE local đè lên production.
- Cách B, cài cả hệ thống lên server (chưa dùng, giữ để sau): req lấy từ Mongo + uploads PRODUCTION
  qua tài khoản chỉ đọc; bản sửa build và chạy lại trên backend THỬ `auto-test-hcc/deploy/compose.server.yml` (127.0.0.1:12015, Mongo
  riêng 12014), không bao giờ build `compose.prod.yml` trên server (`config.server_problems()` chặn); bản sửa đạt commit lên nhánh
  `agent/<mã ca>` của repo `dev-f19/test-auto-test-and-fix` (`agents/publish.py`), không đẩy lên main; cửa sổ bot xem qua noVNC
  `/vnc/` có vé super_admin. Máy local không đặt biến `AUTOTEST_*` thì chạy như cũ.

## Thêm thủ tục mới

### Tên folder pipeline theo key trong ke_khai_links.json

Mỗi khi làm pipeline cho thủ tục mới, key thủ tục trong `app/procedures/registry.py` phải TRÙNG `key` đã khai ở
`app/procedures/data/ke_khai_links.json`, và tên folder pipeline là đúng key đó đổi `-` thành `_`. Ví dụ link
`hoa-giai-tranh-chap-dat-dai` → folder `app/pipelines/hoa_giai_tranh_chap_dat_dai/`, test
`tests/unit/test_hoa_giai_tranh_chap_dat_dai.py`. Thủ tục chưa có link thì thêm link vào `ke_khai_links.json`
trước, chốt key ở đó rồi mới đặt tên folder. Không tự đặt tên folder khác key (kiểu viết tắt, đổi thứ tự chữ).

### Thủ tục mới có đính kèm thì luôn hỗ trợ tách file

Theo yêu cầu người dùng (12/11/2026): mọi thủ tục mới có bước đính kèm phải chạy được cả khi extension BẬT
cài đặt "Tách giấy tờ", không cần người dùng nhắc. Cụ thể:

1. Entry trong `app/procedures/registry.py` khai `"supportsSplitDocuments": True` (thiếu cờ thì planner luôn cắt
   trang dù người dùng tắt cài đặt). Thủ tục đưa lên trợ lý thì entry trong `procedure_registry.py` cũng khai cờ này.
2. Pipeline có `attach/planner.py` điều phối theo `options.splitDocuments is True` (chỉ boolean True mới tách; client
   cũ / tắt tách đính nguyên tệp) giữa `attach/dinh_kem_tach/` và `attach/dinh_kem_khong_tach/`.
3. Chế độ tách: LLM chia giấy theo trang trong MỘT lượt, mỗi giấy một mục có `sourceSegments`, không sót trang,
   ghép hai mặt CCCD; OCR / LLM lỗi thì quay về chế độ không tách. Dùng lại hàm chia trang của một thủ tục cùng cổng
   (vd `khai_sinh_dvc_moi/attach/dinh_kem_tach/planner.py` cho Cổng DVC quốc gia mới), chỉ viết riêng prompt và
   bảng dòng.
4. Test của pipeline có ca tách đúng dòng + không sót trang, ca tắt tách đính nguyên tệp, ca tách lỗi quay về
   không tách. Mẫu: `tests/unit/test_khai_sinh_nuoc_ngoai.py` (2.000528).

### Loại thủ tục trên thống kê = Sở quản lý lĩnh vực

Theo yêu cầu người dùng (08/12/2026): cột "Loại" của web thống kê, ô lọc lĩnh vực ở bảng ghim Auto Fill / trợ lý lấy từ
`app/dashboard/categories.py`, xếp theo cơ quan chuyên môn cấp tỉnh hiện hành (NĐ 45/2025, sau sắp xếp bộ ngành 2025),
KHÔNG còn 6 nhóm quầy. Thủ tục mới thêm mã vào đúng nhóm Sở (bảng lĩnh vực → Sở ghi ở docstring file đó), ví dụ dược /
khám chữa bệnh / bảo trợ xã hội → `y-te`, đăng ký xe / cư trú / lý lịch tư pháp → `cong-an`, đất đai → `nong-nghiep-moi-truong`.

### Làm thủ tục mới thì đưa lên cả trợ lý người dân (tro-ly-nguoi-dan)

Không cần người dùng nhắc: làm xong pipeline lõi (Auto Fill) thì đưa luôn thủ tục đó lên trợ lý, cùng key. Chép theo
một thủ tục ĐÃ chạy trên trợ lý ở cùng cổng, cùng cấp cơ quan (vd cổng NN&MT cấp xã → `ho-tro-co-so-san-xuat-thiet-hai-
dich-benh-dong-vat`; iGate tỉnh → bản Khánh Hòa/Tuyên Quang). Các chỗ phải khai (đều trong `auto-fill-hcc-backend/`):

1. `app/channels/handfree/procedure_registry.py`: entry cùng key với lõi (`detect`, `label`, `shortLabel`,
   `subtitle`, `icon`, `keKhaiUrl` = url trong ke_khai_links, cờ chọn cơ quan, `wizard`, `bxdFlow` nếu là cổng iGate
   các bộ, `requiredDocs`, `uploadHint`). Thủ tục riêng của tỉnh thì thêm `provinceOnly`. Cùng file thêm một dòng vào
   `_HOAN_THIEN_THEO_TINH` (tỉnh nào bảng theo dõi thủ tục ghi "Hoàn thiện phần mềm"): vắng dòng thì tài khoản 11 tỉnh
   theo dõi không thấy thủ tục, test `test_service_list_frequent_province.py` đỏ (nhớ cộng số đếm từng tỉnh trong
   test đó). Bảng chép từ file Excel theo dõi ngày 10/11/2026.

   **Mặc định toàn quốc** (người dùng chốt 16/11/2026): người dùng không nói gì về tỉnh / phạm vi áp dụng thì thủ tục
   mở cho TOÀN QUỐC — không khai `provinceOnly`, dòng `_HOAN_THIEN_THEO_TINH` ghi `_TAT_CA`, không cần hỏi lại. Chỉ
   giới hạn tỉnh khi người dùng nói rõ, hoặc thủ tục là bản riêng của một tỉnh (key / label / link mang tên tỉnh, cổng
   tỉnh, mã thủ tục địa phương).

   **Tên đầy đủ theo tỉnh** (người dùng chốt 01/12/2026, ban đầu chỉ xã Hướng Phùng rồi mở cả tỉnh, bỏ cấu hình theo xã):
   mọi tài khoản Quảng Trị thấy tên đầy đủ (`label`) của thủ tục đất đai thay cho `shortLabel` (bảng
   `_TEN_DAY_DU_THEO_TINH` / `_DAT_DAI_QUANG_TRI`). Thêm thủ tục đất đai Quảng Trị mới thì thêm key vào
   `_DAT_DAI_QUANG_TRI` — key đó tự có luôn lựa chọn ô tròn "Phường/ Xã | Sở" trên thẻ nơi làm nếu là thủ tục CẤP TỈNH (luồng thường chỉ chọn
   Tỉnh, `agencyProvinceOnly`; thủ tục cấp xã chọn Tỉnh + Xã thì không — người dùng chốt lại 02/12/2026, chỉ tài khoản cấp xã
   Quảng Trị, extension khai `supportsAgencySoToggle`; ô thứ hai đổi chữ thành "Văn phòng đất đai" ngày 03/12/2026, khoá `soText`):
   mặc định "Văn phòng đất đai" — trên cổng tick "Sở", ô thứ hai LUÔN chọn Sở NN&MT (người dùng chốt 03/12/2026: KHÔNG điền
   chi nhánh vào ô này), Đồng ý, rồi bấm thẻ "Nộp trực tuyến" của Chi nhánh VPĐK đất đai khu vực I–XVII. Tích ô này thì hiện
   LIST 17 chi nhánh để chọn (`soOptions` = `QT_VPDK_OPTIONS`, không khoá theo xã; popup Auto Fill: list thay chỗ ô Phường/Xã,
   không chèn thêm dòng), mặc định chi nhánh của xã; chọn văn phòng khác thì cổng bấm thẻ của văn phòng đó (trợ lý
   `agency_so_office`, Auto Fill `agencySoOfficeChoice`, nhớ kèm xã lúc chọn — đổi xã là về mặc định) (`QT_KHU_VUC_VPDK` trong `app/procedures/ke_khai_links.py`, từ file
   Khu_vuc_VPDKDD_Quang_Tri.xlsx; trang kết quả nhiều trang thì lật "Sau"); tích "Phường/ Xã" là luồng cũ. Auto Fill có
   cùng lựa chọn (link ke_khai khai `"agencySoToggle": "quangtri"` — thêm thủ tục đất đai Quảng Trị cấp tỉnh mới thì khai cả
   khoá này, test đối chiếu hai bên). Extension trợ lý gọn tên dài còn 2 dòng + "Xem thêm" ở danh sách, bong bóng người dùng và chữ
   đậm trùng `procedure_title` (BE gửi) trong bong bóng trợ lý; giọng đọc vẫn đọc đủ tên.
2. `app/channels/handfree/chat/procedure_picker/prompt.py`: câu người dân hay nói để agent chọn đúng thủ tục, kèm
   chú thích phân biệt với thủ tục dễ nhầm.
3. `app/channels/handfree/chat/script_mong.py`: tên tiếng Mông, ghi "BẢN NHÁP chờ anh Dư soát".
4. Cổng iGate các bộ (bxdFlow): thêm `app/pipelines/<folder>/handfree/__init__.py` + `field_review.py`
   (`PROCEDURE_KEYS`, `REQUIRED = ()`, `NO_ASK`) — ngoại lệ được phép của quy tắc không thêm file mới.
5. Test: `tests/handfree/unit/test_flow_profiles.py` (số đếm + dòng ghi chú, khối kiểm khuôn cấp cơ quan), các danh
   sách key ở `test_field_review.py`, `test_bxd.py`, `test_mae_agency_cap_xa.py`… theo khuôn đã chép; thêm một test
   trợ lý vào file test của pipeline. Chạy riêng từng file test handfree đã sửa (cả cây `tests/handfree` có lỗi
   collect sẵn).

Extension trợ lý (`tro-ly-nguoi-dan-extension-main/`) chỉ phải sửa khi thủ tục nằm trên cổng/host trợ lý chưa chạy:
thêm host vào `maeHost` (content.js) và `HOSTS` (content/bxd/portal.js, field-review-formio.js), kèm cờ capability
riêng. Chỉ đẩy lên thai_dev khi người dùng yêu cầu.

## Test

Chỉ chạy hai cây `tests/unit` và `tests/integration`. Cây `tests/handfree` lỗi collect sẵn, bỏ qua.
Baseline hiện tại có sẵn một số test đỏ không liên quan đến code mới; so số fail trước và sau khi
sửa thay vì cố đưa về 0.

Baseline ngày 2026-11-29, sau khi thêm pipeline 1.013949 giao đất, chuyển mục đích Quảng Trị
(`giao_thue_chuyen_muc_dich_dat_quang_tri`, máy local, plugin win_socketpair, có PYTHONUTF8=1):
`23 failed, 6632 passed, 42 skipped, 13 errors`; đưa thủ tục này lên trợ lý cùng ngày (cờ `supportsBxdFlowQuangTri`, host
`dichvucong.quangtri.gov.vn`): `23 failed, 6638 passed, 42 skipped, 13 errors`; thêm pipeline 1.013978 đăng ký đất đai
lần đầu Quảng Trị (`dang_ky_dat_dai_lan_dau_quang_tri`, kèm trợ lý) cùng ngày: `23 failed, 6654 passed, 42 skipped,
13 errors`; thêm 1.115148 tính lại tiền SDĐ Quảng Trị (`tinh_tien_su_dung_dat_nd_50_2026_quang_tri`, kèm trợ lý):
`23 failed, 6670 passed, 42 skipped, 13 errors`; thêm 1.012796 đính chính GCN sai sót Quảng Trị
(`dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri`): `23 failed, 6685 passed`; thêm 1.013314 xác nhận diện tích nhà ở Quảng
Trị (`xac_nhan_dieu_kien_dien_tich_nha_o_dang_ky_thuong_tru_quang_tri`): `23 failed, 6699 passed, 42 skipped, 13
errors` (cả hai kèm trợ lý); thêm 8 link ke_khai Quảng Trị + 1.010833, pipeline 1.012753 đăng ký lần đầu tổ chức
(`dang_ky_dat_dai_lan_dau_to_chuc_quang_tri`) và 1.012818 thu hồi GCN cấp không đúng quy định
(`thu_hoi_gcn_cap_lan_dau_khong_dung_quy_dinh_quang_tri`), cả hai kèm trợ lý: `23 failed, 6732 passed, 42 skipped, 13
errors`; cùng ngày thêm 1.010833 xác nhận thân nhân người có công (`cap_giay_xac_nhan_than_nhan_nguoi_co_cong`, Bộ Nội
vụ, toàn quốc) và 1.013831 / 1.011443 / 1.011441 Quảng Trị (`dang_ky_bien_dong_chuyen_nhuong_thua_ke_tang_cho_quang_tri`,
`xoa_dang_ky_bien_phap_bao_dam_quang_tri`, `dang_ky_bien_phap_bao_dam_quang_tri`), đều kèm trợ lý: `23 failed, 6789 passed,
42 skipped, 13 errors`; ngày 2026-11-30 thêm 1.013947 xác nhận tiếp tục sử dụng đất nông nghiệp Quảng Trị
(`xac_nhan_tiep_tuc_su_dung_dat_nong_nghiep_quang_tri`, kèm trợ lý): `23 failed, 6806 passed, 42 skipped, 13 errors`; cùng
ngày thêm 1.013833 đăng ký biến động đổi tên / thay đổi thông tin người SDĐ Quảng Trị
(`dang_ky_bien_dong_doi_ten_nguoi_su_dung_dat_quang_tri`, kèm trợ lý): `23 failed, 6824 passed, 42 skipped, 13 errors`; cùng
ngày thêm link 1.010801 và pipeline 1.012784 tách thửa hoặc hợp thửa đất Quảng Trị (`tach_thua_hop_thua_dat_quang_tri`, kèm
trợ lý): `23 failed, 6841 passed, 42 skipped, 13 errors`; cùng ngày thêm pipeline 1.010801 trợ cấp ưu đãi thân nhân liệt sĩ
(`giai_quyet_che_do_tro_cap_uu_dai_than_nhan_liet_si`, Bộ Nội vụ, toàn quốc, kèm trợ lý): `23 failed, 6860 passed, 42 skipped,
13 errors`; cùng ngày sửa `remap_lam_dong.json` (Xã Lạc Dương mới không đổi sang Lang Biang): `23 failed, 6861 passed, 42
skipped, 13 errors`; cùng ngày sửa đính kèm 1.013831 Quảng Trị (`dang_ky_bien_dong_chuyen_nhuong_thua_ke_tang_cho_quang_tri`:
gộp mặt sau trắng, tờ khai thuế SDĐ, phiếu đo đạc): `23 failed, 6865 passed, 42 skipped, 13 errors`; cùng ngày sửa SĐT người nộp theo tờ khai của 1.116909 trợ cấp xã hội NĐ 335: `23 failed, 6867
passed, 42 skipped, 13 errors`; cùng ngày thêm nút "Đính kèm bổ sung" trên trợ lý cho 2.000720 thay đổi nội dung HKD
(`businessAttachMore`, cờ `supportsBusinessAttachMore`): `23 failed, 6873 passed, 42 skipped, 13 errors`; tối cùng ngày kéo BE
thai_dev bba0a6c6a (thiet003: giờ bấm nộp sentAt, iconVx, nen-tep.js trang điện thoại, ngày cấp trùng ngày sinh) và bật
"Đính kèm bổ sung" cho chấm dứt / tạm ngừng / cấp lại GCN HKD: `23 failed, 6882 passed, 42 skipped, 13 errors`; ngày 2026-12-01
thu gọn thẻ "Trường hợp giải quyết" trên trợ lý của 1.013949 Quảng Trị (`maeDialogChoice.facets`, 3 ý ngắn): `23 failed, 6886
passed, 42 skipped, 13 errors`; cùng ngày bật "Tách giấy tờ" cho 10 thủ tục cổng Bộ (ATTP 1.013855 / 2.000591 / 2.001827 /
2.000535, CCHN dược, GPHĐ KCB cấp mới + điều chỉnh, cấp lại GPHN trước 2024, đăng ký hành nghề, GCNKNCM; hàm chung
`an_toan_thuc_pham/attach/dinh_kem_tach/planner.py::plan_tach_theo_trang`): `23 failed, 6898 passed, 42 skipped, 13 errors`; cùng ngày sửa đính kèm tách của 1.013978 Quảng Trị
(`dang_ky_dat_dai_lan_dau_quang_tri`: tệp đã cắt là một giấy, giấy dòng 19 mang tên của bước chia trang — trợ lý và Auto Fill
đính như nhau): `23 failed, 6900 passed, 42 skipped, 13 errors`; cùng ngày thêm 4 link ke_khai Quảng Trị (1.012783,
1.012790, 1.013992, 1.011442): `24 failed, 6901 passed, 42 skipped, 13 errors` — đỏ thứ 24 là
`tests/unit/test_dashboard_xuat_danh_gia.py::test_nhat_ky_lay_qua_100_dong_khi_xuat` (commit 42ef6cffc, import
`test_bug_reports` nên thiếu `mongomock`, cùng loại 13 lỗi collect); cùng ngày thêm pipeline đính kèm 2.000942 cấp bản
sao có chứng thực từ bản chính hợp đồng, giao dịch (`cap_ban_sao_chung_thuc_tu_ban_chinh_hop_dong_giao_dich`, dùng lại
planner chứng thực bản sao, giấy tùy thân vào STT1; kèm trợ lý): `24 failed, 6910 passed, 42 skipped, 13 errors`; cùng ngày
thêm pipeline 1.012783 cấp đổi GCN Quảng Trị (`cap_doi_gcn_quyen_su_dung_dat_quang_tri`, bảng đính kèm 3 dòng GCN / Đơn Mẫu
18 / mảnh trích đo + "Thêm giấy tờ" bản phô tô CCCD; kèm trợ lý): `24 failed, 6927 passed, 42 skipped, 13 errors`; cùng ngày
thêm pipeline 1.012790 đính chính GCN đã cấp Quảng Trị (`dinh_chinh_gcn_da_cap_quang_tri`, bảng đính kèm 4 dòng Đơn / GCN /
giấy chứng minh sai sót / ủy quyền + "Thêm giấy tờ" CCCD; kèm trợ lý): `24 failed, 6945 passed, 42 skipped, 13 errors`; cùng
ngày bật "Tách giấy tờ" cho 1.001699 xác định mức độ khuyết tật (`khuyet_tat`, cổng Bộ Y tế, dùng
`plan_tach_theo_trang`; cờ ở cả lõi và trợ lý): `24 failed, 6947 passed, 42 skipped, 13 errors`; cùng ngày thêm tên đầy
đủ thủ tục đất đai cho tài khoản Quảng Trị (`_TEN_DAY_DU_THEO_TINH`, kèm `procedure_title` trong phản hồi trợ lý) + gọn
tên dài 2 dòng "Xem thêm" trên extension trợ lý: `24 failed, 6950 passed, 42 skipped, 13 errors`; tối cùng ngày kéo BE
thai_dev 6d156d113 (6 commit thiet003 f76ac19be..131a38bb4: nén tệp đính kèm `attach_compress`, thanh tra cải chính viết
tay, tàu cá, mai táng BTXH một dòng, khuyết tật mở khoá người nộp, trang điện thoại mở lại phiên): `24 failed, 6970 passed,
42 skipped, 13 errors`; cùng tối thêm pipeline 1.013992 đăng ký biến động chuyển mục đích SDĐ không phải xin phép Quảng Trị
(`dang_ky_bien_dong_chuyen_muc_dich_sdd_khong_xin_phep_quang_tri`, chủ hồ sơ có thể là tổ chức, người nộp theo giấy giới thiệu;
bảng đính kèm 4 dòng + "Thêm giấy tờ"; kèm trợ lý): `24 failed, 6989 passed, 42 skipped, 13 errors`; cùng tối thêm pipeline
1.011442 đăng ký thay đổi biện pháp bảo đảm Quảng Trị (`dang_ky_thay_doi_bien_phap_bao_dam_quang_tri`, chủ hồ sơ = bên bảo
đảm, người nộp = bên được ủy quyền, số điện thoại ngân hàng không vào ô người; bảng đính kèm 12 dòng, CCCD đính chung dòng 7
văn bản đại diện; kèm trợ lý): `24 failed, 7007 passed, 42 skipped, 13 errors`; cùng tối thêm 4 link ke_khai (1.013995
Quảng Trị, 1.000703 giấy phép kinh doanh vận tải xe ô tô, 1.011441 / 1.011443 Khánh Hòa): không đổi số; thêm pipeline 1.011441
đăng ký biện pháp bảo đảm Khánh Hòa (`dang_ky_bien_phap_bao_dam_khanh_hoa`, form ba khối Khánh Hòa, bảng đính kèm 20 dòng
không "Thêm giấy tờ", Phiếu → dòng 14 + dòng 18 khi nhiều bên; kèm trợ lý): `24 failed, 7023 passed, 42 skipped, 13 errors`;
thêm pipeline 1.011443 xóa đăng ký biện pháp bảo đảm Khánh Hòa (`xoa_dang_ky_bien_phap_bao_dam_khanh_hoa`, bảng đính kèm 13
dòng cổng tick sẵn dòng 4–7 → bỏ tick, GCN + trang bổ sung → dòng 2, Phiếu 03a → dòng 3; kèm trợ lý): `24 failed, 7038
passed, 42 skipped, 13 errors`; thêm pipeline 1.013995 đăng ký tài sản gắn liền với thửa đất đã cấp GCN Quảng Trị
(`dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_quang_tri`, 4 quy trình chung một form, bảng 8 dòng tick sẵn + "Thêm giấy tờ",
GPXD + bản vẽ → dòng 1 và 7; eForm Mẫu 18 không điền; kèm trợ lý, tên đầy đủ cho tài khoản Quảng Trị): `24 failed, 7053
passed, 42 skipped, 13 errors`; thêm pipeline 1.000703 cấp Giấy phép kinh doanh vận tải bằng xe ô tô
(`cap_giay_phep_kinh_doanh_van_tai_bang_xe_o_to`, cổng Bộ Xây dựng, tờ khai T_DonViKinhDoanh, hỗ trợ "Lấy người nộp theo tờ
khai", bảng đính kèm 4 dòng; kèm trợ lý toàn quốc, Sở Xây dựng): `24 failed, 7069 passed, 42 skipped, 13 errors`; khuya
cùng ngày kéo BE thai_dev b075f37a2 (051d05b3a thiet003 chứng thực giao dịch tệp scan chung nhiều giấy, 4 file): `24 failed,
7071 passed, 42 skipped, 13 errors`; ngày 2026-12-02 sửa phân vai trích lục 2.000635 (`trich_luc_dvc_moi`: hồ sơ chỉ có
giấy kết hôn của người khác → người được cấp là người chồng) cùng sửa chủ hộ khai sinh liên thông: `24 failed, 7083 passed,
42 skipped, 13 errors`; cùng ngày thêm bảng tổ dân phố sáp nhập Phường Đồng Sơn, Quảng Trị (NQ 13/NQ-HĐND,
`_TO_DAN_PHO_MOI` trong `_shared/area_remap.py`; tên bắt đầu bằng số chỉ đổi khi có tiền tố, nhận thêm tiền tố "Tổ"):
`24 failed, 7084 passed, 42 skipped, 13 errors`; cùng ngày sửa đính kèm cấp lại Bằng Tổ quốc ghi công
(`cap_lai_to_quoc_ghi_cong`: cổng hiện dòng 1 Bằng cũ, dòng 2 Đơn Mẫu 16 → đảo slotIndex + gửi slotKeywords):
`24 failed, 7106 passed, 42 skipped, 13 errors`; cùng ngày thêm phiếu đánh giá Mẫu 01 người dân cho tài khoản Ninh Bình
trên trợ lý (`app/citizen_survey`: card `survey_mau01` thay phiếu nhanh sau khi nộp, cài đặt tài khoản `citizenSurveyMau01`
bật mặc định, collection `citizen_surveys`, sheet "Tổng hợp Mẫu 01" / "Phiếu Mẫu 01" trong các file xuất báo cáo) — số
trên đã gồm test của thay đổi này (chạy chung cây làm việc), vẫn `24 failed, 7106 passed, 42 skipped, 13 errors`; cùng
ngày TẠM ẨN bản form mới đăng ký hộ kinh doanh (`dang-ky-thanh-lap-ho-kinh-doanh`) ở cả Auto Fill lẫn trợ lý
(`TAM_AN_KEYS` trong `app/procedures/registry.py`; ô "hay dùng" trợ lý về lại `dang-ky-kinh-doanh` — mở lại thì xoá key và
đổi ô về bản mới): `24 failed, 7107 passed, 42 skipped, 13 errors`; cùng ngày thêm lựa chọn "Phường/ Xã | Sở" trên thẻ nơi
làm của trợ lý cho 11 thủ tục đất đai Quảng Trị cấp tỉnh (`agencySoToggle`, bảng `_QT_KHU_VUC_VPDK`): `24 failed,
7111 passed, 42 skipped, 13 errors` (lượt chuyển sang thủ tục cấp tỉnh tối cùng ngày, chạy trên cây làm việc lúc đó: `24 failed, 7129 passed, 42 skipped, 13 errors`); tối cùng ngày sửa 6 test `tests/handfree/unit` CI thai_dev báo đỏ (tạm ẩn hộ kinh doanh, đảo ô
cấp lại Bằng TQGC, nợ dịch Mông `SURVEY_MAU01_INVITE`) — chỉ test + uploadHint, cây unit/integration không đổi số; cùng tối thêm
2 link ke_khai (1.011442 Khánh Hòa, 1.014203 thẩm định thực hành tốt phân phối thuốc) rồi pipeline 1.011442 đăng ký thay đổi
biện pháp bảo đảm Khánh Hòa (`dang_ky_thay_doi_bien_phap_bao_dam_khanh_hoa`, form ba khối Khánh Hòa, nội dung yêu cầu = nguyên
văn Phiếu 02a mục 3; bảng đính kèm 2 dòng không "Thêm giấy tờ": GCN + hồ sơ kỹ thuật thửa đất → dòng 1 Bản chính, văn bản căn
cứ + Phiếu + CCCD → dòng 2 Bản sao; kèm trợ lý): `24 failed, 7129 passed, 42 skipped, 13 errors`; cùng tối bật "Tách giấy tờ" cho 1.116909 trợ cấp xã hội NĐ 335
(`thuc_hien_tro_cap_xa_hoi_nhan_cham_soc_nuoi_duong_hang_thang`, cổng Bộ Y tế, dùng `plan_tach_theo_trang`; cờ ở cả lõi
và trợ lý): `24 failed, 7131 passed, 42 skipped, 13 errors`; cùng tối thêm pipeline 1.014203 thẩm định / đánh giá định kỳ /
kiểm soát thay đổi GDP-GPP (`tham_dinh_danh_gia_thuc_hanh_tot_co_so_phan_phoi_thuoc`, cổng Bộ Y tế cấp Sở, 3 trường hợp A/B/C →
bảng 8 dòng; tắt tách thì một tệp đính vào mọi dòng có giấy của nó; kèm trợ lý toàn quốc): `25 failed, 7147 passed, 42
skipped, 13 errors` — đỏ thứ 25 là `tests/integration/test_cho_thue_thue_mua_nha_o_xa_hoi_attachment_plan.py::
test_khong_con_component_index_va_khong_con_luoi_keyword` hỏng trong pytest (`inspect.findsource` IndexError) khi chạy cả
cây; chạy lại `tests/integration` thì 696/696 pass — chập chờn, thực chất vẫn 24 đỏ. Ngày 2026-12-02 bật "Tách giấy tờ"
cho 12 pipeline cổng Bộ Xây dựng (13 key: GPXD mới / điều chỉnh / gia hạn / sửa chữa ×2, lòng đường vỉa hè, đấu nối tạm,
chặt hạ cây xanh, thẩm định BCNCKT, NOXH cho thuê, phù hiệu xe, xe tập lái, liên vận Việt–Lào; planner cũ dời vào
`attach/dinh_kem_khong_tach/`, `dinh_kem_tach/` bọc `plan_tach_theo_trang`, `build_system_prompt` thêm tham số `ghi_chu`;
cờ ở cả lõi và trợ lý; test chung `tests/unit/test_bo_xay_dung_tach_giay_to.py`): `24 failed, 7246 passed, 42 skipped, 13
errors` (đúng 24 đỏ cũ); tối cùng ngày thay dữ liệu thật hồ sơ mẫu 1.011442 Khánh Hòa / 1.014203 bằng số bịa rồi đẩy BE
thai_dev 788bd5ca1: không đổi số; cùng tối sửa nơi sinh khai sinh liên thông (`khai_sinh_lien_thong`, req_ecab228d8577:
tờ khai và giấy chứng sinh cùng cơ sở y tế → chi tiết lấy địa chỉ in trên giấy chứng sinh): `24 failed, 7247 passed, 42
skipped, 13 errors`; cùng tối cho trợ lý đổi nơi làm bằng lời trên thẻ đất đai Quảng Trị cấp tỉnh (agent `place_picker` trả
thêm `agency_level` so/xa khi thẻ có lựa chọn "Phường/ Xã | Sở"; người dùng chốt: đang tích Sở mà nói làm ở phường/xã — có
tên hay không, "ủy ban" — thì gạt sang Phường/ Xã, khớp chữ tất định `_CAP_XA` vì LLM có lịch sử hay trả rỗng; chỉ giữ Sở
khi nói rõ Sở / văn phòng đăng ký; "phường/xã khác" chưa nêu tên thì gạt ô và hỏi tên — `PLACE_ASK_WARD`): `24 failed,
7248 passed, 42 skipped, 13 errors`; cùng tối bật "Tách giấy tờ" cho 2.001035 chứng thực giao dịch tài sản
(`chung_thuc_giao_dich_tai_san`, planner cũ dời vào `attach/dinh_kem_khong_tach/`, `dinh_kem_tach/` bọc
`plan_tach_theo_trang`; đang tick "tách hồ sơ" (`splitMode`) thì không tách giấy; cờ ở cả lõi và trợ lý): `24 failed, 7257
passed, 42 skipped, 13 errors`; cùng tối sửa ngày quyết định ly hôn XNTTHN (`xac_nhan_tthn_dvc_moi` mapper: `BanAn_Date`
chỉ khớp ngày sau cụm dẫn chiếu biên bản / hoà giải / thụ lý / biên lai / đơn trên OCR thì bỏ, lấy ngày trên tờ khai):
`24 failed, 7259 passed, 42 skipped, 13 errors`; cùng tối đưa lựa chọn "Phường/ Xã | Sở" đất đai Quảng Trị cấp tỉnh sang
Auto Fill (11 link khai `"agencySoToggle": "quangtri"`, bảng `AGENCY_SO_TOGGLES` + chi nhánh theo xã dùng chung với trợ lý ở
`app/procedures/ke_khai_links.py`; API `ke-khai-links` gửi cho mọi tài khoản Quảng Trị trừ cấp tỉnh — Auto Fill có cả role `user` gắn xã như
`donghatest`; radio "Sở" của cổng là sr-only nên agency-select không lọc visible, không thấy radio thì bấm chữ "Sở"; popup hiện hai ô tròn dưới ô
Thủ tục, `content/agency-select.js` lật "Sau" tìm thẻ chi nhánh, `submitCardRequired` không lùi về thẻ đầu): `24 failed,
7260 passed, 42 skipped, 13 errors`; khuya cùng ngày đẩy BE thai_dev af90381b1 và kéo về 2 commit thiet003 (c3e0e1b48 OCR
nhóm chậm gửi máy khác, 5072dbcd8 nơi sinh khai sinh liên thông theo bản in GCS — thay bản sửa nơi sinh của mình):
`24 failed, 7267 passed, 42 skipped, 13 errors`; cùng khuya thêm ô "Họ và tên người đánh giá" (không bắt buộc) vào phiếu
Mẫu 01 Ninh Bình (`form.META` kiểu `text`, `answers.ho_ten`, cột "Người đánh giá" sau "Ngày" ở sheet "Phiếu Mẫu 01"; extension
trợ lý vẽ ô `type: "text"`): `24 failed, 7268 passed, 42 skipped, 13 errors`; khuya cùng ngày thêm pipeline 1.013237 cấp mới
chứng chỉ hành nghề hoạt động xây dựng (`cap_moi_chung_chi_hanh_nghe_xay_dung`, cổng Bộ Xây dựng, eForm G17.000149 chung
cấp mới / cấp lại, cá nhân / tổ chức nộp — tổ chức thì ô CCCD/CMND/MST là mã số thuế; bảng đính kèm 6 dòng, cổng tick sẵn →
`untickUnplannedRows`; ke_khai `selectSo`; kèm trợ lý toàn quốc, Sở Xây dựng): `24 failed, 7286 passed, 42 skipped, 13
errors`; cùng khuya bật "Tách giấy tờ" cho 12 thủ tục Bộ Y tế (mai táng 1.116910 / hưu trí xã hội, tiếp nhận BTXH 1.116907 /
1.116908, đổi cấp lại GXN khuyết tật, tiêm chủng, trợ cấp xã hội hàng tháng, hỏa táng Bắc Ninh / Quảng Ngãi, vận chuyển hỏa
táng, mai táng DTTS Lai Châu, người cao tuổi Bắc Ninh), 6 thủ tục lĩnh vực Xây dựng (thông tin quy hoạch, NOXH Tuyên Quang /
Bắc Ninh, xóa đăng ký phương tiện thủy, số nhà Đà Nẵng ×2) và 3 thủ tục Bộ Công Thương (điện mặt trời mái nhà, sửa đổi CTKM,
khuyến mại may rủi): planner cũ dời vào `attach/dinh_kem_khong_tach/`, `dinh_kem_tach/` bọc `plan_tach_theo_trang`; cờ ở
cả lõi và trợ lý; test chung `tests/unit/test_bo_y_te_tach_giay_to.py` (hàm `kiem_*` dùng lại ở
`test_xay_dung_cong_thuong_tach_giay_to.py`): `24 failed, 7457 passed, 42 skipped, 13 errors` (đúng 24 đỏ cũ); ngày
2026-12-03 bật "Tách giấy tờ" cho 1.012812 hòa giải tranh chấp đất đai (`hoa_giai_tranh_chap_dat_dai`, planner cũ dời vào
`attach/dinh_kem_khong_tach/`, `dinh_kem_tach/` bọc `plan_tach_theo_trang`, dòng 1 nhiều giấy lấy tên giấy của bước chia
trang; cờ ở cả lõi và trợ lý): `24 failed, 7462 passed, 42 skipped, 13 errors`; cùng ngày bật "Tách giấy tờ" cho 13 thủ
tục Bộ Nội vụ (người có công cấp bổ sung / cấp lại GCN, trích lục hồ sơ, sửa đổi thông tin; bổ sung thân nhân liệt sĩ, thăm
viếng mộ, cấp lại Bằng TQGC, chế độ kháng chiến, mai táng dân công hỏa tuyến; thi tuyển / xét tuyển công chức, viên chức
kể cả Lai Châu — Lai Châu mỗi giấy đã cắt mang tên giấy của bước chia trang), cùng khuôn `dinh_kem_khong_tach/` +
`dinh_kem_tach/` bọc `plan_tach_theo_trang`, test `tests/unit/test_bo_noi_vu_tach_giay_to.py`: `24 failed, 7570 passed,
42 skipped, 13 errors` (đúng 24 đỏ cũ); cùng ngày bật "Tách giấy tờ" cho 6 thủ tục NN&MT không theo tỉnh (CCHN thú y cấp
lại / gia hạn, giấy phép khai thác thủy sản, tàu cá ×3) và 13 thủ tục Bộ Tư pháp (xác nhận thông tin hộ tịch, trợ giúp
pháp lý, khai tử liên thông, CCHN luật sư, tập sự công chứng, chứng thực di chúc / phân chia di sản / từ chối di sản / sửa
đổi giao dịch / chữ ký người dịch ×2, cấp bản sao từ sổ gốc, bầu tổ trưởng tổ hòa giải): nhóm đính kèm thuần (mode attach)
có bộ điều phối khoá `splitMode` như 2.001035; planner không đọc chữ (chữ ký người dịch, xét tuyển Lai Châu) dùng
`dat_ten_theo_giay` (thêm vào `an_toan_thuc_pham/attach/dinh_kem_tach/planner.py`) để mỗi giấy mang tên giấy; phân chia di
sản bật tách thì chạy chế độ "không gộp" sẵn có trên giấy đã cắt; test `tests/unit/test_nnmt_tu_phap_tach_giay_to.py`,
sửa 2 test trợ lý (`test_attachment_preferences.py`, `test_chung_thuc_attach_only_luong_cu.py`) theo cờ mới: `24 failed,
7732 passed, 42 skipped, 13 errors` (đúng 24 đỏ cũ); cùng ngày bật "Tách giấy tờ" (chỉ lõi, chưa lên trợ lý) cho 5 thủ tục
lĩnh vực Bộ Tài chính: thành lập công ty TNHH 2 thành viên / cổ phần (cổng ĐKKD qua mạng, Auto Fill cắt trang qua
`applyMergeGroups`) và 3 thủ tục chủ trương đầu tư Lào Cai (`chu_truong_dau_tu_lao_cai`: bộ điều phối giữ 3 hàm `plan_*`;
dòng cố định mang tên giấy; 1.009645 không có "Giấy tờ khác" mà tách quá 4 dòng × 5 tệp thì đính nguyên tệp), test
`tests/unit/test_tai_chinh_tach_giay_to.py`: `24 failed, 7763 passed, 42 skipped, 13 errors` (đúng 24 đỏ cũ); cùng ngày
bật "Tách giấy tờ" cho 2 thủ tục nước sạch (đăng ký lắp đặt `cap_nuoc_sach`, đổi tên hợp đồng `doi_ten_nuoc_sach`; cờ ở cả
lõi và trợ lý), test `tests/unit/test_nuoc_sach_tach_giay_to.py`: `24 failed, 7779 passed, 42 skipped, 13 errors`; cùng ngày lưu ảnh toàn bộ
phiếu Mẫu 01 Ninh Bình đã điền (`app/citizen_survey/image.py` vẽ PNG bằng Pillow khi `store.save`, collection
`citizen_survey_images`; API `/api/v1/dashboard/ratings/survey-images` (.zip, vẽ bù phiếu cũ, tối đa 1.000 phiếu) +
`/info`; nút "Xuất ảnh phiếu" ở màn Đánh giá công dân của `tro-ly-nhan-dan-thong-ke/`): `24 failed, 7788 passed, 42
skipped, 13 errors`; trưa cùng ngày kéo BE thai_dev 46cd718a (thiet003: eec2f01e archive gửi thông tin nhẹ trước tệp,
0ae5bde1 mai táng BTXH / hưu trí xã hội tên giấy ngoài 3 loại, dd12eb69 loại thủ tục 6 nhóm quầy `app/dashboard/categories.py`;
`app/dashboard/router.py` ghép 3 bên với API ảnh phiếu): `24 failed, 7795 passed, 42 skipped, 13 errors`; cùng ngày bật
"Tách giấy tờ" cho bản CỔNG TEST Lào Cai iGate (người dùng chốt: chỉ bản test): 17 pipeline `*_igate_lao_cai` dời planner
vào `attach/dinh_kem_khong_tach/`, `dinh_kem_tach/` bọc `_shared/lao_cai_tach_giay_to.plan_with_split` (khuôn 1.115684);
cờ khai trong vòng `_IGATE_LAO_CAI` sinh mục "<key>-test" (cả 23 mục test), bản chính thức chưa khai cờ nên extension
không gửi `splitDocuments`, vẫn đính nguyên tệp; test `tests/unit/test_lao_cai_igate_test_tach_giay_to.py`: `24 failed,
7933 passed, 42 skipped, 13 errors`; chiều cùng ngày kéo BE thai_dev 6ed54b19 (550fdd12: thẻ danh sách thủ tục trợ lý gắn
loại quầy, 4 file) + trợ lý ead672ab5 (1.20.29: attach-core.js, sidebar.html): không đổi số; cùng chiều khai cờ
`supportsSplitDocuments` bên trợ lý cho 7 thủ tục lõi đã tách mà trợ lý còn thiếu (giám hộ ×2, 2 thủ tục Tuyên Quang, cấp đổi
GCN Bắc Ninh, giấy phép hành nghề chuyển tiếp ×2) và bật "Tách giấy tờ" cho 11 thủ tục Bộ VHTTDL (quảng cáo băng rôn, biểu
diễn nghệ thuật, thẻ hướng dẫn viên ×5, CCHN tu bổ di tích ×2, điểm trò chơi điện tử, xuất bản tài liệu không kinh doanh;
khuôn `dinh_kem_khong_tach/` + `dinh_kem_tach/` bọc `plan_tach_theo_trang`, cờ ở cả lõi và trợ lý), test
`tests/unit/test_vhttdl_tach_giay_to.py`: `24 failed, 8021 passed, 42 skipped, 13 errors`; cùng chiều thêm bảng thôn sáp
nhập Xã Quảng Trạch, Quảng Trị (`_TO_DAN_PHO_MOI`, Đề án 966/ĐA-UBND + Tờ trình 1004/TTr-UBND: Đông Dương + Tô Xá →
Quảng Phương, Tú Loan 1–3 → Tú Loan, Đông Tiến → Hòa Bình; `_TIEN_TO_CUNG_LOAI` thêm "Thôn"): `24 failed, 8022 passed, 42
skipped, 13 errors`; tối cùng ngày bật "Tách giấy tờ" cho đăng ký tạm trú 1.004194 / thường trú 1.004222 (Bộ Công an, cờ ở
cả lõi và trợ lý; planner cũ — chọn MỘT nhóm trường hợp chỗ ở cho cả hồ sơ — dời vào `attach/dinh_kem_khong_tach/`,
`dinh_kem_tach/` bọc `plan_tach_theo_trang`; 5 thủ tục cư trú khác import `_clean_name` từ planner thường trú nay ở
`dinh_kem_khong_tach`), test `tests/unit/test_cu_tru_tach_giay_to.py`: `24 failed, 8039 passed, 42 skipped, 13 errors`; cùng tối khôi phục form cũ eForm Bộ
Tư pháp 1.004859 thay đổi, cải chính hộ tịch cho các xã còn nộp trên moj (vd Xuân Hương, Lâm Đồng;
`thay-doi-cai-chinh-ho-tich-eform` → pipeline cũ `thay_doi_ho_tich`, chỉ Auto Fill, không lên trợ lý; chạy trên cây làm việc
lúc đó): `24 failed, 8051 passed, 42 skipped, 13 errors`; cùng ngày kéo BE thai_dev b853c766 (002af308 thiet003: trợ lý
đi tiếp từ hồ sơ đã mở sẵn trên wizard tư pháp, `chat/page_resume.py`; 7 file, test handfree 39 pass): không đổi số;
cùng ngày bật "Tách giấy tờ" cho 12 thủ tục đất đai Bắc Ninh (10 pipeline: đính chính sai sót 1.115446, giao / thuê /
chuyển mục đích 1.115438, đăng ký lần đầu 1.115443, thu hồi GCN cấp sai 1.115447, biến động chuyển nhượng 1.013831, biến
động 1.115468 + thỏa thuận 1.115470, xóa / đăng ký biện pháp bảo đảm 1.011443 / 1.011441, tách hợp thửa 1.115458, đính chính
GCN đã cấp 1.115436 + 1.115476; cờ ở cả lõi và trợ lý): planner cũ dời vào `attach/dinh_kem_khong_tach/`, `dinh_kem_tach/`
bọc `plan_tach_theo_trang` (không dùng `phan_trang` riêng của Bắc Ninh); biến động 1.115468 / 1.115470 bộ điều phối giữ
tham số `ma`; test `tests/unit/test_bac_ninh_tach_giay_to.py`: `24 failed, 8134 passed, 42 skipped, 13 errors`; cùng ngày
thêm 2 link ke_khai Quảng Trị (1.013962 `giao-dat-o-khong-dau-gia-quang-tri` cấp xã; 1.012791
`thu-hoi-gcn-da-cap-khong-dung-quy-dinh-quang-tri` cấp tỉnh, khai `agencySoToggle` — test đối chiếu hai bên nay chỉ so link
có thủ tục trợ lý cùng key, link chưa làm pipeline được có lựa chọn trước): không đổi số; cùng ngày bật "Tách giấy tờ" cho
2 thủ tục Bộ GD&ĐT (cấp bản sao văn bằng từ sổ gốc 3.000465, miễn giảm học phí GDNN / ĐH tư thục 1.014335; cờ ở cả lõi và
trợ lý; cùng khuôn `dinh_kem_khong_tach/` + `dinh_kem_tach/` bọc `plan_tach_theo_trang`; sửa uploadHint học phí "gộp 1 PDF"
cũ thành mỗi giấy một tệp; test trợ lý `test_attachment_preferences.py` đổi ví dụ thủ tục chưa tách sang
`cap-lai-gcn-do-bi-mat-quang-ninh`), test `tests/unit/test_gd_dt_tach_giay_to.py`: `24 failed, 8152 passed, 42 skipped, 13
errors`; cùng ngày thêm pipeline 1.013962 giao đất ở không đấu giá Quảng Trị (`giao_dat_o_khong_dau_gia_quang_tri`, cấp xã;
trích yếu ghép từ thửa ĐƯỢC GIAO + diện tích + loại đất + thời hạn + quyết định căn cứ, ngày năm 2 số "25/6/21" → năm đủ;
bảng đính kèm MỘT dòng "Đơn theo Mẫu số 01" + "Thêm giấy tờ" cho quyết định / trích lục / chỉnh lý / bản vẽ cắm mốc; kèm
trợ lý, tên đầy đủ cho tài khoản Quảng Trị; mã thêm vào `app/dashboard/categories.py` nhóm đất đai; chạy trên cây làm việc
lúc đó): `24 failed, 8169 passed, 42 skipped, 13 errors`; cùng ngày bật "Tách giấy tờ" cho 4 thủ tục đất đai Lâm Đồng
(diện tích tăng thêm 1.116356, đăng ký lần đầu 1.116360, chuyển mục đích / hình thức / gia hạn 1.116365, đính chính sai sót
1.116358; cờ ở lõi, trợ lý chỉ 2 thủ tục đã lên trợ lý): cùng khuôn `dinh_kem_khong_tach/` + `dinh_kem_tach/` bọc
`plan_tach_theo_trang`; diện tích tăng thêm bật tách thì tệp quét gộp mảnh đo đạc + bản mô tả ranh giới vào đủ dòng 3 và
4 (uploadHint hai bên nhắc cài đặt); test `test_dang_ky_dat_dai_lan_dau_lam_dong_attachment_plan.py` so registry với bộ điều
phối; test `tests/unit/test_lam_dong_tach_giay_to.py`: `24 failed, 8202 passed, 42 skipped, 13 errors`; cùng ngày, theo yêu
cầu người dùng, mục "Giấy tờ soạn tại quầy" của trợ lý theo tỉnh tài khoản (`authorization_letter/card.py::counter_tool_items`):
tài khoản Bắc Ninh thấy "Uỷ quyền làm thủ tục hành chính" (giấy ủy quyền cũ đổi tên) + "Uỷ quyền lĩnh lương" (văn bản ủy quyền
Mẫu 13-HSB, `authorization_letter/linh_luong.py`, endpoint `/render-linh-luong`; tab `uy-quyen-linh-luong.html` dùng chung
`authorization-letter.js` theo `data-mau`), tỉnh khác giữ "Tạo giấy ủy quyền"; test ở
`tests/handfree/unit/test_giay_uy_quyen.py` (38 pass) nên cây unit/integration không đổi số; tối cùng ngày kéo BE
thai_dev 81556ad6 (e5135882 ke-khai-links gắn lĩnh vực quầy `category`; f1775756 thiet003 trợ lý đánh giá hồ sơ trên Cổng
DVC quốc gia cho tài khoản Bắc Ninh, `chat/dvc_rating.py`; 13 file): `24 failed, 8205 passed, 42 skipped, 13 errors`; cùng tối thêm pipeline 1.012791 thu hồi
GCN đã cấp không đúng quy định Quảng Trị cấp tỉnh (`thu_hoi_gcn_da_cap_khong_dung_quy_dinh_quang_tri`, bảng đính kèm 2 dòng
NGƯỢC bản 1.012818: Giấy chứng nhận → dòng 1, Văn bản kiến nghị + mảnh trích đo + biên bản ranh giới → dòng 2; địa chỉ thửa
theo địa danh mới của văn bản kiến nghị; kèm trợ lý, thêm vào `_DAT_DAI_QUANG_TRI` nên có lựa chọn "Phường/ Xã | Văn phòng đất
đai" — 12 thủ tục): `24 failed, 8227 passed, 42 skipped, 13 errors`; cùng tối thêm link + pipeline 1.012784 tách thửa
hoặc hợp thửa đất Khánh Hòa (`tach_thua_hop_thua_dat_khanh_hoa`, link khai `selectSo` (DVCQG tích "Sở") + thẻ chi nhánh VPĐK
theo xã, trợ lý `agencySoFirst`; nội dung yêu cầu = nguyên văn Đơn Mẫu 21 mục 2, ô diện tích thửa gốc Đơn để trống thì lấy
theo Giấy chứng nhận, + mục 3 / 5; bảng đính kèm 4 dòng thứ tự khác số in trong tên: Bản vẽ → dòng 1, Đơn → dòng 2 (kèm
CCCD / ủy quyền, không có "Thêm giấy tờ"), văn bản cơ quan có thẩm quyền → dòng 3, Giấy chứng nhận → dòng 4; kèm trợ lý):
`24 failed, 8251 passed, 42 skipped, 13 errors`; tối cùng ngày kéo BE thai_dev 4a8941c6 (7a2fd59b + 98d00a0b thiet003: lối
vào đánh giá hồ sơ Cổng DVC chuyển sang màn danh sách thủ tục; 4 file, test handfree 50 pass): không đổi số; cùng tối
chuyển bảng thôn / tổ dân phố sáp nhập ra dữ liệu giống bảng phường/xã (`_shared/data/thon_<tinh>.json`, mỗi dòng một thôn
`tinh, xa, loai, thon_cu, thon_moi, ghi_chu`; KHÔNG đặt tên `remap_*.json`; dòng sai vào `_THON_DATA_PROBLEMS`, test kiểm
rỗng + xã có trong danh mục; thêm loại Khu phố / Xóm / Làng / Ấp / Khóm / Buôn): `24 failed, 8254 passed, 42 skipped, 13
errors`; cùng tối bật "Tách giấy tờ" cho 6 thủ tục đất đai Lai Châu (đính chính sai sót `dinh_chinh_sai_sot`, người ở nước
ngoài `dang_ky_dat_dai_tai_san`, toàn bộ diện tích, chuyển mục đích miền núi, giao đất / cho thuê đất, cấp lại GCN do bị mất)
và 6 thủ tục đất đai Ninh Bình (giao / thuê / chuyển mục đích, đính chính GCN Mẫu 18 + Mẫu 11/ĐK, đăng ký lần đầu, cấp đổi
GCN, biến động; cờ ở cả lõi và trợ lý): planner cũ dời vào `attach/dinh_kem_khong_tach/` (7 pipeline khác import
`_data_url_size` / `_other_item`… từ planner chuyển mục đích / giao đất Lai Châu nay trỏ `dinh_kem_khong_tach`),
`dinh_kem_tach/` bọc `plan_tach_theo_trang`; cấp lại GCN Lai Châu đổi `replaceFiles` (bản nén tệp quá 6 MB) của tệp không
cắt về chỉ số tệp gốc; test `tests/unit/test_lai_chau_ninh_binh_tach_giay_to.py`: `24 failed, 8353 passed, 42 skipped, 13
errors` (đúng 24 đỏ cũ); cùng tối nạp thôn / TDP sau sắp xếp 01/7/2026 của 64 xã, phường Quảng Trị vào
`_shared/data/thon_quang_tri.json` (nguồn: nghị quyết HĐND xã trên Công báo tỉnh / cổng xã, tin công bố nghị quyết, phụ lục
QĐ 3836/QĐ-UBND; xã chỉ có đề án / dự thảo thì chưa nạp; `ghi_chu` dòng đầu mỗi xã ghi nguồn + thôn cũ không khai), `loai`
thành loại của TỪNG thôn mới; tên số hoặc một tiếng chỉ đổi khi có tiền tố, tên trùng tên xã (hiện hành / cũ) hay đứng sau
"xã / đường / kiệt…" không đổi, "Thôn 8 Xuân Trạch" không đổi, thôn cũ trùng tên một thôn mới khác bị bỏ: `24 failed, 8353
passed, 42 skipped, 13 errors` (chạy chung cây làm việc với thay đổi Lai Châu / Ninh Bình ở trên; đúng 24 đỏ cũ); cùng tối
bật "Tách giấy tờ" cho mọi thủ tục đất đai còn lại trừ Lào Cai — 14 Quảng Ninh, 11 Đà Nẵng, 5 Quảng Ngãi, 3 key Tuyên Quang
(31 pipeline; cờ ở lõi, trợ lý chỉ thủ tục đã lên trợ lý): cùng khuôn `dinh_kem_khong_tach/` + `dinh_kem_tach/` bọc
`plan_tach_theo_trang`; `pdf_utils.trim_files_for_classify` giữ nguyên tệp có chữ nạp sẵn (giấy đã cắt) để planner chỉ OCR
2 trang đầu không OCR lại; Tuyên Quang bỏ bản chưa ký số trên tệp gốc trước khi chia trang; test
`tests/unit/test_dat_dai_bon_tinh_tach_giay_to.py`: `24 failed, 8605 passed, 42 skipped, 13 errors` (đúng 24 đỏ cũ). Còn
chưa tách: 47 thủ tục Lào Cai (18 iGate chính thức + 29 eForm / DVCQG). Ngày 2026-12-04 kéo BE thai_dev 9fe0e2f4
(f8bc9e86 thiet003: chấm ô cán bộ sửa sau khi trợ lý điền, `app/fill_accuracy/` + `scripts/fill_accuracy_backfill.py`, 6
file mới): `24 failed, 8609 passed, 42 skipped, 13 errors`; cùng ngày đối chiếu `thon_quang_tri.json` với tệp người dùng gửi
"Thôn, TDP Quảng Trị trước và sau sáp nhập.xlsx" (1.996 thôn cũ theo Phụ lục 2 PA 2856/PA-UBND): nạp thêm Hoàn Lão (NQ 14 đã
ký, khớp dự thảo) và Tân Gianh (NQ 14 đã ký), bỏ 6 thôn cũ PA ghi bị chia, bỏ tên số trần khi xã còn "<số> <địa danh>" cùng số,
xã chỉ có dự thảo dùng QĐ 3836 làm nguồn chính; code: tên số khớp CHÍNH NÓ (thôn mới "4") giữ nguyên tiền tố ("TDP 4" cũ không
thành "Thôn 4"): `24 failed, 8609 passed, 42 skipped, 13 errors`; cùng ngày nạp thôn / TDP sau sắp xếp 2026 của Bắc Ninh (64/99
xã), Lào Cai (85/99) và Khánh Hòa (24/64) vào `thon_bac_ninh.json` / `thon_lao_cai.json` / `thon_khanh_hoa.json` (cổng xã: NQ
HĐND, thông báo tên thôn sau sắp xếp; Lào Cai thêm Phương án 01/PA-UBND tỉnh, chỉ nạp nhóm có tên mới khớp QĐ 3453/QĐ-UBND,
bỏ cả xã khi >= 30% nhóm PA đổi tên; xã chỉ có dự thảo thì chưa nạp; công cụ dựng ở scratchpad `build_thon_tinh.py`, không
thuộc repo): `24 failed, 8614 passed, 42 skipped, 13 errors` (cây làm việc lúc đó có thay đổi của phiên khác; đúng 24 đỏ cũ);
cùng ngày nạp thêm Lâm Đồng (`thon_lam_dong.json`, 40/124 xã; QĐ 4362/QĐ-UBND chỉ có tên mới, dùng để xác nhận đề án / tờ
trình khi có tên chữ khớp; Bình Thuận cũ gần như trống vì cổng xã không cho tải tệp đính kèm); tờ trình / đề án / dự thảo có
chữ "nghị quyết" không còn được tính là nguồn đã thông qua (Bắc Ninh bớt Tân Chi); bộ nạp thôn coi thôn mới "01" trùng thôn cũ
"1" (Đức Trọng đánh số 01–17): `24 failed, 8617 passed, 42 skipped, 13 errors` (đúng 24 đỏ cũ); ngày 2026-12-09 nội
dung yêu cầu 1.013314 Khánh Hòa (`xac_nhan_dieu_kien_dien_tich_nha_o_dang_ky_thuong_tru_khanh_hoa`, req_c419860c2022) luôn
lấy mục II.1 "Địa chỉ chỗ ở hợp pháp: …", bỏ mục III: `24 failed, 9482 passed, 42 skipped, 14 errors` (cây làm việc đã có
code các phiên khác; lỗi collect thứ 14 là `tests/unit/test_ten_co_dinh_dinh_kem_byt.py` từ commit 3ed2aa6a8 — `split
("app/pipelines/")` hỏng vì đường dẫn `\` trên Windows, không liên quan code mới); cùng ngày thêm link ke_khai 1.011441
Lào Cai (`dang-ky-bien-phap-bao-dam-lao-cai`, cấp Sở, chi nhánh VPĐKĐĐ theo xã như 1.011443) và pipeline cổng iGate mới
(`dang_ky_bien_phap_bao_dam_igate_lao_cai`, key `dang-ky-bien-phap-bao-dam-igate-lao-cai` + `-test`; bọc mapper cổng cũ đổi
sang ô `data[...]`, bảng đính kèm 20 dòng dùng lại bản Khánh Hòa + `untickUnplannedRows` vì cổng tick sẵn; tách giấy tờ qua
`lao_cai_tach_giay_to`; chỉ Auto Fill, Lào Cai chưa lên trợ lý): `24 failed, 9497 passed, 42 skipped, 14 errors`; cùng ngày thêm link ke_khai 1.011442 Lào Cai
(`dang-ky-thay-doi-bien-phap-bao-dam-lao-cai`) và pipeline cổng iGate mới 1.011442 / 1.011443
(`dang_ky_thay_doi_bien_phap_bao_dam_igate_lao_cai`: bảng 12 dòng riêng thứ tự Lào Cai, phân loại dùng lại bản Quảng Trị;
`xoa_dang_ky_bien_phap_bao_dam_igate_lao_cai`: bọc mapper cổng mới 1.115650, bảng 13 dòng giống iGate Khánh Hòa); cả ba
thủ tục biện pháp bảo đảm cổng mới hỗ trợ "Lấy người nộp theo tờ khai" (`options.submitterMode`): `24 failed, 9534
passed, 42 skipped, 14 errors`; cùng ngày ghi cài đặt "Tách giấy tờ" lúc đính vào trace attach (`traces.split_documents`
= options.splitDocuments planner nhận, cả Auto Fill lẫn trợ lý; không phải bool thì không ghi) cho dòng "Tách đính kèm
file" ở tab Mô phỏng đính kèm của web Quản lý nội bộ (`hcc-vault/viewer`, clone repo `dev-f19/hcc-vault` vào đây cùng
ngày): `24 failed, 9538 passed, 42 skipped, 14 errors`; cùng ngày tắt đính kèm cho tài khoản phường Nha Trang, Khánh Hòa ở 1.012783 / 1.013831 (`ATTACH_OFF_BY_WARD` trong `app/procedures/registry.py`: Auto Fill nhận `hasAttachmentStep` False + API đính kèm từ chối, trợ lý không tự đính, tới bước Thành phần hồ sơ nhắc cán bộ tự đính): `24 failed, 9541 passed, 42 skipped, 14 errors`; cùng ngày thêm sửa tự do ô bất kỳ bằng lời / gõ sau khi điền cho 5 thủ tục tư pháp trang mới (khai sinh, trích lục, khai tử, cải chính, XNTTHN: `FREE_EDIT` + `VOCABULARY` trong `handfree/field_review.py`, router `route_edit` → `field_review_edit`, dùng agent điều phối + chuyên môn bản 2; vòng "Bổ sung" vẫn bản 1; extension trợ lý cờ `supportsFieldFreeEdit`, bộ đọc SurveyJS nhận `noAutoFocus`; test ở `tests/handfree/unit/test_field_review_tu_phap_moi.py` nên cây unit/integration không đổi số): `24 failed, 9541 passed, 42 skipped, 14 errors`; cùng ngày sửa lượt sửa tự do nhầm "sửa số giấy tờ tùy thân" sang ô Số điện thoại (tên ô có chữ "giấy tờ" không còn bị coi là lệnh điều chỉnh giấy tờ; đang hỏi ô trống mà nói sửa / nêu tên ô khác thì chuyển sang lượt sửa): không đổi số; đẩy BE thai_dev 6414bca8f + trợ lý 1.21.6 thai_dev 461eb0d5; ngày 2026-12-10 kéo BE thai_dev
716b33d66 (= main 579011ecd: kiosk chỉ chào, khai sinh liên thông quê quán, area_remap, submit quota, 2 script bù lần nộp;
19 file) + trợ lý 1.21.7 thai_dev 4cff6789 (kiosk tự phục vụ, package-extension.sh): `24 failed, 9549 passed, 42 skipped, 14
errors`; cùng ngày sửa tự do: ô cổng khoá (SurveyJS `isReadOnly`, extension gửi kèm catalog cờ `locked`) → trợ lý báo
`FR_EDIT_LOCKED` không sửa, không sửa ô khác thay; ngày nói liền / đọc từng chữ số (`validator.spoken_dates`, mơ hồ thì hỏi
`FR2_DATE_WHICH`) — test ở `tests/handfree/unit` nên không đổi số; tối cùng ngày kéo BE main 9232768af (thiet003: thanh tra
hưu trí không làm rơi thôn, trợ cấp xã hội ưu tiên xã quầy; 7 file) + trợ lý main 693176d2 (1.21.11): `24 failed, 9553
passed, 42 skipped, 14 errors`; cùng ngày thêm 2 link ke_khai Bộ VHTTDL (1.009386 thay đổi giấy phép bản tin, 1.001782 đăng
cai giải thể thao cấp tỉnh) và pipeline 1.009386 (`chap_thuan_thay_doi_noi_dung_giay_phep_xuat_ban_ban_tin`, cổng liz Bộ
VHTTDL: Ghi chú = câu đề nghị + số / ngày giấy phép, người nộp = người chịu trách nhiệm mục 5, khối ủy quyền = tổ chức, biên
lai đủ 5 ô; bảng đính kèm 3 dòng, có tách giấy tờ — dòng 3 mỗi giấy mang tên giấy; kèm trợ lý toàn quốc): `24 failed, 9576
passed, 42 skipped, 14 errors`; cùng ngày nén tệp trên 6 MB cho 1.013855 ATTP Bộ Y tế (`an_toan_thuc_pham/attach/planner.py`
bọc `nen_tep_qua_6mb` của Lào Cai, bản nén ở `replaceFiles`; req_244e39ad1141: giấy khám sức khỏe scan 53 MB cổng iGate Bộ Y
tế không nhận ở dòng d)): `24 failed, 9577 passed, 42 skipped, 14 errors`; cùng ngày thêm pipeline 1.001782 đăng cai giải thể
thao cấp tỉnh (`dang_cai_to_chuc_giai_thi_dau_vo_dich_tung_mon_the_thao_cap_tinh`, cùng trang liz với 1.009386: Ghi chú = đơn vị
+ tên giải + thời gian + hồ sơ gồm, người nộp = người đại diện, ủy quyền = đơn vị đăng cai, bảng phí "Số lượng" = 1; bảng đính
kèm 3 dòng Điều lệ / Đơn / Chương trình — Đơn ở dòng 2, một tệp gộp cả 3 giấy tắt tách thì đính chung cả 3 dòng, tiêu đề IN HOA
dò trên toàn bộ chữ OCR vì LLM chỉ đọc 14.000 ký tự đầu; kèm trợ lý toàn quốc; cả hai thủ tục DVCQG tích "Sở" — `selectSo` /
`agencySoFirst`; chạy trên cây làm việc lúc đó): `24 failed, 9601 passed, 42 skipped, 14 errors`; cùng ngày sửa tự do nhận
cả lời "bổ sung / điền / thêm / nhập / ghi" + tên ô hoặc giá trị có số (`field_review._fill_words`; "bổ sung các thông tin còn
thiếu" vẫn mở vòng hỏi; test ở `tests/handfree/unit`): không đổi số; cùng ngày thêm khối "Thông tin trong trường hợp
được ủy quyền" cho 1.115443 đăng ký đất đai lần đầu Bắc Ninh (`dang_ky_dat_dai_lan_dau_bac_ninh`: lượt
`purpose="authorized_person"` = chủ hồ sơ đứng Đơn Mẫu 15 / bên A Giấy ủy quyền, dùng chung `enrich_authorized` /
`authorized_subject` của 1.115460; trợ lý `bacNinhAuthorizedPerson`, Auto Fill nút "Điền thông tin người ủy quyền"
trong `popup.js`): `24 failed, 9605 passed, 42 skipped, 14 errors`; cùng ngày đổi mã 3 thủ tục đất đai Khánh Hòa theo QĐ
4365/QĐ-UBND ngày 07/12/2026 (Phụ lục III cấp xã): 1.013978 → 1.117048, 1.012796 → 1.117050 (gộp thu hồi GCN cấp sai),
1.013949 → 1.117042, kèm link DVCQG mới (chỉ entry Khánh Hòa, bản tỉnh khác giữ mã cũ); 1.117042 / 1.117050 thêm
`codeOnPage` vì tên / mã mới không còn khớp `textIncludes` cũ; trợ lý gõ mã cũ không còn ra bản Khánh Hòa: `24 failed,
9608 passed, 42 skipped, 14 errors` (đúng 24 đỏ cũ); cùng ngày sửa nhận diện trên iGate Khánh Hòa (trang in "Quy trình:
1.117042.01"): `content.js` quét cả mã có đuôi ".01" (đuôi từ 3 chữ số như "1.013949.000.00.00.H18" vẫn bỏ), 1.117048 thêm
`codeOnPage`, `textIncludes` 1.117042 đổi sang hai cụm chung tên cũ / tên mới; 1.117050 chưa sửa: không đổi số; cùng ngày cấu
hình Xã Tân Mỹ (Quảng Trị) chỉ điền theo tờ khai cho 25 thủ tục cấp xã văn hóa - xã hội cũ (`TO_KHAI_ONLY_BY_WARD` +
`with_account_to_khai_only` trong `app/procedures/registry.py`, cờ `chiTheoToKhai` → runner chung compact_agent nối quy
tắc cuối prompt, tắt đợt 2; gọi ở router Auto Fill + pipeline_runner trợ lý): `24 failed, 9612 passed, 42 skipped, 14
errors`; tối cùng ngày kéo BE main 7af3289fd (15 commit thiet003 / auto-fix: OCR nền nhường phân loại, kiosk,
giám hộ đổi vai, đất đai Ninh Bình / Đà Nẵng, HKD thay đổi; 44 file) rồi đẩy thai_dev c87e3f6b1: `24 failed, 9640 passed, 42
skipped, 14 errors`; ngày 2026-12-11 thêm bảng bệnh viện Hải Phòng (gồm Hải Dương cũ), Lào Cai (gồm Yên Bái cũ), Quảng
Ninh (`_shared/data_bv/bv_hai_phong.json` / `bv_lao_cai.json` / `bv_quang_ninh.json`, 144 / 91 / 92 dòng): `24 failed, 9644
passed, 42 skipped, 14 errors`; cùng ngày thêm link 2.002308 mai táng phí thanh niên xung phong thời kỳ chống Pháp (cấp xã) và
link + pipeline 1.002396 cấp GCN đủ điều kiện kinh doanh hoạt động thể thao
(`cap_giay_chung_nhan_du_dieu_kien_kinh_doanh_hoat_dong_the_thao`, trang liz Bộ VHTTDL, `selectSo`; người được giải quyết =
doanh nghiệp; khối Tóm tắt / Đề nghị nhãn đoán vì HTML mapping bị Google Dịch — `fill-liz.js` thêm `labelHas` / `labelNot` /
`occurrence`; bảng đính kèm 3 dòng GCN ĐKDN / Đơn Mẫu 02 / Bản tóm tắt Mẫu 3; kèm trợ lý toàn quốc; chạy trên cây làm việc
lúc đó): `24 failed, 9669 passed, 42 skipped, 14 errors`; cùng ngày dân tộc Bru - Vân Kiều chọn được mọi cách viết, kể cả
giấy chỉ ghi "Bru" (`ethnic_normalize.is_bru_van_kieu`; eForm hộ tịch / trích lục trước đây rơi vào "Khác" vì nhãn "Bru - Vân
Kiều" không trùng khóa "bru-van kieu"; cả hai extension: bộ khớp option SurveyJS / ng-select / mat-select / eForm cũ / Choices /
Form.io coi "Bru", "Bru Vân Kiều", "Bru-Vân Kiều", "Vân Kiều" là một, ô có gõ lọc thì gõ "Bru"; không gộp nhóm địa phương
"Bru Vân Kiều (Bru)"): `25 failed, 9688 passed, 42 skipped, 14 errors` — đỏ thứ 25
`test_attach_audit_clean.py::test_moi_loai_giay_da_hoc_khong_bo_tep_va_ten_dat_luat[Bộ Nội vụ]` chập chờn khi chạy cả cây,
chạy riêng 26/26 pass; thực chất vẫn 24 đỏ; cùng ngày thêm pipeline 2.002308 mai táng phí thanh niên xung phong thời
kỳ chống Pháp (`giai_quyet_che_do_mai_tang_thanh_nien_xung_phong_thoi_ky_chong_phap`, cổng Bộ Nội vụ cấp xã, Form.io như
2.002307: eForm ô TNXP riêng, người nhận trợ cấp dùng lại key khối Người nộp occurrence 1, tỉnh BHYT = `data[province]`
occurrence 1, chỉ Mẫu 03; bảng đính kèm 4 dòng hai trường hợp: Mẫu 03 → dòng 1 + 4 bỏ tích 2, 3; Mẫu 04 → dòng 2, 3, 4 bỏ
tích 1; tắt tách thì tệp gộp đính nguyên vào mọi dòng của giấy nó chứa; giấy tiếp nhận hồ sơ không đính, chỉ có giấy đó
thì `nothingToAttach`; kèm trợ lý toàn quốc): `24 failed, 9690 passed, 42 skipped, 14 errors` (đúng 24 đỏ cũ; đỏ
`test_attach_audit_clean[Bộ Nội vụ]` ở lượt chạy trước là code 2.002308 đang làm dở — thủ tục mới vào `CLEAN` mà tệp chỉ
có giấy tiếp nhận chưa khai `nothingToAttach` — đã sửa, không phải chập chờn); cùng ngày kéo BE main d30d7f274 (5 commit
thiet003 / auto-fix: đi tiếp hồ sơ mở sẵn iGate Quảng Trị, chứng thực bản sao / giao dịch, trích lục giấy ủy quyền chung,
khai sinh dân tộc Hán → "Hoa"; 12 file) rồi đẩy BE thai_dev 177dd589a + Auto Fill 1.31.9 + trợ lý 1.21.16: `24 failed, 9702
passed, 42 skipped, 14 errors` (đúng 24 đỏ cũ); cùng ngày tắt tự đính kèm trên TRỢ LÝ cho MỌI thủ tục của tài khoản phường
Nghĩa Lộ, Quảng Ngãi (`ASSISTANT_ATTACH_OFF_WARDS` + `assistant_attach_off_for_account` trong `app/procedures/registry.py`,
`procedure_registry.attach_off` đọc hàm này; Auto Fill giữ nguyên; luồng trang một trang `tu_phap_moi.py` điền xong kết luận
luôn + câu `TPM_ATTACH_OFF_NOTE`, ẩn nút đính kèm; chốt `attach_off` ở `_resolve_docs_target` dời xuống sau các nhánh trang
chung form + bảng đính kèm): `24 failed, 9705 passed, 42 skipped, 14 errors` (đúng 24 đỏ cũ); cùng ngày thêm link ke_khai
2.002039 nhập quốc tịch Việt Nam ở trong nước (cấp Sở, `selectSo`) và pipeline chỉ đính kèm
(`nhap_quoc_tich_viet_nam_o_trong_nuoc`, cổng Bộ Tư pháp `maThuTuc=`, khuôn 2.000528: dòng 1 Đơn / dòng 6 Bản khai lý lịch là
nút "Khai tờ khai" nên bản giấy thêm thành phần mới, giấy tờ dòng 2–5, 7–9 theo `live_rows`; có tách giấy tờ; chỉ Auto Fill,
chưa lên trợ lý; mã vào nhóm `tu-phap` của `categories.py`): `24 failed, 9713 passed, 42 skipped, 14 errors` (đúng 24 đỏ cũ); cùng ngày trợ lý chọn sẵn cách nhận kết quả TRỰC TUYẾN
cho tài khoản phường Hạp Lĩnh, Bắc Ninh ở mọi thủ tục có cách đó, thẻ vẫn cho đổi (`ASSISTANT_RESULT_ONLINE_WARDS` +
`assistant_result_online_for_account` trong `app/procedures/registry.py`, `procedure_registry.result_online_default` /
`is_online_result_label`; tư pháp + Bộ Y tế `guided.preferred_result_method`, trang một trang DVCQG gạt khi đính xong
`tpm._online_autopick`, iGate các bộ + liên thông `lien_thong.online_auto_pick` gạt từng ô, công dân tự bấm thì thôi; cổng
tỉnh Bắc Ninh dạng tab không có cách trực tuyến nên giữ nguyên; Auto Fill không chạm bước này): `24 failed, 9717 passed,
42 skipped, 14 errors` (đúng 24 đỏ cũ); cùng ngày kéo BE main 71199ebc1 (4 commit thiet003 / auto-fix: liên thông khai sinh
số định danh cha/mẹ theo tờ khai, OCR LB quá trần chờ, khai tử nơi cư trú cuối theo tờ khai, nén trang scan lúc chụp; 13 file)
+ bản Mông `TPM_ATTACH_OFF_NOTE` rồi đẩy BE thai_dev 3d812e389: `24 failed, 9723 passed, 42 skipped, 14 errors` (đúng 24 đỏ cũ);
cùng ngày "Bệnh viện Đa khoa tỉnh Khánh Hòa" nay là "Bệnh viện Đa khoa Khánh Hòa" (dòng bảng `bv_*.json` khai
`ten_hien_hanh`: giấy ghi tên cũ vẫn tra được xã, chi tiết nơi sinh điền tên hiện hành qua `hospital_area` / `hospital_name`;
`full_hospital_name` không còn đổi tên mới về tên cũ): `24 failed, 9724 passed, 42 skipped, 14 errors` (đúng 24 đỏ cũ);
cùng ngày bật sửa tự do ô bằng lời / gõ cho 9 thủ tục tư pháp eForm cũ (khai sinh nước ngoài / đăng ký lại / đã có hồ sơ,
kết hôn / kết hôn nước ngoài / đăng ký lại kết hôn, khai tử đăng ký lại / nước ngoài / lưu động: `FREE_EDIT` + `VOCABULARY`;
chỉ khi còn ở Kê khai, chưa Xem trước; extension trợ lý cờ riêng `supportsFieldFreeEditEform`, `content/field-review.js`
nhận `noAutoFocus`; test ở `tests/handfree/unit` nên không đổi số): `24 failed, 9724 passed, 42 skipped, 14 errors`; cùng
ngày trợ lý chọn ô dân tộc: người dân nói / gõ "Vân Kiều", "Văn Kiều", "Bru" → dòng tên chính "Bru Vân Kiều" / "Bru-Vân
Kiều", không chọn nhóm địa phương "(Vân Kiều)" / "(Bru)" kể cả khi LLM đánh số nhầm (`field_review/agent.py::
bru_van_kieu_option`, dùng ở `_match_option` / `_pick_option` bản 1, `v2._match_option`, `v2/validator.check`;
req_3740dbc42b8e — BE + Auto Fill đã nhận "Văn Kiều" từ trước, thêm test hồi quy `test_ket_hon_lai_dot_hai.py`):
`24 failed, 9725 passed, 42 skipped, 14 errors` (đúng 24 đỏ cũ); tối cùng ngày kéo BE main 3d82d3b9c (thiet003: cấp bản
sao sổ gốc tệp dư lấp dòng trống, `idleTimeoutMinutes` 40 phút qua voice/config) + trợ lý main 81dfc285 rồi đẩy BE thai_dev
2881df97f + trợ lý 1.21.17 thai_dev 2d7ce333 (commit 2 cha thai_dev + main): `24 failed, 9728 passed, 42 skipped, 14
errors` (đúng 24 đỏ cũ); cùng ngày thêm 3 link ke_khai (2.001583 thành lập công ty TNHH một thành
viên cổng ĐKKD `enterpriseFlow` LLC1, 1.115148 Bắc Ninh, 1.116659 `selectSo`) và pipeline 1.116659 cấp lại giấy phép khai thác
khoáng sản (`cap_lai_giay_phep_khai_thac_khoang_san`, cổng Bộ Công Thương moit hai form Form.io — occurrence 0 tài khoản / 1 tờ
khai Mẫu 03, khối tài khoản chỉ điền khi CCCD khớp `formContext`, Phần IV số + đơn vị tách ô; bảng đính kèm 4 dòng Văn bản đề
nghị / Bản đồ / Báo cáo kết quả khai thác / Báo cáo ĐTM (quyết định phê duyệt ĐTM vào dòng 4), có tách giấy tờ; kèm trợ lý
toàn quốc Sở Công Thương, mã vào nhóm `cong-thuong`): `24 failed, 9758 passed, 42 skipped, 14 errors` (đúng 24 đỏ cũ); cùng ngày thêm pipeline
1.115148 Bắc Ninh (`tinh_tien_su_dung_dat_nd_50_2026_bac_ninh`, mode "attach" khuôn 1.014589: Văn bản đề nghị → thành phần
TP-G12.00011111 Bản chính, giấy khác → "File đính kèm khác", có tách giấy tờ; khối ủy quyền doiTuongKhac* = người đề nghị
mục I, dùng chung `enrich_authorized` 1.115460, nút Auto Fill thêm key vào `BAC_NINH_AUTHORIZED_PERSON_CONFIG` của
`popup.js`; kèm trợ lý chỉ Bắc Ninh): `24 failed, 9775 passed, 42 skipped, 14 errors` (đúng 24 đỏ cũ). Ngày 2026-12-13 kéo BE thai_dev a3fbc03cb (thiet003: chứng thực chữ ký STT1 nhận văn bản cần ký, handfree đính xong bấm Thêm giấy tờ; 6 file), bật sửa tự do ô bằng lời cho 21 thủ tục Bộ Y tế cổng Form.io (`FREE_EDIT` + `VOCABULARY`, luồng bxd chỉ khi trang ở bước 1 Thông tin hồ sơ; extension trợ lý cờ `supportsFieldFreeEditFormio`, bộ đọc `content/bxd/field-review-formio.js` nhận noAutoFocus + ô khoá `locked`) và thêm pipeline 2.001583 thành lập công ty TNHH một thành viên (`thanh_lap_cong_ty_tnhh_mot_thanh_vien`, cổng ĐKKD LLC1, trang riêng "Thông tin về chủ sở hữu" `OWN_PCtl`; đính kèm tệp gộp cả bộ lên 3 dòng Giấy đề nghị / Điều lệ / Khác, tệp lẻ trùng không đính — item `rowPlan`, Auto Fill `startAttachAllBusiness` tải theo từng dòng; có tách giấy tờ; chỉ Auto Fill vì trợ lý chưa hỗ trợ cổng ĐKKD): `24 failed, 9800 passed, 42 skipped, 14 errors` (đúng 24 đỏ cũ). Cùng ngày kéo BE main bc34963b1 (thiet003 bản chụp trang cổng `app/page_snapshots/`, 12 file; router.py ghép sạch) rồi đẩy BE thai_dev efd2e124e + Auto Fill 1.31.10 + trợ lý 26983070: `24 failed, 9800 passed, 42 skipped, 15 errors` (đúng 24 đỏ cũ; lỗi collect thứ 15 là `tests/unit/test_page_snapshots.py` thiếu `mongomock`). Ngày 2026-12-14 đưa 3 thủ tục thành lập công ty (TNHH một thành viên 2.001583, TNHH hai thành viên, cổ phần 2.002043; cổng ĐKKD qua mạng) lên trợ lý, toàn quốc: cùng luồng business_* với HkdOnline, entry khai `enterpriseFlow` (loại hình LLC1 / LLC2 / SC) + `requiresCapability: supportsEnterpriseFlow`; extension trợ lý thêm máy điền `content/procedures/enterprise-registration.js` (chép từ Auto Fill, adapter rẽ nhánh theo host `dangkyquamang.dkkd.gov.vn`); không vòng hỏi đáp từng khối, không điền lại sau khi xong (trang thành viên là danh sách); chưa thử trên cổng thật: `24 failed, 9807 passed, 42 skipped, 15 errors` (đúng 24 đỏ cũ). Ngày 2026-12-14 bật sửa tự do ô bằng lời cho 17 thủ tục Bộ Nội vụ cổng Form.io (`FREE_EDIT` + `VOCABULARY` trong `handfree/field_review.py`; extension không đổi — bộ đọc Form.io đã có host moha + cờ `supportsFieldFreeEditFormio`; test `BNV_EDIT_KEYS` ở `tests/handfree/unit/test_bxd.py`): không đổi số, `24 failed, 9800 passed, 42 skipped, 15 errors`; cùng ngày đối chiếu khu phố Phường Quảng Trị với NQ 14/NQ-HĐND (Công báo QT số 92 tr. 38–40): bảng thôn nhận ô tuỳ chọn `xa_cu` (khu phố đánh số trùng giữa Phường 1, 2, 3, An Đôn cũ chỉ đổi khi ô xã ghi phường cũ, `_TO_DAN_PHO_THEO_XA_CU`), thêm 10 dòng: `24 failed, 9808 passed, 42 skipped, 15 errors` (cây làm việc có code các phiên khác; đúng 24 đỏ cũ). Cùng ngày thêm bảng bệnh viện 8 tỉnh miền Bắc còn thiếu (`_shared/data_bv/bv_tuyen_quang.json` gồm Hà Giang cũ, `bv_cao_bang`, `bv_lang_son`, `bv_thai_nguyen` gồm Bắc Kạn cũ, `bv_lai_chau`, `bv_dien_bien`, `bv_son_la`, `bv_phu_tho` gồm Vĩnh Phúc + Hòa Bình cũ; 787 dòng; TTYT đổi tên khai `ten_hien_hanh` nên giấy ghi "TTYT huyện Phong Thổ" nay điền "Bệnh viện Đa khoa Phong Thổ"; Tam Dương / Tam Đường bỏ dấu trùng nhau, không có tỉnh thì ra Lai Châu): `24 failed, 9810 passed, 42 skipped, 15 errors` (đúng 24 đỏ cũ). Cùng ngày đưa 2.002039 nhập quốc tịch Việt Nam ở trong nước lên trợ lý, toàn quốc (`nhap-quoc-tich-viet-nam-o-trong-nuoc`, attach-only tư pháp khuôn 2.000942 + chọn Tỉnh gạt "Sở" Sở Tư pháp như 1.002153; requiredDocs chỉ để hướng dẫn, planner lõi tự xếp dòng): `24 failed, 9823 passed, 42 skipped, 15 errors` (cây làm việc có code các phiên khác; đúng 24 đỏ cũ). Cùng ngày đổi mã 4 thủ tục đất đai Khánh Hòa cấp tỉnh theo QĐ 4365/QĐ-UBND Phụ lục II (mã từ QĐ 3377/QĐ-UBND): cấp đổi 1.012783 → 1.117036, tách/hợp thửa 1.012784 → 1.117032, tiếp tục đất nông nghiệp 1.013947 → 1.117026, tài sản 1.013995 → 1.117021, link DVCQG riêng Khánh Hòa (cơ quan "Văn phòng Đăng ký đất đai Khánh Hòa"); `codeOnPage`; bỏ chọn lại Sở NN&MT / thẻ Sở NN&MT (tách thửa giữ bảng chi nhánh theo xã): `24 failed, 9822 passed, 42 skipped, 15 errors` (cây làm việc có code các phiên khác; đúng 24 đỏ cũ); cùng ngày đổi nốt đăng ký biến động 1.013831 → 1.117028 và đính chính GCN đã cấp 1.012790 → 1.117034 (textIncludes theo tên mới, không khớp trang 1.117050; Sở NN&MT chỉ còn ở 3 thủ tục biện pháp bảo đảm): `24 failed, 9824 passed, 42 skipped, 15 errors` (đúng 24 đỏ cũ). Cùng ngày đổi tên tự nhận diện (label ở ke_khai_links, Auto Fill, trợ lý) của 5 thủ tục Khánh Hòa đã đổi mã sang đúng tên trên trang DVCQG mới (1.117028 biến động, 1.117034 / 1.117050 đính chính, 1.117048 lần đầu, 1.117042 giao đất); tên cũ giữ ở `_IGATE_PORTAL_TITLES` để trợ lý vẫn nhận hồ sơ đang mở trên trang cũ: `24 failed, 9825 passed, 42 skipped, 15 errors` (đúng 24 đỏ cũ). Cùng ngày làm lại bảng bệnh viện Ninh Bình (`bv_ninh_binh.json` 11 → 144 dòng, đủ Nam Định + Hà Nam cũ; BVĐK Nam Định nay ở Phường Thiên Trường; sửa 3 dòng sai xã, bỏ "BVĐK Thành phố Phủ Lý") và Hưng Yên (`bv_hung_yen.json` 33 → 118 dòng; sửa 19 dòng sai xã theo QĐ chức năng nhiệm vụ 9/2025, vd BVĐK tỉnh Thái Bình → Phường Trần Hưng Đạo; bỏ "BVĐK Nam Đông Hưng"): `24 failed, 9826 passed, 42 skipped, 15 errors` (cây làm việc có code các phiên khác; đúng 24 đỏ cũ). Cùng ngày kéo BE main c318dbe9b (thiet003: nhật ký hồ sơ lọc theo thủ tục, page_snapshots mốc toast / submitted, giờ server cho gói bản chụp, khai sinh đăng ký lại lấy phường cũ; 11 file, `app/dossiers/repo.py` ghép git merge-file sạch với phần giữ nhịp `pace`) rồi đẩy BE thai_dev bd6396348 + Auto Fill 1.32.1 (giữ nhịp hàng chờ tách hồ sơ) + trợ lý 1.22.3 (thành lập công ty): `24 failed, 9830 passed, 42 skipped, 15 errors` (đúng 24 đỏ cũ). Cùng ngày trích lục 2.000635 (`trich_luc_dvc_moi`, req_00de588c4678): hồ sơ chỉ có TỜ KHAI ĐĂNG KÝ sự kiện (vd tờ khai đăng ký khai sinh, không phải tờ khai cấp bản sao) → loại trích lục theo tiêu đề tờ khai, cơ quan đăng ký = dòng "Kính gửi" (`mapper._registration_form_event` + quy tắc ở prompt phân vai / trích): `27 failed, 9851 passed, 42 skipped, 15 errors` — 3 đỏ thêm là `tests/unit/test_dang_ky_giam_sat_viec_giam_ho.py` của pipeline giám sát việc giám hộ đang làm dở ở phiên khác (chưa track), không liên quan; thực chất vẫn 24 đỏ cũ. Cùng ngày
khai sinh liên thông (`khai_sinh_lien_thong`, req_a146636c328d): tài khoản Phường Lâm Viên (Lâm Đồng) quê quán con LUÔN theo
quê quán cha, bỏ ngoại lệ "sinh ở Lâm Đồng → quê quán mẹ" (cờ server `lamVienQueQuanTheoCha` trong
`with_account_process_options`; cha không có quê quán thì vẫn theo mẹ viền vàng): `24 failed, 9857 passed, 42 skipped, 15
errors` (đúng 24 đỏ cũ). Cùng ngày thêm 3.000323 giám sát việc giám hộ, 1.115474 tài sản gắn liền Bắc Ninh và
1.004088 đăng ký phương tiện thủy lần đầu chưa khai thác (`dang_ky_phuong_tien_lan_dau_chua_khai_thac`, cổng Bộ Xây dựng hai
form trùng key → Phần I `occurrence` 0 / eForm 1, "Lấy người nộp theo tờ khai"; bảng 9 dòng tick sẵn → `untickUnplannedRows`,
HĐ dòng 4 / biên lai dòng 5 / Đơn + CCCD dòng 6 / Bản kê khai dòng 9; có tách giấy tờ; kèm trợ lý toàn quốc): `24 failed, 9892
passed, 42 skipped, 15 errors` (đúng 24 đỏ cũ). Cùng ngày kéo BE main 7b94de239 (4 commit thiet003: chứng thực chữ ký
người dịch CTV gửi tệp lên BE, sheet Nhật ký hồ sơ thêm thời gian làm, date_range năm ngoài 2000–2100 / dưới 1970; 11 file,
`registry.py` ghép git merge-file sạch) rồi đẩy BE thai_dev d6f62899a + Auto Fill fd3c87cb (nút "Đăng xuất khỏi dịch vụ
công"): `24 failed, 9901 passed, 42 skipped, 15 errors` (đúng 24 đỏ cũ). Cùng ngày bản chụp trang cổng của trợ lý gửi kèm
ảnh màn hình tab cổng (CHỈ bản clone `tro-ly-nguoi-dan-extension-theo-doi/`, bản chính đã gỡ theo yêu cầu người dùng: `lib/pageSnapshot.js` chụp `captureVisibleTab` JPEG 60 → 35 nếu quá 1,5 MB, chỉ khi tab cổng
đang hiện trước và sau lúc chụp; BE `app/page_snapshots/` nhận phần `screenshot` JPEG / PNG theo byte đầu ≤ 2 MB, bundle
thêm file role `screenshot`; cờ `pageSnapshot.screenshot` ở /voice/config = `HANDFREE_PAGE_SNAPSHOT_SCREENSHOT`, mặc định bật;
test ở `test_page_snapshots.py` thiếu `mongomock` nên không đổi số): `24 failed, 9901 passed, 42 skipped, 15 errors` (đúng 24
đỏ cũ). Cùng ngày bỏ phần nhận ảnh màn hình đó, kéo BE main 3816bbfc4 (Auto Fill gửi bản chụp theo mã hồ sơ) + 669cf5603
(scan_timing) và bật mặc định `handfree_page_snapshot_enabled` (thai_dev 7e2c89d7d): `24 failed, 9902 passed, 42 skipped, 15
errors` (đúng 24 đỏ cũ). Cùng ngày, chỉ trên trợ lý, tài khoản Xã Phú Trạch (Quảng Trị) thấy giao đất, chuyển mục đích theo mã cũ 1.013949 + link DVCQG cũ (`_BAN_THEO_XA` + `for_account` trong `procedure_registry.py`: mã trên thẻ, gõ mã, link mở trang; xã khác giữ 1.117088; thai_dev 71a7d5c95): `24 failed, 9903 passed, 42 skipped, 15 errors` (đúng 24 đỏ cũ). Cùng ngày 9 thủ tục đất đai Khánh Hòa gạt "Sở" (6 trang mã 1.1170xx kể cả tách thửa + 3 biện pháp bảo đảm) bấm thẻ "Sở Nông nghiệp và Môi trường - tỉnh Khánh Hòa", trang 1 không có thì lật "Sau" (ke_khai_links `submitCardIncludes` + `submitCardRequired`, trợ lý nhận `agencyCardIncludes` qua `_CARD_REQUIRED_BY_KEY`; tách thửa bỏ bảng chi nhánh theo xã; ô thứ hai giữ cơ quan cổng điền sẵn): `24 failed, 9903 passed, 42 skipped, 16 errors` (đúng 24 đỏ cũ; lỗi collect thứ 16 là `tests/unit/test_wallet_survey.py` của phiên khác chưa track). Cùng ngày XNTTHN DVCQG mới bật cờ `marriedAsPeriod` thêm cho Phường Nha Trang, Khánh Hòa (đang có vợ/chồng → option "Từ ngày… đến ngày… chưa đăng ký kết hôn với ai; hiện tại đang có vợ/chồng", bảng `_MARRIED_AS_PERIOD_WARDS`; req_8a962f837109): `24 failed, 9904 passed, 42 skipped, 16 errors` (đúng 24 đỏ cũ). Cùng ngày 9 thủ tục đất đai Khánh Hòa gạt "Sở" chọn thẻ theo CẤP tài khoản (người dùng chốt): HCC tỉnh → thẻ Sở NN&MT, tài khoản phường/xã → thẻ Chi nhánh VPĐK đất đai của xã (15 chi nhánh, 64 xã, tên xã theo danh mục "Ninh Hoà"), xã vắng bảng (Đặc khu Trường Sa) → thẻ Sở (`agencyLevelByAccount` trong ke_khai_links khuôn Lào Cai, trợ lý nối qua `_CARD_BY_WARD_BY_LEVEL`): `24 failed, 9914 passed, 42 skipped, 16 errors` (đúng 24 đỏ cũ). Cùng ngày mở 1.014092 cấp Chứng chỉ hành nghề dược trên trợ lý cho toàn quốc (`_HOAN_THIEN_THEO_TINH` từ `{"danang"}` sang `_TAT_CA`, cộng 1 cho 10 tỉnh trong `test_service_list_frequent_province.py`; thai_dev d8e67eec2): `24 failed, 9914 passed, 42 skipped, 16 errors` (đúng 24 đỏ cũ).
Ngoài đỏ thứ 24 đó, vẫn đúng 23 đỏ như dòng dưới.

Baseline ngày 2026-11-28, sau khi thêm luồng tờ khai không cần quét cho 1.001612 bản Cổng DVC quốc gia
(`dang_ky_thanh_lap_ho_kinh_doanh`, máy local, plugin win_socketpair, có PYTHONUTF8=1):
`23 failed, 6608 passed, 42 skipped, 13 errors`. Vẫn đúng 23 đỏ như dòng dưới.

Baseline ngày 2026-11-27, sau khi thêm pipeline 1.013314 xác nhận điều kiện diện tích nhà ở đăng ký thường trú Khánh Hòa
(`xac_nhan_dieu_kien_dien_tich_nha_o_dang_ky_thuong_tru_khanh_hoa`, máy local, plugin win_socketpair, có PYTHONUTF8=1):
`23 failed, 6599 passed, 42 skipped, 13 errors`. Vẫn đúng 23 đỏ như dòng dưới.

Baseline ngày 2026-11-27, sau khi đưa 3 thủ tục Lai Châu còn lại lên trợ lý (1.115585 `dinh-chinh-sai-sot`, 1.115583
`dang-ky-dat-dai-tai-san-lan-dau-nguoi-o-nuoc-ngoai`, 2.002862 `ho-tro-mai-tang-dan-toc-thieu-so-lai-chau`; máy local, plugin
win_socketpair, có PYTHONUTF8=1): `23 failed, 6576 passed, 42 skipped, 13 errors`. Vẫn đúng 23 đỏ như dòng dưới.

Baseline ngày 2026-11-27, sau khi thêm pipeline 1.012784 tách thửa hoặc hợp thửa đất Ninh Bình
(`tach_thua_hop_thua_dat_ninh_binh`, máy local, plugin win_socketpair, có PYTHONUTF8=1):
`23 failed, 6548 passed, 42 skipped, 13 errors`. Vẫn đúng 23 đỏ như dòng dưới.

Baseline ngày 2026-11-27, sau khi thêm pipeline 1.001612 đăng ký thành lập hộ kinh doanh bản Cổng DVC quốc gia
(`dang_ky_thanh_lap_ho_kinh_doanh`, máy local, plugin win_socketpair, có PYTHONUTF8=1):
`23 failed, 6501 passed, 42 skipped, 13 errors`. Vẫn đúng 23 đỏ như dòng dưới.

Baseline ngày 2026-11-26 tối, sau khi đưa 6 thủ tục đất đai Ninh Bình lên trợ lý (máy local, plugin win_socketpair, có
PYTHONUTF8=1): `23 failed, 6479 passed, 42 skipped, 13 errors`. Vẫn đúng 23 đỏ như dòng dưới.

Baseline ngày 2026-11-26, sau khi thêm pipeline 2.002307 mai táng phí cựu chiến binh Bộ Nội vụ
(`giai_quyet_che_do_mai_tang_cuu_chien_binh_2002307`, máy local, plugin win_socketpair, có PYTHONUTF8=1):
`23 failed, 6463 passed, 42 skipped, 13 errors`. Vẫn đúng 23 đỏ như dòng dưới.

Baseline ngày 2026-11-25, sau khi thêm pipeline 1.012796 đính chính GCN đã cấp lần đầu có sai sót Khánh Hòa
(`dinh_chinh_gcn_cap_lan_dau_sai_sot_khanh_hoa`, máy local, plugin win_socketpair, có PYTHONUTF8=1):
`23 failed, 6428 passed, 42 skipped, 13 errors`. Vẫn đúng 23 đỏ như dòng dưới.

Baseline ngày 2026-11-25, sau khi thêm pipeline 1.115591 tổ chức kinh tế nhận chuyển nhượng QSDĐ Lai Châu
(`to_chuc_kinh_te_nhan_chuyen_nhuong_qsdd_du_an_lai_chau`, máy local, plugin win_socketpair, có PYTHONUTF8=1):
`23 failed, 6397 passed, 42 skipped, 13 errors`. Vẫn đúng 23 đỏ như dòng dưới.

Baseline ngày 2026-11-25, sau khi khôi phục form cũ eForm Bộ Tư pháp xác nhận TTHN 1.004873
(`xac-nhan-tinh-trang-hon-nhan-eform` → pipeline cũ `xac_nhan_tthn`, máy local, plugin win_socketpair, có PYTHONUTF8=1):
`23 failed, 6365 passed, 42 skipped, 13 errors`; khôi phục thêm form cũ trích lục 2.000635 (`trich-luc-ks-eform` → pipeline
cũ `trich_luc`) cùng ngày: `23 failed, 6368 passed, 42 skipped, 13 errors`. Vẫn đúng 23 đỏ như dòng dưới.

Baseline ngày 2026-11-25, sau khi thêm pipeline 1.115692 cấp GCN phần diện tích còn lại Lào Cai
(`dang_ky_cap_gcn_phan_dien_tich_con_lai_du_dieu_kien_lao_cai`, máy local, plugin win_socketpair, có PYTHONUTF8=1):
`23 failed, 6346 passed, 42 skipped, 13 errors`. Vẫn đúng 23 đỏ như dòng dưới; `test_cap_moi_gphn_chuyen_tiep_attach.py::
test_giay_co_chu_llm_tra_other_van_canh_bao_vao_dong_don` thỉnh thoảng đỏ khi chạy cả cây (chạy riêng pass) — chập chờn.

Baseline ngày 2026-11-25, sau khi thêm pipeline 1.115683 gia hạn phương án sử dụng đất kết hợp Lào Cai
(`gia_han_phuong_an_su_dung_dat_ket_hop_da_muc_dich_lao_cai`, máy local, plugin win_socketpair, có PYTHONUTF8=1):
`23 failed, 6313 passed, 42 skipped, 13 errors`. Vẫn đúng 23 đỏ như dòng dưới.

Baseline ngày 2026-11-25, sau khi thêm pipeline 1.115684 giao đất ở Lào Cai cấp xã (`giao_dat_o_khong_dau_gia_lao_cai`,
máy local, plugin win_socketpair, có PYTHONUTF8=1): `23 failed, 6285 passed, 42 skipped, 13 errors`; thêm chế độ "Lấy người nộp theo tờ khai" cùng ngày: `23 failed, 6292 passed, 42 skipped, 13 errors`. Vẫn đúng 23 đỏ như dòng dưới.

Baseline ngày 2026-11-25, sau khi thêm link 1.115684 giao đất ở Lào Cai cấp xã (máy local, plugin win_socketpair, có
PYTHONUTF8=1): `23 failed, 6264 passed, 42 skipped, 13 errors`. 17 đỏ như dòng dưới + 6 đỏ
`tests/unit/test_dashboard_xuat_danh_gia.py` (đến từ commit 9aae1f9b8: `strftime` có chữ tiếng Việt vỡ locale Windows ở
`app/dashboard/export.py`, cùng loại đỏ dashboard cũ).

Baseline ngày 2026-11-24, sau khi thêm 3.000333 cấp Phiếu lý lịch tư pháp Công an cấp tỉnh (máy local, plugin
win_socketpair, có PYTHONUTF8=1): `17 failed, 6249 passed, 42 skipped, 13 errors`. Vẫn đúng 17 đỏ và 13 lỗi collect như dòng dưới.

Baseline ngày 2026-11-24, sau khi thêm khối nhận kết quả (cboRECEIVER_TYPE) cho trang tạm trú (máy local, plugin
win_socketpair, có PYTHONUTF8=1): `17 failed, 6233 passed, 42 skipped, 13 errors`. Vẫn đúng 17 đỏ và 13 lỗi collect như dòng dưới.

Baseline ngày 2026-11-24, sau khi thêm 1.115148 tính lại tiền sử dụng đất Khánh Hòa (máy local, plugin win_socketpair, có
PYTHONUTF8=1): `17 failed, 6223 passed, 42 skipped, 13 errors`. Vẫn đúng 17 đỏ và 13 lỗi collect như dòng dưới.

Baseline ngày 2026-11-24, sau khi thêm đính kèm cho 1.010041 xác nhận thông tin về cư trú (máy local, plugin win_socketpair,
có PYTHONUTF8=1): `17 failed, 6230 passed, 42 skipped, 13 errors`. Vẫn đúng 17 đỏ và 13 lỗi collect như dòng dưới.

Baseline ngày 2026-11-24, sau khi thêm 1.013061 cấp phép thi công công trình trên đường bộ đang khai thác (máy local, plugin
win_socketpair, có PYTHONUTF8=1): `17 failed, 6194 passed, 42 skipped, 13 errors` (gồm test khối "Thông tin chi tiết" thêm cùng ngày). Vẫn đúng 17 đỏ và 13 lỗi collect như dòng dưới.

Baseline ngày 2026-11-24, sau khi thêm 1.115462 xác nhận tiếp tục sử dụng đất nông nghiệp Bắc Ninh (máy local, plugin
win_socketpair, có PYTHONUTF8=1): `17 failed, 6177 passed, 42 skipped, 13 errors`. Vẫn đúng 17 đỏ và 13 lỗi collect như dòng dưới.

Baseline ngày 2026-11-24, sau khi thêm 1.001766 khai tử có yếu tố nước ngoài (máy local, plugin win_socketpair, có
PYTHONUTF8=1): `17 failed, 6145 passed, 42 skipped, 13 errors`. Vẫn đúng 17 đỏ của bản 2026-11-20; lỗi collect thứ 13 là
`tests/unit/test_submit_quota_theo_ke_hoach.py` (đến từ commit d98443ea5), cũng thiếu `mongomock`.

Baseline ngày 2026-11-24, sau khi thêm 1.001766 khai tử có yếu tố nước ngoài + 1.000419 khai tử lưu động (máy local,
plugin win_socketpair, có PYTHONUTF8=1): `17 failed, 6161 passed, 42 skipped, 13 errors`. Vẫn đúng 17 đỏ của bản 2026-11-18;
lỗi collect thứ 13 là `tests/unit/test_submit_quota_theo_ke_hoach.py` (đến từ commit d98443ea5), cũng thiếu `mongomock`.

Baseline ngày 2026-11-20, sau khi thêm 1.001445 trình báo mất hộ chiếu cấp tỉnh (máy local, plugin win_socketpair, có
PYTHONUTF8=1): `17 failed, 5810 passed, 41 skipped, 12 errors` (gồm 3 test chặn tài khoản khác người thêm cùng ngày). Vẫn
đúng 17 đỏ của bản 2026-11-18; lỗi collect thứ 12 là
`tests/unit/test_role_bo_cong_an.py` (đến từ commit a753a9b4), cũng thiếu `mongomock`.

Baseline ngày 2026-11-18, sau khi kéo BE thai_dev d3a90fb6 (máy local, plugin win_socketpair, có PYTHONUTF8=1):
`17 failed, 5611 passed, 41 skipped, 11 errors`. 16 đỏ môi trường cũ + 1 đỏ
`tests/unit/test_khai_sinh_lien_thong_tach_trang.py::test_moc_trang_chi_nhan_moc_cua_dich_vu_ocr_o_moi_planner_tach` (glob trả
`\` trên Windows nên import module hỏng; chạy lại logic với `/` thì cả 46 planner tách đều đạt); lỗi collect thứ 11 là
`tests/unit/test_bien_ban_lam_viec.py`, thiếu `mongomock`.

Baseline ngày 2026-11-17, sau khi chuyển GPXD 1.013225 nhà ở riêng lẻ sang dòng 1/2/4 (máy local, plugin win_socketpair,
có PYTHONUTF8=1): `16 failed, 5369 passed, 41 skipped, 10 errors`. Vẫn đúng 16 đỏ môi trường của bản 2026-11-13; lỗi collect
thứ 10 là `tests/unit/test_partner_api_thong_ke.py` (đến từ commit 00926724), cũng thiếu `mongomock`.

Baseline ngày 2026-11-13, sau khi kéo BE thai_dev dab5931e1 (máy local, plugin win_socketpair, có PYTHONUTF8=1):
`16 failed, 4982 passed, 41 skipped, 9 errors`. Như bản 2026-11-12 cộng 1 đỏ
`tests/unit/test_dashboard_danh_muc_thu_tuc.py::test_xuat_excel_dung_dong_dang_loc_va_trong_pham_vi` (cùng lỗi `strftime` locale
Windows) và 2 lỗi collect thiếu `mongomock`: `tests/unit/test_second_pass.py`, `tests/unit/test_bao_cao_hang_ngay.py` (cài
`mongomock` tạm bằng `pip install --target <scratchpad>` rồi thêm vào PYTHONPATH thì hai file này pass; `test_bug_reports.py`
khi đó còn 7 đỏ 422 / 206 do fastapi + python-multipart local cũ).

Baseline ngày 2026-11-12, sau khi kéo BE thai_dev 0d6416f8 (máy local, plugin win_socketpair, có PYTHONUTF8=1):
`15 failed, 4672 passed, 41 skipped, 7 errors`. 13 đỏ môi trường như cũ (4 heic + 9 v2 422) + 2 đỏ
`tests/unit/test_dashboard_chon_nhieu_don_vi.py` (main thêm: `strftime` có chữ tiếng Việt vỡ locale trên Windows, trong Docker
chạy đúng); lỗi collect thứ 7 là `tests/unit/test_dossier_idle_va_cu_bam_trung.py`, cũng thiếu `mongomock`.

Baseline ngày 2026-11-05, sau khi kéo BE thai_dev 8a15b386 (máy local, plugin win_socketpair, có PYTHONUTF8=1):
`13 failed, 3866 passed, 40 skipped, 6 errors`. Vẫn đúng 13 đỏ môi trường (4 heic + 9 v2 422); lỗi collect thứ 6 là
`tests/unit/test_bug_reports.py` (mới kéo về), cũng thiếu `mongomock` (image Docker cũng không có mongomock).

Baseline ngày 2026-11-02, sau khi đổi Thành phố Quảng Ninh (máy local, plugin win_socketpair, có PYTHONUTF8=1):
`13 failed, 3535 passed, 40 skipped, 5 errors`. Chỉ còn đỏ môi trường (4 heic + 9 v2 422); 2 đỏ `test_dang_ky_hanh_nghe.py`
attach của bản 2026-11-01 đã hết.

Baseline ngày 2026-11-01, sau commit kéo BE thai_dev 2cd2bfe (máy local, plugin win_socketpair, có PYTHONUTF8=1):
`15 failed, 3393 passed, 40 skipped, 5 errors`. Vẫn 4 heic; v2 422 thành 9 (BE kéo về thêm 2 test v2 sha256/409 — cùng lỗi
môi trường fastapi/python-multipart); thêm 2 đỏ `tests/integration/test_dang_ky_hanh_nghe.py` attach (đến từ bản BE kéo về,
planner không import gì của code mới).

Baseline ngày 2026-10-28, sau commit "update code mới" 4e6bce2 (máy local, plugin win_socketpair, có PYTHONUTF8=1):
`11 failed, 3103 passed, 40 skipped, 5 errors`. Lại đúng 11 đỏ môi trường (4 heic + 7 v2 422);
`test_registry_uses_ho_tro_mai_tang_process_pipeline` đã hết đỏ. Bản dán 4e6bce2 đưa 3 test của commit 11e46e3 về bản cũ
(mai táng hưu trí, procedure_picker, assistant_flow) nên đã khôi phục lại; `test_khuyet_tat_compact_agent` chỉnh để nhận
cảnh báo `SECTION_III_WARNING` khi đọc ảnh Mục III lỗi.

Baseline ngày 2026-10-27, sau commit "update code" 60b7f96 (máy local, plugin win_socketpair, có PYTHONUTF8=1):
`12 failed, 3082 passed, 40 skipped, 5 errors`. Thêm 1 đỏ so với 2026-10-25:
`test_registry_uses_ho_tro_mai_tang_process_pipeline` (BE 3e6e220 thêm mã "(1.001731)" vào label mai táng, test còn tên cũ);
lỗi collect thứ 5 là `tests/unit/test_form_snapshots.py`, cũng thiếu `mongomock`.

Baseline ngày 2026-10-25, sau commit "thêm thủ tục" 467a57f (máy local, plugin win_socketpair, có PYTHONUTF8=1):
`11 failed, 3013 passed, 39 skipped, 4 errors` (3013 gồm 2 test freshOcr thêm cùng ngày). Vẫn 11 đỏ môi trường như bản 2026-10-21; lỗi collect thứ 4 là
`tests/unit/test_archive_worker.py` (thêm ở commit 2676438) cũng thiếu `mongomock`.

Baseline ngày 2026-10-21, sau commit "update lại bE" 5792794 (máy local, plugin win_socketpair, có PYTHONUTF8=1):
`11 failed, 2914 passed, 39 skipped, 3 errors`. Đúng 15 đỏ môi trường của bản 2026-10-12 trừ 4 `test_mobile_send_queue`
(pass nhờ UTF-8); 3 errors vẫn là thiếu `mongomock`.

Baseline ngày 2026-10-12, sau commit "thay BE mới" 8b35314 (máy local, plugin win_socketpair, chưa đặt
PYTHONUTF8): `15 failed, 2400 passed, 38 skipped, 3 errors`. Cả 15 đỏ là môi trường, chạy trong image Docker đều pass:
4 `test_heic_to_jpeg` (local thiếu `pillow-heif`), 4 `test_mobile_send_queue` (cp1252; có `PYTHONUTF8=1` thì pass),
7 test v2 trả 422 ở `test_v2_process` / `test_monitor_*_flow` (local fastapi 0.111 / python-multipart 0.0.9, requirements
ghi 0.115.6 / 0.0.20). 3 errors là collect thiếu `mongomock`. Bản BE này bỏ service `batch-worker`
(và `scripts/run_batch_worker.py`) khỏi compose.prod.yml.

Baseline cũ ngày 2026-10-09, sau commit "update BE mới" e9a9dda (máy local, có `--continue-on-collection-errors`):
`111 failed, 2328 passed, 34 skipped, 6 errors`. So với bản 2026-10-07 (`108 failed, 2286 passed`) thêm 3 đỏ đến từ
chính bản BE dán vào, trong đó `test_dieu_chinh_huu_tri_registry` còn đợi tên cũ "Thực hiện, điều chỉnh, thôi hưởng
trợ cấp hưu trí xã hội" sau khi BE đổi label. Bản 2026-10-07:
`108 failed, 2286 passed, 34 skipped, 6 errors`. Lỗi collect thứ 4 là `tests/unit/test_submit_click_khong_dem_doi.py`,
thứ 5 và 6 là `tests/unit/test_auth_refresh_grace.py`, `tests/unit/test_upload_session_sliding_expiry.py` (máy local
thiếu `mongomock`). Bản 2026-10-05 trước đó: `107 failed, 2204 passed, 30 skipped, 5 errors`. So với bản trước (103 failed):
6 test registry cũ đỏ vì `khai-sinh-dang-ky-thuong`, `khai-tu`, `trich-luc-ks`, `thay-doi-cai-chinh-ho-tich` đã
chuyển sang pipeline Cổng DVC quốc gia mới (`*_dvc_moi`, `khai_tu_dvcqg`); 2 test `chuyen_muc_dich_su_dung_dat_lam_dong`
hết đỏ vì file test bị xoá. Các test đỏ nằm ở khai tử, trích lục, xác nhận TTHN,
thay đổi hộ tịch, khuyết tật, xét tuyển viên chức, mai táng. Nếu sửa xong mà số test đỏ giảm hẳn
hoặc tăng lên, cập nhật lại dòng này.

## Lưu ý
Không bao giờ được phép tự ý dùng git để merge code hay đẩy lên github