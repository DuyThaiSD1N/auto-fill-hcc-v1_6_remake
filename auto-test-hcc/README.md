# auto-test-hcc

Web Auto test (cổng 12008: Agent tự sửa, Xem lượt, Ca test) và dịch vụ agent (cổng 12009). Tách riêng khỏi `auto-fill-hcc-backend`, nên bản BE dán đè không xoá
mất phần này.

Hai chế độ chạy lại (chọn ở form tạo ca, `settings.mode`):

- **Cổng thật (`portal`, khôi phục 14/12/2026, mặc định trên web):** bot Chromium mở cổng cùng extension Auto Fill, người dùng chỉ
  đăng nhập VNeID; bot tự vào thủ tục qua panel, điền 5 lần. Bot KHÔNG được nộp hồ sơ (lớp chặn nộp trong `agents/browser.py`, không
  gỡ, không thêm cờ tắt). Mỗi lần chạy ghi **từng bước** (`PortalBot.step`: thời điểm, trang đang mở bỏ query, dòng trạng thái panel,
  ảnh khung nhìn `replay/<lượt>/run<n>_step<k>.png`, tối đa 40 ảnh / lần) vào `run<n>_steps.json` và `run["steps"]`; web hiện dòng
  thời gian từng bước, bấm "Ảnh" xem cổng lúc đó (API `/agent-api/jobs/{id}/steps/{lượt}/{n}/{k}`). **Máy không tự chấm**: chạy kiểm
  xong ca dừng ở bước "Xem kết quả" (approval `kind: "result"`), người xem kết luận Đạt (giữ bản sửa) / Chưa đạt, làm lại theo ghi chú
  (vòng cuối: kết thúc Cần người xem, để lại code) / Chưa đạt, hoàn tác và dừng; tiêu chí trọng tài + field hồi quy chỉ là gợi ý. Không
  tự kết luận "không tái hiện" trước khi sửa. Bản sửa extension chạy kiểm luôn trên cổng (đánh dấu `extensionStale` để nạp lại), không
  build backend. Mỗi lúc chỉ một ca cổng thật (một hồ sơ Chromium / cổng CDP, `Service.active_portal`). Trợ lý chưa chạy được trên cổng
  thật (bị chặn ở tạo ca). Xem bot qua noVNC `/vnc/` (vé super_admin) hoặc trình chạy bot trên máy người dùng (`runner/bot_runner.py`,
  `agents/runner_hub.py`).
- **Gọi backend (`api`):** như từ 18/11/2026 — gọi backend thử với giấy tờ của req (OCR mới mỗi lần) và chấm tự động trên các trường
  backend trả. Tab "Kết quả điền" hiện trường nào nhận giá trị gì trên form mô phỏng (`web/src/simulations`), có "Lượt gốc (req)" để so.
  Bản sửa extension ở chế độ này chỉ kiểm bằng test node + người duyệt, kết thúc "Đã sửa extension, cần thử trên cổng".

- **Theo dõi trên Chrome (14/12/2026):** không bot, cán bộ tự làm trên dichvucong bằng bản clone trợ lý
  `tro-ly-nguoi-dan-extension-theo-doi/`. Trang chi tiết ca có khối "Theo dõi trên Chrome": cấp mã `<mã ca>.<bí mật>` (server chỉ
  lưu băm, cấp lại thì mã cũ hết hiệu lực), dán vào Cài đặt của clone; clone gửi từng bước (`POST /agent-api/watch/steps`, header
  `X-Watch-Code`, multipart meta / conv / screenshot JPEG ≤ 2 MB / frame×6) vào `runs/<ca>/watch/step<k>.json|.jpg|_frame<n>.html.gz`,
  tách khỏi job.json nên ca đang chạy hay đã xong đều nhận. Web đọc `GET /agent-api/jobs/{id}/watch` mỗi 5 giây. nginx mở
  `client_max_body_size 30m` riêng cho đường này. Chưa nối vào vòng sửa (agent chưa đọc nhật ký này, chạy kiểm vẫn theo chế độ đã chọn).

Lỗi OCR (máy đọc chữ sai) không sửa: agent bỏ qua và báo cáo (người dùng chốt lại 14/12/2026).

Đội tester đọc [KE-HOACH.md](KE-HOACH.md): cách bật hệ thống, cách chạy một ca, kịch bản kiểm thử. Team F19 cài máy mới theo [HUONG-DAN-F19.md](HUONG-DAN-F19.md). Cài lên server production theo [HUONG-DAN-SERVER.md](HUONG-DAN-SERVER.md) mục B. File này dành cho người sửa code.

## Web 12008 là server riêng (từ 06/12/2026)

Người dùng đổi ý ngày 06/12/2026: Auto test KHÔNG nằm trong Monitor nữa (bỏ nhóm menu Auto test, proxy `/agent-api/`, `AGENT_URL` của
`monitor-fe`), mà là một server riêng: web 12008, mã ở repo `dev-f19/auto-test-for-hcc`. Đừng nối lại vào Monitor nếu người dùng không yêu
cầu. Web có thanh bên với 3 mục, mỗi màn một đường dẫn (`web/src/router.ts`, `web/src/lab/LabApp.tsx`):

| Mục | Đường dẫn | Mã |
| --- | --- | --- |
| Agent tự sửa | `/agent`, `/agent/<mã ca>`, `?req=<mã req>` mở sẵn form, `?filter=handoff` mở mục Chờ dev | `web/src/lab/auto/` |
| Xem lượt (Tái hiện lượt + Nội dung trợ lý điền) | `/replay`, `/replay/<req>` (thêm `?tab=files` hoặc `?tab=raw`), `/fill/<req>` | `web/src/lab/tools/` |
| Ca test (Bộ ca + Lần chạy + Cấu hình ghi) | `/suites`, `/runs`, `/runs/<số>`, `/config` | `web/src/lab/tools/` |

Xem lượt / Ca test gọi `/agent-api/lab/*` (`agents/lab.py`). Ô tìm nhanh trên thanh trên nhận mã `req_…` và mở Xem lượt. Nút "Xem lượt"
ở bảng kết quả chạy lại mở lượt trên backend thử trong chính web này (trước đây nhảy sang Monitor 12007). Hai lớp CSS trùng tên giữa
`lab.css` và `tools/tools.css` đã đổi: `lab-dot` / `lab-step` của bảng kết quả thành `fix-dot` / `fix-step`.

Tab "Tệp & OCR" (01/12/2026) trong màn kết quả, cạnh "Mô phỏng form": bấm một ô Lần N → danh sách tệp gốc · xem PDF / ảnh ·
thông tin tệp + văn bản OCR của ĐÚNG lần chạy đó (mỗi lần OCR mới nên mỗi lần một bản). API: `/agent-api/jobs/{id}/files`,
`/files/{index}` (ghi nhật ký truy cập lab), `/runs/{phase}/{n}/ocr` (tách `run<n>_ocr.txt` theo tiêu đề `===== <tệp> =====`).
Tệp gốc + `ocr.txt` lượt gốc được giữ thêm ở `runs/<job>/case/` (`orchestrator.keep_case_files`) vì khu làm việc xoá chứng cứ
ca cũ khi ca sau bắt đầu; job tạo trước bản này mà khu làm việc đã xoá thì tab báo không còn tệp gốc.

Hai bố cục: monorepo (thư mục này cạnh `auto-fill-hcc-backend/`; máy local và server cài từ `dev-f19/auto-test-for-hcc`) và repo
backend `dev-f19/auto-fill-hcc-backend` nhánh `auto-fix` (cách cài cũ 23/11–06/12/2026, thư mục này nằm trong gốc repo backend).
`config.BE_REPO_LAYOUT` tự nhận ra; bố cục repo backend luôn dùng khu làm việc vì không có code extension. Server cài bằng
`deploy/setup.sh` cũng bật khu làm việc với monorepo (trừ khi server.env ghi `AUTOTEST_WORKSPACE=0`).

## Khu làm việc, ca hồi quy, nhánh PR (mặc định trên máy local, từ 17/11/2026)

1. **Khu làm việc** (`agents/workspace.py`, thư mục `~/.autotest-hcc/workspace/`, đổi bằng `AUTOTEST_WORKSPACE_DIR`): phải nằm NGOÀI mọi repo git, nằm trong repo thì Claude lấy repo đó làm gốc và agent đọc nhầm code / chứng cứ (lỗi 17/11, `workspace.prepare` nay chặn). Mỗi ca, agent sửa trong một cây code sạch, KHÔNG phải thư mục
   làm việc của người phát triển. Ba repo thật được clone riêng (`dev-f19/auto-fill-hcc-backend`, `…/auto-fill-hcc-extension`,
   `…/tro-ly-nguoi-dan-extension`) và đặt về tag release mới nhất, tức bản đang chạy production: `v20*`, `autofill-v*`, `handfree-v*`.
   Ép ref khác bằng `AUTOTEST_BE_REF` / `_EXT_REF` / `_TROLY_REF`.
   - Đầu ca: lưu phần ca trước để lại vào `runs/<ca trước>/workspace-left.patch`, dọn sạch, đặt lại tag, xoá chứng cứ của ca khác khỏi khu
     làm việc. Extension trong khu làm việc trỏ backend thử; hai file đó codeguard cấm sửa nên không bao giờ vào commit.
   - Backend thử: `deploy/compose.local.yml`, `127.0.0.1:12025`, project `auto-test-hcc-be`, image `autofill-hcc-be:autotest`, service
     `autotest-app`. Không đặt tên `app`, vì trùng alias với stack 12005. Dùng chung Mongo local nên tài khoản test như cũ. 12005 của người
     phát triển và 12015 (stack toàn trình) không bị đụng. Cây khu làm việc đổi thì `verify.ensure_stack` build lại trước khi chạy lại req.
   - Baseline test khoá theo commit git, nên mọi ca cùng tag dùng chung một baseline.
   - **Chạy nhiều ca cùng lúc** (từ 06/12/2026): dịch vụ có `AUTOTEST_SLOTS` luồng (mặc định 3, trần 5, đặt trong `server.env`).
     Mỗi luồng một khu làm việc + một backend thử riêng: luồng 1 giữ nguyên `~/.autotest-hcc/workspace`, 12025, project
     `auto-test-hcc-be`, image `autotest`; luồng k ≥ 2 dùng `workspace-<k>`, cổng `12024+k`, project `auto-test-hcc-be-<k>`, image
     `autotest-<k>`, `runs/_stack-<k>.json`, `runs/_backend_data-<k>` (`config.slot_*`, `-p` ở `verify._compose`). Luồng mới clone
     mượn object của luồng 1 (`--reference-if-able … --dissociate`), lần đầu build image có cache nên nhanh. Agent của luồng này bị
     cấm đọc / sửa khu làm việc luồng khác (`claude_runner`). Chỉ máy local có khu làm việc mới chạy song song; kiểu cũ
     (`AUTOTEST_WORKSPACE=0`), server (`compose.server.yml`) và khi đặt `AUTOTEST_BACKEND` thì một luồng.
   - Mỗi ca chạy trong một **tiến trình con** `python agents/orchestrator.py <mã ca> run|revert|recover` với `AUTOTEST_SLOT` = luồng
     (`server.Service._run_child`), log ở `runs/<ca>/worker.log`; mật khẩu tài khoản chạy lại đi qua stdin, không ghi đĩa. Khi tiến
     trình con chạy, chỉ nó ghi `job.json`; server đọc lại file để trả web và gửi lệnh xuống `runs/<ca>/control/`: `stop` (dừng),
     `verdict.json` (duyệt kế hoạch / bản sửa — tiến trình con chỉ nhận khi đúng khung, vòng, bản đang chờ: `deliver_verdict`).
     `control/worker.json` giữ PID: tắt dịch vụ không giết ca, khởi động lại thì nhận lại tiến trình còn sống (`Service._resume`),
     tiến trình đã chết thì chạy `recover` trên đúng luồng của ca. Ca còn xếp hàng lúc tắt dịch vụ thì báo lỗi, phải tạo lại (mật
     khẩu chỉ ở RAM). Hai ca cùng req không chạy cùng lúc (xoá cache OCR của nhau); hai ca cùng tài khoản thì dùng chung mật khẩu
     tài khoản bóng (`Service.shadow_credentials`). Hoàn tác bản sửa chạy đúng luồng giữ code của ca (`slot_tasks`).
2. **Ca hồi quy** (`agents/regression_case.py`, `regression/`): ca đạt có đụng backend → ca ẩn danh trong `regression/cases`, chỉ khi phát lại
   đạt trên bản sửa. Mỗi bản sửa sau phải giữ đạt các ca đang đạt (`verify.compare_regression`). Chạy được trong CI, xem
   [regression/README.md](regression/README.md).
3. **Nhánh PR** (`publish.push_components`): bản sửa đạt → nhánh `agent/<mã ca>` trên đúng repo thật của phần bị sửa, dựng trên tag release,
   kèm link "Mở PR" trên web. Không tạo PR bằng token, không bao giờ push lên main. Tắt bằng `AUTOTEST_WORKSPACE_PUSH=0`.
4. **Agent chỉ thấy khu làm việc** (`claude_runner`): repo của người phát triển bị chặn cả Read lẫn Edit. Prompt đưa đường dẫn chứng cứ
   tuyệt đối trong khu làm việc. OCR + kế hoạch từng lần chạy lại được chép sang `<chứng cứ>/../replay/<lượt>/` (`_share_replay`).
5. **Sửa cho Auto Fill hay Trợ lý hồ sơ** (`settings.target`): Trợ lý hồ sơ (mặc định khi req là lượt trợ lý) báo hội đồng đây là kênh
   handfree; bản sửa đụng phần trợ lý thì chạy thêm `tests/handfree` và so với trước khi sửa.

Quay về kiểu cũ (sửa thẳng repo người phát triển, build `compose.prod.yml`, 12005): `AUTOTEST_WORKSPACE=0`. Server (cách B) mặc định kiểu cũ.

## Biến môi trường

Dịch vụ đọc thêm `auto-test-hcc/server.env` (gitignore) nếu có.

| Biến | Server trolyhoso | Việc |
| --- | --- | --- |
| `AUTOTEST_SOURCE_MONGO_URI`, `_SOURCE_DB`, `_SOURCE_UPLOADS` | Mongo production (tài khoản `read`), uploads production | Nguồn req, chỉ đọc. Có biến này là chế độ server |
| `AUTOTEST_SOURCE_SSH`, `_SOURCE_SSH_KEY`, `_SOURCE_TUNNEL` | (máy local đọc trolysoao) `nlp@<ip-trolysoao>`, khoá riêng, `12024:127.0.0.1:12004` | `remote.py`: đường hầm tới Mongo + tải tệp qua `deploy/read-uploads.sh`. Vẫn là chế độ local |
| `AUTOTEST_ARCHIVE_URL`, `_USER`, `_PASSWORD` | kho "Quản lý nội bộ" (tài khoản viewer, chỉ trong server.env) | `archive.py`: req mà production đã xoá sau ~30 phút thì lấy từ kho (`/api/runs/<mã req>`, tệp theo sha256) |
| `AUTOTEST_PUBLISH_WEB` | `12018:127.0.0.1:12008` | Đường hầm ngược đưa web lên server; dịch vụ ghi PID ở `runs/_tunnel_pids.txt`, khởi động thì dọn đường hầm mồ côi |
| `AUTOTEST_BACKEND`, `AUTOTEST_TEST_MONGO_URI` | 127.0.0.1:12015, Mongo 12014 | Backend thử: chạy lại, xoá cache OCR, đọc trace |
| `AUTOTEST_COMPOSE_FILE` | `deploy/compose.server.yml` | Build backend thử. `config.server_problems()` chặn khởi động nếu thiếu hoặc là `compose.prod.yml` |
| `AUTOTEST_AUTH_BACKEND` | backend production | Kiểm super_admin của web |
| `AUTOTEST_EXTENSION_BACKEND` | `http://localhost:12015` | `workspace.point_extension` trỏ extension khu làm việc về backend thử |
| `AUTOTEST_GIT_REMOTE` | `origin` | `publish.py` commit bản sửa đạt lên nhánh `agent/<mã ca>` bằng index tạm, không đụng thư mục làm việc |
| `AUTOTEST_DENY_READ_DIRS` | `/opt/autofill-hcc` | Agent không được Read, dù ngoài repo |
| `AUTOTEST_DEVS`, `AUTOTEST_TESTERS` | tên đăng nhập, cách nhau dấu phẩy | Vai trong Agent tự sửa (mục Hai vai tester / dev). Đặt `AUTOTEST_DEVS` thì ai không có tên là tester; không đặt biến nào thì ai cũng là dev |
| `AUTOTEST_HOLD_TIMEOUT_MIN` | 120 (mặc định) | Ca đang giữ (bước lỗi chờ Chạy lại, hoặc Tạm dừng) chờ tối đa bấy nhiêu phút rồi làm như trước khi có nút (mục Giữ ca) |

| Thư mục | Nội dung |
| --- | --- |
| `web/` | Trang web, chạy trong Docker. `src/lab/auto/` là tab chính, `src/lab/Results.tsx` là tab Kết quả điền. |
| `agents/` | Dịch vụ điều phối, chạy trên máy host vì cần `claude`, repo và `docker`. |
| `runs/` | Dữ liệu từng job. Có giấy tờ, đã gitignore, không commit. |

## File trong `agents/`

| File | Việc |
| --- | --- |
| `server.py` | API, xác thực super_admin, hàng đợi + nhiều luồng chạy song song (mỗi ca một tiến trình con) |
| `orchestrator.py` | Máy trạng thái của một job; chạy như tiến trình con của một ca (`child_main`, đọc lệnh ở `control/`) |
| `claude_runner.py` | Chạy agent bằng `claude -p`, giới hạn tool và phạm vi sửa |
| `roles.py` | Prompt và schema từng vai |
| `scoring.py` | Chấm tiêu chí, dò hồi quy |
| `codeguard.py` | Ảnh chụp, hoàn tác, phạm vi sửa, quét dữ liệu thật trong patch |
| `verify.py` | Test BE, test extension, build Docker, healthz |
| `evidence.py` | Gom chứng cứ của req từ Mongo local |
| `replay.py` | Đăng nhập backend, xoá cache OCR, chạy lại req qua `/api/v2/process` (điền hoặc đính kèm) |
| `publish.py` | Commit bản sửa đạt lên nhánh `agent/<mã ca>` (mỗi repo thật một nhánh), push, link mở PR |
| `workspace.py` | Khu làm việc: clone riêng, đặt tag release, dọn sạch, trỏ extension sang backend thử |
| `regression_case.py` | Dựng ca hồi quy ẩn danh từ một lượt chạy lại đạt |
| `remote.py` | Đọc req từ server qua SSH (đường hầm Mongo + `deploy/read-uploads.sh`) |

| Thư mục ngoài `agents/` | Việc |
| --- | --- |
| `regression/` | `run.py` + `harness.py` phát lại ca hồi quy trên một cây backend bất kỳ; `cases/` bộ ca; `ci/regression.yml` mẫu CI |
| `deploy/` | `compose.local.yml` (backend thử local), `compose.server.yml` + `setup.sh` (cách B), `read-uploads.sh` (cách A) |

Job "Thêm thủ tục mới" (`devjob.py`, tab cùng tên trên web) đã gỡ ngày 2026-11-09. Job cũ loại này trong `runs/` vẫn nằm trên đĩa
nhưng dịch vụ không nạp lên web.

## Test lượt đính kèm (từ 17/11/2026)

Web nhận cả mã req của lượt đính kèm (mã hỗ trợ extension hiện sau khi đính), tự nhận loại lượt, không có ô chọn.
Đưa mã lượt điền thì ô tra req gợi ý các lượt đính kèm cùng hồ sơ (`traces.kind=attach` cùng `dossier_id`).

- `evidence.lookup` / `collect` nhận `kind=attach` từ Mongo nguồn và kho lưu trữ (`runs.attach`). Lượt extension tự đính
  (`clientAttachmentCase`) bị từ chối: không có kế hoạch backend để chạy lại. Chứng cứ thêm `attach_plan.json` (kế hoạch, tệp #n
  kèm số trang đếm bằng PyMuPDF / pypdf, `splitDocuments`, `portalRows` = dòng extension đọc trên cổng lúc đó).
- Kế hoạch quy thành **ô ảo** (`scoring.attach_fields`) đặt vào `fields`, nên bảng ô × lần, tiêu chí của trọng tài, hồi quy và
  độ giống lượt gốc dùng nguyên máy chấm của lượt điền. Khoá: `dòng: <tên dòng>` (giấy + trang `[#tệp:trang]`), `loại: <detectedType>`,
  `tệp #n` (trang nào vào dòng nào), `tổng: số mục | trang thiếu | trang trùng | lỗi`. Dòng extension tự thêm mang tên giấy LLM đặt
  gom chung khoá `dòng: Thêm mới` để khoá không đổi giữa các lần chạy.
- Chạy lại: `replay.run_once` gửi `/api/v2/process` với `action=attach`, bỏ `sessionId` / `dossierId`, giữ `attachmentContext`,
  `splitDocuments`; bỏ `replaceFiles` (tệp nén cỡ MB) khỏi kết quả, kế hoạch từng lần ở `replay/<lượt>/run<n>_plan.json`.
- Ca đính kèm không sinh ca hồi quy: bộ phát lại thay tệp bằng ảnh giả 1 trang, planner lại chia giấy theo trang của tệp thật.
- Tab "Kết quả đính kèm" dựng bảng thành phần hồ sơ từ kế hoạch từng lần (`AttachSimulation`), có cả lượt gốc.
- Chưa làm: lượt đính kèm của Trợ lý hồ sơ.

## Thủ tục có thanh tra (điền đợt 2, từ 26/11/2026)

Thủ tục khai `"secondPass"` trong `app/procedures/registry.py` có lớp thanh tra (`app/pipelines/<pipeline>/thanh_tra/`, khung
`_shared/thanh_tra`, `app/second_pass`): sau lượt điền đầu, thanh tra đọc lại OCR độc lập, toà án xử chỗ lệch, bản vá ghi lại vài ô.

- `evidence.second_pass_kind` đọc cờ trong registry (khớp `PROCEDURES` thật), `thanh_tra_info` gắn `case.thanhTra` = {has, kind,
  dir, ran, patched, outcomes}. Lượt gốc có `process_requests.second_pass` thì chứng cứ thêm `second_pass.json` (bản vá + biên bản),
  `fields_dot1.json` (lượt điền đầu), còn `fields.json` là giá trị CUỐI (`scoring.merge_patch`).
- Chạy lại: `replay.second_pass_options` chỉ khai `fillSupports` secondPass* khi lượt gốc có chạy thanh tra (lượt gốc không chạy thì
  bỏ, cho giống). `wait_second_pass` đọc collection `second_pass` của backend thử (≤ 90 s), `apply_second_pass` ghép bản vá vào
  `response.fields`, giữ `firstPassFields`, ghi `run<n>_second_pass.json`. Bảng `reproduce.json` có `dot1` / `originalDot1` ở ô bị vá.
  Máy chấm trên giá trị cuối. Lần chạy không có kết quả thanh tra thì web cảnh báo.
- Backend thử bật `SECOND_PASS_ENABLED=true` (mọi tài khoản, hạn 60 s, 10 lượt song song) trong `deploy/compose.local.yml` và
  `compose.server.yml`. Khoá stack gồm cả nội dung file compose (`verify._stack_key`) nên đổi env là tự dựng lại. Kiểu cũ
  (`AUTOTEST_WORKSPACE=0`, chạy lại trên 12005) không bật thanh tra.
- Hội đồng: thêm vai `thanh_tra` ("Soát thanh tra", `roles.THANH_TRA_ANALYST`), cause `thanh_tra`, mục "Lớp thanh tra" + quy tắc cân
  bằng trong `roles._thanh_tra_note`: lượt điền đầu là nguồn chính, thanh tra là lưới an toàn; lượt đầu đúng mà thanh tra đổi sai →
  sửa thanh tra; lượt đầu sai → sửa lượt đầu, không vá thanh tra để chữa lỗi gốc; không sửa cả hai cho một ô; thanh tra phải đọc giấy
  độc lập. Trọng tài ghi `balance`.
- Bản sửa trong `thanh_tra/` không sinh ca hồi quy (lượt soát chạy nền với context rỗng, bộ phát lại chỉ phát lượt đầu).

## Tốc độ họp (27/11/2026)

Đo 11 ca 7–17/11: vòng độc lập 30–70 s, phản biện 40–107 s (~1,5 USD), trọng tài Opus 50–280 s. Người phản biện mở lại cả hồ sơ
(8–21 lượt tool) và mọi người phải viết lại nguyên ý kiến, nên vòng phản biện chậm; khi cả hội đồng cùng một nguyên nhân ≥ 80 % thì
vòng này chưa lần nào đổi kết luận. Đã đổi:

- `Orchestrator._debate_skip_reason`: mọi thành viên cùng một cause (khác `unknown`), độ tin cậy ≥ `_NO_DEBATE_CONFIDENCE` (80) thì
  bỏ phản biện, kể cả khi cause sửa được; `rounds[].debate.consensus = True` và trọng tài nhận `roles._CRITIC_CHECKS` để tự soát.
  Ý kiến khác nhau hoặc có người dưới 80 % thì vẫn phản biện như cũ.
- `REVIEW_SCHEMA` chỉ bắt `cause / confidence / summary / stance / rebuttal`; `evidence` chỉ ghi bằng chứng mới, `proposal` khi đổi.
  Người phản biện chỉ mở đúng file / dòng nghi ngờ.
- Trọng tài nhận sẵn danh sách khoá field hợp lệ (`scoring.known_fields`), khỏi mở `reproduce.json` để tra và bớt trượt vòng vì sai khoá.
- Lập lại kế hoạch theo góp ý: tiếp phiên cũ của trọng tài (`rounds[].decision.sessionId`, `roles.replan_prompt`), chỉ gửi góp ý; tiếp
  phiên lỗi thì lập lại từ đầu như trước.
- Mỗi ý kiến / quyết định ghi `seconds`, log "Xong sau N giây" theo từng thành viên, để đo lại về sau (`_public_opinion` bỏ trường này
  khỏi prompt của agent khác).

## Giao diện hộp thư + hội thoại (14/12/2026)

Người dùng chốt giao diện kiểu trợ lý phản hồi khách hàng. Trang Agent tự sửa (`web/src/lab/auto/AutoTest.tsx`) chia hai cột: trái
là hộp thư phản ánh (`Inbox`: tìm, lọc, chấm "Cần anh xử lý" theo `needsMe`), phải là hội thoại của ca đang mở. `JobDetail.tsx`
có hai kiểu xem lưu ở localStorage `autotest.agent.layout`: **Hội thoại** (`ChatView`, mặc định) dựng luồng tin từ dữ liệu ca có sẵn
(`chatThread`: phản ánh → điền lại → hội đồng → kết luận → người duyệt → sửa → test → chạy kiểm → kết quả; phần kỹ thuật nằm trong
"Xem chi tiết" của từng tin), thẻ đang chờ (giữ ca, chờ người, duyệt kế hoạch, feedback, duyệt bản sửa / kết quả trên cổng) ở cuối
luồng, ô trả lời dưới cùng dùng chung cho thẻ đang chờ (`NoteCtx`; nút gửi = làm lại / lập lại theo góp ý, `sendActionOf`); **Kỹ
thuật** là trang cũ đầy đủ. Không đổi API của dịch vụ.

Form "Phản ánh mới" không còn chọn "Cổng thật" / máy chạy Chromium của bot (người dùng yêu cầu 14/12/2026: phần trên cổng cán bộ
tự làm trên Chrome của mình, theo dõi qua bản clone trợ lý). Ca mới luôn chạy lại bằng cách gọi backend thử (`mode: "api"`); code
chế độ cổng thật của dịch vụ vẫn giữ, ca cũ vẫn xem được.

## Lỗi chậm (14/12/2026, ngưỡng 60 giây)

Trước đây máy chỉ chấm đúng / sai, nên ca "đính kèm chậm" chạy lại ra đúng là kết thúc "Không tái hiện". Nay:

- `evidence.collect` ghi `timing.json` vào hồ sơ ca (`scoring.timing_brief` từ `trace_steps` của backend): tổng thời gian người dùng
  chờ backend, thời gian riêng từng nhóm (nhận tệp / máy đọc chữ / AI / xử lý sau), các bước và span lâu nhất, từng lần gọi AI (ms,
  số lần thử), từng tệp OCR (số trang, cache), cỡ từng tệp. Chỉ đo BACKEND: thời gian extension tải tệp lên cổng không có ở đây.
- Mỗi lần chạy lại có `timing` (`replay.read_trace` → `scoring.run_timing`), cùng `ms` gọi HTTP.
- Ngưỡng chậm `SLOW_S` = 60 giây (`config.py`, đổi bằng `AUTOTEST_SLOW_S`). Brief của ca có mục "Thời gian" (lượt gốc + các lần
  chạy lại, bao nhiêu lần quá ngưỡng); ca chậm hoặc người dùng báo "chậm / lâu / treo…" thì kèm luật đọc số đo.
- Nguyên nhân mới `cause=slow`. Trọng tài: chậm do code (OCR cả tệp khi chỉ cần vài trang, gọi AI thừa / tuần tự, không nén tệp…)
  thì `fix_code` với tiêu chí bắt buộc `{"field": "thoi_gian_cho_giay", "op": "at_most", "expected": "60"}` kèm tiêu chí giữ đúng
  kết quả; chậm ở máy đọc chữ / máy AI / mạng, hoặc chỉ lượt gốc chậm còn chạy lại bình thường thì `report_only` kèm số đo.
- `thoi_gian_cho_giay` (`scoring.TIME_FIELD`) là ô ảo: máy chấm trên số giây chờ từng lần chạy lại, không vào bảng field, không
  tính hồi quy. Web hiện "Thời gian chờ: lượt gốc … · chạy lại …" trong tin chạy lại, số quá ngưỡng tô đỏ.
- Lưu ý khi đọc: các lần chạy lại OCR mới mỗi lần và chạy 2 lần song song nên có thể chậm hơn lượt gốc trúng cache.

## Không chạy lại trước khi họp (14/12/2026)

Người dùng chốt: lỗi đã xem qua nhật ký theo dõi trên Chrome nên ca KHÔNG chạy lại giấy tờ trước khi họp; vẫn chạy kiểm N lần
sau khi sửa để máy chấm. Form bỏ ô "Chạy lại trước khi họp" (luôn gửi `reproduce: false`), `server.CreateJob.reproduce` mặc định
`False` (gọi API vẫn bật được). Không có lần chạy lại thì bước kiểm trước (`_precheck_runs`) chấm tiêu chí trên lượt gốc, kèm
thời gian chờ lượt gốc cho `thoi_gian_cho_giay`; brief có mục "Không chạy lại trước khi họp" dặn hội đồng dựa vào lượt gốc +
nhật ký theo dõi, acceptance phải trượt trên `fields.json`.

## Agent đọc nhật ký theo dõi trên Chrome (14/12/2026)

Trước mỗi lần dựng brief (họp, trọng tài, agent sửa, vá CI), `Orchestrator._case_brief` gọi `evidence.watch_bundle` chép
`runs/<ca>/watch/` (bước bản clone trợ lý gửi về) sang `<hồ sơ ca>/watch/` — thư mục job nằm ngoài cây agent đọc được:
`watch.json` (`evidence.watch_digest`: các bước theo số thứ tự, giây từ đầu / từ bước trước; `actions` = steplog các bước gộp, bỏ
trùng, có `gapS`; tóm tắt bước lỗi / kẹt, khoảng lặng quá `SLOW_S` giữa các bước và giữa các thao tác), ảnh `step<k>.jpg`, bản chụp
HTML `step<k>_frame<n>.html` (giải nén, cắt ở 400.000 ký tự). Cán bộ có thể vẫn đang làm nên chép lại mỗi lần, chỉ chép tệp
chưa có. Brief có mục "Nhật ký theo dõi trên Chrome" (`roles._watch_note`): đây là cổng thật + extension trợ lý, dùng làm bằng
chứng cho cause=extension / not_a_bug và chậm phía trình duyệt; có khoảng lặng quá ngưỡng thì tự kèm luật lỗi chậm.

## Cách xem cho tester (từ 26/11/2026)

Trang job có nút "Dễ hiểu / Đầy đủ kỹ thuật" (`localStorage` `autotest.agent.view`, mặc định Dễ hiểu). Khung "Tóm tắt dễ hiểu"
(`PlainSummary`): sơ đồ đường đi dữ liệu tô bước gây lỗi (theo cause của trọng tài, chưa có thì số đông hội đồng), kết luận,
thanh tra, kết quả trước / sau sửa, việc tiếp theo, giải thích từ ngữ. Chữ đời thường lấy từ `plain` của trọng tài
(`DECISION_SCHEMA`, bắt buộc) và agent sửa (`FIX_SCHEMA`), kết luận ghi `report.plain`. Chế độ Dễ hiểu thu gọn ý kiến hội đồng,
file, patch, từng bộ test vào mục mở được (`Tech`).

Lý do lỗi / lý do sửa tách từng ý (người dùng yêu cầu 10/12/2026): trọng tài bắt buộc trả `plainError` (lỗi gì), `plainCause`
(vì sao lỗi), `plainFix` (xử lý thế nào và vì sao; không sửa thì vì sao không sửa, ai cần làm gì), `plain` còn là một câu tóm tắt;
agent sửa bắt buộc `plain` (đã sửa gì, kiểu trước / sau) và `plainWhy` (vì sao sửa như vậy là đúng và an toàn). Cả hai nhận chung
quy tắc viết `roles._PLAIN_STYLE` (tên bước cố định, danh sách từ cấm, ví dụ tốt / dở). Web hiện thành từng dòng có nhãn
(`explainRows` trong `JobDetail.tsx`) ở khung Tóm tắt, thẻ trọng tài, khung duyệt kế hoạch và duyệt bản sửa; ca cũ chỉ có `plain`
thì hiện như trước. `finish_job` chép các trường này vào `report`, và `fixPlain` / `fixWhy` chỉ khi ca `fixed`. Mô tả commit
thêm dòng "Nguyên nhân" và "Vì sao sửa vậy".

Ít chữ (người dùng yêu cầu 14/12/2026): `_PLAIN_STYLE` bắt mỗi trường plain* đúng một câu tối đa 20 từ (`plainCause`, `plainWhy`
tối đa 2 câu ngắn), không rào đón, không nhắc lại ý trường khác; `why` của tiêu chí, `balance` cũng là một câu lời thường; ý kiến
hội đồng 1-2 câu. Web: nhãn ngắn (Lỗi / Vì sao / Cách xử lý / Đã sửa / Vì sao sửa vậy), nhãn nguyên nhân bằng lời thường (không
mapper / LLM / OCR), mỗi ý chỉ hiện một chỗ ở chế độ Dễ hiểu (khung Tóm tắt; khung duyệt kế hoạch / bản sửa khi đang chờ; thẻ
trọng tài và thẻ bản sửa trong vòng không lặp lại; banner kết luận chỉ còn tiêu đề), câu hướng dẫn và trạng thái rút ngắn.

## Duyệt kế hoạch sửa (trước khi agent sửa code)

- Trọng tài chọn `fix_code` và tiêu chí chưa đạt trên code hiện tại thì `Orchestrator._await_plan` dừng ở giai đoạn `plan`, ghi
  `job.planApproval` (`round`, `revision`, `canRevise`, `timeoutMin`). Web hiện khung duyệt kế hoạch và gọi
  `POST /agent-api/jobs/{id}/plan` với `{round, revision, decision: approve | retry | reject, note}`.
- `approve`: agent sửa theo kế hoạch. `retry`: trọng tài lập lại kế hoạch có góp ý (`roles.arbiter_prompt(..., plan_notes, previous)`),
  rồi hỏi lại; tối đa `_PLAN_REVISIONS` (3) lần mỗi vòng, kế hoạch cũ lưu ở `rounds[].planHistory`. `reject` hoặc quá giờ: kết luận
  `not_approved`, chưa đụng dòng code nào. Kết quả từng lần duyệt ở `rounds[].planReviews`.
- API từ chối khi `round` / `revision` không khớp: trang cũ không duyệt nhầm kế hoạch đã lập lại.

## Hai vai tester / dev (06/12/2026, ĐÃ TẮT 07/12/2026)

Người dùng bỏ chia vai ngày 07/12/2026: máy không đặt `AUTOTEST_DEVS` / `AUTOTEST_TESTERS` nên mọi tài khoản là dev, một luồng như
trước. Code chia vai bên dưới vẫn còn nhưng không chạy tới (web ẩn nhãn vai và nút Feedback từ tester khi `split` = false).

Người dùng yêu cầu chia đôi luồng vì tester thường không có GitHub để đẩy nhánh bản sửa. Đăng nhập vẫn là tài khoản super_admin
của backend; dịch vụ phân vai theo tên đăng nhập (`config.account_role`, biến `AUTOTEST_DEVS` / `AUTOTEST_TESTERS` trong server.env).
`GET /agent-api/me` trả `{username, role: dev | tester, split, inbox}` (inbox = số ca chờ dev nhận); dịch vụ bản cũ không có API này
thì web coi là dev.

- **Tester**: tạo ca (mã req, lỗi, số lần chạy / vòng sửa), xem mọi ca và màn Auto test. Ở khung duyệt kế hoạch không có nút Đồng ý:
  ghi feedback rồi gửi `POST /plan` với `decision: handoff` (bắt buộc có `note`), hoặc yêu cầu lập lại / dừng. Không duyệt bản sửa,
  không hoàn tác; chỉ dừng được ca mình tạo khi dev chưa nhận. Ca của tester quá giờ duyệt kế hoạch thì tự chuyển dev (`handoff.auto`).
- **Gửi dev**: `_await_plan` trả `handoff` → `HandedOff` → `Orchestrator._handed_off` hoàn tác, build trả backend thử nếu vòng trước đã
  build, ghi `job.handoff` (`round`, `revision`, `note`, `by`, `at`, `auto`, `canRevise`, `claim`) + `job.resumeState` (`attempts`,
  `planNotes`), status `handoff`. Ca nhả luồng (không thuộc `_ACTIVE`), không chạy gì.
- **Dev nhận**: `POST /agent-api/jobs/{id}/claim` với `{decision: approve | retry | reject, note}` (chỉ dev). `reject` đóng ca ngay
  (`orchestrator.close_handoff`, `not_approved`). `approve` / `retry` dựng tài khoản chạy lại, ghi `handoff.claim`, xếp hàng việc
  `resume` (`python orchestrator.py <ca> resume`): dựng lại khu làm việc + chứng cứ, đọc lại `job.dir/replay/reproduce/runs.json`
  (không chạy lại, không họp lại), ghi quyết định vào `planReviews` (`claim: true`) rồi đi tiếp vòng đó: sửa → test → dev duyệt
  bản sửa → build → chạy kiểm. Dịch vụ khởi động lại khi ca dev vừa nhận còn chờ luồng thì ca trở về `handoff` (mật khẩu chỉ ở RAM).
- Chỉ dev: `approve` kế hoạch, `/approval`, `/revert`, `/claim` (`server.require_dev`). Web ẩn nút theo vai, dịch vụ vẫn tự chặn.
- Web 12008: cuối thanh bên trái có nút **Feedback từ tester** (dev, kèm số ca chờ nhận, hỏi lại mỗi 30 giây) mở
  `/agent?filter=handoff`; tester thấy vai của mình; nhãn Dev / Tester cạnh tên đăng nhập. Danh sách ca có mục **Chờ dev**, khung vàng
  của ca đã gửi có nút **Nhận feedback** ở cuối; đầu trang Agent tự sửa cũng có nút Feedback từ tester.

## Duyệt bản sửa

- Bản sửa qua test thì `Orchestrator._await_approval` dừng ở giai đoạn `approve` và ghi `job.approval` (vòng, file, `canRetry`,
  `timeoutMin`). Chưa build Docker. Web hiện khung duyệt và gọi
  `POST /agent-api/jobs/{id}/approval` với `{round, decision: approve | retry | reject, note}`.
- `approve`: build backend thử, chạy kiểm. `retry`: hoàn tác, góp ý vào `attempts[].gop_y_nguoi_duyet`, hội đồng đọc ở vòng sau
  (bắt buộc có góp ý, vòng cuối không cho). `reject` hoặc quá `AUTOTEST_APPROVAL_TIMEOUT_MIN` (60) phút: hoàn tác, kết luận `not_approved`.
- API từ chối khi `round` không khớp vòng đang chờ, để trang cũ không duyệt nhầm patch của vòng sau. Ai duyệt ghi ở `rounds[].approval.by`.
- Người duyệt sửa tay file trong lúc chờ thì mã build theo nội dung trên đĩa, giữ patch lúc duyệt ở `fix.approvedPatch` và cảnh báo.
- Không thêm cờ bỏ qua bước duyệt.

## CI trước khi đẩy GitHub (10/12/2026, chạy ngầm)

Người dùng yêu cầu: CI đỏ thì agent tự sửa lại rồi thử lại, bước này không hiện trên web. `_accept` gọi `_ci_gate` trước khi đẩy
(chỉ khi ca có đẩy, `_will_publish`): chạy các bước của `.github/workflows/ci.yml` mà kiểm tra lúc sửa chưa chạy — backend: smoke
import (`verify.smoke_import`) + `tests/handfree` (so mốc), cộng `tests/unit` + `tests/integration` khi code đã đổi sau kiểm tra
(lượt vá, sửa tay lúc duyệt); extension: `node --check` / JSON của file vừa đổi (+ test node khi đã vá). Đỏ so với mốc trước khi
sửa (mốc smoke / handfree đo nền trong `_measure_baselines` khi ca có đẩy) thì một lượt agent sửa với `roles.ci_fix_prompt`, tối
đa `CI_REPAIRS` (2) lượt; vá ra ngoài phạm vi / lộ dữ liệu thật thì bỏ lượt. Vẫn đỏ hoặc bước này lỗi thì trả file về đúng bản đã
duyệt (`_ci_restore`) và vẫn đẩy. Không đổi bước, không ghi nhật ký ca: chi tiết ở `runs/<ca>/ci.json` + `ci.log`; patch của vòng
cập nhật theo thứ đã đẩy. Lưu ý: lượt vá không build lại / không chạy lại trên backend thử.

## Hết vòng mà chưa đạt (Cần người xem)

- Mỗi vòng trượt vẫn hoàn tác để vòng sau làm lại từ code gốc, nhưng `_round_failed` giữ lại thay đổi của vòng đó trong
  `self.kept`. Hết vòng thì `_keep_last_fix` build trả Docker về code gốc trước, rồi đặt lại code của vòng trượt gần nhất và
  ghi `job.fix` với `unverified: true` để nút Hoàn tác bản sửa dùng được. Không build bản này.
- Không đặt lại khi: người duyệt đã bác vòng đó (`keep=False`), patch lộ dữ liệu thật của hồ sơ, hoặc file đã bị sửa sau khi hoàn tác.

## Giữ ca: chạy lại khi mất mạng, tạm dừng / tiếp tục (09/12/2026)

Trước đây bước nào gọi ra ngoài lỗi (thường do mất mạng) thì `run()` hoàn tác hết, ca `failed`, mất công họp và chạy lại. Nay
tiến trình con KHÔNG kết thúc ca mà giữ nguyên code đang sửa, backend thử, kết quả đã có (`Orchestrator._hold`, ghi `job.hold`:
`id, kind, step, error, options[{action, label}], since, timeoutMin, onTimeout`), web hiện khung vàng với các nút, người dùng bấm
thì ca chạy tiếp từ đúng chỗ đó. Status vẫn là `running`, ca vẫn giữ luồng.

| Bước lỗi | Bấm Chạy lại | Nút thứ hai / hết giờ không ai bấm |
| --- | --- | --- |
| Dựng khu làm việc, build backend thử đầu ca (`JobError`) | làm lại bước đó | hết giờ: ca `failed` như cũ |
| Thu thập chứng cứ (`evidence.CaseError`: Mongo, đường hầm SSH, kho lưu trữ) | làm lại bước đó | như trên |
| Hội đồng thiếu ý kiến (< 2 thành viên trả lời) | chỉ hỏi lại thành viên lỗi | như trên |
| Trọng tài (`AgentError` sau 2 lần thử) | gọi lại trọng tài, không họp lại | như trên |
| Agent sửa code (`AgentError`) | hoàn tác code sửa dở NGAY khi lỗi, rồi sửa lại từ đầu theo kế hoạch đã duyệt | như trên |
| Chạy lại / chạy kiểm có lần `status: error` (+ `replay.LoginError`) | chỉ chạy lại đúng các lần lỗi (`replay.replay(numbers=…)`), ghép với lần đã xong, ghi lại đủ `runs.json` | "Chấm luôn / đi tiếp với các lần đã chạy" = như cũ |
| Build backend thử với bản sửa | build lại | "Coi như vòng này trượt" = như cũ |
| Đẩy nhánh GitHub | chỉ đẩy lại repo lỗi (repo đã lên nhánh mà đẩy lại thì GitHub từ chối) | "Bỏ qua, không đẩy" = như cũ |

- Hết `AUTOTEST_HOLD_TIMEOUT_MIN` (120) phút không ai bấm thì làm đúng như trước khi có nút (cột thứ ba), nên ca không ai trông
  vẫn kết thúc. Bấm Dừng và hoàn tác lúc đang giữ thì `Stopped`, hoàn tác như mọi chỗ khác.
- Không giữ ca ở: vượt trần chi phí, agent sửa ngoài phạm vi, patch lộ dữ liệu thật, test đỏ, hoàn tác lỗi. Đó không phải lỗi mạng.
  Lần chạy lại mà mọi lần lỗi đều là HTTP 4xx (`orchestrator.permanent_error`, trừ 401/408/409/423/425/429) cũng không giữ: backend
  thử từ chối chính yêu cầu, chạy lại y vậy. `UNKNOWN_PROCEDURE` ở bước chạy lại trước khi sửa báo rõ "Backend thử không có thủ tục …".
- **Ca chờ người** (`server.waiting_for_people`, trả trong `GET /agent-api/me` → `waiting`): ca đang chờ duyệt kế hoạch / duyệt
  bản sửa / bước lỗi chờ Chạy lại. Thanh bên web hiện hộp "Ca chờ bạn bấm", tiêu đề tab có số đếm, thông báo trình duyệt (nút "Bật
  thông báo") khi có ca MỚI phải bấm. Tạm dừng do chính người bấm thì không báo.
- **Thời gian từng bước**: `Job.update` ghi `stageLog` [{stage, at}] mỗi lần đổi bước và lúc ca bắt đầu / chạy tiếp. `GET
  /agent-api/jobs/{id}` trả `stageEstimate` = trung vị bước đang chạy ở các ca cũ (`server.stage_estimates`, ≥ 3 mẫu, bỏ bước chờ
  người bấm). Trang ca hiện "bước này X · thường ~Y · đã chạy n/5 lần", quá 2 lần thường lệ + 1 phút thì tô vàng. Ca tạo trước
  09/12/2026 không có `stageLog` nên phải chạy vài ca mới thấy "thường ~".
- **Tạm dừng**: `POST /agent-api/jobs/{id}/pause` → `control/pause` → `request_pause` bật `job.pause_requested`, ghi
  `job.pauseRequest`. Ca dừng ở chỗ an toàn kế tiếp (`_pause_point`: đầu mỗi bước trong `_stage`, giữa hai cặp lần chạy lại qua
  `replay.replay(gate=…)` — tạm dừng xong thì đăng nhập lại, trước vòng phản biện). Bước đang chạy (agent, build, lần chạy lại) chạy
  cho xong. Không cho tạm dừng lúc đang chờ duyệt (không có gì chạy). Tạm dừng quá giờ thì tự chạy tiếp.
- **Bấm nút**: `POST /agent-api/jobs/{id}/resume` `{holdId, action: retry | continue}` → `control/resume.json` → `deliver_resume` chỉ
  nhận khi đúng `holdId` đang chờ và đúng lựa chọn của nó (trang cũ / bấm hai lần thì bỏ, ghi nhật ký). Không `holdId` + `continue`
  khi ca chưa kịp dừng = huỷ lệnh tạm dừng. Quyền như nút Dừng (`_require_control`).
- Chỉ giữ được khi tiến trình con còn sống. Dịch vụ tắt thì tiến trình con vẫn chạy và được nhận lại; máy tắt / tiến trình chết thì
  `recover_interrupted` hoàn tác như cũ.

## Kiểm tra trước khi tạo ca, thăm dò nhẹ, thời gian chờ người (09/12/2026)

- **Kiểm tra trước khi tạo ca**: `GET /agent-api/preflight?requestId=` (`server.system_checks` + `server.request_checks`) trả
  `{ok, checks[{key, label, status: ok | warn | bad, detail}]}`. Mục `bad`: lệnh claude, không backend thử nào trả healthz, Docker
  không trả lời (`docker info`, nhớ 30 giây), thiếu tệp gốc, req đang có ca khác, thủ tục không có pipeline đúng loại lượt trong code
  production của khu làm việc (`evidence.procedure_known`: đọc tĩnh registry, khớp `PROCEDURES` + `_PIPELINE` / `_ATTACH_PIPELINE`;
  key `-test` do registry sinh lúc chạy thì không kết luận). Mục `warn`: thiếu node, ổ đĩa dưới 5 GB, hết luồng rảnh (ca mới xếp
  hàng). Web hỏi khi tra xong mã req và khoá nút Bắt đầu nếu có mục đỏ; `POST /agent-api/jobs` chạy lại đúng các mục này và trả 400
  trước khi dựng tài khoản chạy lại. Không đổi gì trên máy (không dựng tài khoản, không build).
- **Thăm dò bằng ETag**: `GET /agent-api/jobs` và `GET /agent-api/jobs/{id}` trả `ETag`; web gửi lại bằng `If-None-Match`
  (`requestFresh` trong `web/src/lab/api.ts`), dữ liệu không đổi thì 304 rỗng, trang không dựng lại. Tab ẩn thì trang ca và danh
  sách ca nghỉ thăm dò (`usePageVisible`), hiện lại thì tải ngay; hỏi `/me` ở thanh bên vẫn chạy để còn báo trình duyệt. Đồng hồ
  trên trang tự đếm bằng `useNow` trong component nhỏ, không phụ thuộc lần thăm dò.
- **Dải bước có thời gian**: trang ca cộng `stageLog` thành thời gian từng ô (bước `workspace` gộp vào Thu thập), ô chờ người bấm
  (Duyệt kế hoạch, Duyệt, Chờ dev) tô vàng, dòng dưới tách "Máy chạy X · chờ người bấm Y". Giờ giữ ca (lỗi chờ chạy lại, tạm dừng)
  tính vào bước đang đứng.
- **Duyệt nhanh hơn** (không bỏ bước duyệt nào): khung duyệt kế hoạch luôn hiện các file sẽ sửa + rủi ro (cả ở cách xem Dễ hiểu);
  khung duyệt bản sửa luôn hiện patch theo từng file (+/−, file mới, file test; file đổi ≤ 80 dòng mở sẵn); các khung chờ có đếm
  ngược "còn N phút". `waiting` của `/me` có thêm `deadline`: thanh bên hiện hạn gần nhất, tiêu đề tab thêm "⚠" và trình duyệt
  nhắc thêm một lần khi còn ≤ 10 phút.

## Sửa mở rộng: thêm hỗ trợ cho thủ tục, sửa extension (09/12/2026)

Người dùng yêu cầu agent sửa được rộng hơn (vd thủ tục chưa hỗ trợ "Lấy người nộp theo tờ khai", tách giấy tờ nhưng đính sai dòng),
lỗi cần người dùng (OCR đọc sai, giấy mờ / thiếu, bật sai cài đặt) vẫn bỏ qua và báo cáo. Hai lựa chọn người dùng chốt: cho sửa
extension nhưng gắn nhãn chưa kiểm; file mới chỉ trong thư mục pipeline của ca.

- **Nguyên nhân `feature`** (`roles.CAUSES`): code không sai mà thủ tục chưa hỗ trợ một tính năng đã có ở thủ tục khác. Hội đồng +
  trọng tài được dặn cách hai tính năng chạy (`roles._FEATURES`: `options.submitterMode == "owner_as_submitter"` đọc trong mapper
  từng pipeline; `options.splitDocuments is True` + cờ `supportsSplitDocuments` + `attach/dinh_kem_tach/`), chép khuôn thủ tục cùng
  cổng. Trọng tài vẫn ra `fix_code` cho loại này; thiếu cài đặt bật ở lần chạy lại thì phải `report_only`.
- **Cài đặt khi chạy lại** (`JobRequest.replayOverrides`, form tạo ca khung "Cài đặt khi chạy lại"): `submitterMode` (mọi lượt),
  `splitDocuments` (lượt đính kèm) = `keep | on | off`; chỉ lưu giá trị đổi vào `settings.replayOverrides`. `replay.apply_overrides`
  áp lên options của mọi lần chạy lại (cả ca hồi quy); `roles._settings_note` ghi vào hồ sơ ca "lượt gốc bật / tắt, lần chạy lại
  bật / tắt". `evidence.lookup` trả `submitterMode` để form hiện trạng thái lượt gốc.
  Ô "Khoá options khác" ĐÃ GỠ khỏi form (người dùng yêu cầu 14/12/2026); server vẫn nhận `replayOverrides.options` như dưới đây
  (ca cũ, gọi API trực tiếp). Trước đó ô này đặt khoá `options` bất kỳ, mỗi dòng `khoá=giá trị` (true / false / số / chuỗi; trống = bỏ khoá)
  → `replayOverrides.options`; server kiểm tên khoá, tối đa 20 khoá, chuỗi ≤ 300 ký tự, cấm `labRun` / `formContext` (`replay.OPTION_LOCKED`)
  và các khoá phiên (`_DROP_OPTIONS`). Dùng khi lỗi chỉ hiện với một cài đặt khác của extension (vd `agencySoChoice`, `splitMode`).
  Form nhận sẵn `?req=` + `?desc=` trên URL (nút "Gửi Agent tự sửa" của web `support-hcc`).
- **File mới chỉ trong thư mục pipeline** (`fix_code`): `claude_runner.run_agent(create_under=[…])` thêm tool Write nhưng chỉ
  `Write(auto-fill-hcc-backend/app/pipelines/<pipeline>/**)`; `Orchestrator._scope_problem` là chốt chặn thứ hai trên chính file đã
  đổi (Edit với old_string rỗng cũng tạo được file): file mới ngoài thư mục đó, hoặc thay đổi ngoài `auto-fill-hcc-backend/`, bị gỡ
  ngay và trả lại cho agent. Ngoài thư mục pipeline vẫn chỉ sửa file có sẵn (gồm `registry.py` để khai cờ).
  Ngoại lệ (14/12/2026): được tạo bảng dữ liệu tỉnh mới ở `app/pipelines/_shared/data/` (`remap_<tinh>.json`, `thon_<tinh>.json`) và
  `app/pipelines/_shared/data_bv/` (`bv_<tinh>.json`), vì các bảng này nạp tự động theo tên; `codeguard.is_data_table` kiểm tên,
  `codeguard.valid_json` kiểm JSON, sai tên hoặc hỏng JSON thì gỡ như file ngoài phạm vi.
- **`fix_extension`**: trọng tài chọn khi backend trả đúng mà extension điền / đính sai (ca trợ lý: `tro-ly-nguoi-dan-extension-main/`).
  Không cần acceptance, không phép thử trước (chạy lại không chạy extension). Agent chỉ có `Edit` trong đúng extension
  (`edit_backend=False`), chỉ sửa file có sẵn, BẮT BUỘC sửa một file test node `tests/*.test.js | tests/test-*.js`. Kiểm: cả bộ
  test node so với trước khi sửa (`verify.extension_baseline` đo lúc vào vòng) + file test vừa sửa phải xanh. Người duyệt đồng ý thì
  không build, không chạy lại: `_accept` (giữ bản sửa, đẩy nhánh `agent/<ca>`, commit ghi "CHƯA chạy kiểm trên cổng") rồi kết thúc
  `fixed_extension` "Đã sửa extension, cần thử trên cổng". Người dùng nạp extension từ khu làm việc / nhánh và thử tay.
- Hoàn tác (dừng, lỗi, vòng trượt, không duyệt) giờ trả cả file extension về như cũ (`guard.changes(touched)` không còn lọc bỏ
  extension); `Guard(troly=…)` theo `settings.target` ở cả `revert_fix` / `recover_interrupted`.

## Sửa tiếp req khác trong cùng hội thoại (14/12/2026)

Người dùng chốt: xong một ca thì sửa tiếp req khác ngay trong hội thoại đó, không phải tạo phản ánh mới; code CỘNG DỒN.

- Ca đã kết thúc: ô soạn tin cuối hội thoại thành "Sửa tiếp req khác" (mã req + mô tả). `POST /agent-api/jobs/<ca>/next` tạo ca
  mới giữ số lần chạy kiểm / số vòng / sản phẩm của ca trước (cài đặt chạy lại theo từng req thì không chép). Chỉ sửa tiếp ở ca
  MỚI NHẤT của hội thoại (ca đã có ca sau trả 409, web hiện nút mở ca sau).
- Khoá `thread` của ca: `id` (ca đầu), `prev`, `index`, `pin` (commit của ca trước), `base` (file cộng dồn), `notes` (ghi chú các ca
  trước cho hội đồng, `orchestrator.thread_note`). Ca sau đặt khu làm việc đúng commit `pin` (không lấy tag release mới, kẻo bản
  cộng dồn không khớp), rồi chép `runs/<ca>/base/` lên (`workspace.apply_base`). `base/` = bản cộng dồn của ca trước + bản sửa
  đạt của ca trước (`orchestrator.thread_base`); mỗi file giữ bản release (`before/`) và bản mới nhất (`after/`).
- Bản sửa đạt lưu thêm bản sau sửa `afterimage/` (codeguard `keep_preimages`). Ca cũ chưa có thì lấy trong khu làm việc nếu file
  còn đúng sha; không còn thì 409, tạo phản ánh mới. Code Cần người xem (chưa đạt) và bản đã hoàn tác không cộng dồn.
- Codeguard chụp cây SAU khi chép bản cộng dồn, nên duyệt / patch / hoàn tác của ca sau chỉ là phần của nó. Bản cộng dồn còn được
  commit CỤC BỘ trong khu làm việc (`workspace.commit_base`, HEAD tách rời, không đẩy): commit đẩy lên auto-fix / `agent/<ca>` của
  ca sau chỉ mang phần của nó. Thiếu bước này thì commit ca sau mang cả hunk của ca trước và gộp 3 phía lên auto-fix XUNG ĐỘT khi
  hai ca sửa dòng kề nhau (đã thử). Ca trước có bản sửa đạt đã cộng dồn sang ca sau thì không hoàn tác riêng (409, web ẩn nút);
  code Cần người xem thì vẫn hoàn tác được. Kiểu cũ (AUTOTEST_WORKSPACE=0) còn code Cần người xem thì phải hoàn tác rồi mới sửa
  tiếp. Hai lần bấm "Sửa tiếp" cùng lúc / xen với hoàn tác: khoá `_THREAD_LOCK`. Nút "Tải patch gộp"
  (`GET /agent-api/jobs/<ca>/thread-patch`) = cả hội thoại so với bản release.
- Hộp thư gộp mỗi hội thoại một dòng (ca mới nhất, nhãn "N ca"); trên ca có thanh "Hội thoại gồm N ca" để mở ca trước / sau.
- Bắt hồi quy giữa các ca: bộ ca hồi quy phát lại ca đã sửa trước nếu ca đó lưu được ca hồi quy (chỉ bản sửa backend, không phải
  lượt đính kèm / thanh tra). Bản sửa extension hay đính kèm của ca trước không được chạy kiểm lại tự động.

## Quy tắc khi sửa

- Mọi việc quyết định kết quả do mã chạy, không để agent tự báo. Agent không có Bash.
- Agent chỉ sửa extension ở vòng `fix_extension` (quyền Edit đúng thư mục extension, không backend), và bản sửa đó không bao giờ được
  coi là "đã kiểm": nhãn kết quả riêng, commit ghi rõ chưa chạy kiểm. Không đổi `manifest.json`, `api/config.js`, bộ đọc form.
- Không tự ký token bằng secret của backend. Chạy lại dùng `/auth/login` thật: dịch vụ dựng tài khoản test trên Mongo của backend thử bằng `scripts.seed_user` (cùng username, xã, tỉnh với tài khoản đã điền req, cờ `autotest_shadow`, mật khẩu ngẫu nhiên chỉ giữ trong RAM). Chỉ ghi đè tài khoản có cờ đó; trùng tài khoản test của người khác thì dùng `autotest-<username>`.
- Agent con chạy với `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`: cwd là repo nên nó dùng chung thư mục memory `~/.claude/projects/<repo>/memory`
  với phiên Claude Code của người dùng; tự ghi ghi nhớ vào đó là "sửa ngoài phạm vi" và job dừng (job 1.115590 ngày 2026-11-09).

## Test

```powershell
cd auto-test-hcc/agents
python -m pytest tests -q -p no:cacheprovider
```

## Đồng bộ mô phỏng form

`web/src/simulations/`, các component trong `web/src/components/`, `styles.css` và `router.ts` là bản chép từ
`auto-fill-hcc-backend/monitor-fe/src/` (chỉ chép mã, web không gọi gì của Monitor). Thêm mẫu mô phỏng cho thủ tục mới ở Monitor rồi
muốn tab Kết quả điền / Xem lượt thấy thì chép lại thư mục `simulations/`.

## Đổi model

Biến môi trường khi bật dịch vụ: `AUTOTEST_MODEL_ANALYST` (mặc định `sonnet`), `AUTOTEST_MODEL_ARBITER` và `AUTOTEST_MODEL_FIXER`
(mặc định `opus`). `AUTOTEST_JOB_BUDGET_USD` đổi trần chi phí mỗi ca.
