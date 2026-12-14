# Còn thiếu gì để chạy web Auto test trên production

Tình trạng tối 06/12/2026. Web Auto test là **server riêng**: web 12008 cài trên máy production (trolysoao) theo
`HUONG-DAN-SERVER.md` mục B, mã lấy từ repo `dev-f19/auto-test-for-hcc` nhánh `main`. Không còn nối vào Monitor: Monitor production
giữ nguyên, không cần PR hay deploy backend nào cho phần này. Ngày 07/12/2026 người dùng bỏ chia vai tester / dev: mọi tài khoản
super_admin dùng chung một luồng (không đặt `AUTOTEST_DEVS` / `AUTOTEST_TESTERS`).

## Tóm tắt

| # | Việc | Tình trạng |
| --- | --- | --- |
| 1 | Toàn bộ code (web 12008 có Agent tự sửa + Xem lượt + Ca test, dịch vụ agent, bộ cài) lên `dev-f19/auto-test-for-hcc` | **Xong**: nhánh `main` |
| 2 | Chuẩn bị server: user `autotest`, quyền đọc uploads, quyền GitHub | **Xong** 08/12/2026: user `autotest` không sudo, nhóm docker, ACL x trên `/home/nlp`; không dùng GitHub (kiểu cũ, xem mục 0) |
| 3 | Gỡ cầu nối của cách chạy cũ (socat 12008 trên server, đường hầm từ máy local) | **Xong** 08/12/2026: gỡ 2 container socat, comment `AUTOTEST_PUBLISH_WEB` ở máy local |
| 4 | Chạy bộ cài, cắm tài khoản Claude + kho lưu trữ | Bộ cài **xong**; kho lưu trữ **xong** (người dùng chốt dùng chung tài khoản kho của máy local, 08/12/2026); token Claude **xong** (token cá nhân của người dùng, 08/12/2026) |
| 5 | Tạo tài khoản super_admin production cho người dùng web | **Xong**: `autotest01`…`autotest10` (mật khẩu chỉ ở máy người dùng) |
| 6 | Chỉ mở 12008 trong mạng nội bộ / VPN | **Xong**: nginx chỉ nghe 127.0.0.1 + IP Tailscale + IP Netbird (`WEB_LISTEN_DIRECTIVES` trong `deploy/.env`), không nghe LAN |
| 7 | Chạy thử một ca thật đủ luồng, xem giao diện | Chưa |
| 8 | Đơn vị đồng ý gửi giấy tờ thật lên Claude | **Xong** (người dùng báo 08/12/2026); dùng token Claude cá nhân |
| 9 | (Repo backend: `thai_dev` và `auto-fix` còn nhóm menu Auto test cũ trong Monitor) | Chờ người dùng quyết có gỡ không |

Việc 2–7 phải làm trên server hoặc trên GitHub với quyền của đội: máy phát triển không có shell trên trolysoao (khoá SSH của
Agent tự sửa chỉ được mở đường hầm Mongo và đọc tệp upload).

## 0. Cách đang chạy trên server (08/12/2026, tối)

- Khu làm việc (`AUTOTEST_WORKSPACE=1`): mỗi ca agent sửa trong `~autotest/.autotest-hcc/workspace`, clone 3 repo thật ở nhánh
  **`auto-fix`** mới nhất (`AUTOTEST_BE_REF` / `EXT_REF` / `TROLY_REF` = `origin/auto-fix`).
- Bản sửa đạt (đã duyệt + chạy kiểm đạt) = một commit **nối tiếp lên `auto-fix`** của đúng repo bị sửa trên GitHub
  (`AUTOTEST_PUSH_BRANCH=auto-fix`, không force; nhánh đã đi tiếp thì dựng lại bằng gộp 3 phía, xung đột thì báo lỗi, bản sửa
  còn ở `fix.patch`). Không bao giờ đẩy vào `main`. Người dùng mở PR `auto-fix` → `main` khi muốn gộp.
- Timer `autotest-sync` (30 phút, `publish.py sync`): ghép `main` vào `auto-fix` của 3 repo (fast-forward hoặc commit gộp, xung
  đột thì để nguyên và ghi `runs/_sync.json`). Nhờ vậy code agent sửa luôn theo production, không cần chép bản chụp.
- Token GitHub fine-grained (Contents: Read and write, 3 repo) ở `AUTOTEST_GITHUB_TOKEN` trong `server.env`, đưa vào git qua
  header `GIT_CONFIG_*`, bị bỏ khỏi môi trường của agent.
- `/home/autotest/autotest-hcc` (bản chụp monorepo, lấy từ `fixes.git`) giờ chỉ để chạy dịch vụ + web + build backend thử lần
  đầu; cập nhật code auto-test-hcc lên server vẫn bằng bundle vào `fixes.git` (máy local giữ ref `refs/server/base`).
- Docker trên server hết dải mạng mặc định: `compose.server.yml` đặt subnet riêng `AUTOTEST_NET_SUBNET` (mặc định 10.215.12.0/24).
- Node 22 và Claude Code cài trong `~/.local` của `autotest`, không đụng gói hệ thống (chỉ thêm gói `acl`).

## 1. Đã có trên GitHub

- `dev-f19/auto-test-for-hcc` (private) nhánh **`main`**: nguyên monorepo, trong đó `auto-test-hcc/` (dịch vụ agent, web 12008, bộ
  cài `deploy/`). Web 12008 có thanh bên 3 mục: Agent tự sửa, Xem lượt, Ca test. Monitor trong repo này đã gỡ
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
nano ~/autotest-hcc/auto-test-hcc/server.env
#   ANTHROPIC_API_KEY=<API key Claude Console của đơn vị>   hoặc   CLAUDE_CODE_OAUTH_TOKEN=<token của 'claude setup-token'>
#   AUTOTEST_ARCHIVE_URL=<kho>  AUTOTEST_ARCHIVE_USER=<tài khoản dịch vụ>  AUTOTEST_ARCHIVE_PASSWORD=<mật khẩu>
sudo systemctl restart autotest-agent
PROD_DIR=/home/nlp/hcc bash ~/autotest-hcc/auto-test-hcc/deploy/setup.sh check
```

- `setup.sh check` in `[CẦN LÀM]` cho từng việc còn thiếu (Claude, kho lưu trữ).
- **Kho lưu trữ**: production xoá tệp gốc, OCR, kết quả điền khoảng 30 phút sau lượt cuối; thiếu tài khoản kho thì chỉ tạo ca được
  với lượt vừa điền. Tài khoản phải là tài khoản dịch vụ do đơn vị cấp, chỉ đọc. Cần kiểm server gọi tới được địa chỉ kho.
- Trên server dịch vụ chạy **một ca một lúc** (chạy song song chỉ bật trên máy local); ca xếp hàng tự chạy khi ca trước xong.

### 2.4 Tài khoản đăng nhập web

Mỗi người một tài khoản **super_admin trên backend production** (web 12008 đăng nhập qua `/auth/` của backend production):

```bash
cd /home/nlp/hcc
docker compose -f compose.prod.yml exec app python -m scripts.manage_super_admin --username <tên>           # xem kế hoạch
docker compose -f compose.prod.yml exec app python -m scripts.manage_super_admin --username <tên> --apply   # tạo, nhập mật khẩu
```

Không chia vai: mọi tài khoản super_admin dùng chung một luồng. Tài khoản super_admin cũng đăng nhập được Monitor và xem mọi dữ
liệu, kể cả giấy tờ thật: chỉ cấp cho người trong đội.

### 2.5 Mở web

Web 12008 đọc được hồ sơ thật. Chỉ mở trong mạng nội bộ hoặc VPN, hoặc đặt sau reverse proxy HTTPS đang dùng. Đừng mở thẳng ra
Internet. Người dùng vào `http://<server>:12008` (không qua Monitor).

### 2.6 Chạy thử trước khi giao cho đội

- [ ] Một ca thật đủ luồng: tạo ca → duyệt kế hoạch → AI sửa → duyệt bản sửa → build → chạy kiểm → nhánh `agent/<mã ca>` lên
      GitHub, có link Mở PR.
- [ ] Xem lượt: dán một mã `req_…` vào ô tìm nhanh, mở được Tái hiện lượt / Nội dung trợ lý điền; Ca test chạy được một bộ ca.

Đến nay mới có test tự động (agent và backend là bản giả, kể cả một ca đầu-cuối qua API); chưa ai xem giao diện trên trình duyệt và
chưa chạy ca thật trên server.

### 2.7 Dữ liệu

Mỗi ca gửi chữ OCR và ảnh giấy tờ thật của req lên Claude qua tài khoản cắm vào server. Đơn vị phải cho phép trước khi dùng.

## 3. Giới hạn đã biết

- **Không có thông báo chủ động** (email / chat) khi ca chờ duyệt: người dùng phải mở web 12008. Khung duyệt chờ tối đa 60 phút.
- Cập nhật code về sau: `setup.sh update` kéo `main` của `auto-test-for-hcc` (mục B7), chạy khi dịch vụ rảnh.
