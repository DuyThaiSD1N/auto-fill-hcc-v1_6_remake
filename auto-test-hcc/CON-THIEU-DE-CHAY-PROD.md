# Còn thiếu gì để chạy Agent tự sửa (tester / dev) trên production

Tình trạng tối 06/12/2026. Web Auto test là **server riêng**: web 12008 cài trên máy production (trolysoao) theo
`HUONG-DAN-SERVER.md` mục B, mã lấy từ repo `dev-f19/auto-test-for-hcc` nhánh `main`. Không còn nối vào Monitor: Monitor production
giữ nguyên, không cần PR hay deploy backend nào cho phần này. Luồng và cách dùng cho tester / dev xem `LUONG-TESTER-DEV.md`.

## Tóm tắt

| # | Việc | Tình trạng |
| --- | --- | --- |
| 1 | Toàn bộ code (web 12008 có Agent tự sửa chia vai + Xem lượt + Ca test, dịch vụ agent, bộ cài) lên `dev-f19/auto-test-for-hcc` | **Xong**: nhánh `main` |
| 2 | Chuẩn bị server: user `autotest`, quyền đọc uploads, quyền GitHub | Chưa |
| 3 | Gỡ cầu nối của cách chạy cũ (socat 12008 trên server, đường hầm từ máy local) | Chưa |
| 4 | Chạy bộ cài, cắm tài khoản Claude + kho lưu trữ, đặt `AUTOTEST_DEVS` | Chưa |
| 5 | Tạo tài khoản super_admin production cho tester / dev | Chưa |
| 6 | Chỉ mở 12008 trong mạng nội bộ / VPN | Chưa |
| 7 | Chạy thử một ca thật đủ luồng, xem giao diện bằng 2 tài khoản | Chưa |
| 8 | Đơn vị đồng ý gửi giấy tờ thật lên Claude | Chưa rõ |
| 9 | (Repo backend: `thai_dev` và `auto-fix` còn nhóm menu Auto test cũ trong Monitor) | Chờ người dùng quyết có gỡ không |

Việc 2–7 phải làm trên server hoặc trên GitHub với quyền của đội: máy phát triển không có shell trên trolysoao (khoá SSH của
Agent tự sửa chỉ được mở đường hầm Mongo và đọc tệp upload).

## 1. Đã có trên GitHub

- `dev-f19/auto-test-for-hcc` (private) nhánh **`main`**: nguyên monorepo, trong đó `auto-test-hcc/` (dịch vụ agent, web 12008, bộ
  cài `deploy/`). Web 12008 có thanh bên 3 mục: Agent tự sửa (chia vai tester / dev), Xem lượt, Ca test. Monitor trong repo này đã gỡ
  hẳn nhóm menu Auto test, proxy `/agent-api/` và `AGENT_URL`.
- Repo backend `dev-f19/auto-fill-hcc-backend`: nhánh `thai_dev` (2 commit Monitor) và `auto-fix` (`main` + 1 commit) còn bản cũ có
  nhóm menu Auto test trong Monitor. Không dùng để cài nữa. Nếu bản đó lên production thì menu tự ẩn (Monitor không gọi được dịch vụ
  khi `.env` production không có `AGENT_URL`); muốn gỡ hẳn khỏi repo backend thì người dùng quyết rồi đẩy bản Monitor của monorepo.

## 2. Việc còn lại, theo thứ tự

### 2.1 Chuẩn bị server (mục B1, cần sudo)

- Thư mục production trên trolysoao là `/home/nlp/hcc`, không phải `/opt/autofill-hcc` mặc định: mọi lệnh đặt `PROD_DIR=/home/nlp/hcc`.
- Tạo user `autotest` (nhóm `docker`), cấp quyền **đọc** `PROD_DIR/data/uploads` và `PROD_DIR/.env` bằng `setfacl` như mục B1.
  Thư mục production nằm trong `/home/nlp`: nếu `/home/nlp` không cho người khác đi qua thì cấp thêm
  `sudo setfacl -m u:autotest:x /home/nlp /home/nlp/hcc`.
- Quyền GitHub cho user `autotest`: đọc `dev-f19/auto-test-for-hcc` (repo private); đọc + push 3 repo thật (`auto-fill-hcc-backend`,
  `auto-fill-hcc-extension`, `tro-ly-nguoi-dan-extension`) để đẩy nhánh `agent/<mã ca>`. Một token fine-grained (Contents read cho
  `auto-test-for-hcc`, read/write cho 3 repo thật). **Tester không cần GitHub**: mọi bản sửa đạt được đẩy bằng quyền này của server.

### 2.2 Gỡ cầu nối của cách chạy cũ

Đến nay Agent tự sửa chạy trên máy local và đưa web 12008 lên server qua đường hầm. Web 12008 cài trên server sẽ nghe cổng 12008 ở
mạng host, nên phải gỡ trước khi cài:

- Trên trolysoao: container socat `autotest-web-proxy` và `autotest-web-proxy-netbird` (đang chiếm 12008).
- Trên máy local: tắt dịch vụ agent 12009 hoặc xoá `AUTOTEST_PUBLISH_WEB` khỏi `auto-test-hcc/server.env`, để máy local thôi đẩy
  web lên server. Docker Desktop máy local còn một container `autotest-web-proxy-netbird` hỏng (khởi động lại liên tục), xoá được.

### 2.3 Cài (mục B2, B3)

```bash
sudo -iu autotest
PROD_DIR=/home/nlp/hcc bash -c 'git clone --branch main git@github.com:dev-f19/auto-test-for-hcc.git ~/autotest-hcc \
  && bash ~/autotest-hcc/auto-test-hcc/deploy/setup.sh install'
claude setup-token        # đăng nhập tài khoản Claude của đơn vị, in ra token
nano ~/autotest-hcc/auto-test-hcc/server.env
#   CLAUDE_CODE_OAUTH_TOKEN=<token>
#   AUTOTEST_ARCHIVE_URL=<kho>  AUTOTEST_ARCHIVE_USER=<tài khoản dịch vụ>  AUTOTEST_ARCHIVE_PASSWORD=<mật khẩu>
#   AUTOTEST_DEVS=<tên đăng nhập super_admin của dev, cách nhau dấu phẩy>
sudo systemctl restart autotest-agent
PROD_DIR=/home/nlp/hcc bash ~/autotest-hcc/auto-test-hcc/deploy/setup.sh check
```

- `setup.sh check` in `[CẦN LÀM]` cho từng việc còn thiếu (Claude, kho lưu trữ, `AUTOTEST_DEVS`).
- **Kho lưu trữ**: production xoá tệp gốc, OCR, kết quả điền khoảng 30 phút sau lượt cuối; thiếu tài khoản kho thì chỉ tạo ca được
  với lượt vừa điền. Tài khoản phải là tài khoản dịch vụ do đơn vị cấp, chỉ đọc. Cần kiểm server gọi tới được địa chỉ kho.
- Trên server dịch vụ chạy **một ca một lúc** (chạy song song chỉ bật trên máy local); ca xếp hàng tự chạy khi ca trước xong. Ca đã
  gửi dev không giữ chỗ.

### 2.4 Tài khoản tester / dev

Mỗi người một tài khoản **super_admin trên backend production** (web 12008 đăng nhập qua `/auth/` của backend production):

```bash
cd /home/nlp/hcc
docker compose -f compose.prod.yml exec app python -m scripts.manage_super_admin --username <tên>           # xem kế hoạch
docker compose -f compose.prod.yml exec app python -m scripts.manage_super_admin --username <tên> --apply   # tạo, nhập mật khẩu
```

Tên dev ghi vào `AUTOTEST_DEVS` (mục 2.3); ai không có tên là tester. Tài khoản super_admin cũng đăng nhập được Monitor và xem mọi
dữ liệu, kể cả giấy tờ thật: chỉ cấp cho người trong đội.

### 2.5 Mở web

Web 12008 đọc được hồ sơ thật. Chỉ mở trong mạng nội bộ hoặc VPN, hoặc đặt sau reverse proxy HTTPS đang dùng. Đừng mở thẳng ra
Internet. Người dùng vào `http://<server>:12008` (không qua Monitor).

### 2.6 Chạy thử trước khi giao cho tester

- [ ] Đăng nhập web 12008 bằng tài khoản dev: góc trên có nhãn **Dev**, cuối thanh bên trái có nút **Feedback từ tester**.
- [ ] Đăng nhập bằng tài khoản tester: nhãn **Tester**, khung kế hoạch không có nút Đồng ý.
- [ ] Một ca thật đủ luồng: tester tạo ca → gửi feedback → dev bấm Nhận feedback → AI sửa → dev duyệt bản sửa → build → chạy kiểm
      → nhánh `agent/<mã ca>` lên GitHub, có link Mở PR.
- [ ] Xem lượt: dán một mã `req_…` vào ô tìm nhanh, mở được Tái hiện lượt / Nội dung trợ lý điền; Ca test chạy được một bộ ca.
- [ ] Khởi động lại dịch vụ khi có một ca Chờ dev nhận: ca vẫn còn, dev nhận được.

Đến nay mới có test tự động (agent và backend là bản giả, kể cả một ca đầu-cuối qua API); chưa ai xem giao diện trên trình duyệt và
chưa chạy ca thật theo luồng tester / dev.

### 2.7 Dữ liệu

Mỗi ca gửi chữ OCR và ảnh giấy tờ thật của req lên Claude qua tài khoản cắm vào server. Đơn vị phải cho phép trước khi dùng.

## 3. Giới hạn đã biết

- **Không có thông báo chủ động** (email / chat) khi tester gửi feedback: dev phải mở web 12008 (số trên nút cập nhật mỗi 30 giây).
- **Vai đặt bằng biến môi trường**: thêm / đổi người phải sửa `server.env` và khởi động lại dịch vụ; chưa có màn quản lý vai.
- Ca tester gửi ở **vòng 2 trở đi** không giữ "code của vòng trượt gần nhất": nếu hết vòng sau khi dev nhận, ca kết thúc Cần người
  xem mà không để lại code của vòng trước lần gửi.
- Dịch vụ khởi động lại khi ca **dev vừa nhận còn xếp hàng**: ca trở về Chờ dev nhận (mật khẩu tài khoản chạy lại chỉ nằm trong
  RAM), dev phải bấm Nhận lại.
- Khi dev nhận, ca **dựng lại khu làm việc** về tag release mới nhất. Nếu production vừa ra bản mới giữa lúc gửi và lúc nhận, AI sửa
  trên bản mới, nhưng kết quả chạy lại trước khi sửa vẫn là của bản cũ.
- Cập nhật code về sau: `setup.sh update` kéo `main` của `auto-test-for-hcc` (mục B7), chạy khi dịch vụ rảnh.
