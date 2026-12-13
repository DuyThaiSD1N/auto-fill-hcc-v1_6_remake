"""Đi tiếp từ trang hồ sơ công dân đã mở sẵn (wizard tư pháp 4 bước của dichvucongnganhtuphap).

Công dân / cán bộ có thể đã tự mở hồ sơ trên cổng trước khi bấm Bắt đầu ở trợ lý. Mở lại trang thủ tục lúc đó là tạo
hồ sơ mới và mất phần đã làm, nên trợ lý nhận ra trang rồi đi tiếp từ đúng bước đang mở.

Nhận ra bằng snapshot trang, không đoán theo cú bấm:
  - THỦ TỤC: tên thủ tục ở đầu thanh bước (`div.step h2`) khớp trọn nhãn registry sau khi fold dấu, bỏ chữ "Thủ tục" ở
    đầu và phần ngoặc ở cuối — cổng ghi không thống nhất ("Đăng ký lại khai tử", "Thủ tục xác nhận thông tin hộ tịch
    (Cấp Xã)"). Chỉ thủ tục khai `pageResume` (profile tư pháp cũ).
  - BƯỚC: thanh bước (`wizardStep`) và nút đi tiếp đang hiện (`wizardButtonStep`, mỗi bước một id riêng) phải chỉ CÙNG
    một bước — lệch nhau là trang đang chuyển bước, chưa kết luận.
  - Chỉ bước 1–3. Bước 4 (Thông tin nhận kết quả) hồ sơ gần nộp xong: không đi tiếp, chào như thường.

Tư pháp mới (trang nộp MỘT TRANG dichvucong.gov.vn/nop-ho-so, profile tu-phap-moi): không có thanh bước, form + bảng thành
phần hồ sơ cùng trang. Nhận ra bằng URL `formalityId=<id>` (trùng id cuối `keKhaiUrl` của thủ tục) + form SurveyJS đã dựng
(`formKind` = surveyjs) — URL đúng mà form chưa hiện thì chưa kết luận.

Cổng iGate các bộ (Bộ Y tế, Bộ Xây dựng, Bộ NN&MT, Bộ Nội vụ, Bộ Công Thương) Bộ GD&ĐT chỉ trang kê khai) và cổng tỉnh Khánh Hòa, Ninh Bình, Lâm Đồng, Tuyên Quang, Quảng Trị (thủ tục maePortal khai `pageResume`), hai trang:
  - Trang "Chọn trường hợp giải quyết" (`/vi/nps/apply?MaTTHC=<mã>`): mã TTHC trên URL trùng mã của thủ tục (`code` trong
    ke_khai_links, hoặc `MaTTHC=`/`maThuTuc=` trong `detect`). Hồ sơ chưa tạo, đi tiếp = dùng trang đang mở thay vì mở lại
    thủ tục từ DVCQG.
  - Trang kê khai (`/vi/padsvc/apply-online/<id cổng>`, URL không có mã TTHC): tên thủ tục ở `h2.title` khớp nhãn
    registry hoặc một tên khai ở `portalTitles` (cổng ghi tên đầy đủ / bớt chữ) + thanh bước mat-stepper (bước đang chọn).
    Extension chỉ gửi TITLE_SENT_MAX ký tự đầu của tên: tên dài hơn (thủ tục đất đai) khớp theo phần đầu.
    Chỉ bước 1–2; bước 3–4 gần nộp xong, chào như thường.

Cổng riêng (không phải iGate), cùng cờ `supportsPageResumeIgate`:
  - Bộ VHTTDL (`dichvucong.bvhttdl.gov.vn`, form liz): nộp MỘT trang `/nop-ho-so?MaTTHC=<mã>` → mã trên URL + form đã dựng
    (`formKind` = liz).
  - Lai Châu (`dichvucong.laichau.gov.vn`, eForm Nth mỗi bước một trang): trang 1 chỉ mang mã nội bộ của cổng; từ bước 2 tiêu
    đề h4 ghi "<mức độ> <mã TTHC> - <tên>" → mã đó + bước đọc từ tiêu đề trang (`lcStep`). Chỉ bước 2–3; bước 4 Lệ phí gần
    nộp xong.
  - Cổng DVC Bộ Công an (`dichvucong.bocongan.gov.vn`, eForm Nth như Lai Châu nhưng tiêu đề tab không ghi bước): trang
    "Chọn trường hợp hồ sơ" mang mã nội bộ `ma-thu-tuc-public` trùng link `keKhaiUrl` của thủ tục; trang nhập thông tin
    (form kê khai + thành phần hồ sơ cùng trang, `bcaKeKhaiForm`) ghi "<mức độ> <mã TTHC> - <tên>" ở tiêu đề h4.
  - Cổng cư trú / căn cước Bộ Công an (`dichvucong.dancuquocgia.gov.vn`): hồ sơ MỘT trang `/portal/p/home/<trang>.html`,
    nhiều thủ tục dùng chung một trang (đăng ký thường trú, tách hộ…) phân biệt bằng tham số `TT` → khớp đúng cặp
    (trang, TT) của `keKhaiUrl` + khối cơ quan đã dựng (`bcaAgencyBlock`). Đăng nhập xong cổng quay về đúng URL cũ.
  - Cổng Bắc Ninh (`dichvucong.bacninh.gov.vn`, Liferay): trang nộp 4 tab cùng trang, URL mang
    `_org_bn_hoso_noptructuyen_maThuTucHanhChinh=<mã>` → mã đó + tab đang mở (`bnTab`). Chỉ tab 1–3; tab 4 có nút Nộp hồ sơ.
  - Hộ kinh doanh HkdOnline (`hokinhdoanh.dkkd.gov.vn`, 5 thủ tục cùng một cổng, URL không mang thủ tục): extension đọc
    loại hồ sơ từ ô "Loại đăng ký" + khối dữ liệu đang mở (`businessProcedureHint`: create / change / dissolution /
    suspension / reissue) → khớp `businessWorkflow` của thủ tục. Chỉ khi đang trong hồ sơ (`businessStage` main /
    main-root = trang "Khối dữ liệu"); màn tìm kiếm hộ kinh doanh dùng chung thay đổi + cấp lại nên không mời.
  - Cổng liên thông (`lienthong.dichvucong.gov.vn`, khai sinh / khai tử): URL `#/ke-khai/<mã>` giữ nguyên qua 6 bước → mã đó
    (khớp `detect.urlIncludes`) + bước trên thanh bước (`lienThongStep`). Chỉ bước 1–4; bước 5 nhận kết quả, 6 hoàn thành.

Extension khai `supportsPageResume` mới gửi tên thủ tục + bước theo nút; bản cũ không có → giữ luồng cũ. Cổng iGate cần
thêm `supportsPageResumeIgate` (extension đọc tên ở h2 + báo khi trang danh sách thủ tục đổi sang hai trang trên).
"""

import re

from app.channels.handfree.chat.intents import fold
from app.channels.handfree.procedure_registry import PROCEDURES
from app.procedures.ke_khai_links import KE_KHAI_LINKS

CAPABILITY = "supportsPageResume"
# Extension chưa khai thì flow báo "cổng đổi mẫu mới, chưa hỗ trợ" (chat/tu_phap_moi.py) → không mời đi tiếp trang một trang.
TU_PHAP_MOI_CAPABILITY = "supportsTuPhapMoi"
# Extension gửi khi đang ở màn danh sách thủ tục mà trang đổi sang hồ sơ (mở sau khi bấm Bắt đầu).
PROBE_EVENT = "page_resume_probe"
# Nút "Chọn thủ tục khác" trên thẻ mời đi tiếp: về danh sách thủ tục trong phiên hiện tại.
DECLINE_ACTION = "page_resume_decline"
# Nhãn bước nguyên văn trên thanh bước của cổng — trợ lý nói đúng chữ công dân đang thấy.
STEP_LABELS = {1: "Thông tin chủ hồ sơ", 2: "Kê khai thông tin", 3: "Thành phần hồ sơ"}
RESUME_STEPS = tuple(STEP_LABELS)
# Trang nộp một trang: cả trang là một bước.
SINGLE_PAGE = "mot-trang"
STEP_LABELS[SINGLE_PAGE] = "Kê khai thông tin và thành phần hồ sơ"
_SINGLE_PAGE_URL = re.compile(r"^https://dichvucong\.gov\.vn/nop-ho-so\?(?:.*&)?formalityId=([0-9a-f-]{36})(?:&|$)")
IGATE_CAPABILITY = "supportsPageResumeIgate"
# Cổng iGate đã kiểm trên trang thật: trang chọn trường hợp + trang kê khai cùng khuôn đọc ở trên.
IGATE_HOSTS = ("dichvucongbyt.moh.gov.vn", "dvc.moc.gov.vn", "dichvucongnnmt.mae.gov.vn", "dichvucongbnv.moha.gov.vn",
               "dichvucong-tthc.moit.gov.vn", "dichvucong.khanhhoa.gov.vn", "dichvucong.ninhbinh.gov.vn",
               "dichvucong.lamdong.gov.vn", "dichvucong.tuyenquang.gov.vn", "dvc.moet.gov.vn",
               "dichvucong.quangtri.gov.vn")
# Sidebar cắt tên thủ tục ở 400 ký tự trước khi gửi (page_context.procedureTitle) → tên dài đúng bằng mức này là tên đã cắt.
TITLE_SENT_MAX = 400
IGATE_CASE = "igate-truong-hop"
# Nhãn bước nguyên văn trên thanh bước iGate. Bước số trùng bước wizard tư pháp nhưng khác tên → khoá riêng.
IGATE_STEPS = {1: "igate-1", 2: "igate-2"}
STEP_LABELS[IGATE_CASE] = "Chọn trường hợp giải quyết"
STEP_LABELS["igate-1"] = "Thông tin hồ sơ"
STEP_LABELS["igate-2"] = "Thành phần hồ sơ"
_IGATE_CASE_URL = re.compile(r"^https://([^/?#]+)/vi/nps/apply\?(?:.*&)?MaTTHC=([0-9.]+)(?:&|$)")
_IGATE_APPLY_URL = re.compile(r"^https://([^/?#]+)/vi/padsvc/apply-online/")
BVHTTDL_HOST = "dichvucong.bvhttdl.gov.vn"
_BVHTTDL_URL = re.compile(r"^https://dichvucong\.bvhttdl\.gov\.vn/nop-ho-so\?(?:.*&)?MaTTHC=([0-9.]+)(?:&|$)")
LAI_CHAU_HOST = "dichvucong.laichau.gov.vn"
_LAI_CHAU_URL = re.compile(r"^https://dichvucong\.laichau\.gov\.vn/")
_LAI_CHAU_CODE = re.compile(r"(?:^|\s)(\d\.\d{6})\s*-")
LAI_CHAU_STEPS = {2: "lc-2", 3: "lc-3"}
BCA_HOST = "dichvucong.bocongan.gov.vn"
_BCA_URL = re.compile(r"^https://dichvucong\.bocongan\.gov\.vn/")
_BCA_CASE_URL = re.compile(r"/chon-truong-hop-ho-so\?(?:.*&)?ma-thu-tuc-public=(\d+)(?:&|$)")
BCA_CASE = "bca-truong-hop"
BAC_NINH_HOST = "dichvucong.bacninh.gov.vn"
_BAC_NINH_URL = re.compile(r"^https://dichvucong\.bacninh\.gov\.vn/.*[?&]_org_bn_hoso_noptructuyen_maThuTucHanhChinh=([0-9.]+)(?:&|$)")
# Nhãn nguyên văn 4 tab trang nộp cổng Bắc Ninh.
BAC_NINH_STEPS = {1: "bn-1", 2: "bn-2", 3: "bn-3"}
STEP_LABELS["bn-1"] = "Chọn cơ quan tiếp nhận"
STEP_LABELS["bn-2"] = "Nhập đơn đăng ký"
STEP_LABELS["bn-3"] = "Tải thành phần hồ sơ"
_HKD_URL = re.compile(r"^https://hokinhdoanh\.dkkd\.gov\.vn/", re.IGNORECASE)
HKD_STEP = "hkd-khoi-du-lieu"
STEP_LABELS[HKD_STEP] = "Khối dữ liệu"
# Gợi ý loại hồ sơ của extension → businessWorkflow của thủ tục ("change-exact" = thay đổi nội dung đã chắc).
_HKD_HINTS = {"create": "create", "change": "change", "change-exact": "change", "dissolution": "dissolution",
              "suspension": "suspension", "reissue": "reissue"}
_CU_TRU_URL = re.compile(r"^https://dichvucong\.dancuquocgia\.gov\.vn/portal/p/home/([\w-]+\.html)(?:\?([^#]*))?")
STEP_LABELS[BCA_CASE] = "Chọn trường hợp hồ sơ"
STEP_LABELS["lc-2"] = "Thông tin người nộp"
STEP_LABELS["lc-3"] = "Thông tin hồ sơ"
_LIEN_THONG_URL = re.compile(r"^https://lienthong\.dichvucong\.gov\.vn/#/ke-khai/([0-9.]+)(?:[/?&]|$)")
# Nhãn nguyên văn thanh bước cổng liên thông.
LIEN_THONG_STEPS = {1: "lt-1", 2: "lt-2", 3: "lt-3", 4: "lt-4"}
STEP_LABELS["lt-1"] = "Lựa chọn cơ quan thực hiện"
STEP_LABELS["lt-2"] = "Kê khai"
STEP_LABELS["lt-3"] = "Xem lại các tờ khai chi tiết"
STEP_LABELS["lt-4"] = "Đính kèm thành phần hồ sơ"
# Cổng riêng đã bật (không phải iGate): nhánh wizard tư pháp không xét thủ tục của các cổng này.
OWN_PORTAL_HOSTS = (BVHTTDL_HOST, LAI_CHAU_HOST, BCA_HOST, BAC_NINH_HOST)


def read(page_context: dict | None, url: str = "") -> dict:
    """Phần snapshot trang dùng để nhận ra hồ sơ mở sẵn (lấy từ page_context + URL tab của lượt)."""
    ctx = page_context if isinstance(page_context, dict) else {}

    def _int(value) -> int:
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return 0

    return {
        # Tên thủ tục đất đai trên cổng tỉnh dài tới ~600 ký tự (đăng ký biến động 1.013831).
        "title": str(ctx.get("procedureTitle") or "")[:1000],
        "step": _int(ctx.get("wizardStep")),
        "buttonStep": _int(ctx.get("wizardButtonStep")),
        "formKind": str(ctx.get("formKind") or "")[:40],
        "lcStep": _int(ctx.get("lcStep")),
        "ltStep": _int(ctx.get("lienThongStep")),
        "bcaForm": bool(ctx.get("bcaKeKhaiForm")),
        "bcaAgency": bool(ctx.get("bcaAgencyBlock")),
        "bnTab": _int(ctx.get("bnTab")),
        "bizHint": str(ctx.get("businessProcedureHint") or "")[:40],
        "bizStage": str(ctx.get("businessStage") or "")[:40],
        "url": str(url or "")[:2000],
    }


def _title_key(title: str) -> str:
    key = fold(title or "")
    key = re.sub(r"^thu tuc\s+", "", key)
    # Cổng Quảng Trị ghi tên tỉnh trong ngoặc ở đầu một số thủ tục ("(Quảng Trị) Giao đất, …").
    key = re.sub(r"^\([^()]*\)\s*", "", key)
    # Cổng iGate có tiêu đề kết thúc bằng dấu câu ("… bất động sản.", "… nhà ở riêng lẻ:").
    key = re.sub(r"[\s.:;]+$", "", key)
    return re.sub(r"\s*\([^()]*\)$", "", key).strip()


def same_title(a: dict, b: dict) -> bool:
    """Hai thủ tục mang cùng tên trên cổng (bản theo tỉnh, cấp xã/cấp tỉnh…): target() trả thủ tục ĐẦU TIÊN khớp tên nên
    trang của thủ tục này có thể nhận ra thành thủ tục kia."""
    def keys(proc: dict) -> set[str]:
        return {_title_key(t) for t in [proc.get("label") or "", *(proc.get("portalTitles") or [])]} - {""}
    return bool(keys(a) & keys(b))


def target(conv: dict, page: dict | None) -> dict | None:
    """{key, step} khi trang đang mở hồ sơ của một thủ tục pageResume (wizard bước 1–3, hoặc trang nộp một trang); không
    thì None."""
    caps = conv.get("client_capabilities") or {}
    if caps.get(CAPABILITY) is not True:
        return None
    page = page or {}
    igate = _igate_target(caps, page)
    if igate is None:
        igate = _own_portal_target(caps, page)
    if igate is not None:
        return igate or None
    single = _SINGLE_PAGE_URL.match(page.get("url") or "")
    if single and page.get("formKind") == "surveyjs":
        if caps.get(TU_PHAP_MOI_CAPABILITY) is not True:
            return None
        for proc in PROCEDURES:
            if (proc.get("pageResume") and proc.get("singlePageDossier")
                    and str(proc.get("keKhaiUrl") or "").endswith("/" + single.group(1))):
                return {"key": proc["key"], "step": SINGLE_PAGE}
        return None
    title = _title_key(page.get("title") or "")
    step = page.get("step") or 0
    if not title or step not in RESUME_STEPS or page.get("buttonStep") != step:
        return None
    for proc in PROCEDURES:
        # Thủ tục một trang trùng tên thủ tục wizard (khai sinh, khai tử…) nhưng không có thanh bước → chỉ xét wizard.
        if (proc.get("pageResume") and not proc.get("singlePageDossier") and not proc.get("maePortal")
                and not any(on_host(proc, host) for host in (*IGATE_HOSTS, *OWN_PORTAL_HOSTS))
                and not _lien_thong_codes(proc) and not _cu_tru_page(str(proc.get("keKhaiUrl") or ""))
                and not proc.get("businessWorkflow")
                and _title_key(proc.get("label") or "") == title):
            return {"key": proc["key"], "step": step}
    return None


def _igate_target(caps: dict, page: dict) -> dict | None:
    """Trang thuộc cổng iGate đã bật → {key, step}, hoặc {} khi chưa nhận ra (không xét tiếp nhánh tư pháp); None = không
    phải cổng iGate."""
    url = page.get("url") or ""
    case = _IGATE_CASE_URL.match(url)
    apply = _IGATE_APPLY_URL.match(url)
    host = (case or apply).group(1) if (case or apply) else ""
    if host not in IGATE_HOSTS:
        return None
    if caps.get(IGATE_CAPABILITY) is not True:
        return {}
    procs = [p for p in PROCEDURES if p.get("pageResume") and on_host(p, host)]
    if case:
        # Thủ tục không maePortal (DVCQG vào thẳng trang kê khai) thì luồng không tự chọn trang này → không mời.
        hits = [p for p in procs if p.get("maePortal") and case.group(2) in _tthc_codes(p)]
        return {"key": hits[0]["key"], "step": IGATE_CASE} if len(hits) == 1 else {}
    raw = page.get("title") or ""
    title = _title_key(raw)
    step = IGATE_STEPS.get(page.get("step") or 0)
    if not title or not step:
        return {}
    cut = len(raw) >= TITLE_SENT_MAX

    def same(proc: dict) -> bool:
        names = {_title_key(t) for t in [proc.get("label") or "", *(proc.get("portalTitles") or [])]}
        return title in names or (cut and any(name.startswith(title) for name in names))

    hits = [p for p in procs if same(p)]
    if len(hits) > 1:
        # Hai thủ tục khác mã chỉ khác nhau ở tiền tố ngoặc mà _title_key bỏ đi (Quảng Trị: "(Quảng Trị) Cấp đổi …" vs
        # "Cấp đổi …") → so nguyên văn với tên khai ở portalTitles.
        exact = fold(raw).strip(" .:;")
        hits = [p for p in hits if exact in {fold(t).strip(" .:;") for t in p.get("portalTitles") or []}] or hits
    return {"key": hits[0]["key"], "step": step} if len(hits) == 1 else {}


def _own_portal_target(caps: dict, page: dict) -> dict | None:
    """Trang nộp của cổng Bộ VHTTDL / Lai Châu / liên thông → {key, step}, {} khi chưa nhận ra; None = không phải các cổng
    này."""
    url = page.get("url") or ""
    lien_thong = _LIEN_THONG_URL.match(url)
    if lien_thong:
        if caps.get(IGATE_CAPABILITY) is not True:
            return {}
        step = LIEN_THONG_STEPS.get(page.get("ltStep") or 0, "")
        hits = [p for p in PROCEDURES if p.get("pageResume") and lien_thong.group(1) in _lien_thong_codes(p)]
        return {"key": hits[0]["key"], "step": step} if step and len(hits) == 1 else {}
    if _HKD_URL.match(url):
        workflow = _HKD_HINTS.get(page.get("bizHint") or "")
        if caps.get(IGATE_CAPABILITY) is not True or not workflow or page.get("bizStage") not in ("main", "main-root"):
            return {}
        hits = [p for p in PROCEDURES if p.get("pageResume") and p.get("businessWorkflow") == workflow]
        return {"key": hits[0]["key"], "step": HKD_STEP} if len(hits) == 1 else {}
    if _BCA_URL.match(url):
        return _bca_target(caps, page, url)
    bac_ninh = _BAC_NINH_URL.match(url)
    if bac_ninh:
        step = BAC_NINH_STEPS.get(page.get("bnTab") or 0, "")
        if caps.get(IGATE_CAPABILITY) is not True or not step:
            return {}
        hits = [p for p in PROCEDURES if p.get("pageResume") and on_host(p, BAC_NINH_HOST)
                and bac_ninh.group(1) in _bac_ninh_codes(p)]
        return {"key": hits[0]["key"], "step": step} if len(hits) == 1 else {}
    cu_tru = _CU_TRU_URL.match(url)
    if cu_tru:
        if caps.get(IGATE_CAPABILITY) is not True or not page.get("bcaAgency"):
            return {}
        hits = [p for p in PROCEDURES if p.get("pageResume") and _cu_tru_page(str(p.get("keKhaiUrl") or "")) == (
            cu_tru.group(1), _query_tt(cu_tru.group(2) or ""))]
        return {"key": hits[0]["key"], "step": SINGLE_PAGE} if len(hits) == 1 else {}
    bvh = _BVHTTDL_URL.match(url)
    host = BVHTTDL_HOST if bvh else (LAI_CHAU_HOST if _LAI_CHAU_URL.match(url) else "")
    if not host:
        return None
    if caps.get(IGATE_CAPABILITY) is not True:
        return {}
    procs = [p for p in PROCEDURES if p.get("pageResume") and on_host(p, host)]
    if bvh:
        # URL đúng mà form chưa dựng xong → chưa kết luận.
        code, step = (bvh.group(1), SINGLE_PAGE) if page.get("formKind") == "liz" else ("", "")
    else:
        found = _LAI_CHAU_CODE.search(page.get("title") or "")
        code, step = (found.group(1) if found else ""), LAI_CHAU_STEPS.get(page.get("lcStep") or 0, "")
    if not code or not step:
        return {}
    hits = [p for p in procs if code in _tthc_codes(p)]
    return {"key": hits[0]["key"], "step": step} if len(hits) == 1 else {}


def on_host(proc: dict, host: str) -> bool:
    """Thủ tục chạy trên cổng `host`: urlScope ghi đúng host, hoặc tên miền gốc của cổng tỉnh (`khanhhoa.gov.vn` →
    `dichvucong.khanhhoa.gov.vn`), hoặc portalHost."""
    scopes = (proc.get("detect") or {}).get("urlScope") or []
    return proc.get("portalHost") == host or any(host == s or host.endswith("." + s) for s in scopes)


def _bca_target(caps: dict, page: dict, url: str) -> dict:
    if caps.get(IGATE_CAPABILITY) is not True:
        return {}
    procs = [p for p in PROCEDURES if p.get("pageResume") and on_host(p, BCA_HOST)]
    case = _BCA_CASE_URL.search(url)
    if case:
        # Thủ tục nộp thẳng qua DVCQG (keKhaiUrl không phải link cổng) không biết mã nội bộ → không mời ở trang này.
        hits = [p for p in procs if _BCA_CASE_URL.search(str(p.get("keKhaiUrl") or ""))
                and _BCA_CASE_URL.search(str(p.get("keKhaiUrl") or "")).group(1) == case.group(1)]
        return {"key": hits[0]["key"], "step": BCA_CASE} if len(hits) == 1 else {}
    found = _LAI_CHAU_CODE.search(page.get("title") or "")
    if not found or not page.get("bcaForm"):
        return {}
    hits = [p for p in procs if found.group(1) in _tthc_codes(p)]
    return {"key": hits[0]["key"], "step": SINGLE_PAGE} if len(hits) == 1 else {}


def _bac_ninh_codes(proc: dict) -> set[str]:
    """Mã TTHC cổng Bắc Ninh khai ở `detect.urlIncludes` ("maThuTucHanhChinh=<mã>")."""
    codes = set()
    for url in (proc.get("detect") or {}).get("urlIncludes") or []:
        match = re.search(r"maThuTucHanhChinh=([0-9.]+)$", str(url))
        if match:
            codes.add(match.group(1))
    return codes


def _query_tt(query: str) -> str:
    found = re.search(r"(?:^|&)TT=([^&]*)", query or "")
    return found.group(1) if found else ""


def _cu_tru_page(url: str) -> tuple[str, str] | None:
    """(trang, TT) của link cổng cư trú / căn cước; None = không phải link cổng đó."""
    found = _CU_TRU_URL.match(url)
    return (found.group(1), _query_tt(found.group(2) or "")) if found else None


def _lien_thong_codes(proc: dict) -> set[str]:
    """Mã thủ tục cổng liên thông khai ở `detect.urlIncludes` ("lienthong.dichvucong.gov.vn/#/ke-khai/<mã>")."""
    codes = set()
    for url in (proc.get("detect") or {}).get("urlIncludes") or []:
        match = re.search(r"lienthong\.dichvucong\.gov\.vn/#/ke-khai/([0-9.]+)$", str(url))
        if match:
            codes.add(match.group(1))
    return codes


_LINK_CODES = {str(link["key"]): str(link.get("code") or "") for link in KE_KHAI_LINKS if link.get("key")}


def _tthc_codes(proc: dict) -> set[str]:
    """Mã TTHC của thủ tục: `code` ke_khai_links / entry + mã trong detect (`MaTTHC=` / `maThuTuc=`)."""
    codes = {_LINK_CODES.get(proc.get("key") or "", ""), str(proc.get("code") or "")}
    for url in (proc.get("detect") or {}).get("urlIncludes") or []:
        match = re.match(r"(?:MaTTHC|maThuTuc)=([0-9.]+)$", str(url))
        if match:
            codes.add(match.group(1))
    return codes - {""}
