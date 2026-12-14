"""Normalize don vi hanh chinh cu -> moi theo cac dot sap nhap.

Cach dung:
    from app.pipelines._shared.area_remap import remap_area

    area = {"quocGia": "Viet Nam", "tinh": "Binh Thuan", "xa": "Ham Kiem", "diaChi": "To 3"}
    area = remap_area(area)
    # -> {"quocGia": "Viet Nam", "tinh": "Lam Dong", "xa": "Xa Ham Kiem", "diaChi": "To 3"}

Cach them tinh moi:
    Tao file JSON ten remap_<ten_tinh>.json trong cung thu muc _shared/data/.
    Module tu load tat ca file remap_*.json luc khoi dong.

Thon / to dan pho sap nhap (doi ten trong o dia chi chi tiet):
    data/thon_<ten_tinh>.json, moi dong mot thon cu -- xem chu thich tren _TO_DAN_PHO_MOI.

Cau truc moi entry JSON:
    {
        "tinh_cu":  "Binh Thuan",
        "xa_cu":    "Ham Kiem",
        "tinh_moi": "Lam Dong",
        "xa_moi":   "Xa Ham Kiem",
        "ghi_chu":  "..."
    }

Luu y ambiguous:
    Mot so don vi cung ten ton tai o nhieu huyen trong cung tinh cu.
    Nhung entry nay duoc danh dau "ambiguous": true trong JSON --
    module se BO QUA chung khi tra cuu, tranh mapping sai.

Khoa tuy chon:
    "huyen_cu": cap huyen cu, go nhap nhang ten xa trung o nhieu huyen (xem _REMAP_BY_DISTRICT).
    "chinh": true -- xa cu bi chia cho nhieu don vi moi, day la don vi duoc chon khi giay to
        chi ghi ten xa cu. Chi dat khi van ban sap nhap cho can cu ro (vd Ha Noi theo NQ 1656:
        xa cu chia DUNG 2 noi, mot noi "mot phan", noi kia "phan con lai").
"""

from __future__ import annotations

import contextvars
import json
import re
import unicodedata
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# Load tat ca file remap_*.json trong thu muc data/
# ---------------------------------------------------------------------------
_DATA_DIR = Path(__file__).parent / "data"

# Lookup dict: (fold(tinh_cu), fold(xa_cu)) -> {"tinh": ..., "xa": ...}
_REMAP: dict[tuple[str, str], dict[str, str]] = {}

# Lookup d\u1ef1 ph\u00f2ng: (fold(tinh_cu), fold(xa_cu) \u0111\u00e3 B\u1ece H\u1ebeT kho\u1ea3ng tr\u1eafng) -> {"tinh": ..., "xa": ...}.
# OCR/LLM \u0111\u00f4i khi tr\u1ea3 t\u00ean x\u00e3 vi\u1ebft d\u00ednh li\u1ec1n (vd "langbiang" thay v\u00ec "Lang Biang") -> exact-fold
# lookup \u1edf _REMAP tr\u01b0\u1ee3t v\u00ec c\u00f2n kho\u1ea3ng tr\u1eafng kh\u00e1c nhau. Bang nay khop bat chap khoang trang.
_REMAP_NOSPACE: dict[tuple[str, str], dict[str, str]] = {}

# Lookup CH\u1ec8 THEO T\u1ec8NH: fold(tinh_cu) -> tinh_moi. D\u00f9ng khi x\u00e3 kh\u00f4ng kh\u1edbp \u0111\u01b0\u1ee3c entry n\u00e0o (t\u00ean
# \u0111\u1ecdc sai/kh\u00f4ng c\u00f3 trong b\u1ea3ng) NH\u01afNG t\u1ec9nh c\u0169 \u0111\u00e3 bi\u1ebft ch\u1eafc \u0111\u1ed5i t\u00ean qua s\u00e1p nh\u1eadp -- v\u1eabn \u0111i\u1ec1n \u0111\u00fang
# t\u1ec9nh m\u1edbi, kh\u00f4ng gi\u1eef t\u1ec9nh c\u0169 (ch\u1eafc ch\u1eafn kh\u00f4ng c\u00f2n trong danh m\u1ee5c hi\u1ec7n h\u00e0nh -> ch\u1ecdn dropdown s\u1ebd
# l\u1ed7i). Ch\u1ec9 c\u00f3 entry cho t\u1ec9nh TH\u1ef0C S\u1ef0 xu\u1ea5t hi\u1ec7n trong b\u1ea3ng remap (\u0111\u00e3 \u0111\u1ed5i t\u00ean); t\u1ec9nh ch\u01b0a t\u1eebng \u0111\u1ed5i
# th\u00ec kh\u00f4ng c\u00f3 \u1edf \u0111\u00e2y -> h\u00e0nh vi gi\u1eef nguy\u00ean nh\u01b0 c\u0169, kh\u00f4ng \u0111\u1ee5ng v\u00e0o x\u00e3 h\u1ee3p l\u1ec7 ch\u01b0a c\u1ea7n remap.
_TINH_ONLY: dict[str, str] = {}

# fold(tinh MOI) -> {fold(tinh CU)}: moi tinh cu da nhap vao tinh moi do ("hung yen" -> {"hung yen",
# "thai binh"}). Giay to ghi TINH MOI ma xa con ten CU cua mot tinh cu KHAC thi cac bang khoa theo tinh
# cu tra truot (vd "Tuyên Quang" + "Thị trấn Yên Phú" -- thi tran cu cua Ha Giang): bang nay cho biet
# phai tra them o tinh cu nao.
_OLD_PROVINCES_BY_NEW: dict[str, set[str]] = {}

# fold(tinh_cu) -> ten tinh cu nguyen van trong bang remap ("Bắc Giang", "Hà Nam"). Lam kho tu vung
# cho correct_area(): giay to cu ghi tinh cu, OCR doc sai chinh ta thi phai sua ve DUNG ten tinh cu
# do roi de remap_area() doi sang tinh moi nhu thuong le.
_OLD_PROVINCE_NAMES: dict[str, str] = {}
# (fold(tinh_cu), fold(xa_cu)) -> ten xa cu nguyen van, cho MOI entry trong bang remap, KE CA entry
# ambiguous ma _REMAP bo qua. correct_area() can biet mot ten la CO THAT (du mo ho) de khong "sua" no
# sang mot xa ke ben, va can ten nguyen van de tra ve cho remap_area() xu ly tiep.
_OLD_WARD_NAMES: dict[tuple[str, str], str] = {}
# (fold(tinh_cu), fold(ten xa cu da bo ngoac huyen)) -> MOI cach viet nguyen van cua don vi cu (ke ca
# entry ambiguous). _OLD_WARD_NAMES chi giu entry dau nen khong biet "Ba Tô" va "Thị trấn Ba Tơ" cung
# mot khoa fold; _new_ward_only() can du ca de quyet mot ten co trung nguyen van don vi cu nao khong.
_OLD_WARD_SPELLINGS: dict[tuple[str, str], set[str]] = {}

# Lookup NGUOC: (fold_province(tinh MOI), fold_accent(xa CU)) -> ten xa MOI.
#
# Giay to cap/in LAI sau sap nhap 2025 mang TINH MOI, nhung dong dia chi tren do van con ten XA CU
# (vd CCCD: "Thon 5 Nghia Trung / Nghia Hung, Ninh Binh" -- "Nghia Trung" la xa cu thuoc tinh cu Nam
# Dinh). _REMAP key theo (tinh CU, xa cu) nen cap (tinh MOI, xa cu) tra truot hoan toan, dia chi roi
# xuong pass-through va tra ve mot ten xa KHONG CON trong danh muc -> dropdown Phuong/Xa tren cong
# bo trong. Bang nay vao dung khe do.
_REMAP_BY_NEW_PROVINCE: dict[tuple[str, str], str] = {}
# Cung mot ten xa cu, nhieu tinh cu khac nhau, cung don ve mot tinh moi nhung RA HAI xa moi khac
# nhau -> khong du can cu de chon, bo qua thay vi doan bua.
_REMAP_BY_NEW_PROVINCE_AMBIGUOUS: set[tuple[str, str]] = set()
# (tinh_moi, xa_cu, xa_moi) cua nhung entry da qua duoc vong loc ambiguous o _load_remap_files().
# Giu tam o day vi index nguoc can _fold_province(), ham do dinh nghia sau _load_remap_files().
_REMAP_SOURCE_ENTRIES: list[tuple[str, str, str]] = []

# Lookup 3 KHOA: (fold(tinh_cu), fold(xa_cu), fold_district(huyen_cu)) -> {"tinh": ..., "xa": ...}.
#
# Go dung cai nut ma canh gac "ambiguous" o _load_remap_files() danh phai bo tay: mot ten xa/phuong
# ton tai o NHIEU huyen trong cung mot tinh cu, moi cai di ve mot don vi moi khac nhau. Kinh dien
# nhat la phuong DANH SO -- "Phường 1" co o ca TP Da Lat cu (-> "Phường Xuân Hương - Đà Lạt") lan TP
# Bao Loc cu (-> "Phường 1 Bảo Lộc"). Chi co (tinh, xa) thi that su khong du can cu, nen bang 2 khoa
# BO QUA ca hai; nhung khi giay to CO ghi cap huyen thi cai nut do co loi giai chac chan.
#
# Bang nay nap TAT CA entry co "huyen_cu" -- KE CA nhung entry bi vong loc ambiguous gat di, vi day
# chinh la cho dung den chung. Khong co goi y huyen thi khong ai tra bang nay -> hanh vi cu giu nguyen.
_REMAP_BY_DISTRICT: dict[tuple[str, str, str], dict[str, str]] = {}
# Cung du lieu voi _REMAP_BY_DISTRICT, gom theo (tinh, xa): (fold(tinh_cu), fold(xa_cu)) ->
# {fold_district(huyen_cu): mapping}. Biet mot ten xa cu la TRUNG o nhieu huyen de khong tra nguyen
# ten cu ra ngoai khi thieu goi y huyen (xem _remap_area_cached, buoc 1c).
_DISTRICTS_BY_WARD: dict[tuple[str, str], dict[str, dict[str, str]]] = {}

# Lookup theo DUNG DON VI CU: (fold(tinh_cu), nhan loai, fold_accent(ten xa cu)) -> mapping. Nhan
# loai la "xa"/"phuong"/"thi tran", "" cho khoa khong nhan (gom moi nhan cung ten).
#
# _REMAP khoa theo _fold() -- mat ca nhan lan dau -- nen nhieu don vi KHAC NHAU dung chung mot khoa:
# Ha Noi co "Phường Vạn Phúc" (Ha Dong), "Xã Vạn Phúc" (Thanh Tri), "Xã Vân Phúc" (Phuc Tho) cung
# khoa "van phuc", ra ba xa moi khac nhau -> vong loc ambiguous bo ca ba, ten cu lot ra ngoai va o
# Phuong/Xa bo trong. Bang nay giu rieng tung don vi, va moi don vi tu chon dich theo thu tu: mot
# dich duy nhat, dich giu ten cu, dich danh dau "chinh". Chi tra khi _REMAP truot.
_REMAP_EXACT: dict[tuple[str, str, str], dict[str, str]] = {}
# Khoa (tinh, nhan, ten) co don vi cu ton tai, KE CA khi khong chon duoc dich -- de khong lui ve
# khoa khong nhan cho mot ten co nhan da biet la mo ho.
_REMAP_EXACT_SEEN: set[tuple[str, str, str]] = set()
# (tinh, ten) cua _REMAP_EXACT_SEEN, bo nhan: tinh cu nay co don vi cu ten do (nhan nao cung duoc).
_REMAP_EXACT_NAMES: set[tuple[str, str]] = set()


_UNIT_PREFIX_RE = re.compile(
    r"^\s*(xã|xa|phường|phuong|thị trấn|thi tran|tt)\.?\s+", re.IGNORECASE
)


def _fold(text: str) -> str:
    """Bo dau, lowercase, chuan hoa khoang trang -- dung de so sanh key.

    Tien to loai don vi phai cat TRUOC khi bo dau. Cat sau thi "Phuong Liet" (TEN THAT cua xa,
    bo dau ra "phuong liet") bi hieu la tien to "Phuong" + "Liet" -> key con moi "liet", trong khi
    ban day du "Phuong Phuong Liet" ra "phuong liet": hai ben khong bao gio gap nhau. Danh muc
    hien hanh co 9 xa dinh bay nay (Phuong Liet, Phuong Duc, Xa Dung, Phuong Son, Xa Phien...),
    va no con DE RA map mo GIA -- "Phuong Son" cut con "son" roi dung do voi entry khac.
    """
    t = _UNIT_PREFIX_RE.sub("", str(text or ""))
    t = unicodedata.normalize("NFD", t)
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn")
    t = t.replace("Đ", "D").replace("đ", "d")
    return re.sub(r"\s+", " ", t).strip().lower()


def _fold_nospace(text: str) -> str:
    """_fold() roi bo luon khoang trang -- dung de khop ten xa viet dinh lien (vd "langbiang")."""
    return _fold(text).replace(" ", "")


def _is_glued_ward_name(text: str) -> bool:
    """Ten xa co phai MOT tu viet dinh lien khong (sau khi cat nhan loai don vi).

    Phai cat "Xa/Phuong/Thi tran" TRUOC khi dem khoang trang. Dem tren chuoi tho thi
    "Phường Langbiang" (dinh lien that, chi co khoang trang cua nhan) bi cham la ten da co
    khoang trang dung -> truot ca hai bang tra nospace, tra ve nguyen "Phường Langbiang" --
    mot ten KHONG co trong danh muc, dropdown Phuong/Xa tren cong bo trong.

    Ten da co khoang trang THAT ("Phường Xuân Hương") van tra False nhu cu, nen khong bi
    dong nham qua "core" cua mot phuong khac.
    """
    core = _UNIT_PREFIX_RE.sub("", str(text or "")).strip()
    return bool(core) and " " not in core


def _fold_accent(text: str) -> str:
    """Nhu _fold() nhung GIU dau thanh -- chi bo qua VI TRI dat dau.

    _fold() bo het dau nen "Binh Thanh" (Thạnh) va "Binh Thanh" (Thành) trung key. Voi bang remap
    thi chap nhan duoc (co canh gac ambiguous khi trung dich), nhung TRA DANH MUC HIEN HANH thi
    khong: no se bien "Bình Thạnh" thanh "Xã Bình Thành" -- mot xa KHAC.

    Cach lam: tach chu cai goc va dau thanh cua tung tu, roi SAP XEP dau. Nho vay "Hòa" (kieu dat
    dau cu) va "Hoà" (kieu moi) van la MOT, con "Thạnh" (nang) va "Thành" (huyen) thi KHAC nhau.
    """
    raw = _UNIT_PREFIX_RE.sub("", str(text or "")).strip().lower()
    out: list[str] = []
    for word in re.split(r"\s+", raw):
        if not word:
            continue
        decomposed = unicodedata.normalize("NFD", word)
        base = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
        marks = sorted(ch for ch in decomposed if unicodedata.category(ch) == "Mn")
        base = base.replace("đ", "d")
        out.append(base + "".join(marks))
    return " ".join(out)


# Dau gach ngan cach ten xa voi hau to cap huyen/thanh pho ("Tân Hà - Lâm Hà"). Gom ca gach
# ngang dai ma trinh soan thao hay tu doi.
_DASH_RE = re.compile(r"\s*[-–—]+\s*")


def _fold_accent_dashless(text: str) -> str:
    """_fold_accent() roi coi dau gach nhu mot khoang trang.

    Danh muc viet hau to cap huyen/thanh pho theo HAI kieu: co gach ("Phường Cam Ly - Đà Lạt")
    va lien khong gach ("Xã Tân Hà Lâm Hà"). To khai in ra thi luon dung dau gach cho ca hai,
    nen chi nhin cach viet la khong the biet ben nao dung -- bo gach o CA HAI ben roi so thi
    het van de. Toan quoc chi 7/3321 ten xa co dau gach va bo gach xong khong ten nao trung
    ten nao, nen buoc nay khong the dong nham hai xa vao lam mot.
    """
    # Phai bo gach TRUOC khi fold: _fold_accent() gom dau thanh ve cuoi TUNG TU, nen cat mot tu
    # da fold ("ha-lam" + hai dau) thanh hai se dinh ca hai dau vao tu sau. "Tân Hà-Lâm Hà" viet
    # sat khong khoang trang la cach viet rat pho bien tren to khai.
    return _fold_accent(_DASH_RE.sub(" ", str(text or "")))


_DISTRICT_PREFIX_RE = re.compile(
    r"^(tp|thanh pho|tx|thi xa|q|quan|h|huyen|city of)\.?\s+", re.IGNORECASE
)


def _fold_district(text: str) -> str:
    """Fold ten cap huyen de so khop: bo tien to loai (TP/TX/Quan/Huyen) va duoi "cu".

    Giay to viet cap huyen du kieu: "Đà Lạt", "TP Đà Lạt", "Thành phố Đà Lạt", "TP. Đà Lạt cũ".
    Tat ca deu phai quy ve mot khoa, neu khong goi y huyen se tra truot dung luc can nhat.
    """
    folded = _fold(text)
    folded = _DISTRICT_PREFIX_RE.sub("", folded).strip()
    folded = re.sub(r"\s+cu$", "", folded).strip()
    return folded


def _expand_abbrev(text: str) -> str:
    """Mo rong viet tat phuong/xa truoc khi lookup.

    P9 / P.9 / P 9 → Phường 9
    X5 / X.5       → Xã 5
    Phường 06 / P.06 → Phường 6 (CMND, so ho khau cu in so 0 dau; danh muc va bang sap nhap khong co)
    Giu nguyen neu khong khop mau viet tat.
    """
    t = text.strip()
    # P<so> hoac P.<so> hoac P <so> (ca hoa lan thuong)
    m = re.fullmatch(r"[Pp]\.?\s*0*(\d+)", t)
    if m:
        return f"Phường {m.group(1)}"
    # X<so> hoac X.<so>
    m = re.fullmatch(r"[Xx]\.?\s*0*(\d+)", t)
    if m:
        return f"Xã {m.group(1)}"
    # Nhan day du ma so co so 0 dau: "Phường 06" -> "Phường 6".
    m = re.fullmatch(r"(phường|xã)\s+0+(\d+)", unicodedata.normalize("NFC", t), re.IGNORECASE)
    if m:
        return f"{'Phường' if m.group(1).lower() == 'phường' else 'Xã'} {m.group(2)}"
    return t


_WARD_ABBREV_LABELS = {"p": "Phường", "ph": "Phường", "x": "Xã", "tt": "Thị trấn"}
_WARD_ABBREV_RE = re.compile(r"(p|ph|x|tt)\s*\.\s*([^\W\d_].*)|(p|ph|x)\s+([^\W\d_].*)", re.IGNORECASE)


def _expand_ward_label(text: str) -> str:
    """_expand_abbrev() + nhan viet tat truoc TEN chu -- CHI cho dia chi trong nuoc.

    P. Vĩnh Hải / P.Vĩnh Hải / Ph. Vĩnh Hải / P Vĩnh Hải → Phường Vĩnh Hải; X.Vĩnh Lương → Xã Vĩnh Lương;
    TT.Diên Khánh → Thị trấn Diên Khánh. Khong ten xa nao bat dau bang tu mot chu cai "P"/"X" nen khong nuot nham
    ten that. "TT." dinh lien ten khong vao duoc _UNIT_PREFIX_RE (can khoang trang sau nhan).
    """
    t = _expand_abbrev(str(text or ""))
    m = _WARD_ABBREV_RE.fullmatch(t)
    if not m:
        return t
    label = _WARD_ABBREV_LABELS[(m.group(1) or m.group(3)).lower()]
    return f"{label} {(m.group(2) or m.group(4)).strip()}"


# Ghi chu trong ngoac o cuoi xa_cu KHONG phai ten cap huyen: "(phan)", "(mot phan)", "(thi tran)"...
_XA_CU_NOTES = {"phan", "mot phan", "phan con lai", "thi tran", "phuong", "xa", "huyen", "quan", "cu"}
_XA_CU_DISTRICT_RE = re.compile(r"^(.*\S)\s*\(([^()]+)\)\s*$")


def _split_xa_cu_district(xa_cu: str) -> tuple[str, str]:
    """Tach cap huyen ma bang remap nhet vao ngoac sau ten xa cu.

    Nhieu file remap khong dung khoa "huyen_cu" ma viet "Tân Thành (huyện Bắc Sơn)",
    "Phường 1 (TP Bạc Liêu)", "Tân An (Tân Châu)". De nguyen chuoi do lam khoa thi khong giay to
    nao khop duoc -- ca bang 2 khoa lan 3 khoa -- va xa cu roi xuong pass-through: CCCD ghi
    "Tân Thành, Bắc Sơn, Lạng Sơn" ra "Tân Thành" (mot xa KHAC o Huu Lung) thay vi "Xã Nhất Hòa".

    Tra (ten xa, ten huyen). Ngoac chi la ghi chu ("(phần)", "(thị trấn)") thi giu nguyen xa_cu.
    """
    m = _XA_CU_DISTRICT_RE.match(xa_cu)
    if not m:
        return xa_cu, ""
    inner = m.group(2).split(",")[0].strip()  # "Châu Thành, KG" -> "Châu Thành"
    if not _fold_district(inner) or _fold(inner) in _XA_CU_NOTES:
        return xa_cu, ""
    return m.group(1), inner


def _unit_label(text: str) -> str:
    """Nhan loai don vi o dau ten xa da fold: "phuong", "xa", "thi tran"; khong co nhan -> ""."""
    m = _UNIT_PREFIX_RE.match(str(text or ""))
    if not m:
        return ""
    label = _fold(m.group(1))
    return "thi tran" if label == "tt" else label


def _resolve_unit(items: list[tuple[dict[str, str], bool]], ten_cu: str) -> Optional[dict[str, str]]:
    """Dich cua MOT don vi cu: dich duy nhat, roi dich giu ten cu, roi dich "chinh". Khong chac -> None."""
    dests = {(m["tinh"], m["xa"]): m for m, _ in items}
    if len(dests) == 1:
        return next(iter(dests.values()))
    keepers = {k: m for k, m in dests.items() if _fold_accent(m["xa"]) == _fold_accent(ten_cu)}
    if len(keepers) == 1:
        return next(iter(keepers.values()))
    chinh = {(m["tinh"], m["xa"]): m for m, is_chinh in items if is_chinh}
    if len(chinh) == 1:
        return next(iter(chinh.values()))
    return None


def _load_remap_files() -> None:
    """Load tat ca remap_*.json va build lookup dict."""
    if not _DATA_DIR.exists():
        return
    
    # Track duplicate keys to mark as ambiguous
    _duplicate_tracker: dict[tuple[str, str], list[dict]] = {}
    _source_xa_cu: dict[tuple[str, str], list[str]] = {}
    # (tinh, nhan, ten co dau) -> fold_district(huyen_cu) -> ([(mapping, chinh)], ten xa cu)
    _units: dict[tuple[str, str, str], dict[str, tuple[list, str]]] = {}

    for json_file in sorted(_DATA_DIR.glob("remap_*.json")):
        try:
            with open(json_file, encoding="utf-8-sig") as f:
                entries: list[dict] = json.load(f)
        except Exception as e:  # noqa: BLE001
            import logging
            logging.getLogger(__name__).warning("area_remap: cannot load %s -- %s", json_file, e)
            continue

        for entry in entries:
            if entry.get("tinh_cu") and entry.get("xa_cu"):
                _OLD_WARD_NAMES.setdefault(
                    (_fold(entry["tinh_cu"]), _fold(entry["xa_cu"])), entry["xa_cu"]
                )
                xa_cu_ten = _split_xa_cu_district(entry["xa_cu"])[0]
                _OLD_WARD_SPELLINGS.setdefault(
                    (_fold(entry["tinh_cu"]), _fold(xa_cu_ten)), set()
                ).add(xa_cu_ten)
            # Bo qua entry ambiguous
            if entry.get("ambiguous"):
                continue
            tinh_cu = entry.get("tinh_cu") or ""
            xa_cu   = entry.get("xa_cu") or ""
            if not tinh_cu or not xa_cu:
                continue
            _OLD_PROVINCE_NAMES.setdefault(_fold(tinh_cu), tinh_cu)
            _OLD_PROVINCES_BY_NEW.setdefault(_fold(entry.get("tinh_moi") or tinh_cu), set()).add(_fold(tinh_cu))
            key = (_fold(tinh_cu), _fold(xa_cu))
            mapping = {
                "tinh": entry.get("tinh_moi") or tinh_cu,
                "xa":   entry.get("xa_moi")   or xa_cu,
            }

            # Index 3 khoa nap TRUOC vong loc ambiguous: entry ghi ro huyen_cu thi cap
            # (tinh, xa, huyen) la duy nhat, khong con gi de nham. Trung khoa 3 -> du lieu mau
            # thuan, giu entry dau va bo qua phan sau thay vi ghi de am tham.
            # Huyen ghi trong ngoac ("Tân Thành (huyện Bắc Sơn)") CHI vao bang 3 khoa: ngoac do
            # co mat chinh vi ten xa trung, thieu goi y huyen thi van khong du can cu -> bang 2
            # khoa giu nguyen nhu cu.
            huyen_cu = entry.get("huyen_cu") or ""
            xa_cu_district = xa_cu
            if not huyen_cu:
                xa_cu_district, huyen_cu = _split_xa_cu_district(xa_cu)
            is_chinh = bool(entry.get("chinh"))
            if huyen_cu:
                # Xa cu bi chia NGAY TRONG mot huyen: entry "chinh" thang, khong de entry dau tien.
                district_key = (key[0], _fold(xa_cu_district), _fold_district(huyen_cu))
                by_district = _DISTRICTS_BY_WARD.setdefault((key[0], _fold(xa_cu_district)), {})
                if is_chinh:
                    _REMAP_BY_DISTRICT[district_key] = mapping
                    by_district[_fold_district(huyen_cu)] = mapping
                else:
                    _REMAP_BY_DISTRICT.setdefault(district_key, mapping)
                    by_district.setdefault(_fold_district(huyen_cu), mapping)
            # Huyen trong ngoac chi co nghia khi giay to ghi huyen (bang 3 khoa) -- giu dung nhu bang 2 khoa.
            if xa_cu_district == xa_cu:
                unit_key = (key[0], _unit_label(xa_cu), _fold_accent(xa_cu))
                unit_items, _ = _units.setdefault(unit_key, {}).setdefault(
                    _fold_district(huyen_cu) if huyen_cu else "", ([], xa_cu)
                )
                unit_items.append((mapping, is_chinh))

            # Track all entries for this key to detect duplicates
            if key not in _duplicate_tracker:
                _duplicate_tracker[key] = []
            _duplicate_tracker[key].append(mapping)
            # key da fold (mat dau) -- index nguoc can ten xa cu CON DAU de khong dong nham
            # "Thanh" (Thanh) voi "Thanh" (Thanh). Giu ten cu cua TUNG entry (song song voi
            # _duplicate_tracker): mot khoa fold co the gom nhieu xa cu khac dau ("Ba Tô"/"Ba Tơ").
            _source_xa_cu.setdefault(key, []).append(xa_cu)
    
    # Only add entries that are NOT duplicates (or are marked ambiguous)
    for key, mappings in _duplicate_tracker.items():
        # If there are multiple different mappings for the same key, skip them all (ambiguous)
        unique_mappings = {(m["tinh"], m["xa"]) for m in mappings}
        sources = _source_xa_cu.get(key) or []
        xa_cu_goc = sources[0] if sources else ""
        if len(unique_mappings) > 1:
            # Xa cu tach ra nhieu don vi moi, NHUNG mot trong so do GIU NGUYEN ten cu ->
            # chon chinh no. Day la truong hop don vi bi cat bot dia gioi ma van giu ten:
            # giay to ghi "X" thi kha nang cao thuoc "X" moi, khong phai mieng cat sang ten
            # khac. Bo tay o day nghia la tra ve ten CU -- mot ten khong con trong danh muc,
            # dropdown Phuong/Xa se do. So sanh bang _fold_accent de "Thanh" (nang) khong
            # dong nham voi "Thanh" (huyen). So voi ten cu CUA CHINH entry do: so voi ten cu
            # cua entry dau thi "Ba Tô"->"Xã Ba Tô" luon thang, nuot ca "Thị trấn Ba Tơ"->"Xã Ba Tơ".
            keepers = [(m, src) for m, src in zip(mappings, sources)
                       if _fold_accent(m["xa"]) == _fold_accent(src)]
            unique_keepers = {(m["tinh"], m["xa"]) for m, _ in keepers}
            if len(unique_keepers) == 1:
                mappings = [keepers[0][0]]
                xa_cu_goc = keepers[0][1]
            else:
                # Multiple different destinations for same source -> ambiguous, skip
                import logging
                logging.getLogger(__name__).info(
                    "area_remap: skipping ambiguous entry %s -> %s (multiple mappings found)",
                    key, unique_mappings
                )
                continue
        
        # Single mapping or all duplicates point to same destination -> safe to use
        mapping = mappings[0]
        _REMAP[key] = mapping
        
        tinh_cu_folded, xa_cu_folded = key
        key_nospace = (tinh_cu_folded, xa_cu_folded.replace(" ", ""))
        if key_nospace not in _REMAP_NOSPACE:
            _REMAP_NOSPACE[key_nospace] = mapping
        
        if tinh_cu_folded not in _TINH_ONLY:
            _TINH_ONLY[tinh_cu_folded] = mapping["tinh"]

        if xa_cu_goc:
            _REMAP_SOURCE_ENTRIES.append((mapping["tinh"], xa_cu_goc, mapping["xa"]))

    # Moi don vi cu (tinh, nhan, ten) chon dich rieng; ten trung o nhieu huyen thi moi huyen phai ra
    # CUNG mot dich, khong thi de 1c xu ly theo huyen. Khoa khong nhan chi nhan khi moi nhan cung ten
    # ra cung mot dich ("Yên Viên" thi tran lan xa deu ve "Xã Phù Đổng").
    by_name: dict[tuple[str, str], list[Optional[dict[str, str]]]] = {}
    for (tinh_key, label, ten), districts in _units.items():
        resolved = [_resolve_unit(items, ten_cu) for items, ten_cu in districts.values()]
        dests = {(m["tinh"], m["xa"]) for m in resolved if m}
        unit = resolved[0] if len(dests) == 1 and all(resolved) else None
        _REMAP_EXACT_SEEN.add((tinh_key, label, ten))
        _REMAP_EXACT_NAMES.add((tinh_key, ten))
        if unit and label:
            _REMAP_EXACT[(tinh_key, label, ten)] = unit
        by_name.setdefault((tinh_key, ten), []).append(unit)
    for (tinh_key, ten), units in by_name.items():
        dests = {(m["tinh"], m["xa"]) for m in units if m}
        if len(dests) == 1 and all(units):
            _REMAP_EXACT[(tinh_key, "", ten)] = units[0]


_load_remap_files()  # chay 1 lan luc import


# ---------------------------------------------------------------------------
# Bang tra ten xa/phuong HIEN HANH (khong can remap) da bo khoang trang -- dung khi
# OCR/LLM tra ten xa dinh lien nhung do CHINH LA ten xa MOI (khong nam trong bang remap
# o tren, vi khong bi doi ten qua sap nhap). Vd "langbiang" (tinh "Lam Dong") -> "Phường
# Lang Biang - Đà Lạt". Xay dung tu danh muc hanh chinh hien hanh (app.locations.catalog).
# ---------------------------------------------------------------------------
_CURRENT_WARD_NOSPACE: dict[tuple[str, str], str] = {}

# Bang tra ten xa/phuong HIEN HANH theo ten da fold (CON khoang trang, da bo tien to
# "Xa/Phuong/Thi tran"). Dung cho hai ca rat pho bien sau sap nhap 2025:
#   (a) Giay to ghi TINH CU nhung XA da la ten MOI ("Bac Giang" + "Xa Hiep Hoa").
#   (b) OCR/LLM tra TEN HUYEN CU lam xa -- ma xa moi lai LAY CHINH TEN HUYEN do
#       ("huyen Hiep Hoa" -> "Xa Hiep Hoa"). Bang remap chi co key theo XA cu nen tra truot.
# Ca hai truoc day deu roi xuong nhanh _TINH_ONLY va bi XOA TRANG o Xa/Phuong.
_CURRENT_WARD: dict[tuple[str, str], str] = {}
# Ten fold bi TRUNG trong cung mot tinh -> khong du can cu de chon, bo qua thay vi doan bua.
_CURRENT_WARD_AMBIGUOUS: set[tuple[str, str]] = set()

# Nhu _CURRENT_WARD nhung khoa da BO DAU GACH o ca hai ben -- go cach viet hau to cap huyen/
# thanh pho khong khop nhau giua to khai va danh muc (vd to khai "Tân Hà - Lâm Hà", danh muc
# "Xã Tân Hà Lâm Hà"). Tra SAU _CURRENT_WARD nen ten khop san khong di qua day.
_CURRENT_WARD_DASHLESS: dict[tuple[str, str], str] = {}
_CURRENT_WARD_DASHLESS_AMBIGUOUS: set[tuple[str, str]] = set()


def _build_current_ward_index() -> None:
    try:
        from app.locations.catalog import PROVINCES, WARDS_BY_SLUG
    except Exception as e:  # noqa: BLE001
        import logging
        logging.getLogger(__name__).warning(
            "area_remap: khong nap duoc danh muc hanh chinh hien hanh -- %s", e
        )
        return
    for province in PROVINCES:
        communes = WARDS_BY_SLUG.get(province["slug"], {}).get("communes") or []
        for ward_full_name in communes:
            # Ten day du, vd "Phường Lang Biang - Đà Lạt" -> bo khoang trang toan bo.
            full_nospace = _fold_nospace(ward_full_name)
            # Phan "loi" truoc hau to "- <thanh pho>" (mot so phuong sau sap nhap co hau to
            # nay), vd "lang biang" tu "Phường Lang Biang - Đà Lạt" -> van khop duoc khi
            # OCR/LLM chi doc "langbiang", khong doc hau to thanh pho.
            core_nospace = _fold(ward_full_name).split(" - ")[0].strip().replace(" ", "")
            for tinh_key in (_fold(province["text"]), _fold(province["name"])):
                for nospace_key in (full_nospace, core_nospace):
                    key = (tinh_key, nospace_key)
                    if key not in _CURRENT_WARD_NOSPACE:
                        _CURRENT_WARD_NOSPACE[key] = ward_full_name
                # CHI index ten DAY DU. Khong index phan "loi" truoc hau to "- <thanh pho>":
                # lam vay se noi "Phuong Xuan Huong" (dung nhu option tren form) thanh "Phuong Xuan
                # Huong - Da Lat" -- da co test khoa hanh vi nay.
                for spaced_key in {_fold_accent(ward_full_name)}:
                    if not spaced_key:
                        continue
                    key = (tinh_key, spaced_key)
                    existing = _CURRENT_WARD.get(key)
                    if existing is None:
                        _CURRENT_WARD[key] = ward_full_name
                    elif existing != ward_full_name:
                        _CURRENT_WARD_AMBIGUOUS.add(key)
                dashless_key = (tinh_key, _fold_accent_dashless(ward_full_name))
                if dashless_key[1]:
                    existing = _CURRENT_WARD_DASHLESS.get(dashless_key)
                    if existing is None:
                        _CURRENT_WARD_DASHLESS[dashless_key] = ward_full_name
                    elif existing != ward_full_name:
                        _CURRENT_WARD_DASHLESS_AMBIGUOUS.add(dashless_key)


_build_current_ward_index()  # chay 1 lan luc import


# ---------------------------------------------------------------------------
# Tra NGUOC danh muc hien hanh: ten xa/phuong -> tinh dang so huu no.
#
# OCR chu viet tay tren to khai doc sai TEN TINH rat de: chi 34 tinh nhung chu viet tay thi
# "Bac Ninh" ra "lai ninh", "Bac Giang" ra "Ba Ria - Vung Tau". Cap (tinh sai, xa dung) khong
# chon duoc gi tren cong -- ca hai dropdown do. Ten xa nguoc lai rat dac trung: 2376/2745 ten
# xa chi ton tai o DUNG MOT tinh, nen khi cap khong hop le ma ten xa lai duy nhat toan quoc thi
# tinh moi la ve dang sai, khong phai xa.
# ---------------------------------------------------------------------------
# fold_accent(ten xa) -> (ten tinh khong tien to, ten xa day du trong danh muc)
_PROVINCE_BY_WARD: dict[str, tuple[str, str]] = {}
# Ten xa trung o nhieu tinh -> khong du can cu suy ra tinh, bo qua thay vi doan bua.
_WARD_NAME_AMBIGUOUS: set[str] = set()
# (fold(tinh), fold_accent(xa)) co that trong danh muc hien hanh.
_CURRENT_PAIRS: set[tuple[str, str]] = set()
# fold(ten tinh, ca dang "Tinh X" lan "X") -> ten tinh khong tien to.
_CURRENT_PROVINCES: dict[str, str] = {}
# Nhu tren nhung da bo moi ky tu khong phai chu/so -- de bat cach viet dinh lien ("TP.HoChiMinh").
_PROVINCE_NOSPACE: dict[str, str] = {}
# fold() cua MOI cach viet danh muc chap nhan: nhan day du va ten tran.
_PROVINCE_LABELS_FOLD: set[str] = set()


_PROVINCE_PREFIX_RE = re.compile(r"^(tinh|thanh pho|tp)\.?\s+")

# Nhan loai don vi cap xa dung o dau ten ("Xa Vinh Loc", "Phuong 1", "TT. Dat Do").
_WARD_LABEL_RE = re.compile(r"^\s*(xã|phường|thị trấn|tt\.?)\b", re.IGNORECASE)


def _fold_province(text: str) -> str:
    """Fold ten tinh, BO tien to loai don vi.

    Danh muc goc ghi "Tinh Bac Ninh"/"Thanh pho Ho Chi Minh", bang remap ghi "TP. Ho Chi Minh",
    con giay to thi ghi tran "Bac Ninh". Ba cach viet do phai la MOT tinh, neu khong moi dia chi
    di qua bang remap HCM deu bi cham la "khong con trong danh muc".
    """
    return _PROVINCE_PREFIX_RE.sub("", _fold(text)).strip()


# Thành phố trực thuộc trung ương (sau sắp xếp 2025): nhãn đúng là "Thành phố X", tỉnh còn lại "Tỉnh X".
# Nhiều cổng Form.io chọn option theo ĐÚNG chuỗi nhãn → "Tỉnh Đà Nẵng" sẽ TRƯỢT option "Thành phố Đà Nẵng".
# Bắc Ninh: cổng DVC đã đổi option sang "Thành phố Bắc Ninh" (khớp danh mục locations).
# Quảng Ninh: Thành phố Quảng Ninh trực thuộc TW từ 01/9/2026 (NQ 36/2026/QH16), danh mục đã đổi.
_CENTRAL_CITIES = frozenset({
    "ha noi", "hai phong", "da nang", "can tho", "ho chi minh", "hue", "bac ninh", "quang ninh",
})


def province_label(value: object) -> Optional[str]:
    """Nhãn tỉnh/thành chuẩn: 'Thành phố X' cho TP trực thuộc TW, 'Tỉnh X' cho tỉnh còn lại.

    Bỏ tiền tố loại đơn vị ở đầu (nếu có) để lấy tên trần rồi gắn lại đúng loại. Trả None khi rỗng.
    """
    text = " ".join(str(value or "").split()).strip()
    if not text:
        return None
    bare = re.sub(r"^(tỉnh|thành phố|tp\.?)\s+", "", text, flags=re.IGNORECASE).strip()
    if not bare:
        return None
    return f"{'Thành phố' if _fold(bare) in _CENTRAL_CITIES else 'Tỉnh'} {bare}"


# 9 TP trực thuộc TW từ 20/9/2026: thêm Đồng Nai (30/4/2026), Quảng Ninh + Bắc Ninh (NQ 24/8/2026).
# Tạm chỉ dùng cho hộ tịch (kết hôn, khai sinh, khai tử) qua city_province*; _CENTRAL_CITIES ở trên
# đã có Bắc Ninh, Quảng Ninh, còn thiếu Đồng Nai vì province_label() đang phục vụ mọi thủ tục khác.
_CITY_PROVINCES_2026 = _CENTRAL_CITIES | {"dong nai"}


def city_province(value: object) -> object:
    """'Tỉnh X' → 'Thành phố X' khi X đã lên thành phố trực thuộc TW; giá trị khác trả nguyên.

    Giấy tờ cấp trước khi lên thành phố ghi "Tỉnh Quảng Ninh"; remap_area giữ nguyên chuỗi đó vì
    Quảng Ninh không sáp nhập. Ô tỉnh eForm hộ tịch chỉ còn "Thành phố Quảng Ninh" nên "Tỉnh X"
    trượt option (tên trần "Quảng Ninh" thì vẫn khớp, không cần đụng).
    """
    if not isinstance(value, str):
        return value
    match = re.match(r"^\s*tỉnh\s+(.+?)\s*$", value, flags=re.IGNORECASE)
    if match and _fold(match.group(1)) in _CITY_PROVINCES_2026:
        return f"Thành phố {match.group(1)}"
    return value


def city_province_area(area):
    """city_province() cho khóa 'tinh' của object địa chỉ {quocGia, tinh, xa, diaChi}."""
    if isinstance(area, dict) and isinstance(area.get("tinh"), str):
        tinh = city_province(area["tinh"])
        if tinh != area["tinh"]:
            return {**area, "tinh": tinh}
    return area


def _ward_keys(ward_full_name: str) -> set[str]:
    """Cac cach viet ten mot xa co the gap trong du lieu doc ra.

    Ten day du ("Phuong Lang Biang - Da Lat") va phan loi truoc hau to "- <thanh pho>"
    ("Lang Biang") deu tro ve cung mot xa.
    """
    keys = {_fold_accent(ward_full_name)}
    core = _fold_accent(ward_full_name).split(" - ")[0].strip()
    if core:
        keys.add(core)
    return {key for key in keys if key}


def _build_reverse_catalog_index() -> None:
    try:
        from app.locations.catalog import PROVINCES, WARDS_BY_SLUG
    except Exception as e:  # noqa: BLE001
        import logging
        logging.getLogger(__name__).warning(
            "area_remap: khong nap duoc danh muc hanh chinh de tra nguoc -- %s", e
        )
        return
    for province in PROVINCES:
        province_name = province["name"]
        for label in (province["text"], province["name"]):
            _CURRENT_PROVINCES[_fold_province(label)] = province_name
            _PROVINCE_NOSPACE[re.sub(r"[^a-z0-9]+", "", _fold_province(label))] = province_name
            _PROVINCE_LABELS_FOLD.add(_fold(label))
        for ward_full_name in WARDS_BY_SLUG.get(province["slug"], {}).get("communes") or []:
            for key in _ward_keys(ward_full_name):
                _CURRENT_PAIRS.add((_fold_province(province_name), key))
                existing = _PROVINCE_BY_WARD.get(key)
                if existing is None:
                    _PROVINCE_BY_WARD[key] = (province_name, ward_full_name)
                elif existing[0] != province_name:
                    _WARD_NAME_AMBIGUOUS.add(key)


_build_reverse_catalog_index()  # chay 1 lan luc import


def _build_new_province_index() -> None:
    """Dung bang tra (tinh MOI, xa CU) -> xa MOI tu chinh cac entry remap da loc ambiguous."""
    for tinh_moi, xa_cu, xa_moi in _REMAP_SOURCE_ENTRIES:
        key = (_fold_province(tinh_moi), _fold_accent(xa_cu))
        if not key[0] or not key[1]:
            continue
        existing = _REMAP_BY_NEW_PROVINCE.get(key)
        if existing is None:
            _REMAP_BY_NEW_PROVINCE[key] = xa_moi
        elif existing != xa_moi:
            # Hai tinh cu khac nhau cung co xa ten nay, cung don ve mot tinh moi nhung ra hai xa
            # moi khac nhau -> khong du can cu, bo qua ca hai.
            _REMAP_BY_NEW_PROVINCE_AMBIGUOUS.add(key)


_build_new_province_index()  # chay 1 lan luc import, sau _load_remap_files()


def _remap_by_new_province(tinh: str, xa: str) -> Optional[str]:
    """Ten xa MOI khi giay to ghi TINH MOI nhung xa van la ten CU. None neu khong chac chan.

    Chi tra ket qua khi cap (tinh, xa) hien tai THUC SU khong chon duoc tren cong: dieu kien nay
    la thu chan quan trong nhat cua ca nhanh -- dia chi dang dung tot khong bao gio bi dong.
    """
    if not xa or not tinh:
        return None
    if is_current_area(tinh, xa):
        return None
    key = (_fold_province(tinh), _fold_accent(xa))
    if key in _REMAP_BY_NEW_PROVINCE_AMBIGUOUS:
        return None
    return _REMAP_BY_NEW_PROVINCE.get(key)


# Viet tat cap tinh khong nam trong danh muc: khoa = fold da bo moi ky tu khong phai chu/so.
# ket_hon va trich_luc moi noi giu mot ban sao cua danh sach nay; gio chung mot cho.
_PROVINCE_ALIASES = {
    "hcm": "Hồ Chí Minh",
    "tphcm": "Hồ Chí Minh",
    "thanhphohcm": "Hồ Chí Minh",
}


def canonical_province(value: object) -> Optional[str]:
    """Ten tinh/thanh nhu DANH MUC ghi, bo moi tien to loai don vi. Khong nhan ra -> None.

    Giay to viet ten tinh moi kieu: "TP Ho Chi Minh", "TP. Ho Chi Minh", "Thanh pho Ho Chi Minh",
    "Tinh Bac Ninh", hay tran "Ho Chi Minh" -- LLM tra lai nguyen van cach viet no doc duoc. Dropdown
    tren cong chi co MOT nhan ("Thanh pho Ho Chi Minh"), con extension khop option theo ranh gioi tu:
    "Ho Chi Minh" nam tron trong nhan do nen chon duoc, "TP Ho Chi Minh" thi khong nam trong ma cung
    khong chua nhan -> truot ca hai chieu, o tinh bo trong (req_dd367e1e8712).

    Tra ten TRAN cua danh muc ("Ho Chi Minh", "Bac Ninh") -- dung cach viet ma phan lon du lieu
    dang chay van chon duoc, va nam tron trong nhan day du nen cong liet ke kieu nao cung khop.
    """
    key = _fold_province(str(value or ""))
    if not key:
        return None
    name = _CURRENT_PROVINCES.get(key)
    if not name:
        # Viet tat dinh lien khong co khoang trang sau tien to ("TP.HCM", "TPHCM", "HCM") -- _fold_province
        # chi cat duoc tien to CO khoang trang nen cac dang nay roi het xuong day.
        compact = re.sub(r"[^a-z0-9]+", "", key)
        # Tien to dinh lien vao ten, khong co khoang trang de _fold_province cat ("TP.Hồ Chí Minh").
        bare = re.sub(r"^(tinh|thanhpho|tp)", "", compact)
        name = (
            _PROVINCE_NOSPACE.get(compact)
            or _PROVINCE_ALIASES.get(compact)
            or _PROVINCE_NOSPACE.get(bare)
            or _PROVINCE_ALIASES.get(bare)
        )
    if not name:
        return None
    return name


def canonical_ward(tinh: object, xa: object) -> Optional[str]:
    """Ten phuong/xa DAY DU trong danh muc ("Vinh Loc" -> "Xa Vinh Loc"). Khong chac -> None.

    Ten TRAN khong co nhan loai la mo ho voi chinh danh muc: HCM co ca "Xa Vinh Loc" lan "Xa Tan
    Vinh Loc", ma "Vinh Loc" nam tron trong ca hai -> extension thay 2 option cung khop long va BO
    QUA (khong doan bua), o Phuong/Xa bo trong. Dan ve ten day du thi khop CHINH XAC dung mot option.

    Chi tra khi ten fold (GIU dau thanh) ung voi DUNG MOT xa cua tinh do.
    """
    province = canonical_province(tinh)
    ward = str(xa or "").strip()
    if not province or not ward:
        return None
    key = (_fold(province), _fold_accent(ward))
    if key in _CURRENT_WARD_AMBIGUOUS:
        return None
    return _CURRENT_WARD.get(key) or current_ward_dashless(province, ward)


def current_ward_dashless(tinh: object, xa: object) -> Optional[str]:
    """Ten phuong/xa DAY DU khi to khai va danh muc viet hau to cap huyen khac nhau o dau gach.

    "Tân Hà - Lâm Hà" tren to khai va "Xã Tân Hà Lâm Hà" trong danh muc la MOT xa, nhung moi
    bang tra deu so chuoi nen cap nay truot sach -> o Phuong/Xa bi cham la ten chet va bo trong
    (req_9a2497c5d578). Bo dau gach o ca hai ben roi so la khop.

    Tra None khi khong chac: tinh khong nhan ra, hoac bo gach xong ten ung voi nhieu xa.
    """
    ward = str(xa or "").strip()
    if not ward or not str(tinh or "").strip():
        return None
    key = (_fold(tinh), _fold_accent_dashless(ward))
    if not key[1] or key in _CURRENT_WARD_DASHLESS_AMBIGUOUS:
        return None
    return _CURRENT_WARD_DASHLESS.get(key)


def is_current_area(tinh: str, xa: str) -> bool:
    """Cap tinh/xa nay co chon duoc tren cong khong (theo danh muc hanh chinh hien hanh).

    Tinh rong -> khong co gi de kiem; xa rong -> chi kiem ten tinh. Danh muc chua nap duoc
    (import loi) thi coi nhu hop le: tha bo qua con hon xoa du lieu dung.
    """
    if not _CURRENT_PROVINCES:
        return True
    province_key = _fold_province(tinh)
    if not province_key:
        return True
    if province_key not in _CURRENT_PROVINCES:
        return False
    if not str(xa or "").strip():
        return True
    return (_fold_province(_CURRENT_PROVINCES[province_key]), _fold_accent(xa)) in _CURRENT_PAIRS


def _exact_name(value: str) -> str:
    """So nguyen van ca nhan lan dau, chi bo khac biet hoa/thuong va khoang trang."""
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def _new_ward_only(tinh: str, xa: str) -> Optional[str]:
    """Ten xa CO NHAN chac chan la don vi HIEN HANH -> ten trong danh muc; khong chac -> None.

    Bang sap nhap khoa theo ten fold (mat nhan, mat dau) nen ten moi trung ten mot xa cu khac nhan
    hoac khac dau bi doi oan: "Phường Thanh Xuân" (Ha Noi moi) trung khoa "Xã Thanh Xuân" (Soc Son
    cu) -> "Xã Nội Bài"; "Xã Ba Tơ" trung khoa "Ba Tô" -> "Xã Ba Tô". Chi khang dinh khi ten khop
    NGUYEN VAN mot don vi hien hanh VA khong trung nguyen van don vi cu nao cung khoa: don vi cu co
    nhan thi so ca nhan, khong nhan thi so ten con dau. Trung -> giay to cu hay moi deu co the
    ("Phường Mường Thanh" vua la ten cu vua la ten moi) -> None, de cac buoc remap xu ly nhu cu.
    """
    full = canonical_ward(tinh, xa)
    if not full or _exact_name(full) != _exact_name(xa):
        return None
    # Khoa tinh bo tien to ("Tỉnh"/"Thành phố") cho khop khoa tinh cu cua bang sap nhap.
    for old in _OLD_WARD_SPELLINGS.get((_fold_province(tinh), _fold(xa)), ()):
        if _WARD_LABEL_RE.match(old):
            if _exact_name(old) == _exact_name(xa):
                return None
        elif _fold_accent(old) == _fold_accent(xa):
            return None
    return full


# ---------------------------------------------------------------------------
# Do GAN DUNG ten xa khi OCR doc lech dau (OPT-IN -- khong nhanh nao o tren tu goi).
# ---------------------------------------------------------------------------

# Ten fold ngan hon nguong nay thi mot ky tu lech da la mot phan qua lon cua ten -> de dung
# nham sang xa khac ("Thang" vs "Thanh", "Tan An" vs "Tan Am"). Chi do ten du dai.
_NEAR_MATCH_MIN_LEN = 6


def _off_by_one(a: str, b: str) -> bool:
    """Hai chuoi lech DUNG MOT ky tu (thay/them/bot). Bang nhau -> False."""
    if a == b:
        return False
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la == lb:
        return sum(1 for x, y in zip(a, b) if x != y) == 1
    if la > lb:
        a, b, la = b, a, lb
    i = 0
    while i < la and a[i] == b[i]:
        i += 1
    return a[i:] == b[i + 1:]


@lru_cache(maxsize=128)
def _ward_candidates(tinh: str) -> tuple[tuple[str, str], ...]:
    """Moi ten xa ma tinh nay biet -> (ten da fold, ten xa MOI tra ve).

    Gop ca ba nguon da co: ten xa CU cua tinh cu (_REMAP), ten xa CU tra theo tinh MOI
    (_REMAP_BY_NEW_PROVINCE) va ten xa HIEN HANH cua tinh (_CURRENT_WARD). Entry da bi danh
    dau ambiguous o cac bang do thi khong nhan vao day -- chung von khong du can cu.
    """
    tinh_folded = _fold(tinh)
    prov_folded = _fold_province(tinh)
    out: dict[str, set[str]] = {}

    def offer(name_folded: str, xa_moi: str) -> None:
        if name_folded and xa_moi:
            out.setdefault(name_folded, set()).add(xa_moi)

    for (prov, xa_cu), mapping in _REMAP.items():
        if prov == tinh_folded:
            offer(xa_cu, mapping["xa"])
    for (prov, xa_cu_acc), xa_moi in _REMAP_BY_NEW_PROVINCE.items():
        if prov == prov_folded and (prov, xa_cu_acc) not in _REMAP_BY_NEW_PROVINCE_AMBIGUOUS:
            offer(_fold(xa_cu_acc), xa_moi)
    for (prov, ward_acc), ward in _CURRENT_WARD.items():
        if prov == tinh_folded and (prov, ward_acc) not in _CURRENT_WARD_AMBIGUOUS:
            offer(_fold(ward_acc), ward)

    # Mot ten fold ma ra NHIEU xa moi khac nhau thi chinh no da mo ho -> bo khoi kho ung vien.
    return tuple((name, next(iter(targets))) for name, targets in out.items() if len(targets) == 1)


def near_match_ward(tinh: str, xa: str) -> str:
    """Ten xa/phuong HIEN HANH khi ten doc duoc chi lech DUNG MOT ky tu so voi ten that.

    Sinh ra de go dung mot loai loi: OCR doc sai MOT dau tren giay viet tay. Vi du that --
    to khai ghi "UBND xa Dong Lo, huyen Hiep Hoa, tinh Bac Giang" nhung OCR ra "xa Dong le":
    moi bang tra deu truot (khong bang nao chua "dong le" vi do khong phai ten hanh chinh),
    o Xa/Phuong tren cong bo trong.

    KHONG phai fallback chung -- ba lop chan giu no o dung pham vi mot loi go dau:
      1. Chi do trong PHAM VI MOT TINH da biet;
      2. Chi nhan lech DUNG MOT ky tu, va chi voi ten du dai (_NEAR_MATCH_MIN_LEN);
      3. Chi tra ve khi TAT CA ung vien cung chi ve MOT xa moi. Ten nao co tu hai ung vien
         khac dich tro len thi bo tay -- de trong con hon dien nham mot xa khac.

    Ket qua la mot PHONG DOAN co can cu, khong phai du lieu doc duoc: nguoi goi phai danh dau
    field do la default de extension to vang cho can bo soat lai.
    """
    if not tinh or not xa:
        return ""
    xa_folded = _fold(xa)
    if len(xa_folded) < _NEAR_MATCH_MIN_LEN:
        return ""
    targets = {
        xa_moi for name, xa_moi in _ward_candidates(tinh) if _off_by_one(xa_folded, name)
    }
    return targets.pop() if len(targets) == 1 else ""


def accent_only_ward(tinh: str, xa: str) -> str:
    """Ten xa/phuong HIEN HANH khi ten doc duoc chi lech DAU so voi ten that ("Đăk Cẩm" / "Phường Đăk Cấm").

    OCR chu viet tay hay doc nham dau thanh; cac bang tra so ten CON DAU nen truot, con near_match_ward()
    bo qua cap trung khoa khong dau. Chi tra ve khi trong PHAM VI MOT TINH, khoa khong dau trung DUNG MOT
    xa hien hanh; khong thi "".
    """
    if not tinh or not xa:
        return ""
    xa_folded = _fold(xa)
    targets = {xa_moi for name, xa_moi in _ward_candidates(tinh) if name == xa_folded}
    return targets.pop() if len(targets) == 1 else ""


def province_for_ward(xa: str) -> Optional[tuple[str, str]]:
    """Tinh DUY NHAT dang co phuong/xa ten nay -> (ten tinh, ten xa day du).

    Tra None khi ten xa khong co trong danh muc, hoac trung ten o nhieu tinh -- luc do khong
    du can cu de sua, giu nguyen cho nguoi dung tu chon con hon doi sang tinh khac.
    """
    key = _fold_accent(xa)
    if not key or key in _WARD_NAME_AMBIGUOUS:
        return None
    return _PROVINCE_BY_WARD.get(key)


# ---------------------------------------------------------------------------
# SUA CHINH TA ten tinh/xa do OCR doc sai (remap_area() goi mac dinh; correct_spelling=False de tat).
#
# Chi dua ve MOT ten CO THAT trong kho tu vung, KHONG doi tinh cu sang tinh moi -- viec do van la
# cua remap_area(). Giay to cu ghi "Bắc Giamg" thi sua thanh "Bắc Giang" (tinh cu), roi remap doi
# sang "Bắc Ninh" nhu moi ngay. Gia tri da khop chinh xac thi khong bao gio bi dong vao.
# ---------------------------------------------------------------------------

# Tinh: khoa (bo dau, bo khoang trang) duoi 4 ky tu thi khong sua -- "LD", "HN" la viet tat,
# remap_area co nhanh rieng. Ngan hon 8 ky tu chiu 1 loi, tu 8 ky tu chiu 2.
_PROVINCE_FIX_MIN_LEN = 4
_PROVINCE_FIX_LONG_LEN = 8
# Xa: cung nguong toi thieu voi near_match_ward; tu 12 ky tu chiu 2 loi. Duoi nguong toi thieu
# chi sua loi dau (khoa khong dau trung khit).
_WARD_FIX_MIN_LEN = 6
_WARD_FIX_LONG_LEN = 12


def _edit_distance(a: str, b: str, limit: int) -> int:
    """Khoang cach Damerau (OSA): thay/them/bot/dao hai ky tu ke nhau. Vuot limit -> limit + 1."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev2: list[int] = []
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        if min(cur) > limit:
            return limit + 1
        prev2, prev = prev, cur
    return min(prev[-1], limit + 1)


def _compact(text: str) -> str:
    """Khoa so gan dung cho ten xa: bo dau, bo nhan loai, bo moi ky tu khong phai chu/so.

    "rn" gop thanh "m": OCR rat hay doc "m" thanh "rn" (va nguoc lai), ma do la HAI loi -- vuot nguong
    voi ten ngan. Am tiet tieng Viet khong bao gio ket thuc bang "r" nen gop nhu vay khong lam trung
    hai ten that.
    """
    return re.sub(r"[^a-z0-9]+", "", _fold(text)).replace("rn", "m")


# Nhan loai don vi dung o dau ten xa, dang da _compact_labeled().
_WARD_LABELS_COMPACT = ("xa", "phuong", "thitran")


def _compact_labeled(text: str) -> str:
    """Nhu _compact() nhung GIU nhan loai ("Phường Phú Tân" -> "phuongphutan").

    _fold() chi cat duoc nhan viet DUNG. OCR doc hong chinh chu "Phường"/"Xã" ("Phưng", "XXã",
    "Phườnq") thi nhan khong cat duoc, ca chuoi lech khoi moi ten trong kho. So ca dang co nhan thi
    nhan hong chi la mot loi nhu moi loi khac.
    """
    t = unicodedata.normalize("NFD", str(text or ""))
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn").replace("Đ", "D").replace("đ", "d")
    return re.sub(r"[^a-z0-9]+", "", t.lower()).replace("rn", "m")


def _province_key(text: object) -> str:
    """Khoa so gan dung cho ten tinh: nhu _compact() nhung bo tien to "Tinh"/"Thanh pho"/"TP"."""
    return re.sub(r"[^a-z0-9]+", "", _fold_province(str(text or "")))


@lru_cache(maxsize=1)
def _province_vocab() -> tuple[tuple[str, str], ...]:
    """(khoa, ten tinh) cua moi tinh HIEN HANH va moi tinh CU co trong bang remap.

    Tinh cu trung khoa voi tinh hien hanh ("TP. Hồ Chí Minh") thi lay ten hien hanh.
    """
    out: dict[str, str] = {}
    for name in list(_CURRENT_PROVINCES.values()) + list(_OLD_PROVINCE_NAMES.values()):
        key = _province_key(name)
        if key:
            out.setdefault(key, name)
    return tuple(out.items())


def _province_known(tinh: str) -> bool:
    """Ten tinh nay da la mot cach viet remap_area() hieu duoc (khong can, va khong duoc, sua)."""
    key = _province_key(tinh)
    if canonical_province(tinh) or any(key == k for k, _ in _province_vocab()):
        return True
    city = re.sub(r"^(tp|thanh pho|thi xa|tx|city of)\.?\s+", "", _fold(tinh)).strip()
    return city in _CITY_TO_PROVINCE or _fold(tinh) in _CITY_TO_PROVINCE


def _province_candidates(tinh: str) -> list[str]:
    """Moi tinh trong kho tu vung lech khong qua nguong so voi ten doc duoc, gan nhat truoc."""
    key = _province_key(tinh)
    limit = 1 if len(key) < _PROVINCE_FIX_LONG_LEN else 2
    scored = []
    for vocab_key, name in _province_vocab():
        dist = _edit_distance(key, vocab_key, limit)
        if dist <= limit:
            scored.append((dist, name))
    return [name for _, name in sorted(scored)]


@lru_cache(maxsize=128)
def _ward_vocab(tinh: str) -> dict[str, frozenset]:
    """Khoa compact cua moi ten xa tinh nay biet -> tap (ten nguyen van, ten xa DICH hien hanh).

    Gop: xa cu cua tinh cu (_REMAP), xa cu tra theo tinh moi (_REMAP_BY_NEW_PROVINCE), xa hien hanh
    (_CURRENT_WARD, ca ten day du lan phan loi truoc hau to "- <thanh pho>"). Tinh cu da doi ten thi
    gop them kho cua tinh moi -- giay to cu hay ghi tinh cu kem ten xa MOI. Ten co that nhung mo ho
    (entry ambiguous) chi toi None: van tinh la "co that" nhung khong bao gio la dich de sua toi.
    """
    names = {tinh, canonical_province(tinh) or tinh}
    tinh_moi = _TINH_ONLY.get(_fold(tinh))
    if tinh_moi:
        names |= {tinh_moi, canonical_province(tinh_moi) or tinh_moi}
    provs = {_fold_province(n) for n in names}
    out: dict[str, set] = {}

    def offer(name: str, target: Optional[str]) -> None:
        keys = set()
        for form in (name, name.split(" - ")[0]):
            bare = _compact(form)
            keys.add(bare)
            if _UNIT_PREFIX_RE.match(form):
                keys.add(_compact_labeled(form))
            elif bare:
                # Ten xa cu trong bang remap thuong ghi tran ("Đông Lỗ") -- khong biet la xa hay phuong.
                keys.update(label + bare for label in _WARD_LABELS_COMPACT)
        for key in keys:
            if key:
                out.setdefault(key, set()).add((name, target))

    # Tinh MOI: xa cu cua MOI tinh cu da nhap vao deu la ten co that ("Tân Hòa" cua Thai Binh khi giay
    # to ghi "Hưng Yên"). Thieu thi ten do bi "sua" sang xa cu lech mot chu ("Tân Học") roi ra xa khac.
    # Dich lay theo bang tra nguoc (tinh moi, xa cu); mo ho -> None, chi tinh la co that.
    tinh_cu_khac = {p for n in names for p in _other_old_provinces(_fold(n))}
    for key, xa_cu in _OLD_WARD_NAMES.items():
        if _fold_province(key[0]) in provs:
            mapping = _REMAP.get(key)
            offer(xa_cu, mapping["xa"] if mapping else None)
        elif key[0] in tinh_cu_khac:
            for prov in provs:
                rev = (prov, _fold_accent(xa_cu))
                if rev in _REMAP_BY_NEW_PROVINCE or rev in _REMAP_BY_NEW_PROVINCE_AMBIGUOUS:
                    offer(xa_cu, None if rev in _REMAP_BY_NEW_PROVINCE_AMBIGUOUS else _REMAP_BY_NEW_PROVINCE[rev])
                    break
            else:
                offer(xa_cu, None)
    for tinh_moi, xa_cu, xa_moi in _REMAP_SOURCE_ENTRIES:
        key = (_fold_province(tinh_moi), _fold_accent(xa_cu))
        if key[0] in provs:
            offer(xa_cu, None if key in _REMAP_BY_NEW_PROVINCE_AMBIGUOUS else xa_moi)
    for (prov, ward), ward_full in _CURRENT_WARD.items():
        if _fold_province(prov) in provs:
            offer(ward_full, None if (prov, ward) in _CURRENT_WARD_AMBIGUOUS else ward_full)
    return {key: frozenset(entries) for key, entries in out.items()}


def _ward_exists(tinh: str, xa: str) -> bool:
    """Ten xa nay CO THAT trong tinh nay (hien hanh hoac cu, ke ca ten mo ho), theo DUNG cach so cua
    remap_area(): xa hien hanh so CO dau thanh, bang xa cu so khong dau.

    So khong dau ca hai thi "Xã Hiệp Hoá" (OCR doc nham dau) bi coi la co that, trong khi remap
    so danh muc hien hanh co dau nen van truot -> lot qua ca hai buoc.
    """
    if canonical_province(tinh) and is_current_area(tinh, xa):
        return True
    names = {tinh, canonical_province(tinh) or tinh}
    folds = {_fold(n) for n in names}
    provs = {_fold_province(n) for n in names}
    xa_fold, xa_acc = _fold(xa), _fold_accent(xa)
    # Tinh moi: xa cu cua cac tinh cu da nhap vao cung la ten co that (xem _ward_vocab).
    folds |= {p for f in set(folds) for p in _other_old_provinces(f)}
    return (
        any((f, xa_fold) in _OLD_WARD_NAMES for f in folds)
        or any((p, xa_acc) in _REMAP_BY_NEW_PROVINCE for p in provs)
        or any((f, xa_acc) in _CURRENT_WARD_AMBIGUOUS for f in folds)
    )


def _closest_ward(tinh: str, xa: str) -> Optional[str]:
    """Ten xa CO THAT (nguyen van, cu hoac moi) gan ten doc duoc nhat, trong pham vi tinh do.

    Moi ten trong nguong phai cung chi ve MOT xa dich; chi can mot ten chi xa khac (hoac la ten mo
    ho) la bo tay. Chu so phai giu nguyen: "Phuong 1 Bao Loc" khong bao gio thanh "Phuong 2".

    Tra ten NGUYEN VAN chu khong tra thang xa dich: xa dich di kem TINH CU co the trung ten mot xa
    cu khac cua chinh tinh do ("An Nghia" la xa moi, nhung cung la xa cu cua Hoa Binh) -> remap_area()
    doi them mot lan nua ra xa sai. Ten tra ve phai qua duoc phep thu: remap no ra dung xa dich.
    """
    key = _compact(xa)
    # "Thôn ...", "Tổ dân phố ..." khong phai ten xa -- do sat mot xa nao do cung khong duoc sua.
    if not key or _VILLAGE_PREFIX_RE.match(_fold(xa)):
        return None
    # Ten ngan: lech mot chu la qua de trung ten khac -> chi sua loi DAU (khoa khong dau trung khit,
    # vd OCR doc "Bàn Cờ" thanh "Bản Cờ").
    if len(key) < _WARD_FIX_MIN_LEN:
        limit = 0
    else:
        limit = 1 if len(key) < _WARD_FIX_LONG_LEN else 2
    digits = re.findall(r"\d+", key)
    variants = {key, _compact_labeled(xa)}
    matches: list[tuple[int, str, Optional[str]]] = []
    for name_key, entries in _ward_vocab(tinh).items():
        if re.findall(r"\d+", name_key) != digits:
            continue
        dist = min(_edit_distance(v, name_key, limit) for v in variants)
        if dist <= limit:
            matches.extend((dist, source, target) for source, target in entries)
    targets = {target for _, _, target in matches}
    if len(targets) != 1 or None in targets:
        return None
    target_key = _fold_accent(next(iter(targets)))
    for _, source, _ in sorted(matches):
        # correct_spelling=False: phep thu chi chay remap, khong goi lai chinh buoc sua (de quy).
        remapped = remap_area({"tinh": tinh, "xa": source, "diaChi": ""}, correct_spelling=False) or {}
        if _fold_accent(remapped.get("xa") or "") == target_key:
            return source
    return None


@lru_cache(maxsize=1024)
def _correct_area_cached(tinh: str, xa: str) -> tuple[str, str, tuple[str, ...]]:
    changed: list[str] = []
    if tinh and len(_province_key(tinh)) >= _PROVINCE_FIX_MIN_LEN and not _province_known(tinh):
        candidates = _province_candidates(tinh)
        chosen: Optional[str] = None
        if xa:
            # Ten xa la bang chung: "Hà Nom" lech deu Hà Nam va Hà Nội, nhung xa ghi kem chi co o
            # MOT trong hai tinh thi chon duoc tinh do.
            backed = [name for name in candidates if _ward_exists(name, xa)]
            if len(backed) == 1:
                chosen = backed[0]
        if chosen is None and len(candidates) == 1:
            chosen = candidates[0]
        if chosen is None and xa:
            # Ten tinh doc ra vo nghia nhung ten xa chi ton tai o dung mot tinh tren ca nuoc.
            found = province_for_ward(xa)
            if found:
                chosen = found[0]
        if chosen:
            tinh = chosen
            changed.append("tinh")
    if tinh and xa and _province_known(tinh) and not _ward_exists(tinh, xa):
        fixed = _closest_ward(tinh, xa)
        if fixed:
            xa = fixed
            changed.append("xa")
    return tinh, xa, tuple(changed)


# Xa goi y cua luot xu ly cho buoc sua chinh ta xa. Hai muc:
# - YEU: xa cua tai khoan quay (nguoi dan nop o quay xa nao thuong o chinh xa do). Chi dung khi ten doc duoc khong
#   gan ten xa co that nao (le ra o xa trong); KHONG de len ket qua sua chinh ta: nguoi o xa khac van nop o quay nay
#   ("Bình chính" la xa cu Bình Chánh lech 1 chu, khong phai xa quay Bình Minh).
# - MANH: xa noi nhan ho so ghi tren chinh giay ("Kinh gui: UBND xa ..."), thu tuc tu doc. Duoc de len xa cu gan
#   nhat lech chu ("Bình Lương": xa cu Bình Dương lech 1 chu, xa nhan ho so Bình Chương lech 2), tru khi ten doc chi
#   lech DAU voi mot ten co that ("Đinh Cương" la Đình Cương).
_WARD_HINTS: contextvars.ContextVar[tuple[tuple[str, bool], ...]] = contextvars.ContextVar(
    "area_remap_ward_hints", default=())
_HINT_LABEL_RE = re.compile(r"^\s*(?:hcc|tt\s*hcc|ubnd|uỷ ban nhân dân|ủy ban nhân dân)\s+", re.IGNORECASE)
_HINT_LIMIT = 2


@contextmanager
def ward_hints(*names: object, strong: bool = False):
    """Trong khoi with, buoc sua chinh ta xa (correct_area) dung cac xa nay lam goi y (muc YEU / MANH, xem tren). Ten
    dang "HCC Xã X", "Xã X - Tỉnh Y" deu nhan; ten khong phai xa hien hanh cua tinh dang sua thi bi bo qua luc dung."""
    clean = []
    for name in names:
        text = re.sub(r"^p\.\s*", "Phường ", _HINT_LABEL_RE.sub("", str(name or "").strip()), flags=re.IGNORECASE)
        text = re.split(r"\s*[-–,]\s*|\s+tỉnh\s+", text, flags=re.IGNORECASE)[0].strip()
        if text:
            clean.append((text, strong))
    token = _WARD_HINTS.set(_WARD_HINTS.get() + tuple(clean))
    try:
        yield
    finally:
        _WARD_HINTS.reset(token)


def _hinted_ward(tinh: str, xa: str, corrected: str) -> Optional[str]:
    """Xa goi y (ten hien hanh day du) khi ten xa doc duoc KHONG co that trong tinh va lech toi 2 chu voi dung mot
    xa goi y cua tinh do; con lai None. ``corrected``: ten _closest_ward() da chon ("" khi khong chon duoc) -- co ten
    thi chi goi y MANH, va khong khi ten do chi lech dau. Ten ngan, "Thôn ..." hay lech chu so thi khong."""
    hints = [name for name, strong in _WARD_HINTS.get() if strong or not corrected]
    if not hints or not tinh or not xa or not _province_known(tinh) or _ward_exists(tinh, xa):
        return None
    key = _compact(xa)
    if len(key) < _WARD_FIX_MIN_LEN or _VILLAGE_PREFIX_RE.match(_fold(xa)):
        return None
    variants = {key, _compact_labeled(xa)}
    if corrected and variants & {_compact(corrected), _compact_labeled(corrected)}:
        return None
    found = set()
    for hint in hints:
        ward = canonical_ward(tinh, hint)
        if not ward or not is_current_area(tinh, ward):
            continue
        targets = {_compact(ward), _compact(ward.split(" - ")[0]), _compact_labeled(ward)}
        if any(re.findall(r"\d+", t) != re.findall(r"\d+", key) for t in targets):
            continue
        if min(_edit_distance(v, t, _HINT_LIMIT) for v in variants for t in targets) <= _HINT_LIMIT:
            found.add(ward)
    return found.pop() if len(found) == 1 else None


def correct_area(tinh: object, xa: object) -> tuple[str, str, tuple[str, ...]]:
    """Sua loi chinh ta OCR o ten tinh va ten xa -> (tinh, xa, cac truong da sua).

    Tinh: chi sua khi ten doc duoc KHONG khop ten tinh nao (hien hanh lan cu), ve tinh gan nhat
    trong nguong. Nhieu tinh cung lot nguong thi dung ten xa lam bang chung de chon; khong chon
    duoc thi giu nguyen. Ten tinh cu duoc sua ve TINH CU -- remap_area() lo phan doi sang tinh moi.

    Xa: chi sua trong pham vi tinh (da sua hoac von dung), ve ten xa DICH hien hanh, khi moi ten lot
    nguong cung chi ve mot xa. Xa da khop chinh xac thi khong dong vao.

    Day la PHONG DOAN co can cu: truong nao nam trong tuple thu ba thi nguoi goi nen danh dau la
    default de extension to vang cho can bo soat lai.
    """
    new_tinh, new_xa, changed = _correct_area_cached(str(tinh or "").strip(), str(xa or "").strip())
    hinted = _hinted_ward(new_tinh if "tinh" in changed else str(tinh or "").strip(), str(xa or "").strip(),
                          new_xa if "xa" in changed else "")
    if hinted:
        new_xa, changed = hinted, tuple(dict.fromkeys((*changed, "xa")))
    return (
        new_tinh if "tinh" in changed else str(tinh or ""),
        new_xa if "xa" in changed else str(xa or ""),
        changed,
    )


# ---------------------------------------------------------------------------
# Bang: thanh pho/thi xa thuoc tinh -> ten tinh chinh thuc
# LLM doi khi tra "tinh" = ten thanh pho thuoc tinh (vd "Da Lat") thay vi ten tinh ("Lam Dong").
# Bang nay normalize truoc khi lookup remap xa.
# ---------------------------------------------------------------------------
_CITY_TO_PROVINCE: dict[str, str] = {
    # Lâm Đồng
    "da lat":        "Lâm Đồng",
    "bao loc":       "Lâm Đồng",
    # Đắk Lắk
    "buon ma thuot": "Đắk Lắk",
    "buon ho":       "Đắk Lắk",
    # Đắk Nông
    "gia nghia":     "Đắk Nông",
    # Bình Thuận
    "phan thiet":    "Bình Thuận",
    "la gi":         "Bình Thuận",
    # Quảng Nam
    "tam ky":        "Quảng Nam",
    "hoi an":        "Quảng Nam",
    # Quảng Trị
    "dong ha":       "Quảng Trị",
    "quang tri":     "Quảng Trị",   # thị xã Quảng Trị cũ
    # Thừa Thiên Huế → Thành phố Huế trực thuộc TW (từ 01/01/2026)
    "thua thien hue": "Huế",
    "hue":            "Huế",
    "thanh pho hue":  "Huế",
    # Bắc Ninh → Thành phố Bắc Ninh trực thuộc TW
    "bac ninh":      "Bắc Ninh",
    "thanh pho bac ninh": "Bắc Ninh",
    "tu son":        "Bắc Ninh",
    # Quảng Ninh: các thành phố thuộc tỉnh cũ. KHÔNG khóa "quang ninh": "Tỉnh Quảng Ninh" phải giữ
    # tiền tố để city_province() đổi ra "Thành phố Quảng Ninh" cho ô tỉnh eForm hộ tịch.
    "ha long":       "Quảng Ninh",
    "cam pha":       "Quảng Ninh",
    "uong bi":       "Quảng Ninh",
    "mong cai":      "Quảng Ninh",
    # Bắc Giang
    "bac giang":     "Bắc Giang",
    # Nghệ An: TP Vinh cũ tách thành các phường "Thành Vinh", "Vinh Hưng"... không phường nào mang đúng tên "Vinh"
    # nên _province_of_locality() không suy được tỉnh từ danh mục.
    "vinh":          "Nghệ An",
}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def _scan_for_xa(text: str, tinh_folded: str) -> Optional[dict]:
    """Scan tung token trong chuoi text de tim xa/phuong hop le trong bang remap.

    Dung khi LLM/OCR gop nhieu cap dia chi vao 1 truong, vi du:
        "Tu Tra - Don Duong"  (thon - xa)
        "Suoi Thong C, Don Duong"  (thon, xa)
        "Rl Lon Tu Tra"  (thon xa viet lien)

    Uu tien token dai nhat khop bang (tranh nham token con).
    """
    if not text:
        return None
    # Tach theo dau phan cach pho bien
    separators = re.compile(r"[\s,;/\-–—]+")
    raw_tokens = [t.strip() for t in separators.split(text) if t.strip()]
    if not raw_tokens:
        return None

    # Thu ghep 1, 2, 3 token lien tiep (de bat ten xa nhieu chu, vd "Nam Ban", "Ka Do")
    candidates: list[tuple[str, str]] = []  # (original_text, folded)
    for length in (3, 2, 1):
        for i in range(len(raw_tokens) - length + 1):
            chunk = " ".join(raw_tokens[i:i + length])
            candidates.append((chunk, _fold(chunk)))

    best_original = None
    best_mapping = None
    best_len = 0
    for original, folded in candidates:
        # Token số đơn lẻ trong địa chỉ thường là số nhà/ngõ (vd "Cò/1 Đồng Tâm"),
        # không đủ chứng cứ để coi là tên phường/xã. Cụm có nhãn "Phường 1" vẫn
        # được giữ vì original còn chứa tiền tố đơn vị hành chính.
        if folded.isdigit() and original.strip() == folded:
            continue
        key = (tinh_folded, folded)
        mapping = _REMAP.get(key) or _REMAP_NOSPACE.get((tinh_folded, folded.replace(" ", "")))
        if mapping and len(folded) > best_len:
            best_original = original
            best_mapping = mapping
            best_len = len(folded)

    return (best_original, best_mapping) if best_mapping else None


def _remap_exact(tinh_folded: str, xa: str) -> Optional[dict[str, str]]:
    """Tra _REMAP_EXACT: ten co nhan so dung nhan, ten tran (hoac nhan khong co don vi nao) so moi nhan."""
    ten = _fold_accent(xa)
    if not ten:
        return None
    label = _unit_label(xa)
    if label and (tinh_folded, label, ten) in _REMAP_EXACT_SEEN:
        return _REMAP_EXACT.get((tinh_folded, label, ten))
    return _REMAP_EXACT.get((tinh_folded, "", ten))


def _other_old_provinces(tinh_folded: str) -> list[str]:
    """Cac tinh CU khac (khong tinh chinh no) da nhap vao tinh moi nay. Tinh khong phai tinh moi -> []."""
    return sorted(p for p in _OLD_PROVINCES_BY_NEW.get(tinh_folded, ()) if p != tinh_folded)


def _remap_other_old_provinces(
    tinh_folded: str, xa: str, dia_chi: str
) -> tuple[Optional[dict[str, str]], bool]:
    """Ten xa CO NHAN ma tinh moi khong co don vi cu nao cung nhan -> tra DUNG nhan o cac tinh cu khac.

    Giay to ghi tinh MOI, xa la ten cu cua tinh cu KHAC: "Tuyên Quang" + "Thị trấn Yên Phú" (thi tran
    cu Bac Me, Ha Giang). _remap_exact() tren tinh moi thay nhan "thi tran" khong khop don vi nao nen
    lui ve so moi nhan va ra "Xã Yên Phú" (xa cu cua Tuyen Quang, Ham Yen) -- mot xa KHAC. Nhan ghi
    tren giay to la can cu: tra don vi dung nhan do o cac tinh cu da nhap vao.

    Khong tinh cu nao co don vi dung nhan (bang ghi ten tran "Đồng Sơn", hoac nhan tren giay to lech
    nhan trong bang) thi so moi nhan -- nhu _remap_exact() trong mot tinh -- nhung CHI KHI chinh tinh
    nay khong co don vi cu nao ten do: co thi de cac buoc duoi xu ly nhu cu (tinh moi trung ten tinh cu,
    giay to ghi "Hưng Yên" van co the la Hung Yen cu). Ten so CO dau: "Việt Hùng" (Thai Binh) khong
    phai "Việt Hưng" (Hung Yen) du chung khoa _REMAP.

    Tra (mapping, co_don_vi): co_don_vi=True khi it nhat mot tinh cu khac co don vi ten do. Co don vi
    ma khong ra duoc MOT dich (ten trung o nhieu huyen, nhieu tinh cu) thi thu ten huyen trong diaChi,
    van khong ra -> (None, True): de trong xa thay vi tra ten cu (chet) hay doan sang don vi khac.
    """
    label = _unit_label(xa)
    ten = _fold_accent(xa)
    others = _other_old_provinces(tinh_folded)
    if not ten or not others:
        return None, False
    if label and (tinh_folded, label, ten) in _REMAP_EXACT_SEEN:
        return None, False
    xa_fold = _fold(xa)
    found = [(p, label) for p in others if (p, label, ten) in _REMAP_EXACT_SEEN] if label else []
    if not found:
        # Bang ghi huyen trong ngoac ("Tân Hà (Lâm Hà)") khong vao _REMAP_EXACT_NAMES -> xet ca _DISTRICTS_BY_WARD.
        # Ten trung mot xa HIEN HANH (khac nhan) cung de cac buoc duoi: khong co nhan khop lam can cu thi
        # xa moi giu ten cu van la dich hop ly nhat, nhu truoc.
        if (
            (tinh_folded, ten) in _REMAP_EXACT_NAMES
            or (tinh_folded, xa_fold) in _DISTRICTS_BY_WARD
            or canonical_ward(tinh_folded, xa)
        ):
            return None, False
        # _DISTRICTS_BY_WARD khoa khong dau -> chi nhan khi co cach viet cu TRUNG DAU ("Tân Hưng (huyện Ba
        # Tri)" khong phai "Tân Hùng").
        found = [
            (p, "") for p in others
            if (p, ten) in _REMAP_EXACT_NAMES
            or (
                (p, xa_fold) in _DISTRICTS_BY_WARD
                and any(_fold_accent(s) == ten for s in _OLD_WARD_SPELLINGS.get((p, xa_fold), ()))
            )
        ]
    if not found:
        return None, False
    dests: dict[tuple[str, str], dict[str, str]] = {}
    for p, nhan in found:
        mapping = _REMAP_EXACT.get((p, nhan, ten))
        if mapping:
            dests[(mapping["tinh"], mapping["xa"])] = mapping
            continue
        # Don vi chi nam trong bang co huyen ("Tân Hưng (huyện Ba Tri)"): moi huyen cung MOT dich thi lay.
        by_district = {
            (m["tinh"], m["xa"]): m for m in (_DISTRICTS_BY_WARD.get((p, xa_fold)) or {}).values()
        }
        if len(by_district) != 1:
            dests = {}
            break
        dests.update(by_district)
    if len(dests) == 1:
        return next(iter(dests.values())), True
    dia_folded = _fold(dia_chi)
    hits = {
        (m["tinh"], m["xa"]): m
        for p, _ in found
        for district, m in (_DISTRICTS_BY_WARD.get((p, xa_fold)) or {}).items()
        if district and re.search(rf"(?<![a-z0-9]){re.escape(district)}(?![a-z0-9])", dia_folded)
    }
    if len(hits) == 1:
        return next(iter(hits.values())), True
    return None, True


@lru_cache(maxsize=1024)
def _remap_area_cached(
    tinh: str,
    xa: str,
    dia_chi: str,
    allow_diachi_fallback: bool,
    huyen: str = "",
) -> tuple[str, str, str]:
    """Cached version of remap logic. Returns (tinh_moi, xa_moi, dia_chi_moi)."""
    # Viết tắt tỉnh remap_area() chưa đổi được ra tên đầy đủ (lạ, hoặc "QN" không kèm xã) → xóa xa để
    # tránh điền sai.
    if tinh:
        letters_only = re.sub(r"[^a-z0-9]", "", _fold(tinh))
        if len(letters_only) <= 2:
            return (tinh, "", dia_chi)

    # Mở rộng viết tắt phường/xã trước khi lookup: P9 → Phường 9, X5 → Xã 5
    xa_expanded = _expand_abbrev(xa) if xa else xa

    # Khi xa đã có nhãn hành chính rõ, diaChi chỉ là chi tiết địa chỉ.
    xa_has_admin_label = bool(_WARD_LABEL_RE.match(xa_expanded)) if xa_expanded else False

    # Ten tinh NHU GIAY TO GHI, truoc Buoc 1. _CITY_TO_PROVINCE co ca tinh cu da doi ten ("Thua Thien
    # Hue" -> "Hue"), trong khi bang sap nhap khoa theo TINH CU -> tra bang ten da doi thi khong bao
    # gio trung, xa cu cua Hue chi con duong _remap_by_new_province() so CO dau. "Khê Tre" (OCR them
    # dau) truot ca hai, roi lot ra ngoai nguyen van.
    tinh_goc_folded = _fold(tinh)

    # Buoc 1: normalize thanh pho thuoc tinh -> ten tinh
    tinh_for_lookup = re.sub(
        r"^\s*(tp|thanh pho|thi xa|tx|city of)\.?\s+",
        "",
        _fold(tinh),
        flags=re.IGNORECASE,
    ).strip() if tinh else ""
    
    tinh_normalized = _CITY_TO_PROVINCE.get(tinh_for_lookup) or _CITY_TO_PROVINCE.get(_fold(tinh)) if tinh else None
    if tinh_normalized:
        tinh = tinh_normalized

    tinh_folded = _fold(tinh)

    # Buoc 1a: ten xa co nhan da chac chan la don vi hien hanh -> giu nguyen, khong tra bang sap
    # nhap (cac bang ben duoi khoa theo ten fold nen dong nham ten moi voi xa cu cung khoa).
    if xa_has_admin_label:
        current_full = _new_ward_only(tinh, xa_expanded)
        if current_full:
            return (tinh, current_full, dia_chi)

    # Buoc 1b: giay to CO ghi cap huyen -> tra bang 3 khoa truoc. Day la duong DUY NHAT chon dung
    # duoc mot ten xa/phuong trung o nhieu huyen trong cung tinh cu (vd "Phường 1" cua TP Da Lat cu
    # va cua TP Bao Loc cu): bang 2 khoa buoc phai bo qua ca hai vi khong du can cu, con cap
    # (tinh, xa, huyen) thi duy nhat. Tra truot -> roi xuong dung luong cu, khong doi hanh vi.
    if huyen and xa_expanded:
        mapping_huyen = _REMAP_BY_DISTRICT.get(
            (tinh_folded, _fold(xa_expanded), _fold_district(huyen))
        )
        if mapping_huyen:
            return (mapping_huyen["tinh"], mapping_huyen["xa"], dia_chi)
        # Tinh MOI + huyen cu cua mot tinh cu KHAC da nhap vao ("Hưng Yên" + "Minh Tân" + "Đông Hưng"
        # -- Dong Hung la huyen cu cua Thai Binh). Bang 3 khoa khoa theo tinh cu nen tra them o do;
        # dung MOT dich moi nhan.
        hits_huyen = {
            (m["tinh"], m["xa"]): m
            for p in _other_old_provinces(tinh_folded)
            for m in [_REMAP_BY_DISTRICT.get((p, _fold(xa_expanded), _fold_district(huyen)))]
            if m
        }
        if len(hits_huyen) == 1:
            mapping_huyen = next(iter(hits_huyen.values()))
            return (mapping_huyen["tinh"], mapping_huyen["xa"], dia_chi)

    # Buoc 1b2: bang 2 khoa bo qua ten nay (nhieu don vi cu chung khoa fold, hoac xa cu bi chia) ->
    # tra theo DUNG don vi cu. CCCD Ha Noi ghi "Phú La, Hà Đông": xa cu chia cho Duong Noi va Kien
    # Hung, truoc day lot nguyen "Phú La" ra ngoai va o Phuong/Xa bo trong. Ten tran trung ten hien
    # hanh ("Thanh Trì") hay ten co nhan khop nguyen van don vi hien hanh ("Phường Nam Cường" Lao Cai,
    # vua cu vua moi) thi de cac buoc duoi giu nguyen nhu cu.
    # Tra ca khi _REMAP CO khoa: hai don vi khac dau chung khoa fold thi _REMAP chon don vi giu ten
    # ("Phượng Sơn") va nuot luon don vi kia -- CCCD ghi "Thị trấn Phương Sơn, Lục Nam" ra "Phường
    # Phượng Sơn" thay vi "Phường Lục Nam". Khoa fold duy nhat thi hai bang ra cung mot dich.
    if xa_has_admin_label:
        dang_hien_hanh = _exact_name(canonical_ward(tinh, xa_expanded) or "") == _exact_name(xa_expanded)
    else:
        dang_hien_hanh = is_current_area(tinh, xa_expanded)
    if xa_expanded and not dang_hien_hanh:
        mapping_khac, co_don_vi_khac = _remap_other_old_provinces(tinh_folded, xa_expanded, dia_chi)
        if mapping_khac:
            return (mapping_khac["tinh"], mapping_khac["xa"], dia_chi)
        if co_don_vi_khac:
            return (tinh, "", dia_chi)
        mapping_exact = _remap_exact(tinh_folded, xa_expanded)
        if not mapping_exact and tinh_goc_folded != tinh_folded:
            mapping_exact = _remap_exact(tinh_goc_folded, xa_expanded)
        # "Thành phố Đà Nẵng"/"TP Hà Nội": bang khoa theo ten tinh tran ("da nang") -> tra lai ten da bo
        # tien to, khong thi xa cu bi chia co "chinh" (Hoa Lien, Cua Dong...) lot nguyen ten cu ra ngoai.
        if not mapping_exact and tinh_for_lookup and tinh_for_lookup != tinh_folded:
            mapping_exact = _remap_exact(tinh_for_lookup, xa_expanded)
        if mapping_exact:
            return (mapping_exact["tinh"], mapping_exact["xa"], dia_chi)

    # Buoc 1c: ten xa cu TRUNG o nhieu huyen (bang 2 khoa da bo qua) ma khong co goi y huyen dung.
    # Tra nguyen ten cu ("Phường 1") ra ngoai thi extension snap sang don vi moi CUNG TEN ("Phường 1
    # Bảo Lộc") du giay to ghi Da Lat -> sai im lang. Thu tim ten huyen trong diaChi; van khong ra
    # thi BO TRONG xa de can bo tu chon, khong doan.
    if xa_expanded and (tinh_folded, _fold(xa_expanded)) not in _REMAP:
        by_district = _DISTRICTS_BY_WARD.get((tinh_folded, _fold(xa_expanded))) or {}
        destinations = {(m["tinh"], m["xa"]) for m in by_district.values()}
        if len(destinations) > 1 and not is_current_area(tinh, xa_expanded):
            dia_folded = _fold(dia_chi)
            hits = {
                (m["tinh"], m["xa"])
                for district, m in by_district.items()
                if district and re.search(rf"(?<![a-z0-9]){re.escape(district)}(?![a-z0-9])", dia_folded)
            }
            if len(hits) == 1:
                tinh_hit, xa_hit = next(iter(hits))
                return (tinh_hit, xa_hit, dia_chi)
            # Xa de trong nhung TINH phai la tinh MOI: giu "Thái Bình"/"Hà Giang" (tinh cu, khong con
            # trong danh muc) thi o Tinh tren cong cung bo trong theo.
            tinh_dich = {t for t, _ in destinations}
            return (next(iter(tinh_dich)) if len(tinh_dich) == 1 else tinh, "", dia_chi)

    # Buoc 2: lookup bang sap nhap (tinh, xa)
    key = (tinh_folded, _fold(xa_expanded))
    mapping = _REMAP.get(key)
    if (
        not mapping
        and xa_expanded
        and tinh_goc_folded != tinh_folded
        and not is_current_area(tinh, xa_expanded)
    ):
        mapping = _REMAP.get((tinh_goc_folded, _fold(xa_expanded)))
    if not mapping and xa_expanded and _is_glued_ward_name(xa_expanded):
        # Ten xa THUC SU viet dinh lien khong dau cach (vd "langbiang" thay vi "Lang Biang") ->
        # khop bat chap khoang trang. CHI ap dung khi phan ten (sau khi cat nhan "Xa/Phuong/Thi
        # tran") dinh lien, tranh dong nham ten da co khoang trang dung nhung khac cach viet (vd
        # hau to "- <thanh pho>") vao mot xa khac.
        mapping = _REMAP_NOSPACE.get((tinh_folded, _fold_nospace(xa_expanded)))
    if mapping:
        return (mapping["tinh"], mapping["xa"], dia_chi)

    # Buoc 2b: ten xa co the DA LA ten hien hanh (khong doi qua sap nhap, khong nam trong
    # bang remap) nhung OCR/LLM tra dinh lien khong dau cach (vd "langbiang") -> tra ve dung
    # ten co khoang trang chuan tu danh muc hien hanh. CHI kich hoat khi PHAN TEN (da cat nhan
    # "Xa/Phuong/Thi tran") THUC SU la MOT TU dinh lien -- nho cat nhan truoc ma "Phường
    # Langbiang" cung vao duoc nhanh nay, con ten da co khoang trang dung (vd "Phường Xuân
    # Hương", thieu hau to "- Đà Lạt") KHONG duoc dong qua "core" cua phuong khac.
    if xa_expanded and _is_glued_ward_name(xa_expanded):
        current_ward = _CURRENT_WARD_NOSPACE.get((tinh_folded, _fold_nospace(xa_expanded)))
        if current_ward:
            return (tinh, current_ward, dia_chi)

    # Buoc 2b3: to khai va danh muc viet hau to cap huyen/thanh pho khac nhau o CHO DAU GACH --
    # to khai "Tân Hà - Lâm Hà", danh muc "Xã Tân Hà Lâm Hà" (va nguoc lai: "Cam Ly Đà Lạt" vs
    # "Phường Cam Ly - Đà Lạt"). Danh muc dung ca hai kieu nen nhin cach viet khong doan duoc ben
    # nao dung; bo gach o ca hai ben roi so. Ten khop san da ra o cac buoc tren, nen buoc nay chi
    # don nhung cap truoc day truot sach va bi cham la ten chet (-> o Phuong/Xa bo trong).
    current_ward_dash = current_ward_dashless(tinh, xa_expanded)
    if current_ward_dash:
        return (tinh, current_ward_dash, dia_chi)

    # Buoc 2b2: giay to mang TINH MOI nhung dong dia chi con ten XA CU. Rat pho bien voi giay to
    # cap/in lai sau sap nhap 2025 (vd CCCD ghi "Thon 5 Nghia Trung / Nghia Hung, Ninh Binh": tinh
    # da la ten moi "Ninh Binh", con "Nghia Trung" la xa CU cua tinh cu Nam Dinh). _REMAP key theo
    # (tinh CU, xa cu) nen cap nay tra truot het cac buoc tren, roi xuong pass-through va tra ve mot
    # ten xa khong con trong danh muc -> dropdown Phuong/Xa tren cong bo trong.
    # _remap_by_new_province() chi tra ket qua khi cap hien tai THUC SU khong chon duoc tren cong,
    # nen khong the dong nham mot dia chi dang dung tot.
    xa_moi_theo_tinh_moi = _remap_by_new_province(tinh, xa_expanded)
    if xa_moi_theo_tinh_moi:
        return (tinh, xa_moi_theo_tinh_moi, dia_chi)

    # Buoc 2c: xa khong khop entry nao, nhung TINH CU DA BIET CHAC doi ten qua sap nhap (co trong
    # bang remap) -> phai dien TINH MOI (tinh cu chac chan khong con trong danh muc hien hanh, giu
    # nguyen se khong chon duoc tren cong). Tinh nao CHUA TUNG doi ten thi khong co trong _TINH_ONLY
    # -> roi xuong cac nhanh cu, khong dung den xa hop le chua can remap.
    tinh_only_moi = _TINH_ONLY.get(tinh_folded)
    if tinh_only_moi and _fold(tinh_only_moi) != tinh_folded:
        # Truoc khi BO TRONG xa, thu mot nhip cuoi: ten xa co the DA LA TEN HIEN HANH cua tinh MOI.
        # Hai duong dan toi day:
        #   (a) Giay to ghi tinh CU nhung xa da la ten MOI (vd "Bac Giang" + "Xa Hiep Hoa").
        #   (b) OCR/LLM tra TEN HUYEN CU lam xa -- rat pho bien vi sau sap nhap 2025 nhieu xa moi
        #       lay chinh ten huyen cu (huyen Hiep Hoa -> "Xa Hiep Hoa"). Bang remap chi co key theo
        #       ten XA cu nen tra truot.
        # Dung dung trieu chung "co luc remap duoc co luc khong": ket qua doi theo viec agent tra
        # ten xa cu hay ten huyen. So ten CO DAU (_fold_accent) de khong dong nham "Binh Thanh"
        # sang "Binh Thanh"; ten fold trung nhau trong cung tinh thi bo qua, khong doan bua.
        if xa_expanded:
            ward_key = (_fold(tinh_only_moi), _fold_accent(xa_expanded))
            if ward_key not in _CURRENT_WARD_AMBIGUOUS:
                current_ward_spaced = _CURRENT_WARD.get(ward_key)
                if current_ward_spaced:
                    return (tinh_only_moi, current_ward_spaced, dia_chi)
        # Van khong ra: BO TRONG xa de can bo tu chon (khong du can cu giu ten xa cu, vi ca tinh do
        # da to chuc lai).
        return (tinh_only_moi, "", dia_chi)

    if xa_has_admin_label:
        return (tinh, xa_expanded, dia_chi)

    # MẶC ĐỊNH TẮT fallback
    if not allow_diachi_fallback:
        return (tinh, xa_expanded, dia_chi)

    # Buoc 3: fallback A — thu dung diaChi lam xa
    if dia_chi and xa_expanded:
        key_dia = (tinh_folded, _fold(dia_chi))
        mapping_dia = _REMAP.get(key_dia)
        if mapping_dia:
            return (mapping_dia["tinh"], mapping_dia["xa"], xa_expanded)

    # Buoc 4: fallback B — scan token trong xa hoac diaChi
    for scan_src, keep_as_detail in ((xa_expanded, True), (dia_chi, False)):
        if not scan_src:
            continue
        result = _scan_for_xa(scan_src, tinh_folded)
        if result:
            matched_original, matched_mapping = result
            if keep_as_detail:
                return (matched_mapping["tinh"], matched_mapping["xa"], scan_src)
            else:
                return (matched_mapping["tinh"], matched_mapping["xa"], xa_expanded)

    return (tinh, xa_expanded, dia_chi)


# Đơn vị DƯỚI cấp xã — không bao giờ là tên xã/phường. Cố ý KHÔNG có "bản"/"làng": tên xã vùng cao
# hay bắt đầu bằng "Bản ..." nên đoán theo tiền tố đó là xoá nhầm xã thật.
_VILLAGE_PREFIX_RE = re.compile(
    r"^(thon|xom|ap|buon|khom|soc|to dan pho|tdp|to|khu pho|kp|khu dan cu|kdc)\b[\s.]"
)


# Thôn / tổ dân phố sáp nhập: giấy tờ cấp trước còn ghi tên thôn/tổ dân phố cũ, ô địa chỉ chi tiết
# phải ghi tên mới. Dữ liệu nằm ở data/thon_<tinh>.json -- KHÔNG đặt tên remap_*.json: tên đó là
# bảng phường/xã, _load_remap_files() sẽ nạp nhầm. Mỗi dòng một thôn cũ:
#     {"tinh": "Quảng Trị", "xa": "Xã Quảng Trạch", "loai": "Thôn",
#      "thon_cu": "Tú Loan 1", "thon_moi": "Tú Loan", "ghi_chu": "căn cứ, lý do..."}
# - "tinh", "xa": đơn vị HIỆN HÀNH. Ra được xã mới rồi mới đổi thôn, nên tên chung chung ("Thanh
#   Bình") ở nơi khác không bị đụng; giấy tờ ghi tỉnh/xã cũ thì bảng phường/xã đổi ra xã mới trước.
# - "loai": loại của thôn MỚI (khoá của _TIEN_TO_CUNG_LOAI); một xã có thể vừa có thôn vừa có bản.
#   Tiền tố cũ đứng trước tên ("Thôn", "Khu phố", "TDP"...) đổi theo, tên trần thì chỉ đổi tên.
# - "thon_cu" không kèm tiền tố. Tên mới tự khớp chính nó ("Thôn Đồng Ngư" thành "Tổ dân phố Đồng
#   Ngư"), không cần khai. Thôn GIỮ NGUYÊN chỉ phải khai (thon_cu = thon_moi) khi tên của nó chứa tên
#   một thôn bị đổi: thiếu dòng "Hua Chít" thì "Chít" bên trong bị đổi thành "Pha Mu".
# - Thôn cũ bị chia cho nhiều thôn mới (một xóm, một số hộ) thì KHÔNG khai: không biết người ở phần nào.
# - Tên ghép số khai cả hai chiều ("1 Phú Vinh" / "Phú Vinh 1"). Tên bắt đầu bằng số ("3", "3 Hải
#   Thành") hoặc chỉ một tiếng ("Đông") chỉ đổi khi có tiền tố ("TDP 3", "Thôn Đông"): "Số 3" là số nhà,
#   "Đông" nằm trong "Đông Hà". Hai cách đặt dấu ("Hòa" / "Hoà") khai thành hai dòng.
# - Tên trần trùng tên xã (hiện hành hay xã cũ nhập vào) hoặc đứng ngay sau cấp hành chính / đường phố
#   ("xã Quảng Phương", "đường Hà Trung") không đổi.
# - "xa_cu" (không bắt buộc): xã/phường CŨ của thôn cũ, khi tên thôn cũ chỉ phân biệt được theo xã cũ
#   ("Khu phố 4" của Phường 1 cũ và "Khu phố 4" của Phường 3 cũ cùng nhập Phường Quảng Trị, vào hai khu
#   phố mới khác nhau). Dòng có "xa_cu" chỉ dùng khi giấy tờ ghi đúng xã cũ đó ở ô xã (tên viết như bảng
#   phường/xã: "Phường 1", "Phường An Đôn"); ô xã đã ghi xã hiện hành thì không biết thôn thuộc xã cũ nào,
#   giữ nguyên. Dòng này không bị luật "thôn cũ trùng tên một thôn mới" bỏ: xã cũ đã cho biết là tên cũ.
# Dòng sai (thiếu ô, loại lạ, một thôn cũ hai tên mới, một thôn mới hai loại, thôn cũ trùng tên một thôn
# mới khác) bị bỏ qua và ghi vào _THON_DATA_PROBLEMS; test kiểm danh sách đó rỗng và mọi xã có trong
# danh mục hiện hành.
_TO_DAN_PHO_MOI: dict[tuple[str, str], dict[str, tuple[str, str]]] = {}
# (tỉnh, xã hiện hành) -> {khoá xã cũ (_khoa_xa_cu) -> {thôn cũ: (thôn mới, loại)}}: các dòng có "xa_cu".
_TO_DAN_PHO_THEO_XA_CU: dict[tuple[str, str], dict[str, dict[str, tuple[str, str]]]] = {}
_THON_DATA_PROBLEMS: list[str] = []
_THON_FIELDS = ("tinh", "xa", "loai", "thon_cu", "thon_moi")

# Tiền tố đơn vị dưới xã đứng ngay trước tên ("TDP.Ngọc Tỉnh", "Khu phố Ngọc Lâm"). "Tổ" trần là
# cách viết tắt tổ dân phố đánh số ("Tổ 3" ở Đồng Sơn), đặt sau "tổ dân phố" để ưu tiên khớp đủ.
# "Khối phố" là tổ dân phố cũ của Quảng Nam (nay Đà Nẵng), đợt 2026 đổi thành tổ dân phố.
_TO_DAN_PHO_PREFIX = (
    r"thôn|xóm|làng|bản|ấp|khóm|buôn|tổ\s+dân\s+phố|tdp|khu\s+phố|khối\s+phố|kp|khu\s+dân\s+cư|kdc|tổ"
)
# Các "loai" dùng được trong data/thon_*.json -> cách viết đã đúng loại đơn vị thì giữ nguyên ("TDP
# Ngọc Tỉnh" ra "TDP Liễu Khê"). Thêm loại mới thì thêm cả ở đây lẫn vào _TO_DAN_PHO_PREFIX.
_TIEN_TO_CUNG_LOAI: dict[str, set[str]] = {
    "Tổ dân phố": {"tổ dân phố", "tdp"},
    "Khu phố": {"khu phố", "kp"},
    "Thôn": {"thôn"},
    "Bản": {"bản"},
    "Xóm": {"xóm"},
    "Làng": {"làng"},
    "Ấp": {"ấp"},
    "Khóm": {"khóm"},
    "Buôn": {"buôn"},
}
# Tên trần đứng ngay sau những chữ này là tên xã / huyện / đường, không phải thôn.
_KHONG_PHAI_THON_TRUOC = re.compile(
    r"(?<!\w)(?:xã|phường|thị\s+trấn|thị\s+xã|huyện|quận|tỉnh|thành\s+phố|tp|tt|p"
    r"|đường|phố|ngõ|ngách|hẻm|kiệt)\s*\.?\s*$",
    re.IGNORECASE,
)


def _thon_key(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _khoa_xa_cu(xa_cu: object) -> str:
    """Khoá so xã cũ của dòng "xa_cu": "Phường 01", "P. An Đôn", "Phường 1 (thị xã Quảng Trị)" -> "01"->"1"..."""
    ten = _split_xa_cu_district(_expand_ward_label(str(xa_cu or "")).strip())[0]
    return re.sub(r"(?<!\d)0+(?=\d)", "", _fold(ten))


def _load_thon_files(
    data_dir: Path = _DATA_DIR,
    theo_xa_cu: Optional[dict[tuple[str, str], dict[str, dict[str, tuple[str, str]]]]] = None,
) -> tuple[dict[tuple[str, str], dict[str, tuple[str, str]]], list[str]]:
    """Đọc data/thon_*.json -> ((tỉnh, xã) -> {thôn cũ: (thôn mới, loại)}, danh sách dòng sai).

    Dòng có "xa_cu" không vào kết quả chính mà ghi vào `theo_xa_cu` (nếu truyền) theo khoá xã cũ.
    """
    bang_xa: dict[tuple[str, str], dict[str, tuple[str, str]]] = {}
    if theo_xa_cu is None:
        theo_xa_cu = {}
    # Khoá fold -> (tỉnh, xã) của dòng đầu: "Xã Quảng Trạch" / "Quảng Trạch" là một xã.
    ten_xa: dict[tuple[str, str], tuple[str, str]] = {}
    loai_moi: dict[tuple[str, str], dict[str, str]] = {}
    loi: list[str] = []
    for json_file in sorted(data_dir.glob("thon_*.json")):
        try:
            with open(json_file, encoding="utf-8-sig") as f:
                rows = json.load(f)
        except Exception as e:  # noqa: BLE001
            loi.append(f"{json_file.name}: không đọc được -- {e}")
            continue
        if not isinstance(rows, list):
            loi.append(f"{json_file.name}: phải là danh sách dòng [...]")
            continue
        for so, row in enumerate(rows, 1):
            noi = f"{json_file.name} dòng {so}"
            if not isinstance(row, dict):
                loi.append(f"{noi}: không phải object {{...}}")
                continue
            o = {k: unicodedata.normalize("NFC", str(row.get(k) or "")).strip() for k in _THON_FIELDS}
            thieu = [k for k in _THON_FIELDS if not o[k]]
            if thieu:
                loi.append(f"{noi}: thiếu {', '.join(thieu)}")
                continue
            if o["loai"] not in _TIEN_TO_CUNG_LOAI:
                loi.append(f"{noi}: loại \"{o['loai']}\" chưa hỗ trợ (dùng: {', '.join(_TIEN_TO_CUNG_LOAI)})")
                continue
            khoa = ten_xa.setdefault((_fold_province(o["tinh"]), _fold(o["xa"])), (o["tinh"], o["xa"]))
            xa_cu = _khoa_xa_cu(row.get("xa_cu")) if str(row.get("xa_cu") or "").strip() else ""
            if xa_cu:
                doi = theo_xa_cu.setdefault(khoa, {}).setdefault(xa_cu, {})
            else:
                doi = bang_xa.setdefault(khoa, {})
            da_co_loai = loai_moi.setdefault(khoa, {}).setdefault(_thon_key(o["thon_moi"]), o["loai"])
            if da_co_loai != o["loai"]:
                loi.append(f"{noi}: thôn mới \"{o['thon_moi']}\" đã khai loại \"{da_co_loai}\", dòng này ghi \"{o['loai']}\"")
                continue
            cu = next((t for t in doi if _thon_key(t) == _thon_key(o["thon_cu"])), o["thon_cu"])
            if doi.get(cu, (o["thon_moi"], o["loai"]))[0] != o["thon_moi"]:
                loi.append(f"{noi}: thôn \"{cu}\" đã khai sang \"{doi[cu][0]}\", dòng này ghi \"{o['thon_moi']}\"")
                continue
            doi[cu] = (o["thon_moi"], o["loai"])
    # Thôn cũ đổi sang tên khác mà trùng tên một thôn MỚI: "Thôn B" trên giấy là B cũ hay B mới thì không
    # biết, đổi đi là làm sai địa chỉ đã ghi đúng tên mới -> bỏ dòng đó.
    # So cả khi bỏ số 0 đứng đầu: thôn mới "01" và thôn cũ "1" người dân viết như nhau.
    def _khoa_so(ten: str) -> str:
        return re.sub(r"(?<!\d)0+(?=\d)", "", _thon_key(ten))

    for (tinh, xa), doi in bang_xa.items():
        ten_moi = {_khoa_so(moi) for moi, _ in doi.values()}
        for cu, (moi, _) in list(doi.items()):
            if _khoa_so(cu) != _khoa_so(moi) and _khoa_so(cu) in ten_moi:
                loi.append(f"{xa}: thôn cũ \"{cu}\" (sang \"{moi}\") trùng tên một thôn mới -- bỏ dòng này")
                del doi[cu]
    return bang_xa, loi


# (fold_province(tinh), fold(xa)) -> (regex bắt [tiền tố] + tên, tên đã _thon_key -> (tên mới, loại),
# tên xã hiện hành + các xã cũ nhập vào nó đã _fold).
_TO_DAN_PHO_INDEX: dict[
    tuple[str, str], tuple[re.Pattern, dict[str, tuple[str, str]], set[str]]
] = {}


def _ten_thon_duoc_viet_tran(ten: str) -> bool:
    """Tên khớp được khi không có tiền tố: từ hai tiếng trở lên và không bắt đầu bằng số.

    "3" trần là số nhà, "Đông" trần nằm trong "Đông Hà" -- hai loại này chỉ đổi khi có "Thôn"/"TDP"... đứng trước.
    """
    return len(ten.split()) >= 2 and not ten[:1].isdigit()


# Như _TO_DAN_PHO_INDEX nhưng cho giấy tờ ghi xã cũ: khoá thêm _khoa_xa_cu(xã cũ); bảng = bảng chung
# của xã hiện hành đè thêm các dòng "xa_cu" của xã cũ đó.
_TO_DAN_PHO_INDEX_XA_CU: dict[
    tuple[str, str, str], tuple[re.Pattern, dict[str, tuple[str, str]], set[str]]
] = {}


def _thon_index_entry(
    doi: dict[str, tuple[str, str]], ten_xa: set[str]
) -> tuple[re.Pattern, dict[str, tuple[str, str]], set[str]]:
    bang = {**{moi: (moi, loai) for moi, loai in doi.values()}, **doi}
    # Tên dài trước: "Mãn Xá Đông" phải khớp trọn, không để "Mãn Xá" ăn mất nửa.
    ten = sorted((unicodedata.normalize("NFC", t) for t in bang), key=len, reverse=True)
    tran = [t for t in ten if _ten_thon_duoc_viet_tran(t)]
    # Nhóm 1-3: [tiền tố] + tên bất kỳ; nhóm 4: tên trần (xem _ten_thon_duoc_viet_tran).
    pattern = re.compile(
        r"(?<!\w)(?:((" + _TO_DAN_PHO_PREFIX + r")(?:\s*\.\s*|\s+))("
        + "|".join(map(re.escape, ten))
        + r")"
        + ("|(" + "|".join(map(re.escape, tran)) + ")" if tran else "")
        + r")(?!\w)",
        re.IGNORECASE,
    )
    return pattern, {_thon_key(t): moi for t, moi in bang.items()}, ten_xa


def _build_thon_index(data_dir: Path = _DATA_DIR) -> None:
    """Nạp lại data/thon_*.json và dựng _TO_DAN_PHO_INDEX (reload() gọi lại hàm này)."""
    theo_xa_cu: dict[tuple[str, str], dict[str, dict[str, tuple[str, str]]]] = {}
    bang_xa, loi = _load_thon_files(data_dir, theo_xa_cu)
    _TO_DAN_PHO_MOI.clear()
    _TO_DAN_PHO_MOI.update(bang_xa)
    _TO_DAN_PHO_THEO_XA_CU.clear()
    _TO_DAN_PHO_THEO_XA_CU.update(theo_xa_cu)
    _THON_DATA_PROBLEMS[:] = loi
    if loi:
        import logging
        for dong in loi:
            logging.getLogger(__name__).warning("area_remap: bảng thôn -- %s", dong)
    _TO_DAN_PHO_INDEX.clear()
    _TO_DAN_PHO_INDEX_XA_CU.clear()
    xa_cu_theo_xa_moi: dict[tuple[str, str], set[str]] = {}
    for tinh_moi, xa_cu, xa_moi in _REMAP_SOURCE_ENTRIES:
        xa_cu_theo_xa_moi.setdefault((_fold_province(tinh_moi), _fold(xa_moi)), set()).add(_fold(xa_cu))
    for (tinh, xa), doi in _TO_DAN_PHO_MOI.items():
        khoa = (_fold_province(tinh), _fold(xa))
        _TO_DAN_PHO_INDEX[khoa] = _thon_index_entry(doi, {khoa[1]} | xa_cu_theo_xa_moi.get(khoa, set()))
    for (tinh, xa), cac_xa_cu in _TO_DAN_PHO_THEO_XA_CU.items():
        khoa = (_fold_province(tinh), _fold(xa))
        ten_xa = {khoa[1]} | xa_cu_theo_xa_moi.get(khoa, set())
        for xa_cu, doi in cac_xa_cu.items():
            _TO_DAN_PHO_INDEX_XA_CU[(*khoa, xa_cu)] = _thon_index_entry(
                {**_TO_DAN_PHO_MOI.get((tinh, xa), {}), **doi}, ten_xa
            )


def _ten_trong_match(m: re.Match) -> str:
    return m.group(3) if m.group(1) else m.group(4)


def _to_tran_khac_loai(m: re.Match, loai: str) -> bool:
    """"Tổ" trần chỉ là viết tắt tổ dân phố khi bảng khai loại "Tổ dân phố" ("Tổ 3" ở Đồng Sơn).

    Xã có thôn / bản mới thì "Tổ 1" là tổ trong thôn, khu ("Tổ 1, Khu …, thị trấn Ái Nghĩa"), không phải
    "Thôn 1" cũ của bảng (Đại Lộc: thôn 1 → Đại Hòa) -> giữ nguyên.
    """
    return bool(m.group(1)) and re.sub(r"\s+", " ", _thon_key(m.group(2))) == "tổ" and loai != "Tổ dân phố"


def _remap_thon(tinh: object, xa: object, dia_chi: object, xa_cu: object = None) -> object:
    """Đổi thôn/tổ dân phố cũ trong địa chỉ chi tiết sang tổ dân phố sau sáp nhập (xem _TO_DAN_PHO_MOI).

    `xa_cu`: ô xã giấy tờ ghi trước khi đổi sang xã hiện hành `xa` -- là một xã cũ có dòng "xa_cu" trong
    bảng thì dùng bảng riêng của xã cũ đó.
    """
    if not isinstance(dia_chi, str) or not dia_chi or not tinh or not xa:
        return dia_chi
    khoa = (_fold_province(str(tinh)), _fold(str(xa)))
    entry = _TO_DAN_PHO_INDEX_XA_CU.get((*khoa, _khoa_xa_cu(xa_cu))) if xa_cu else None
    entry = entry or _TO_DAN_PHO_INDEX.get(khoa)
    if not entry:
        return dia_chi
    pattern, bang, ten_xa = entry

    def _doi(m: re.Match) -> str:
        goc = _ten_trong_match(m)
        ten, tien_to = bang.get(_thon_key(goc), (goc, ""))
        if _to_tran_khac_loai(m, tien_to):
            return m.group(0)
        # "Thôn 8 Xuân Trạch": số đi liền tên xã cũ là thôn 8 của xã đó, không chắc là "Thôn 8" trong bảng.
        if goc.isdigit() and re.match(r"\s+[^\W\d_]", m.string[m.end():]):
            return m.group(0)
        # Tên số khớp CHÍNH NÓ (thôn mới "4"): "Tổ dân phố 4" cũ có thể là đơn vị khác hẳn "Thôn 4" mới
        # (Hoàn Lão: TDP 4 vào thôn 3) -> giữ nguyên, không đổi tiền tố.
        if goc[:1].isdigit() and _thon_key(goc) == _thon_key(ten):
            return m.group(0)
        if not m.group(1):
            # Tên trần là tên xã (hiện hành hay xã cũ nhập vào) hoặc đứng sau "xã", "đường"...: giữ nguyên.
            if _fold(goc) in ten_xa or _KHONG_PHAI_THON_TRUOC.search(m.string, 0, m.start()):
                return m.group(0)
            return ten
        # Đã ghi đúng loại đơn vị ("TDP", "Tổ dân phố") thì giữ cách viết của giấy tờ.
        if re.sub(r"\s+", " ", _thon_key(m.group(2))) in _TIEN_TO_CUNG_LOAI.get(tien_to, ()):
            return m.group(1) + ten
        return f"{tien_to} {ten}"

    moi = _bo_to_trung(pattern, bang, pattern.sub(_doi, unicodedata.normalize("NFC", dia_chi)))
    return moi if moi != unicodedata.normalize("NFC", dia_chi) else dia_chi


def _bo_to_trung(pattern: re.Pattern, bang: dict[str, tuple[str, str]], dia_chi: str) -> str:
    """Bỏ đoạn lặp cùng một tổ dân phố mới sau khi đổi tên.

    Địa chỉ tài khoản cổng hay ghi cả tên cũ lẫn tên mới ("Khu dân cư Ngọc Tỉnh, TDP Liễu Khê"); đổi
    xong hai đoạn cùng ra Liễu Khê thì chỉ giữ một, ưu tiên cách viết đủ ("Tổ dân phố Liễu Khê"). Chỉ
    gộp đoạn mà cả đoạn là [tiền tố] + tên ("Số 5 Liễu Khê" là số nhà, giữ nguyên).
    """
    doan = [d.strip() for d in dia_chi.split(",")]
    giu: list[str] = []
    vi_tri: dict[str, int] = {}
    for d in doan:
        m = pattern.fullmatch(d)
        if not m:
            giu.append(d)
            continue
        goc = _ten_trong_match(m)
        ten, tien_to = bang.get(_thon_key(goc), (goc, ""))
        if _to_tran_khac_loai(m, tien_to):
            giu.append(d)
            continue
        if ten not in vi_tri:
            vi_tri[ten] = len(giu)
            giu.append(d)
        elif d == f"{tien_to} {ten}":
            giu[vi_tri[ten]] = d
    return ", ".join(giu) if len(giu) < len(doan) else dia_chi


_build_thon_index()  # chay 1 lan luc import


def ward_in_old_district(tinh: object, xa: object, huyen: object) -> bool:
    """Bang 3 khoa co ghi xa cu `xa` thuoc huyen cu `huyen` (tinh nay hoac tinh cu da nhap vao) khong.

    Chi doc. Ten xa so khong dau (_fold) va chiu lech MOT ky tu voi ten du dai: OCR doc sai mot chu
    cua xa cu that van phai tinh la xa cu cua huyen, de nguoi goi khong hieu nham sang thon.
    Bang 3 khoa chi co cac entry ghi huyen_cu, nen False KHONG co nghia xa do khong thuoc huyen.
    """
    xa_key, huyen_key, tinh_key = _fold(str(xa or "")), _fold_district(str(huyen or "")), _fold_province(str(tinh or ""))
    if not xa_key or not huyen_key or not tinh_key:
        return False
    provinces = {tinh_key, *_other_old_provinces(tinh_key)}
    for p, x, h in _REMAP_BY_DISTRICT:
        if h != huyen_key or p not in provinces:
            continue
        if x == xa_key or (len(xa_key) >= _NEAR_MATCH_MIN_LEN and _off_by_one(xa_key, x)):
            return True
    return False


def thon_in_ward(tinh: object, xa_hien_hanh: object, ten: object) -> bool:
    """`ten` la thon/to dan pho (ten cu hoac ten moi) cua xa HIEN HANH nay trong data/thon_*.json khong.

    Chi doc. Ten trung chinh ten xa hoac ten mot xa cu nhap vao xa do thi KHONG tinh (giong _remap_thon):
    ten vua la xa cu vua la ten thon thi khong du can cu de coi la thon.
    """
    if not tinh or not xa_hien_hanh or not ten:
        return False
    entry = _TO_DAN_PHO_INDEX.get((_fold_province(str(tinh)), _fold(str(xa_hien_hanh))))
    if not entry:
        return False
    _, bang, ten_xa = entry
    # "Thôn X" / "TDP.X" -> chi lay ten X de tra bang.
    goc = re.sub(
        r"^(?:" + _TO_DAN_PHO_PREFIX + r")(?:\s*\.\s*|\s+)",
        "",
        " ".join(unicodedata.normalize("NFC", str(ten)).split()),
        flags=re.IGNORECASE,
    ).strip()
    if not goc or _fold(goc) in ten_xa:
        return False
    return _thon_key(goc) in bang


# ---------------------------------------------------------------------------
# VIET TAT TEN TINH nguoi dan ghi tay tren don: "KH" = Khanh Hoa, "Q.Ngai", "TT-Hue", "BR-VT".
# Truoc day tinh <= 2 ky tu bi chan het (giu nguyen "KH", xoa xa) -> mapper ghep ra "Tinh KH", o Tinh
# tren cong khong chon duoc option nao.
#
# Khoa sinh TU DONG tu ten moi tinh (hien hanh + tinh cu trong bang sap nhap) theo hai kieu viet tat
# hay gap: chu cai dau moi tieng ("KH", "BRVT", "TTH") va chu cai dau cac tieng truoc + nguyen tieng
# cuoi ("K.Hòa", "Q.Ngãi", "TT Huế"). Them vai thanh pho hay bi viet tat dung cho ten tinh: "ĐL" la
# Da Lat hay Dak Lak thi phai co ten xa moi chon duoc, khong doan liem la Dak Lak.
# Mot khoa ung nhieu tinh ("QN": Quang Ninh / Quang Nam / Quang Ngai) -> ten xa chi co o DUNG MOT tinh
# thi chon tinh do; cac tinh cung ve mot tinh MOI sau sap nhap ("NT": Ninh Thuan / Nha Trang -> Khanh
# Hoa) thi lay tinh moi; con lai de nguyen nhu cu, khong doan.
# ---------------------------------------------------------------------------
_ABBREV_CITIES = {
    "Đà Lạt": "Lâm Đồng",
    "Bảo Lộc": "Lâm Đồng",
    "Nha Trang": "Khánh Hòa",
    "Buôn Ma Thuột": "Đắk Lắk",
    "Vũng Tàu": "Bà Rịa - Vũng Tàu",
}
_ABBREV_GLUED_PREFIX_RE = re.compile(r"^(tinh|thanhpho|tp)")
_VIET_NAM_FOLDS = frozenset({"", "viet nam", "vietnam", "vn"})


def _abbrev_keys(name: str) -> set[str]:
    """Hai kieu viet tat cua mot ten tinh nhieu tieng, dang khoa _province_key()."""
    words = re.findall(r"[a-z0-9]+", _fold_province(name))
    if len(words) < 2:
        return set()
    initials = "".join(word[0] for word in words)
    return {initials, initials[:-1] + words[-1]}


@lru_cache(maxsize=1)
def _province_abbrevs() -> dict[str, tuple[str, ...]]:
    """Khoa viet tat -> cac tinh no co the la (ten tinh cu hoac hien hanh, remap_area doi tiep)."""
    provinces: dict[str, str] = {}
    for name in list(_CURRENT_PROVINCES.values()) + list(_OLD_PROVINCE_NAMES.values()):
        provinces.setdefault(_fold_province(name), name)  # "TP. Hồ Chí Minh" cu = "Hồ Chí Minh" hien hanh
    sources = [(name, name) for name in provinces.values()] + list(_ABBREV_CITIES.items())
    # Khoa trung ten THAT (tinh, thanh pho) thi khong phai viet tat -- de cac buoc tra cuu khac lo.
    real = {_province_key(name) for name in provinces.values()}
    real |= {re.sub(r"[^a-z0-9]+", "", city) for city in _CITY_TO_PROVINCE}
    out: dict[str, dict[str, str]] = {}
    for written, province in sources:
        for key in _abbrev_keys(written):
            if key not in real:
                out.setdefault(key, {}).setdefault(_fold_province(province), province)
    return {key: tuple(sorted(found.values())) for key, found in out.items()}


def _abbrev_backed(tinh: str, xa: str) -> bool:
    """Ten xa co that o tinh nay -- tinh cu thi tinh ca xa cua tinh moi no da nhap vao."""
    if _ward_exists(tinh, xa):
        return True
    tinh_moi = _TINH_ONLY.get(_fold(tinh))
    return bool(tinh_moi) and _fold_province(tinh_moi) != _fold_province(tinh) and _ward_exists(tinh_moi, xa)


def _province_from_abbrev(tinh: object, xa: object = "") -> Optional[str]:
    """Ten tinh day du khi o tinh la viet tat ("KH" -> "Khánh Hòa"). Khong phai viet tat / khong chac -> None.

    Tra ten tinh CU neu viet tat la cua tinh cu ("LA" -> "Long An"): remap_area doi sang tinh moi va
    tra xa theo dung tinh cu, chinh xac hon tra thang tinh moi.
    """
    key = _province_key(tinh)
    if not key:
        return None
    table = _province_abbrevs()
    candidates = table.get(key) or table.get(_ABBREV_GLUED_PREFIX_RE.sub("", key))  # "TP.HCM", "Tỉnh.KH"
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]
    ward = str(xa or "").strip()
    if ward:
        backed = [name for name in candidates if _abbrev_backed(name, ward)]
        if len(backed) == 1:
            return backed[0]
    news = {_fold_province(_TINH_ONLY.get(_fold(name)) or name) for name in candidates}
    if len(news) == 1:
        return _TINH_ONLY.get(_fold(candidates[0])) or candidates[0]
    return None


# ---------------------------------------------------------------------------
# O TINH GHI CAP HUYEN CU. Don viet tay hay ghi "phường X NT - KH", "P. Y, TP Cam Ranh", "Q.1"; LLM dat thanh
# pho/huyen cu vao o tinh ("Nha Trang", "TP Cam Ranh", "H. Diên Khánh", "Quận 1"), ca cum "thanh pho - tinh"
# ("NT - KH", "Nha Trang, Khánh Hòa"), co luc che ten phuong moi mang ten thanh pho ("Phường Bắc Nha Trang" ->
# xa "Bắc", tinh "Nha Trang"). _CITY_TO_PROVINCE chi biet vai chuc thanh pho nen cac cap nay lot nguyen ra
# ngoai -- o Tinh lan o Phuong/Xa tren cong deu khong chon duoc -- hoac bi correct_area() "sua" sang mot tinh
# khac co xa trung ten ("Quy Nhơn" -> "Ninh Bình"). Chi chay khi o tinh KHONG phai mot tinh remap_area() hieu.
# ---------------------------------------------------------------------------
_LOCALITY_PREFIX_RE = re.compile(
    r"^\s*(?:thành\s+phố|thanh\s+pho|thị\s+xã|thi\s+xa|huyện|huyen|quận|quan|tỉnh|tinh|tp|tx|q|h)(?:\s*\.\s*|\s+)",
    re.IGNORECASE,
)
_LOCALITY_SPLIT_RE = re.compile(r"\s*(?:[,/]|[-–—])\s*")


def _locality_province(text: str, xa: str) -> Optional[str]:
    """Phan nay cua o tinh la mot TINH (ten day du, tinh cu, viet tat "KH") -> ten remap_area() hieu duoc."""
    name = _province_from_abbrev(text, xa) or text
    return name if _province_known(name) else None


def _city_hint(text: str) -> str:
    """Goi y cap huyen viet tat ("NT") -> ten thanh pho ("Nha Trang") khi do la thanh pho hay bi viet tat."""
    key = _province_key(text)
    return next((city for city in _ABBREV_CITIES if key in _abbrev_keys(city)), text)


def _city_district_hint(tinh: str) -> str:
    """O tinh la thanh pho trong _CITY_TO_PROVINCE ("Đà Lạt") -> giu ten do lam goi y cap huyen.

    Buoc 1 cua _remap_area_cached doi thanh pho sang tinh roi BO ten thanh pho, nen phuong danh so trung o
    nhieu thanh pho cu ("Phường 1" Da Lat va Bao Loc) bi bo trong du giay to da ghi ro thanh pho. Ten vua la
    thanh pho vua la tinh ("Bắc Ninh", "Quảng Trị") thi khong lam goi y.
    """
    city = re.sub(r"^\s*(tp|thanh pho|thi xa|tx|city of)\.?\s+", "", _fold(tinh)).strip()
    if city not in _CITY_TO_PROVINCE or _fold_province(city) in _CURRENT_PROVINCES or city in _OLD_PROVINCE_NAMES:
        return ""
    return city


@lru_cache(maxsize=1)
def _ward_name_provinces() -> dict[str, tuple[frozenset, frozenset]]:
    """fold(ten xa, bo nhan) -> (cac tinh HIEN HANH co xa ten do -- khoa _fold_province, ke ca ten xa cu tinh theo
    tinh moi; ten cac tinh CU co xa cu ten do)."""
    new: dict[str, set[str]] = {}
    old: dict[str, set[str]] = {}
    for province, ward in _CURRENT_PAIRS:
        new.setdefault(_fold(ward), set()).add(province)
    for tinh_cu, xa_cu in _OLD_WARD_NAMES:
        name = re.sub(r"\s*\([^()]*\)\s*$", "", xa_cu).strip()
        new.setdefault(name, set()).add(_fold_province(_TINH_ONLY.get(tinh_cu) or tinh_cu))
        old.setdefault(name, set()).add(_OLD_PROVINCE_NAMES.get(tinh_cu) or tinh_cu)
    return {key: (frozenset(value), frozenset(old.get(key, ()))) for key, value in new.items()}


@lru_cache(maxsize=1)
def _old_provinces_of_ward() -> dict[tuple[str, str], frozenset]:
    """(fold_province(tinh moi), fold(xa moi)) -> ten cac tinh CU co don vi nhap vao xa moi do."""
    out: dict[tuple[str, str], set[str]] = {}
    for table in (_REMAP, _REMAP_BY_DISTRICT):
        for key, mapping in table.items():
            dest = (_fold_province(mapping["tinh"]), _fold(mapping["xa"]))
            out.setdefault(dest, set()).add(_OLD_PROVINCE_NAMES.get(key[0]) or key[0])
    return {key: frozenset(value) for key, value in out.items()}


def _province_of_city_ward(province: str, ward: str) -> str:
    """Thanh pho cu song tiep thanh MOT phuong ("Phường Rạch Giá", An Giang): tinh CU cua thanh pho do (Kiên Giang)
    neu chi mot tinh cu nhap vao phuong. Tra bang theo tinh cu moi chinh xac -- tinh moi gop nhieu tinh cu thi xa
    cu trung ten o tinh cu khac ("Vĩnh Thanh" cua An Giang cu) bi tra nham."""
    olds = _old_provinces_of_ward().get((_fold_province(province), _fold(ward)))
    return next(iter(olds)) if olds and len(olds) == 1 else province


def _province_of_locality(tinh: str, xa: str, ward_led: bool = False) -> Optional[tuple[str, str, str]]:
    """O tinh ghi cap huyen cu -> (tinh, xa, goi y cap huyen). Khong du can cu -> None.

    Theo thu tu: cum "thanh pho - tinh" lay phan tinh; ten phuong moi bi che ("Bắc" + "Nha Trang") ghep lai;
    thanh pho/huyen cu con ten mot phuong/xa hien hanh ("Nha Trang" -> Phường Nha Trang) lay tinh (cu) cua no.
    Xa doc duoc chi co o tinh khac: xa co o DUNG MOT tinh thi theo xa, khong thi van theo ten thanh pho (bang sap
    nhap co the thieu xa cu). ward_led=True (correct_area() khong co ung vien sua tinh): cap huyen khong con ten
    don vi nao ("Quận 1") thi xa doc duoc chi co o MOT tinh -> tinh do.
    """
    text = " ".join(str(tinh or "").split())
    if not text:
        return None
    xa = _expand_ward_label(str(xa or ""))
    seen_in, seen_old = _ward_name_provinces().get(_fold(xa), (frozenset(), frozenset())) if xa else ((), ())

    def by_ward() -> Optional[tuple[str, str, str]]:
        if len(seen_in) != 1:
            return None
        # Xa cu chi thuoc mot tinh cu -> tra theo tinh cu do; khong thi theo tinh moi.
        old = next(iter(seen_old)) if len(seen_old) == 1 else None
        if old and _fold_province(_TINH_ONLY.get(_fold(old)) or old) in seen_in:
            return old, xa, text
        key = next(iter(seen_in))
        return _CURRENT_PROVINCES.get(key) or key, xa, text

    parts = [part for part in _LOCALITY_SPLIT_RE.split(text) if part]
    if len(parts) >= 2:
        province = _locality_province(parts[-1], xa)
        if province:
            return province, xa, _city_hint(" ".join(parts[:-1]))
    fallback = None
    for name in [text] + (parts if len(parts) >= 2 else []):
        locality = _LOCALITY_PREFIX_RE.sub("", name).strip()
        if not locality:
            continue
        if xa:
            for joined in (f"{xa} {locality}", f"{xa} - {locality}"):
                hit = province_for_ward(joined)
                if hit:
                    return hit[0], hit[1], locality
        province = _CITY_TO_PROVINCE.get(_fold(locality))
        if not province:
            hit = province_for_ward(locality)
            province = _province_of_city_ward(*hit) if hit else None
        if not province:
            continue
        if seen_in and _fold_province(_TINH_ONLY.get(_fold(province)) or province) not in seen_in:
            fallback = fallback or (province, xa, locality)
            continue
        return province, xa, locality
    if fallback:
        return by_ward() or fallback
    return by_ward() if ward_led else None


# Phuong/xa viet tat PHAN DUOI mang ten thanh pho cu: "Bắc NT" / "Bắc N.Trang" = Phường Bắc Nha Trang, "Xuân
# Hương ĐL" = Phường Xuân Hương - Đà Lạt. Khoa: ten da fold, dau cau thanh khoang trang.
_ABBR_PUNCT_RE = re.compile(r"[.\-–—/,]+")


def _abbr_key(text: str) -> str:
    return " ".join(_ABBR_PUNCT_RE.sub(" ", _fold(text)).split())


@lru_cache(maxsize=1)
def _suffix_abbrev_index() -> dict[tuple[str, str], Optional[str]]:
    """(fold(tinh), cach viet tat) -> ten phuong/xa hien hanh day du; None khi cach viet ung nhieu xa.

    Chi viet tat mot CUM CUOI tu hai tu tro len va giu nguyen it nhat mot tu dau ("Bắc NT", khong phai "BNT"):
    viet tat ca ten thi qua ngan, de trung. Cach viet trung dung ten mot xa that cua tinh thi bo.
    """
    by_province: dict[str, set[str]] = {}
    for (province, _), full in _CURRENT_WARD.items():
        by_province.setdefault(province, set()).add(full)
    out: dict[tuple[str, str], Optional[str]] = {}
    for province, fulls in by_province.items():
        real = {_abbr_key(full) for full in fulls}
        for full in fulls:
            words = _abbr_key(full).split()
            for size in range(2, len(words)):
                head, run = words[:-size], words[-size:]
                initials = "".join(word[0] for word in run)
                lead = [word[0] for word in run[:-1]]
                for tail in (initials, " ".join(initials), "".join(lead) + run[-1], " ".join([*lead, run[-1]])):
                    key = " ".join([*head, tail])
                    if key not in real:
                        out[(province, key)] = full if out.get((province, key), full) == full else None
    return out


def _ward_from_suffix_abbrev(tinh: object, xa: object) -> Optional[str]:
    province = canonical_province(tinh)
    key = _abbr_key(_expand_ward_label(str(xa or "")))
    if not province or not key:
        return None
    return _suffix_abbrev_index().get((_fold(province), key))


def _canonical_tinh(value: object) -> str:
    """Chi sua cach viet ten tinh khi no KHONG phai mot cach viet hop le cua danh muc.

    Danh muc chap nhan hai cach: nhan day du ("Thanh pho Ho Chi Minh") va ten tran ("Ho Chi Minh").
    Gia tri da la mot trong hai thi de yen -- mot so pipeline (ket_hon, trich_luc) da chot nhan day
    du va co test khoa, sua tiep la dap len quyet dinh cua ho. Chi cac cach viet NGOAI danh muc
    ("TP Ho Chi Minh", "TP.HCM", "Tinh Bac Ninh") moi duoc dan ve ten tran.

    Tinh CU thi dan ve dung cach viet cua bang sap nhap, bo qua dau gach: bang ghi "Thua Thien Hue"
    nhung CMND cu ghi "Thua Thien - Hue"; bang ghi "Ba Ria - Vung Tau" nhung giay to hay bo gach.
    Lech mot dau gach la truot het: khong doi sang tinh moi, khong sua duoc chinh ta xa.
    """
    text = str(value or "")
    if _fold(text) in _PROVINCE_LABELS_FOLD:
        return text
    return canonical_province(text) or dict(_province_vocab()).get(_province_key(text)) or text


def remap_area(
    area: Optional[dict],
    allow_diachi_fallback: bool = False,
    huyen_hint: Optional[str] = None,
    correct_spelling: bool = True,
) -> Optional[dict]:
    """Nhan object dia chi {quocGia, tinh, xa, diaChi}, tra ve da normalize.

    Buoc 1: neu "tinh" la thanh pho/thi xa thuoc tinh (vd "Da Lat") -> doi sang ten tinh (vd "Lam Dong").
    Buoc 1b: neu biet CAP HUYEN cu (huyen_hint, hoac khoa "huyen"/"quanHuyen" trong area) -> tra bang
             3 khoa de chon dung don vi moi khi ten xa trung o nhieu huyen (vd "Phường 1" Da Lat vs
             Bao Loc). Khoa goi y nay bi BO khoi ket qua tra ve.
    Buoc 2: neu (tinh, xa) co trong bang sap nhap -> thay bang ten don vi moi.
    Buoc 3 (fallback A): neu xa khong khop, thu dung diaChi lam xa de lookup.
    Buoc 4 (fallback B): scan tung token trong xa hoac diaChi de tim xa hop le.
    Tinh viet tat ("KH", "LĐ", "Q.Ngãi", "BR-VT") duoc doi ra ten day du TRUOC moi buoc (xem
    _province_from_abbrev). Viet tat <= 2 ky tu khong doi duoc (la, hoac mo ho ma ten xa khong go duoc,
    vd "QN" khong kem xa) -> giu nguyen tinh, xoa xa tranh dien sai.
    Neu khong co entry nao -> giu nguyen (pass-through).
    correct_spelling (mac dinh BAT): truoc moi buoc tren, sua loi chinh ta OCR o tinh/xa (xem
    correct_area()). Truyen False de tat cho pipeline nao can giu nguyen ten doc duoc.
    """
    if not area or not isinstance(area, dict):
        return area

    # Dua ten tinh ve dung cach viet trong danh muc TRUOC moi buoc tra cuu: cac bang ben duoi deu
    # fold bo tien to nen ket qua tra cuu khong doi, nhung gia tri DI RA thi het "TP "/"Tinh " -- do
    # moi la thu cong dung de chon option.
    # Viet tat ten tinh tren don ("KH", "Q.Ngãi") -> ten day du. Dia chi nuoc ngoai thi khong dung vao:
    # "TQ" o do la Trung Quoc chu khong phai Tuyen Quang.
    tinh_goc = area.get("tinh")
    viet_nam = _fold(area.get("quocGia") or "") in _VIET_NAM_FOLDS
    if viet_nam:
        tinh_goc = _province_from_abbrev(tinh_goc, area.get("xa")) or tinh_goc
    tinh_raw: str = _canonical_tinh(tinh_goc)
    xa_raw:   str = area.get("xa")   or ""
    dia_raw:  str = area.get("diaChi") or ""
    # "huyen"/"quanHuyen" la khoa GOI Y, khong phai o tren bieu mau (dia chi hien hanh chi con 2
    # cap). Nhan vao de go nhap nhang ten xa trung, roi BO khoi ket qua -- de lot ra ngoai la them
    # mot khoa la vao gia tri field ma khong ai doc.
    huyen_raw: str = (
        huyen_hint or area.get("huyen") or area.get("quanHuyen") or _city_district_hint(tinh_raw)
    )

    # O tinh ghi thanh pho/huyen cu ("Nha Trang", "TP Cam Ranh", "Quận 1", "NT - KH"): doi ra tinh, ten cu lam
    # goi y cap huyen. Phai truoc correct_area(): no "sua" ten la sang tinh co xa trung ten ("Quy Nhơn" -> "Ninh
    # Bình"). Ten tinh doc sai chinh ta ("Bắc Giamg") con ung vien sua thi de correct_area() lo nhu cu.
    if viet_nam and tinh_raw and not _province_known(tinh_raw):
        locality = _province_of_locality(tinh_raw, xa_raw) or (
            None if _province_candidates(tinh_raw) else _province_of_locality(tinh_raw, xa_raw, ward_led=True)
        )
        if locality:
            tinh_raw, xa_raw, locality_hint = locality
            huyen_raw = huyen_raw or locality_hint

    # LLM hay đặt đơn vị DƯỚI cấp xã ("Thôn M'Lọn", "Tổ dân phố 3") vào ô xã rồi đẩy tên xã thật
    # sang "huyen" (địa chỉ "Thôn M'Lọn, xã Đơn Dương, tỉnh Lâm Đồng" ra xa="Thôn M'Lọn",
    # huyen="Đơn Dương"). Ô xã khi đó không khớp option nào → cổng bỏ trống cả xã lẫn địa chỉ chi
    # tiết. Trả thôn/tổ về diaChi; nếu gợi ý cấp huyện LÀ một xã/phường hiện hành của tỉnh thì dùng
    # nó làm xã (sau sáp nhập nhiều xã mang tên huyện cũ). Không khớp danh mục thì để trống xã.
    # Tên xã thật cũng có thể bắt đầu bằng "Sóc"/"Tô"/"Buôn" ("Xã Sóc Sơn", "Xã Tô Hiệu", "Phường
    # Buôn Hồ") -- xã hiện hành hoặc xã cũ trong bảng sáp nhập thì không phải thôn/tổ.
    if (
        xa_raw
        and _VILLAGE_PREFIX_RE.match(_fold(xa_raw))
        and not (tinh_raw and is_current_area(tinh_raw, xa_raw))
        and (_fold(tinh_raw), _fold(xa_raw)) not in _OLD_WARD_NAMES
    ):
        if _fold(xa_raw) not in _fold(dia_raw):
            dia_raw = f"{dia_raw}, {xa_raw}" if dia_raw else xa_raw
        xa_raw = ""
        if huyen_raw and tinh_raw and is_current_area(tinh_raw, huyen_raw):
            # Lấy đủ nhãn trong danh mục ("Xã Đơn Dương") để khớp option trên cổng.
            found = province_for_ward(huyen_raw)
            same_province = bool(found) and _fold_province(found[0]) == _fold_province(tinh_raw)
            xa_raw = found[1] if same_province else huyen_raw
            huyen_raw = ""

    if correct_spelling:
        tinh_raw, xa_raw, _ = correct_area(tinh_raw, xa_raw)

    if not tinh_raw and not xa_raw:
        return {k: v for k, v in area.items() if k not in ("huyen", "quanHuyen")} if huyen_raw else area

    # Sử dụng cached function để tính toán
    tinh_moi, xa_moi, dia_moi = _remap_area_cached(
        tinh_raw,
        xa_raw,
        dia_raw,
        allow_diachi_fallback,
        huyen_raw,
    )
    # Xa viet tat ma duong thuong khong ra don vi hien hanh (ket qua da chon duoc thi KHONG dong vao):
    # nhan viet tat truoc ten ("P. Vĩnh Hải", "TT.Diên Khánh") -> tra lai voi nhan day du; phan duoi ten mang ten
    # thanh pho cu viet tat ("Bắc NT", "Xuân Hương ĐL") -> ten day du trong danh muc cua tinh.
    if viet_nam and xa_raw and not (xa_moi and is_current_area(tinh_moi, xa_moi)):
        expanded = _expand_ward_label(xa_raw)
        if expanded != xa_raw.strip():
            retry = _remap_area_cached(tinh_raw, expanded, dia_raw, allow_diachi_fallback, huyen_raw)
            if retry[1] and is_current_area(retry[0], retry[1]):
                # Nhan da day du nen buoc canonical_ward() ben duoi bo qua -> lay ten day du o day.
                tinh_moi, xa_moi, dia_moi = retry[0], canonical_ward(retry[0], retry[1]) or retry[1], retry[2]
    if viet_nam and xa_raw and not (xa_moi and is_current_area(tinh_moi, xa_moi)):
        xa_moi = _ward_from_suffix_abbrev(tinh_moi, xa_raw) or xa_moi

    out = {**area, "tinh": tinh_moi, "xa": xa_moi, "diaChi": dia_moi}
    # Ten xa tran ("Vinh Loc") van con mo ho voi danh muc -> dan ve ten day du ("Xa Vinh Loc").
    # Chi cham vao ten CHUA co nhan loai: ten da co nhan ("Phuong Xuan Huong") la dung nguyen van
    # option tren cong roi, noi them hau to se lam truot.
    if out.get("xa") and not _WARD_LABEL_RE.match(str(out["xa"])):
        out["xa"] = canonical_ward(out.get("tinh"), out["xa"]) or out["xa"]
    if out.get("diaChi"):
        out["diaChi"] = _remap_thon(out.get("tinh"), out.get("xa"), out["diaChi"], xa_cu=xa_raw)
    out.pop("huyen", None)
    out.pop("quanHuyen", None)
    return out


_AREA_DETAIL_KEYS = ("diaChi", "dia_chi", "diachi", "chiTiet")
_AREA_WARD_KEYS = ("xa", "xã", "phuong", "phường")


def _looks_like_area(value: dict) -> bool:
    """Object nay co phai mot dia chi hanh chinh khong.

    Dat nguong o "co tinh + (xa hoac dia chi)": du chat de khong dung nham mot object bat ky co
    khoa "tinh", du long de bat het cac bien the dat ten ma cac pipeline dang dung.
    """
    if not any(value.get(k) for k in ("tinh", "tỉnh")):
        return False
    return any(value.get(k) for k in _AREA_WARD_KEYS + _AREA_DETAIL_KEYS)


def remap_area_deep(value, allow_diachi_fallback: bool = False, correct_spelling: bool = True):
    """Chuan hoa MOI object dia chi long trong mot gia tri field (dict/list long nhau).

    Dung o BUOC CHUNG ngay sau khi LLM tra ket qua, truoc khi mapper cua tung thu tuc dung toi --
    mot cho duy nhat thay vi 40 mapper moi cho mot dong. Nho vay:
      * goi y cap huyen ("huyen"/"quanHuyen") duoc TIEU THU dung luc no con trong du lieu; mapper
        dung sau do co dung lai dict 4 khoa cung khong lam mat no nua;
      * ten xa/phuong den tay mapper DA LA ten trong danh muc hien hanh, nen remap_area() ma mapper
        goi lai chi con la no-op.

    Gia tri khong phai dia chi -> tra ve nguyen ven, khong dung toi.
    """
    if isinstance(value, list):
        return [remap_area_deep(item, allow_diachi_fallback, correct_spelling) for item in value]
    if not isinstance(value, dict):
        return value
    out = {k: remap_area_deep(v, allow_diachi_fallback, correct_spelling) for k, v in value.items()}
    if _looks_like_area(out):
        remapped = remap_area(out, allow_diachi_fallback, correct_spelling=correct_spelling)
        if isinstance(remapped, dict):
            return remapped
    return out


_PROVINCE_LABEL_RE = re.compile(r"^(thanh pho|tinh|tp|t\.)\.?\s*", re.IGNORECASE)


def _mentioned_in(text_folded: str, name: str) -> bool:
    """Ten don vi nay co THUC SU xuat hien trong text OCR khong (bo nhan loai, bo dau)."""
    key = _PROVINCE_LABEL_RE.sub("", _fold(name)).strip()
    if not key:
        return True
    return key in text_folded


def drop_fabricated_province(value, ocr_text: str):
    """Bo ten TINH/HUYEN ma LLM tu bia ra: giay to khong he nhac toi, va cung khong khop voi xa.

    LLM doi khi "dien not" cap tren cho mot dia chi chi ghi den cap xa. Vi du that: to khai chi co
    "Tổ 3, Phường Nghĩa Lộ" (khong mot chu nao ve tinh) nhung LLM tra ve tinh "Thành phố Hà Nội" va
    huyen "Quận Hà Đông" -- ca hai deu khong co trong giay. Dien mot tinh bia ra thi nguy hiem hon
    han bo trong: no trong nhu du lieu that va cong van cho chon.

    HAI dieu kien phai cung dung moi bo, de khong dap nham suy luan DUNG:
      1. Ten tinh khong xuat hien o bat ky dau trong text OCR;
      2. cap (tinh, xa) KHONG co trong danh muc hanh chinh hien hanh.
    Suy luan dung tu ten xa duy nhat (vd doc duoc "Phường Xuân Hương - Đà Lạt" roi tu dien tinh
    "Lâm Đồng") van thoa dieu kien 1 nhung KHONG thoa dieu kien 2 -> giu nguyen.

    KHONG doi tinh theo ten xa: "Phường Nguyễn Du" (Ha Noi cu) trung khoa voi "Xã Nguyễn Du" cua
    Hung Yen, sua kieu do la keo ca dia chi sang tinh khac.
    """
    if not ocr_text:
        return value
    text_folded = _fold(ocr_text)
    if isinstance(value, list):
        return [drop_fabricated_province(item, ocr_text) for item in value]
    if not isinstance(value, dict):
        return value
    out = {k: drop_fabricated_province(v, ocr_text) for k, v in value.items()}
    if not _looks_like_area(out):
        return out
    for key in ("huyen", "quanHuyen"):
        if out.get(key) and not _mentioned_in(text_folded, out[key]):
            out.pop(key)
    for key in ("tinh", "tỉnh"):
        tinh = out.get(key)
        if not tinh or _mentioned_in(text_folded, tinh):
            continue
        xa = next((out.get(k) for k in _AREA_WARD_KEYS if out.get(k)), "")
        if not is_current_area(tinh, xa):
            out[key] = ""
    return out


def _blank_unselectable_ward(value) -> bool:
    """Xoa ten xa/phuong KHONG chon duoc tren cong. True neu co xoa (de danh dau vien vang).

    Sua TAI CHO, di sau vao list/dict long nhau nhu remap_area_deep().
    """
    changed = False
    if isinstance(value, list):
        for item in value:
            changed |= _blank_unselectable_ward(item)
        return changed
    if not isinstance(value, dict):
        return False
    for item in value.values():
        changed |= _blank_unselectable_ward(item)
    if not _looks_like_area(value):
        return changed
    tinh = value.get("tinh") or value.get("tỉnh") or ""
    for ward_key in _AREA_WARD_KEYS:
        xa = value.get(ward_key)
        if not xa or is_current_area(tinh, xa):
            continue
        value[ward_key] = ""
        changed = True
    return changed


def flag_unselectable_areas(fields):
    """Chot chan CHUNG: khong giao cho extension mot ten xa/phuong khong co trong danh muc.

    Remap khong phai luc nao cung ra ket qua -- ten xa trung o nhieu huyen (vd "Phường 1" cua ca Da
    Lat lan Bao Loc), giay to qua cu, OCR doc sai. Nhung luc do backend van tra ten cu nguyen si, va
    extension KHONG biet do la ten chet: no do lỏng trong dropdown, vo phai option nao chua cum do
    ("Phường 1 Bảo Lộc") roi to XANH nhu vua dien dung. Sai kieu nay khong ai soat ra.

    Nen: xoa ten xa do va danh dau default -> extension bo trong o phuong/xa va TO VIEN VANG, can bo
    tu chon. Tinh van duoc giu, cac o khac khong anh huong. Chua nap duoc danh muc thi
    is_current_area() tra True het -> khong dong gi ca.
    """
    if not isinstance(fields, list):
        return fields
    for field in fields:
        if not isinstance(field, dict):
            continue
        if _blank_unselectable_ward(field.get("value")):
            field["default"] = True
    return fields


def reload() -> None:
    """Reload tat ca file JSON (dung khi hot-reload trong development)."""
    _REMAP.clear()
    _REMAP_NOSPACE.clear()
    _TINH_ONLY.clear()
    _OLD_PROVINCES_BY_NEW.clear()
    _OLD_PROVINCE_NAMES.clear()
    _OLD_WARD_NAMES.clear()
    _OLD_WARD_SPELLINGS.clear()
    _REMAP_BY_DISTRICT.clear()
    _DISTRICTS_BY_WARD.clear()
    _REMAP_EXACT.clear()
    _REMAP_EXACT_SEEN.clear()
    _REMAP_EXACT_NAMES.clear()
    _REMAP_SOURCE_ENTRIES.clear()
    _load_remap_files()
    _CURRENT_WARD_NOSPACE.clear()
    _CURRENT_WARD.clear()
    _CURRENT_WARD_AMBIGUOUS.clear()
    _CURRENT_WARD_DASHLESS.clear()
    _CURRENT_WARD_DASHLESS_AMBIGUOUS.clear()
    _build_current_ward_index()
    _PROVINCE_BY_WARD.clear()
    _WARD_NAME_AMBIGUOUS.clear()
    _PROVINCE_NOSPACE.clear()
    _PROVINCE_LABELS_FOLD.clear()
    _CURRENT_PAIRS.clear()
    _CURRENT_PROVINCES.clear()
    _build_reverse_catalog_index()
    _REMAP_BY_NEW_PROVINCE.clear()
    _REMAP_BY_NEW_PROVINCE_AMBIGUOUS.clear()
    _build_new_province_index()
    _build_thon_index()
    # Clear cache khi reload data
    _remap_area_cached.cache_clear()
    _ward_candidates.cache_clear()
    _province_vocab.cache_clear()
    _province_abbrevs.cache_clear()
    _ward_name_provinces.cache_clear()
    _old_provinces_of_ward.cache_clear()
    _suffix_abbrev_index.cache_clear()
    _ward_vocab.cache_clear()
    _correct_area_cached.cache_clear()
