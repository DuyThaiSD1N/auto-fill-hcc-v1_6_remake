# Agent tự sửa: luồng chạy và hướng dẫn cho tester / dev

> **ĐÃ TẮT ngày 07/12/2026.** Người dùng bỏ chia vai: không đặt `AUTOTEST_DEVS` / `AUTOTEST_TESTERS`, mọi tài khoản là dev và
> dùng chung một luồng như trước 06/12 (duyệt kế hoạch → AI sửa → duyệt bản sửa → build → chạy kiểm → đẩy nhánh GitHub). Tài liệu
> này giữ lại để dùng nếu bật lại chia vai.

Áp dụng từ 06/12/2026. Màn hình: web Auto test cổng 12008 (server riêng, không nằm trong Monitor) › **Agent tự sửa**. Thanh bên
trái của web còn **Xem lượt** (tái hiện một lượt, nội dung trợ lý điền) và **Ca test**.

## 1. Tóm tắt

Agent tự sửa nhận một **mã req** bị báo lỗi, cho hệ thống điền lại với đúng giấy tờ đó, để một hội đồng AI tìm nguyên nhân. Nếu
là lỗi code, AI **trọng tài** lập kế hoạch sửa. Luồng được chia cho hai loại tài khoản:

- **Tester** làm phần đầu: tạo ca, đọc kế hoạch của trọng tài, gửi **feedback cho dev**. Tester không cho AI sửa code, vì bản sửa
  phải đẩy lên GitHub mà tester thường không có tài khoản GitHub.
- **Dev** làm phần sau: nhận feedback, cho AI sửa code backend, duyệt bản sửa, build, chạy kiểm. Dev cũng làm được mọi việc của
  tester.

## 2. Sơ đồ luồng

```mermaid
flowchart TD
    A[Tester chép mã req<br/>từ kho Quản lý nội bộ] --> B[Tạo ca mới: mã req + lỗi<br/>+ số lần chạy / số vòng sửa]
    B --> C[Hệ thống tự chạy:<br/>thu thập → chạy lại → hội đồng họp → trọng tài]
    C -->|OCR đọc sai / chỉ báo cáo /<br/>điền lại đã đúng| K[Kết thúc sớm,<br/>không cần gửi dev]
    C -->|Lỗi code: có kế hoạch sửa| D{Khung vàng<br/>Duyệt kế hoạch}
    D -->|Tester: Gửi feedback cho dev<br/>hoặc quá 60 phút| E[Ca Chờ dev nhận<br/>ca nhả luồng chạy]
    D -->|Lập lại theo góp ý| C2[Trọng tài lập lại kế hoạch] --> D
    D -->|Dừng| X[Kết thúc, chưa sửa gì]
    D -->|Dev tạo ca: Đồng ý| F
    E -->|Dev: Nhận feedback| F[AI sửa code backend<br/>→ chạy test]
    E -->|Dev: Nhận, lập lại kế hoạch| C2
    E -->|Dev: Đóng ca| X
    F --> G{Khung vàng<br/>Duyệt bản sửa — chỉ dev}
    G -->|Đồng ý| H[Build backend thử → chạy lại để chấm]
    G -->|Làm lại theo góp ý| C
    G -->|Dừng| X
    H -->|Đạt| I[Đã sửa: bản sửa lên nhánh agent/mã-ca<br/>dev mở PR]
    H -->|Chưa đạt, còn vòng| C
    H -->|Hết vòng| J[Cần người xem]
```

Không sơ đồ thì đọc theo thứ tự: **tester** tạo ca → hệ thống chạy tới khi trọng tài có kế hoạch → **tester** gửi feedback →
ca chờ → **dev** bấm Nhận feedback → AI sửa → **dev** duyệt bản sửa → build → chạy kiểm → kết luận.

## 3. Ai làm được gì

| Việc | Tester | Dev |
| --- | :---: | :---: |
| Tạo ca, xem mọi ca, Xem lượt, Ca test | Có | Có |
| Gửi feedback cho dev ở khung kế hoạch | Có | Có |
| Yêu cầu trọng tài lập lại kế hoạch | Có | Có |
| Đồng ý kế hoạch, cho AI sửa code | Không | Có |
| Nhận feedback (cho ca tester gửi chạy tiếp) | Không | Có |
| Duyệt bản sửa (Đồng ý / Làm lại / Dừng) | Không | Có |
| Hoàn tác bản sửa | Không | Có |
| Dừng ca | Chỉ ca mình tạo, khi dev chưa nhận | Mọi ca |

**Biết mình là vai nào**: góc trên bên phải web 12008 có nhãn **Tester** hoặc **Dev** cạnh tên đăng nhập. Không thấy nhãn nghĩa là
máy chạy dịch vụ chưa chia vai: khi đó ai cũng là dev, giống trước đây.

Vai do người quản trị đặt trên máy chạy dịch vụ (biến `AUTOTEST_DEVS`, mục 8). Tester cần đổi vai thì báo người quản trị.

## 4. Hướng dẫn cho tester

### Bước 1. Lấy mã req

Mở kho **Quản lý nội bộ** (mục Lượt bị sửa / Người dùng sửa), chép **mã req** của lượt bị báo lỗi (dạng `req_…`). Ghi lại người
dân sửa ô nào, sửa thành gì: đó là chỗ trợ lý điền sai.

### Bước 2. Tạo ca

1. Vào web 12008 › **Agent tự sửa**, bấm **Tạo ca mới**. Khung **Hướng dẫn chạy** trong form tóm tắt lại các bước.
2. Dán **mã req**, bấm Enter. Thẻ bên cạnh hiện thủ tục, tài khoản, số tệp, loại lượt (điền / đính kèm).
   - Thẻ báo **thiếu tệp gốc** thì không chạy được, chọn req khác.
   - Lỗi nằm ở bước **đính kèm** thì bấm mã đính kèm cùng hồ sơ hiện dưới thẻ.
3. Ghi **Lỗi người dùng báo**: ô nào sai, đúng ra phải là gì, theo giấy nào. Ví dụ tốt: *"Ô giới tính trống, giấy khai sinh ghi
   Nữ"*, *"Ô nơi cấp CCCD ghi Công an tỉnh, mặt sau CCCD ghi Cục Cảnh sát QLHC về TTXH"*. Càng cụ thể, hội đồng càng tìm đúng chỗ.
4. **Sửa cho**: web tự chọn Auto Fill hoặc Trợ lý hồ sơ theo req, thường giữ nguyên.
5. **Tuỳ chọn** (mặc định 2 lần chạy, 2 vòng sửa):
   - *Số lần chạy*: số lần cho hệ thống điền lại để chấm, lần nào cũng đọc chữ (OCR) mới. Lỗi lúc có lúc không thì tăng lên 3–5.
   - *Số vòng sửa tối đa*: số lần hội đồng được thử sửa lại khi vòng trước chưa đạt.
6. Bấm **Bắt đầu**.

### Bước 3. Theo dõi

Ca tự chạy qua các bước trên thanh tiến trình: Thu thập → Chạy lại → Họp → Trọng tài. Thường mất vài phút. Khung **Tóm tắt dễ
hiểu** cho biết lỗi nằm ở bước nào (đọc chữ, AI trích, ghép vào ô, thanh tra, điền lên cổng) và hệ thống đang làm gì.

Ca có thể **kết thúc sớm**, khi đó không cần gửi dev:

| Kết luận | Nghĩa |
| --- | --- |
| Bỏ qua: lỗi OCR | Máy đọc chữ đọc sai giấy (ảnh mờ, viết tay); sửa code không giúp được |
| Chỉ báo cáo | Không sửa code, lý do ghi ở phần kết luận |
| Không tái hiện | Điền lại nhiều lần đều đúng: lỗi đã được sửa trước đó, hoặc chỉ thỉnh thoảng mới xảy ra |

### Bước 4. Gửi feedback cho dev

Khi trọng tài lập xong kế hoạch, ca dừng ở khung vàng **Chờ bạn duyệt kế hoạch sửa**. Đọc phần chữ thường (nguyên nhân, việc sẽ
sửa, **Máy sẽ tự kiểm sau khi sửa**), rồi:

- Ghi **feedback cho dev** vào ô bên dưới: kế hoạch đúng hay sai chỗ nào, giấy tờ nói gì, có ca khác cùng lỗi không. Ví dụ:
  *"Kế hoạch đúng. Giấy khai sinh ghi Nữ ở dòng Giới tính. Phường A cũng báo lỗi giống vậy."*
- Bấm **Gửi feedback cho dev**. Ô feedback bắt buộc phải có chữ.

Hai lựa chọn khác:

- **Lập lại kế hoạch theo góp ý**: thấy kế hoạch sai hướng thì ghi góp ý rồi bấm nút này. Trọng tài lập kế hoạch mới, tối đa 3 lần
  mỗi vòng.
- **Không sửa, dừng**: ca kết thúc, chưa sửa gì. Chỉ hiện với ca bạn tạo.

Quá **60 phút** chưa gửi thì ca **tự chuyển cho dev**, không mất công hội đồng đã họp.

### Bước 5. Sau khi gửi

Ca chuyển sang trạng thái **Chờ dev nhận** (mục **Chờ dev** trong danh sách) và **nhả luồng chạy**, nên ca khác chạy được ngay.
Dev nhận thì ca chạy tiếp; kết quả cuối hiện ngay trong ca này. Mở lại ca bất cứ lúc nào để xem.

## 5. Hướng dẫn cho dev

### Thấy feedback mới

- Cuối thanh bên trái web 12008 có nút **Feedback từ tester**, kèm số ca đang chờ (cập nhật mỗi 30 giây). Bấm vào để mở mục **Chờ dev**.
- Trang Agent tự sửa cũng có nút **Feedback từ tester** ở đầu trang và nút **Nhận** trên từng dòng.

### Nhận feedback

Mở ca. Khung vàng **Feedback tester gửi, chờ dev nhận** hiện feedback của tester, kế hoạch của trọng tài và các tiêu chí máy sẽ
chấm. Ô **Ghi chú của dev** chỉ bắt buộc khi yêu cầu lập lại kế hoạch. Ở **cuối khung** có 3 nút:

| Nút | Hệ thống làm gì |
| --- | --- |
| **Nhận feedback, cho agent sửa theo kế hoạch** | Ca xếp hàng chờ luồng rảnh, dựng lại khu làm việc, rồi AI sửa code đúng theo kế hoạch đó. Không chạy lại, không họp lại |
| **Nhận, yêu cầu trọng tài lập lại kế hoạch** | Trọng tài lập kế hoạch mới theo ghi chú của bạn, rồi hỏi bạn duyệt kế hoạch mới |
| **Không sửa, đóng ca** | Ca kết thúc ở kết luận "Không được duyệt", chưa sửa dòng code nào |

### Duyệt bản sửa

AI sửa xong và test tự động đã qua thì ca dừng ở khung vàng **Chờ bạn duyệt bản sửa**. Lúc này code mới nằm trong khu làm việc,
**chưa build**. Đọc phần bản sửa (chế độ "Đầy đủ kỹ thuật" hiện patch và kết quả từng bộ test), rồi chọn:

| Nút | Hệ thống làm gì |
| --- | --- |
| Đồng ý, build và chạy kiểm | Build backend thử với bản sửa, chạy lại đủ số lần để chấm |
| Không đồng ý, làm lại theo góp ý | Hoàn tác, hội đồng họp lại ở vòng sau và đọc góp ý (bắt buộc ghi; vòng cuối thì nút này tắt) |
| Không đồng ý, dừng | Hoàn tác và kết thúc |

**Sửa tay trước khi đồng ý**: sửa thẳng file trong khu làm việc của luồng ghi trên khung (mặc định
`~/.autotest-hcc/workspace` cho luồng 1, `~/.autotest-hcc/workspace-2`, `-3`… cho luồng sau) trên máy chạy dịch vụ, rồi bấm Đồng ý.
Hệ thống build đúng nội dung đang có trên đĩa và ghi lại patch.

Khung duyệt chờ tối đa 60 phút; quá giờ thì tự hoàn tác và kết thúc, vì ca đang giữ một luồng.

### Kết quả

| Kết luận | Việc của dev |
| --- | --- |
| **Đã sửa** | Máy chạy dịch vụ có quyền đẩy GitHub thì bản sửa lên nhánh `agent/<mã ca>` của repo bị sửa, dựng trên tag đang chạy production; mục **Bàn giao** có link **Mở PR**. Không đẩy được thì bản sửa nằm trong khu làm việc + tệp `fix.patch` của ca. Không dùng thì bấm **Hoàn tác bản sửa** |
| **Cần người xem** | Hết vòng mà chưa đạt. Code của vòng trượt gần nhất để lại trong khu làm việc (chưa build) để xem tiếp, hoặc bấm Hoàn tác |
| **Không được duyệt** | Đã dừng ở bước duyệt, code giữ nguyên |

## 6. Trạng thái của ca

| Nhãn | Nghĩa | Giữ luồng chạy? |
| --- | --- | --- |
| Đang xếp hàng (thứ N) | Đủ ca chạy cùng lúc, chờ ca khác xong | Không |
| Đang chạy: <bước> | Đang thu thập / chạy lại / họp / sửa / test / build | Có |
| Chờ bạn duyệt kế hoạch | Trọng tài có kế hoạch, chờ tester gửi dev hoặc dev đồng ý | Có (tối đa 60 phút) |
| **Chờ dev nhận** | Tester đã gửi feedback | **Không** |
| Chờ bạn / dev duyệt bản sửa | AI sửa xong, chờ dev | Có (tối đa 60 phút) |
| Đã sửa / Cần người xem / … | Đã kết luận | Không |
| Lỗi | Hệ thống lỗi giữa chừng, đọc dòng đỏ; báo dev kèm mã ca | Không |
| Đã dừng | Có người bấm Dừng, mọi thay đổi đã hoàn tác | Không |

Trên máy local dịch vụ mặc định chạy song song tối đa 3 ca (`AUTOTEST_SLOTS`, mỗi ca một khu làm việc + một backend thử riêng);
cài trên server thì một ca một lúc. Mỗi req chỉ chạy một ca một lúc.

## 7. Lỗi hay gặp

| Thông báo | Cách xử lý |
| --- | --- |
| "Tài khoản tester không cho agent sửa code…" | Đúng thiết kế: tester bấm Gửi feedback cho dev |
| "Tester chỉ dừng được ca mình tạo…" | Nhờ người tạo ca hoặc dev dừng |
| "Req này đang có ca … chạy hoặc xếp hàng" | Chờ ca kia xong, hoặc dừng nó, rồi tạo / nhận lại |
| "Ca không chờ dev nhận…" | Có dev khác vừa nhận hoặc ca đã đóng: tải lại trang |
| Ca dev vừa nhận lại về "Chờ dev nhận" | Dịch vụ khởi động lại khi ca còn xếp hàng; bấm Nhận feedback lần nữa |
| "Dịch vụ agent chưa chạy" | Máy chạy dịch vụ đang tắt hoặc mất kết nối: báo người quản trị |
| Không thấy nhãn Tester / Dev | Máy chạy dịch vụ chưa đặt `AUTOTEST_DEVS`: ai cũng là dev |

## 8. Phần kỹ thuật (cho dev / người quản trị)

**Cấu hình vai** (`auto-test-hcc/server.env` trên máy chạy dịch vụ, rồi khởi động lại dịch vụ):

```
AUTOTEST_DEVS=dev.a,dev.b        # ai không có tên ở đây là tester
# hoặc AUTOTEST_TESTERS=tester.a  # chỉ người có tên là tester, còn lại dev
```

Tên là tên đăng nhập của tài khoản super_admin (tạo bằng `python -m scripts.manage_super_admin --username <tên> --apply` của
backend). Không đặt biến nào thì ai cũng là dev.

**API** (dịch vụ `auto-test-hcc/agents/server.py`, đi qua `/agent-api/` của web 12008):

| API | Ai | Việc |
| --- | --- | --- |
| `GET /agent-api/me` | mọi người | `{username, role, split, inbox}`; dịch vụ bản cũ trả 404, web coi là dev |
| `POST /agent-api/jobs/{id}/plan` `decision: handoff` + `note` | mọi người | Gửi feedback cho dev |
| `POST /agent-api/jobs/{id}/plan` `decision: approve` | dev | Cho AI sửa |
| `POST /agent-api/jobs/{id}/plan` `decision: reject` | dev, hoặc tester tạo ca | Dừng |
| `POST /agent-api/jobs/{id}/claim` `decision: approve / retry / reject` | dev | Nhận feedback |
| `POST /agent-api/jobs/{id}/approval`, `/revert` | dev | Duyệt / hoàn tác bản sửa |
| `POST /agent-api/jobs/{id}/stop` | dev, hoặc tester tạo ca khi dev chưa nhận | Dừng |

**Bên trong**: tester gửi thì `Orchestrator._handed_off` trả code + backend thử về như cũ, ghi `job.handoff` (`round`, `revision`,
`note`, `by`, `at`, `auto`, `canRevise`, `claim`) và `job.resumeState` (`attempts`, `planNotes`), status `handoff`. Dev nhận thì
dịch vụ xếp hàng việc `resume` (`python orchestrator.py <ca> resume`): dựng lại khu làm việc + chứng cứ, đọc lại
`runs/<ca>/replay/reproduce/runs.json`, ghi quyết định vào `rounds[].planReviews` (`claim: true`) rồi đi tiếp vòng đó. Chi tiết ở mục
"Hai vai tester / dev" của `README.md`. Test: `agents/tests/test_orchestrator.py` (các test `tester`, `dev`, `dau_cuoi`).
