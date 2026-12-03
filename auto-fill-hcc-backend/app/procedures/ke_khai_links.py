"""Link trang kê khai của từng thủ tục trên Cổng DVC quốc gia.

Nguồn dữ liệu: `data/ke_khai_links.json` (trước đây nằm ở auto-fill-hcc-extension/data/
procedure-links.js — đã dồn về backend để extension không phải đóng gói dữ liệu riêng).
`key` trùng key thủ tục trong registry nên chọn link nào là chọn luôn đúng pipeline điền tự động.

`provinceOnlyAgency`: khối "Chọn cơ quan thực hiện" của thủ tục này CHỈ có ô Tỉnh/Thành phố,
không có ô Phường/Xã (thủ tục do cấp tỉnh tiếp nhận). Thiếu cờ thì popup bắt cán bộ chọn đủ
tỉnh + xã mới cho đi tiếp, còn agency-select.js chờ đủ 2 ô rồi bỏ cuộc vì cổng chỉ render 1 ô.

`selectSo` / `selectSoProvinces`: thủ tục nộp tại Sở — thay vì chọn Phường/Xã, trợ lý tick radio
"Sở" ở khối "Chọn cơ quan thực hiện" rồi bấm "Nộp trực tuyến" của thẻ ĐẦU TIÊN. `selectSo: true`
áp dụng cho mọi tỉnh; `selectSoProvinces: ["danang", ...]` CHỈ áp dụng ở các tỉnh liệt kê (slug lấy
từ /locations/catalog = `code_name` bỏ dấu gạch dưới) — cùng một mã TTHC nhưng tỉnh khác vẫn nộp ở
cấp xã, bật tràn cả nước là hồ sơ đi lạc cơ quan tiếp nhận. Extension chốt cờ theo tỉnh đang chọn
ở popup.js:selectSoFor.

`soAgencyByProvince`: tick "Sở" xong cổng tự điền sẵn Sở ĐẦU danh sách ở ô thứ hai — tỉnh nào tiếp nhận ở
cơ quan khác thì khai `{"danang": "Chi cục An toàn thực phẩm thành phố"}` (slug như `selectSoProvinces`),
trợ lý chọn lại đúng option CHỨA chuỗi đó (nhãn cổng dài hơn, có thêm tên tỉnh). Tỉnh không có trong bảng
giữ Sở cổng điền sẵn. Extension chốt theo tỉnh đang chọn ở popup.js:soAgencyFor; trợ lý người dân đọc cùng
bảng (procedure_registry → agencySoByProvince).

`agencyWard`: Phường/Xã CỐ ĐỊNH phải chọn ở khối "Chọn cơ quan thực hiện", thay cho xã đang lưu
ở popup (vd "Đặc khu Cô Tô" cho các thủ tục Quảng Ninh chỉ nộp qua đặc khu). Chỉ dùng cùng thủ tục
đặc thù của một tỉnh (nhãn "Tỉnh - …"), vì tỉnh được ép theo tiền tố nhãn ở popup.js:agencyLocationFor.

`directSubmit`: trang chi tiết thủ tục KHÔNG bắt chọn Tỉnh/Thành phố hay Phường/Xã (vd 2.001428, 1.001456
của Bộ Công an cấp tỉnh) — trợ lý bấm thẳng "Nộp hồ sơ" rồi "Nộp trực tuyến". Đi cùng `needsAgencySelect: false`
để popup không đòi cán bộ chọn địa chỉ; content/agency-select.js lên đạn theo cờ này dù không có tỉnh.

`bcaSubmit`: "Nộp trực tuyến" trên DVCQG ném sang trang thủ tục của Cổng DVC Bộ Công an
(dichvucong.bocongan.gov.vn/bocongan/bothutuc/tthc?...MaTTHC=<mã>) → trợ lý bấm tiếp nút "Nộp hồ sơ"
(`a.bca-search-btn`) bên đó, chỉ khi MaTTHC trên URL trùng `code`. Đi cùng `autoConfirm: false`: luồng này
không có modal "Thông tin chung" trên DVCQG.
Thủ tục KHÔNG có trang DVCQG (vd 1.013066, 2.000076, 2.001485, 1.010919, 2.000311 về đăng ký xe — DVCQG đã gộp
sang mã mới) thì `url` là chính trang thủ tục cổng Bộ Công an `/bocongan/bothutuc/tthc?matt=<số>`, vẫn khai
`directSubmit` + `bcaSubmit`: popup lên đạn thẳng chặng "bca", mở trang xong bấm "Nộp hồ sơ" bên đó. URL này không
mang MaTTHC nên mã đối chiếu đọc ở mục "Mã thủ tục" trên trang.

`submitCardIncludes`: trang kết quả của Cổng QG ra NHIỀU thẻ cùng tên thủ tục, khác nhau ở "Cơ quan
thực hiện" / "Đối tượng". Mặc định trợ lý lấy thẻ ĐẦU; khai chuỗi này thì nó tìm đúng thẻ chứa chuỗi
đó (vd "Cơ quan thực hiện: Văn phòng Đăng ký đất đai") rồi mới bấm "Nộp trực tuyến" — bấm nhầm thẻ là
hồ sơ đi lạc cơ quan tiếp nhận ngay từ bước đầu. Không khớp thì cảnh báo và rơi về quy ước thẻ đầu.

`submitCardIncludesByWard`: như `submitCardIncludes` nhưng CHỈ áp cho Phường/Xã liệt kê, dạng
`{"Phường Liên Chiểu": "Khu vực 5 (Hòa Khánh, Liên Chiểu, Hải Vân)"}` (tên xã theo /locations/catalog).
Xã có trong bảng thì đè `submitCardIncludes`; xã khác giữ nguyên cách chọn thẻ cũ. Extension chốt
chuỗi theo xã đang chọn ở popup.js:submitCardIncludesFor.

`submitCardIndex`: chốt thẻ "Nộp trực tuyến" theo VỊ TRÍ trong danh sách kết quả (đếm từ 1), dùng khi
không có chuỗi đủ phân biệt (vd Đà Nẵng 1.013980: tick Sở xong, Văn phòng Đăng ký đất đai là thẻ thứ 2).
`submitCardIncludes` khớp được thì vẫn ưu tiên chuỗi. Danh sách chưa đủ số thẻ thì trợ lý dừng, nhường
cán bộ bấm tay, chứ không rơi về thẻ đầu.

`provincePortalFlow`: thủ tục đặc thù của tỉnh — bấm "Nộp trực tuyến" trên cổng quốc gia xong là
cổng ném sang CỔNG TỈNH, ở đó còn phải bấm "Nộp hồ sơ" đúng dòng, qua đăng nhập riêng của tỉnh rồi
chọn cơ quan tiếp nhận. `{host, rowIncludes, rowIndex, agency}` do content/portal-quangninh.js đọc:
`rowIncludes` chọn dòng theo chữ (một mã TTHC ra nhiều biến thể đồng bằng / miền núi, hải đảo),
`rowIndex` là phương án dự phòng theo vị trí, `agency` là chi nhánh phải chọn trong modal
"Thông tin chung". Đổi địa bàn tiếp nhận thì sửa `agency` ở đây, KHÔNG sửa engine.

`agencySoToggle`: slug tỉnh của lựa chọn "Phường/ Xã | Văn phòng đất đai" (bảng `AGENCY_SO_TOGGLES`, chữ ô thứ hai ở
`soText`) — vd "quangtri" cho thủ tục đất đai Quảng Trị cấp tỉnh. API chỉ giữ khoá này cho tài khoản cấp xã của đúng tỉnh
(kèm bảng ở `agencySoToggles` của phản hồi); popup hiện hai ô tròn, mặc định "Văn phòng đất đai" → gộp nhánh `so` vào cấu
hình chọn cơ quan (selectSo, soAgencyByProvince = Sở NN&MT ở ô thứ hai, submitCardIncludesByWard theo xã đang chọn hoặc văn
phòng cán bộ chọn trong list `soOptions`). Chọn
"Phường/ Xã" là luồng cũ. Trợ lý người dân dùng chung bảng chi nhánh
(procedure_registry._QT_SO_TOGGLE).

Đọc một lần lúc process khởi động, giống app/locations/catalog.py.

`provinceOnly` (tính lúc trả API, không khai tay): thủ tục ĐẶC THÙ của tỉnh chỉ hiện cho tài khoản
đúng tỉnh đó. Tỉnh suy từ tiền tố nhãn ("[Tỉnh Bắc Ninh] …", "Quảng Ninh - …", "(Lào Cai - Cấp
phường/xã) …") và host `urlScope` của registry lõi (dichvucong.quangninh.gov.vn…). Cùng ý với
`provinceOnly` khai tay bên registry trợ lý (app/channels/handfree/procedure_registry.py).
"""
import json
import re
from pathlib import Path

from app.locations.catalog import PROVINCES, find_province

_DATA_FILE = Path(__file__).parent / "data" / "ke_khai_links.json"


def _load() -> list[dict]:
    raw = json.loads(_DATA_FILE.read_text(encoding="utf-8"))
    return list(raw["links"])


KE_KHAI_LINKS: list[dict] = _load()


# ── Lựa chọn "Phường/ Xã | Văn phòng đất đai" của thủ tục đất đai Quảng Trị cấp tỉnh (người dùng chốt 02/12/2026; ô
# thứ hai đổi chữ "Sở" → "Văn phòng đất đai" ngày 03/12/2026) ──
# Tích "Văn phòng đất đai": chọn Tỉnh → tick "Sở" trên cổng → ô thứ hai chọn Sở NN&MT (người dùng chốt 03/12/2026: ô thứ
# hai trên cổng LUÔN là Sở NN&MT, không phải chi nhánh) → Đồng ý → bấm "Nộp trực tuyến" ở thẻ Chi nhánh VPĐK đất đai đã chọn
# trong list (mặc định chi nhánh của khu vực chứa xã đang chọn — bảng dưới, chép từ file Khu_vuc_VPDKDD_Quang_Tri.xlsx người
# dùng gửi 02/12/2026; "P." = phường). Xã vắng bảng (vd Đặc khu Cồn Cỏ) và chưa chọn văn phòng → không chốt thẻ, bấm thẻ
# đầu như luồng Sở chung.
QT_KHU_VUC_VPDK: dict[str, tuple[str, ...]] = {
    "I": ("Quảng Trạch", "Tân Gianh", "Trung Thuần", "Hòa Trạch", "Phú Trạch"),
    "II": ("P. Ba Đồn", "P. Bắc Gianh", "Nam Gianh", "Nam Ba Đồn"),
    "III": ("Đồng Lê", "Tuyên Hóa", "Tuyên Lâm", "Tuyên Sơn", "Tuyên Phú", "Tuyên Bình"),
    "IV": ("Minh Hóa", "Dân Hóa", "Kim Điền", "Kim Phú", "Tân Thành"),
    "V": ("Hoàn Lão", "Bố Trạch", "Bắc Trạch", "Đông Trạch", "Nam Trạch", "Phong Nha", "Thượng Trạch"),
    "VI": ("P. Đồng Hới", "P. Đồng Thuận", "P. Đồng Sơn"),
    "VII": ("Quảng Ninh", "Ninh Châu", "Trường Ninh", "Trường Sơn"),
    "VIII": ("Lệ Thủy", "Cam Hồng", "Sen Ngư", "Tân Mỹ", "Trường Phú", "Lệ Ninh", "Kim Ngân"),
    "IX": ("Vĩnh Linh", "Cửa Tùng", "Vĩnh Hoàng", "Vĩnh Thủy", "Bến Quan"),
    "X": ("Gio Linh", "Cửa Việt", "Cồn Tiên", "Bến Hải"),
    "XI": ("P. Đông Hà", "P. Nam Đông Hà"),
    "XII": ("Triệu Phong", "Ái Tử", "Triệu Bình", "Triệu Cơ", "Nam Cửa Việt"),
    "XIII": ("P. Quảng Trị",),
    "XIV": ("Hải Lăng", "Nam Hải Lăng", "Diên Sanh", "Mỹ Thủy", "Vĩnh Định"),
    "XV": ("Cam Lộ", "Hiếu Giang"),
    "XVI": ("Hướng Hiệp", "Đakrông", "Ba Lòng", "Tà Rụt", "La Lay"),
    "XVII": ("Khe Sanh", "Lao Bảo", "Tân Lập", "Hướng Lập", "Hướng Phùng", "Lìa", "A Dơi"),
}


def _qt_ten_xa_day_du(ten: str) -> str:
    """Tên xã trong bảng khu vực → tên đầy đủ như danh mục / tài khoản ("P. Đồng Hới" → "Phường Đồng Hới")."""
    return f"Phường {ten[3:]}" if ten.startswith("P. ") else f"Xã {ten}"


# Chuỗi chốt thẻ: thẻ cổng ghi "Cơ quan thực hiện: Chi nhánh Văn phòng Đăng ký đất đai khu vực VI - tỉnh Quảng Trị". Giữ
# " - tỉnh" sau số La Mã để "khu vực I" không khớp nhầm "khu vực II"/"khu vực XI".
QT_THE_CHI_NHANH_THEO_XA: dict[str, str] = {
    _qt_ten_xa_day_du(ten): f"Chi nhánh Văn phòng Đăng ký đất đai khu vực {khu_vuc} - tỉnh Quảng Trị"
    for khu_vuc, ds_xa in QT_KHU_VUC_VPDK.items() for ten in ds_xa
}

# Danh sách văn phòng cho ô chọn khi tích "Văn phòng đất đai" (người dùng chốt 03/12/2026: chọn trong list, không khoá
# theo xã) — mặc định chi nhánh của xã đang chọn, cán bộ / công dân đổi được sang chi nhánh khác. `wards` để hiện dòng
# phụ và tìm theo tên xã.
QT_VPDK_OPTIONS: list[dict] = [
    {"name": f"Chi nhánh Văn phòng Đăng ký đất đai khu vực {khu_vuc} - tỉnh Quảng Trị",
     "wards": [_qt_ten_xa_day_du(ten) for ten in ds_xa]}
    for khu_vuc, ds_xa in QT_KHU_VUC_VPDK.items()
]

# Bảng lựa chọn "Phường/ Xã | Văn phòng đất đai" cho Auto Fill, theo slug tỉnh ở khoá `agencySoToggle` của link. `soText`
# là chữ ô tròn thứ hai (người dùng đổi "Sở" → "Văn phòng đất đai" ngày 03/12/2026). `so` gộp đè lên link khi tích ô đó —
# đúng các cờ chọn cơ quan sẵn có của popup / content/agency-select.js: tick "Sở" trên cổng, ô thứ hai chọn Sở NN&MT
# (`soAgencyByProvince`), rồi bấm thẻ Chi nhánh VPĐK của xã đang chọn (`submitCardIncludesByWard`) hoặc văn phòng cán bộ chọn
# trong list `soOptions`. `submitCardRequired`: không thấy thẻ chi nhánh (kể cả sau khi lật trang "Sau") thì dừng cho cán
# bộ bấm, không lùi về thẻ đầu (thẻ đầu là chi nhánh khác).
AGENCY_SO_TOGGLES: dict[str, dict] = {
    "quangtri": {
        "soText": "Văn phòng đất đai",
        "soLabel": "Văn phòng Đăng ký đất đai - tỉnh Quảng Trị",
        # Ô chọn văn phòng (thay chỗ ô Phường/Xã của popup); chọn văn phòng khác chi nhánh của xã thì popup đè THẺ bằng tên đó.
        "soOptions": QT_VPDK_OPTIONS,
        "so": {
            "selectSo": True,
            "soAgencyByProvince": {"quangtri": "Sở Nông nghiệp và Môi trường"},
            "submitCardIncludes": "",
            "submitCardIncludesByWard": QT_THE_CHI_NHANH_THEO_XA,
            "submitCardRequired": True,
        },
    },
}


# Tài khoản cấp tỉnh giữ luồng cũ. Auto Fill có cả role "user" / "tdp" gắn xã (vd donghatest) nên không chỉ "commune"
# như trợ lý (người dùng thử bằng tài khoản role "user" ngày 02/12/2026).
_SO_TOGGLE_ROLES_TINH = frozenset({"province", "province_admin"})


def with_agency_so_toggles(links: list[dict], user: dict | None) -> tuple[list[dict], dict]:
    """Giữ `agencySoToggle` chỉ cho tài khoản của đúng tỉnh, trừ tài khoản cấp tỉnh (luồng cũ); trả kèm bảng các lựa
    chọn đang dùng để popup tra (một bản cho mọi link, khỏi nhân bảng 77 xã theo từng link)."""
    role = str((user or {}).get("role") or "")
    slug = account_province_slug(user) if user and role not in _SO_TOGGLE_ROLES_TINH else ""
    used: dict[str, dict] = {}
    result: list[dict] = []
    for link in links:
        toggle = str(link.get("agencySoToggle") or "")
        if not toggle:
            result.append(link)
        elif toggle == slug and toggle in AGENCY_SO_TOGGLES:
            used[toggle] = AGENCY_SO_TOGGLES[toggle]
            result.append(link)
        else:
            result.append({k: v for k, v in link.items() if k != "agencySoToggle"})
    return result, used


def _code_detect_parts(code: str) -> list[str]:
    """Mảnh URL nhận diện theo mã TTHC quốc gia ở bước chọn của cổng bộ/ngành.

    Bấm "Nộp trực tuyến" trên DVCQG, cổng bộ mở trang chọn quy trình dạng
    ``dvc.moc.gov.vn/vi/nps/apply?MaTTHC=1.013229&MaDVC=1.013229.01&...``. Trang này chưa có
    apply-online/process id nên chỉ mã trên URL là định danh được thủ tục. Mã luôn đủ 6 chữ số
    sau dấu chấm nên ``matthc=<mã>`` không dính mã dài hơn; ``MaDVC`` là mã TTHC + đuôi ``.xx``
    nên chốt thêm dấu chấm. Popup so khớp trên URL đã lower-case.
    """
    return [f"matthc={code}", f"madvc={code}."]


def with_ke_khai_detect_urls(procedures: list[dict]) -> list[dict]:
    """Bổ sung URL trang chi tiết DVCQG và mã TTHC vào cấu hình detect trả cho extension.

    URL kê khai và mã TTHC đã có một nguồn chuẩn ở ``ke_khai_links.json``. Ghép lúc trả API giúp
    popup nhận diện được thủ tục ngay tại trang ``/thu-tuc-hanh-chinh/<uuid>`` và tại trang chọn
    quy trình mang ``MaTTHC=`` của cổng bộ, mà không phải chép lại vào từng entry của registry.
    Entry có ``urlScope`` vẫn bị giới hạn host như cũ, nên các thủ tục tỉnh dùng chung một mã
    không nhận nhầm sang nhau.
    """
    parts_by_key: dict[str, list[str]] = {}
    for item in KE_KHAI_LINKS:
        key = str(item.get("key") or "")
        if not key:
            continue
        parts: list[str] = []
        url = str(item.get("url") or "").strip()
        if url:
            parts.append(url)
        code = str(item.get("code") or "").strip()
        if code:
            parts.extend(_code_detect_parts(code))
        if parts:
            parts_by_key[key] = parts
    result: list[dict] = []
    for procedure in procedures:
        public_procedure = dict(procedure)
        parts = parts_by_key.get(str(procedure.get("key") or ""))
        if parts:
            detect = dict(procedure.get("detect") or {})
            url_includes = list(detect.get("urlIncludes") or [])
            lowered = {str(u).lower() for u in url_includes}
            for part in parts:
                if part.lower() not in lowered:
                    url_includes.append(part)
                    lowered.add(part.lower())
            detect["urlIncludes"] = url_includes
            public_procedure["detect"] = detect
        result.append(public_procedure)
    return result


# "[Tỉnh Bắc Ninh] …", "[Tỉnh Lào Cai - Cấp Sở] …", "(Lào Cai - Cấp phường/xã) …", "Quảng Ninh - …".
# Phần bắt được chỉ tính là tỉnh khi khớp danh mục: "… do ngành Lao động - Thương binh …" không phải tỉnh.
_PROVINCE_PREFIX = re.compile(r"^\s*(?:[\[(]\s*([^\])]+?)\s*(?:[\])]|\s-\s)|(.+?)\s+-\s+)")
_PROVINCE_SLUGS = frozenset(province["slug"] for province in PROVINCES)


def _label_province_slug(label: str | None) -> str:
    match = _PROVINCE_PREFIX.match(str(label or ""))
    if not match:
        return ""
    province = find_province(match.group(1) or match.group(2) or "")
    return province["slug"] if province else ""


def _url_scope_province_slugs(detect: dict | None) -> set[str]:
    """Tỉnh theo host urlScope: dichvucong.<slug>.gov.vn, <slug>.gov.vn. Cổng bộ ngành không ra tỉnh."""
    slugs: set[str] = set()
    for scope in (detect or {}).get("urlScope") or []:
        host = re.sub(r"^[a-z]*:?//", "", str(scope).strip().lower()).split("/", 1)[0]
        slugs.update(part for part in host.split(".") if part in _PROVINCE_SLUGS)
    return slugs


def procedure_province_slugs(procedure: dict) -> list[str]:
    """Tỉnh mà thủ tục lõi chỉ dành riêng — rỗng là thủ tục dùng chung cả nước.

    Entry khai tay `provinceOnly` (như registry trợ lý) thì lấy đúng danh sách đó, không suy nữa.
    """
    if procedure.get("provinceOnly"):
        return sorted(procedure["provinceOnly"])
    slugs = _url_scope_province_slugs(procedure.get("detect"))
    label_slug = _label_province_slug(procedure.get("label"))
    if label_slug:
        slugs.add(label_slug)
    return sorted(slugs)


def link_province_slugs(link: dict, procedures_by_key: dict[str, dict]) -> list[str]:
    """Tỉnh của link kê khai: tiền tố nhãn link + tỉnh của thủ tục lõi cùng key.

    Nhãn link nhiều khi không ghi tỉnh dù thủ tục lõi đã khoá tỉnh (vd `dinh-chinh-sai-sot` Lai Châu),
    nên phải gộp cả hai. Chiều ngược lại thì KHÔNG: thủ tục lõi cổng bộ ngành không khoá tỉnh, chỉ nhãn
    link mới khoá (vd `tham-dinh-bcnckt` từng ghi "Ninh Bình - …"; 12/11/2026 bỏ tiền tố, mở toàn quốc).
    """
    if link.get("provinceOnly"):
        return sorted(link["provinceOnly"])
    slugs = set()
    label_slug = _label_province_slug(link.get("label"))
    if label_slug:
        slugs.add(label_slug)
    core = procedures_by_key.get(str(link.get("key") or ""))
    if core:
        slugs.update(procedure_province_slugs(core))
    return sorted(slugs)


def account_province_slug(user: dict | None) -> str:
    province = find_province(str((user or {}).get("tinh") or ""))
    return province["slug"] if province else ""


def visible_in_province(items: list[dict], province_slug: str) -> list[dict]:
    """Giữ thủ tục dùng chung + thủ tục riêng của `province_slug`, kèm `provinceOnly` cho extension.

    `province_slug` rỗng (tài khoản chưa gán tỉnh / tỉnh ngoài danh mục) → KHÔNG lọc, giống
    is_allowed_in_province bên trợ lý: thà hiện thừa còn hơn ẩn sạch thủ tục riêng của mọi tỉnh.
    """
    result: list[dict] = []
    for item in items:
        only = item.get("provinceOnly") or []
        if only and province_slug and province_slug not in only:
            continue
        result.append(item)
    return result


def with_province_only(items: list[dict], slugs_for) -> list[dict]:
    result: list[dict] = []
    for item in items:
        slugs = slugs_for(item)
        result.append({**item, "provinceOnly": slugs} if slugs else item)
    return result
