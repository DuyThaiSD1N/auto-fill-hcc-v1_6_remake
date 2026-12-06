# Còn thiếu gì để chạy Agent tự sửa (tester / dev) trên production

Tình trạng ngày 06/12/2026. Đã chốt **cài cả hệ thống lên server production** (trolysoao), theo `HUONG-DAN-SERVER.md` mục B.
Luồng và cách dùng cho tester / dev xem `LUONG-TESTER-DEV.md`.

## Tóm tắt

| # | Việc | Tình trạng |
| --- | --- | --- |
| 1 | Toàn bộ code (Monitor Auto test + chia vai, `auto-test-hcc/`, bộ cài) lên nhánh `auto-fix` | **Xong**: `main` + 1 commit |
| 2 | (`thai_dev` giữ 2 commit Monitor cũ, thiếu bản sửa hiện sai vai: không dùng để đưa Monitor lên) | Giữ nguyên |
| 3 | PR `auto-fix` → `main`, deploy Monitor production | Chưa |
| 4 | Chuẩn bị server: user `autotest`, quyền đọc uploads, quyền GitHub | Chưa |
| 5 | Gỡ cầu nối của cách chạy cũ (socat 12008 trên server, đường hầm từ máy local) | Chưa |
| 6 | Chạy bộ cài, cắm tài khoản Claude + kho lưu trữ, đặt `AUTOTEST_DEVS` | Chưa |
| 7 | Tạo tài khoản super_admin production cho tester / dev | Chưa |
| 8 | Nối Monitor production với dịch vụ (`AGENT_URL`) | Chưa |
| 9 | Chạy thử một ca thật đủ luồng, xem giao diện bằng 2 tài khoản | Chưa |
| 10 | Đơn vị đồng ý gửi giấy tờ thật lên Claude | Chưa rõ |

Việc 3–10 phải làm trên server hoặc trên GitHub với quyền của đội: máy phát triển không có shell trên trolysoao (khoá SSH của
Agent tự sửa chỉ được mở đường hầm Mongo và đọc tệp upload).

## 1. Đã có trên GitHub

- `dev-f19/auto-fill-hcc-backend` nhánh **`auto-fix`** = `main` mới nhất + **đúng 1 commit** gồm: nhóm menu Auto test của Monitor
  (Agent tự sửa chia vai, Xem lượt, Ca test), proxy `/agent-api/`, khối `AGENT_URL` / `extra_hosts` của service `monitor-fe`;
  `auto-test-hcc/` (dịch vụ agent, web 12008, bộ cài `deploy/`); `.dockerignore` bỏ `auto-test-hcc/` khỏi image. Bộ test dịch vụ chạy
  trong đúng bố cục này: 202 passed. Có sửa một lỗi chỉ gặp trên server mới cài: khu làm việc chưa clone thì tra mã req để tạo ca
  đầu tiên bị lỗi 500.
- Nhánh `thai_dev` vẫn còn 2 commit Monitor cũ (thiếu bản sửa: đổi tài khoản trên cùng trang vẫn hiện vai cũ). Đưa Monitor lên
  production bằng `auto-fix`.

Lưu ý: ngày 26/11 nhánh `auto-fix` từng bị đặt lại bằng `main`. Trước khi cài hoặc cập nhật, kiểm nhánh còn thư mục
`auto-test-hcc/`; mất thì báo người phát triển đẩy lại.

## 2. Việc còn lại, theo thứ tự

### 2.1 Đưa Monitor lên production

1. Mở PR `auto-fix` → `main` (1 commit), gộp, deploy production như mọi lần (production deploy từ `main`). Gộp xong `main` có thêm
   thư mục `auto-test-hcc/`; `.dockerignore` đã loại thư mục này khỏi image backend nên production không đổi gì ngoài Monitor.
2. Monitor production chỉ có nhóm menu Auto test khi gọi được dịch vụ (mục 2.6); trước đó Monitor chạy như cũ.

### 2.2 Chuẩn bị server (mục B1, cần sudo)

- Thư mục production trên trolysoao là `/home/nlp/hcc`, không phải `/opt/autofill-hcc` mặc định: mọi lệnh đặt `PROD_DIR=/home/nlp/hcc`.
- Tạo user `autotest` (nhóm `docker`), cấp quyền **đọc** `PROD_DIR/data/uploads` và `PROD_DIR/.env` bằng `setfacl` như mục B1.
  Thư mục production nằm trong `/home/nlp`: nếu `/home/nlp` không cho người khác đi qua thì cấp thêm
  `sudo setfacl -m u:autotest:x /home/nlp /home/nlp/hcc`.
- Quyền GitHub cho user `autotest`: đọc nhánh `auto-fix`; đọc + push 3 repo thật (`auto-fill-hcc-backend`,
  `auto-fill-hcc-extension`, `tro-ly-nguoi-dan-extension`) để đẩy nhánh `agent/<mã ca>`. Một token fine-grained (Contents read/write).
  **Tester không cần GitHub**: mọi bản sửa đạt được đẩy bằng quyền này của server.

### 2.3 Gỡ cầu nối của cách chạy cũ

Đến nay Agent tự sửa chạy trên máy local và đưa web 12008 lên server qua đường hầm. Web 12008 cài trên server sẽ nghe cổng 12008 ở
mạng host, nên phải gỡ trước khi cài:

- Trên trolysoao: container socat `autotest-web-proxy` và `autotest-web-proxy-netbird` (đang chiếm 12008).
- Trên máy local: tắt dịch vụ agent 12009 hoặc xoá `AUTOTEST_PUBLISH_WEB` khỏi `auto-test-hcc/server.env`, để máy local thôi đẩy
  web lên server. Docker Desktop máy local còn một container `autotest-web-proxy-netbird` hỏng (khởi động lại liên tục), xoá được.

### 2.4 Cài (mục B2, B3)

```bash
sudo -iu autotest
PROD_DIR=/home/nlp/hcc bash -c 'git clone --branch auto-fix git@github.com:dev-f19/auto-fill-hcc-backend.git ~/autotest-hcc \
  && bash ~/autotest-hcc/auto-test-hcc/deploy/setup.sh install'
claude setup-token        # đăng nhập tài khoản Claude của đơn vị, in ra token
nano ~/autotest-hcc/auto-test-hcc/server.env
#   CLAUDE_CODE_OAUTH_TOKEN=<token>
#   AUTOTEST_ARCHIVE_URL=<kho>  AUTOTEST_ARCHIVE_USER=<tài khoản dịch vụ>  AUTOTEST_ARCHIVE_PASSWORD=<mật khẩu>
#   AUTOTEST_DEVS=<tên đăng nhập Monitor của dev, cách nhau dấu phẩy>
sudo systemctl restart autotest-agent
PROD_DIR=/home/nlp/hcc bash ~/autotest-hcc/auto-test-hcc/deploy/setup.sh check
```

- `setup.sh check` in `[CẦN LÀM]` cho từng việc còn thiếu (Claude, kho lưu trữ, `AUTOTEST_DEVS`, `AGENT_URL`).
- **Kho lưu trữ**: production xoá tệp gốc, OCR, kết quả điền khoảng 30 phút sau lượt cuối; thiếu tài khoản kho thì chỉ tạo ca được
  với lượt vừa điền. Tài khoản phải là tài khoản dịch vụ do đơn vị cấp, chỉ đọc. Cần kiểm server gọi tới được địa chỉ kho.
- Trên server dịch vụ chạy **một ca một lúc** (chạy song song chỉ bật trên máy local); ca xếp hàng tự chạy khi ca trước xong. Ca đã
  gửi dev không giữ chỗ.

### 2.5 Tài khoản tester / dev

Mỗi người một tài khoản **super_admin trên backend production** (dịch vụ kiểm tài khoản bằng backend production):

```bash
cd /home/nlp/hcc
docker compose -f compose.prod.yml exec app python -m scripts.manage_super_admin --username <tên>           # xem kế hoạch
docker compose -f compose.prod.yml exec app python -m scripts.manage_super_admin --username <tên> --apply   # tạo, nhập mật khẩu
```

Tên dev ghi vào `AUTOTEST_DEVS` (mục 2.4); ai không có tên là tester. super_admin xem được mọi dữ liệu Monitor, kể cả giấy tờ thật:
chỉ cấp cho người trong đội.

### 2.6 Nối Monitor production với dịch vụ (mục B4)

1. Thêm `AGENT_URL=http://host.docker.internal:12008` vào `/home/nlp/hcc/.env`.
2. `cd /home/nlp/hcc && docker compose -f compose.prod.yml up -d monitor-fe` (Monitor phải là bản đã có Auto test, mục 2.1).
3. Có firewall thì cho mạng Docker vào 12008: `sudo ufw allow from 172.16.0.0/12 to any port 12008 proto tcp`.
4. Kiểm: `curl -s http://127.0.0.1:12007/agent-api/health` ra JSON có `"lab": true`.
5. Chỉ mở 12007 / 12008 trong mạng nội bộ hoặc VPN (đọc được hồ sơ thật).

### 2.7 Chạy thử trước khi giao cho tester

- [ ] Đăng nhập Monitor bằng tài khoản dev: góc trên có nhãn **Dev**, cuối thanh bên trái có nút **Feedback từ tester**.
- [ ] Đăng nhập bằng tài khoản tester: nhãn **Tester**, khung kế hoạch không có nút Đồng ý.
- [ ] Một ca thật đủ luồng: tester tạo ca → gửi feedback → dev bấm Nhận feedback → AI sửa → dev duyệt bản sửa → build → chạy kiểm
      → nhánh `agent/<mã ca>` lên GitHub, có link Mở PR.
- [ ] Khởi động lại dịch vụ khi có một ca Chờ dev nhận: ca vẫn còn, dev nhận được.

Đến nay mới có test tự động (agent và backend là bản giả, kể cả một ca đầu-cuối qua API); chưa ai xem giao diện trên trình duyệt và
chưa chạy ca thật theo luồng tester / dev.

### 2.8 Dữ liệu

Mỗi ca gửi chữ OCR và ảnh giấy tờ thật của req lên Claude qua tài khoản cắm vào server. Đơn vị phải cho phép trước khi dùng.

## 3. Giới hạn đã biết

- **Không có thông báo chủ động** (email / chat) khi tester gửi feedback: dev phải mở Monitor (số trên nút cập nhật mỗi 30 giây).
- **Vai đặt bằng biến môi trường**: thêm / đổi người phải sửa `server.env` và khởi động lại dịch vụ; chưa có màn quản lý vai.
- Ca tester gửi ở **vòng 2 trở đi** không giữ "code của vòng trượt gần nhất": nếu hết vòng sau khi dev nhận, ca kết thúc Cần người
  xem mà không để lại code của vòng trước lần gửi.
- Dịch vụ khởi động lại khi ca **dev vừa nhận còn xếp hàng**: ca trở về Chờ dev nhận (mật khẩu tài khoản chạy lại chỉ nằm trong
  RAM), dev phải bấm Nhận lại.
- Khi dev nhận, ca **dựng lại khu làm việc** về tag release mới nhất. Nếu production vừa ra bản mới giữa lúc gửi và lúc nhận, AI sửa
  trên bản mới, nhưng kết quả chạy lại trước khi sửa vẫn là của bản cũ.
- Cập nhật code về sau: `setup.sh update` kéo nhánh `auto-fix` (mục B8), chạy khi dịch vụ rảnh. Monitor cập nhật theo đường phát hành
  của backend (`main`).
