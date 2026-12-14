"""Phân loại tất định (không gọi LLM) + dấu vân tay để gom các sự cố giống nhau thành một nhóm.

Mỗi quy tắc khớp regex trên ``mã + thông điệp`` (đã bỏ dấu, chữ thường). Quy tắc đầu tiên khớp thắng, nên quy tắc
hẹp đứng trước quy tắc rộng. Không khớp quy tắc nào → ``unknown`` (cần người xem).
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class Category:
    key: str
    label: str
    # Có phải lỗi của hệ thống không: "yes" lỗi thật cần sửa, "no" không phải lỗi, "infra" lỗi vận hành / hạ tầng.
    is_bug: str
    hint: str


CATEGORIES: dict[str, Category] = {c.key: c for c in (
    Category("infra", "Hạ tầng (OCR / LLM / máy chủ)", "infra",
             "Xem tab Hạ tầng: máy OCR / LLM nào chậm hay chết, hàng chờ có đầy không."),
    Category("network", "Mạng phía người dùng", "no",
             "Mạng tại quầy chập chờn. Hướng dẫn tải lại trang và thử lại."),
    Category("session", "Phiên đăng nhập hết hạn", "no",
             "Phiên VNeID / tài khoản hết hạn. Đăng nhập lại rồi làm tiếp."),
    Category("quota", "Hết lượt / bị chặn theo cấu hình", "no",
             "Giới hạn theo kế hoạch hoặc cấu hình tài khoản, không phải lỗi."),
    Category("ocr", "Giấy tờ / OCR", "no",
             "Ảnh mờ, thiếu trang hoặc OCR đọc sai. Chụp lại rõ hơn; lặp lại nhiều thì chuyển đội OCR."),
    Category("user", "Thao tác người dùng", "no",
             "Người dùng huỷ, đóng tab hoặc đổi thủ tục giữa chừng."),
    Category("portal", "Cổng dịch vụ công thay đổi / không thấy ô", "yes",
             "Ô, nút hoặc bước trên cổng không còn như cũ. Nhiều xã cùng lúc thì gần như chắc cổng đổi giao diện."),
    Category("fill", "Điền thiếu / sai ô", "yes",
             "Pipeline không điền được ô hoặc điền sai. Mở lượt để xem trường thiếu."),
    Category("attach", "Đính kèm lỗi", "yes",
             "Bước đính kèm không đính được tệp vào dòng. Xem kế hoạch đính kèm của lượt."),
    Category("stuck", "Kẹt trên trang", "yes",
             "Trợ lý đứng yên quá 90 giây trên cùng một trang. Xem bản chụp để biết cổng đang chờ gì."),
    Category("extension", "Lỗi extension (JS)", "yes",
             "Lỗi JavaScript trong extension. Ghi lại phiên bản extension trong bản chụp."),
    Category("pipeline", "Lỗi pipeline backend", "yes",
             "Pipeline ném lỗi. Mở lượt xem bước lỗi trong trace."),
    Category("unknown", "Chưa phân loại", "unknown", "Chưa khớp quy tắc nào, cần người xem."),
)}

_RULES: list[tuple[str, re.Pattern]] = [(key, re.compile(pat)) for key, pat in (
    ("quota", r"quota|het luot|submit_limit|vuot gioi han nop|attach_off|tat dinh kem"),
    ("session", r"token_expired|invalid_refresh|\b401\b|unauthori[sz]ed|het han phien|phien .*het han|dang nhap lai|"
                r"vneid.*(het|dang xuat)|session_not_found"),
    ("user", r"aborterror|abort(ed)?\b|nguoi dung huy|user cancel|da huy|dong tab|session_procedure_mismatch|"
             r"doi thu tuc"),
    ("network", r"failed to fetch|networkerror|err_internet|err_network|mat ket noi|khong co mang|net::|offline"),
    ("infra", r"timeout|timed out|readtimeout|connecterror|connection (refused|reset)|\b50[234]\b|"
              r"bad gateway|service unavailable|qua tran|hang cho|llm.*(loi|error|fail)|ocr.*(timeout|loi may|"
              r"unavailable)|cuda|out of memory|\boom\b|econnrefused|max retries"),
    ("ocr", r"anh mo|khong doc duoc|ocr|chars=0|trang trang|khong co chu|no_files|bad_file_type|"
            r"giay to khong (ro|hop le)|thieu trang"),
    ("extension", r"js_error|typeerror|referenceerror|cannot read propert|is not a function|undefined is not"),
    ("stuck", r"^stuck\b|\bket tren trang\b|dung yen qua"),
    ("portal", r"khong tim thay (o|nut|truong|dong)|not found.*(selector|element|button)|selector|"
               r"khong thay (o|nut)|no such element|element not (found|visible)"),
    ("attach", r"attach|dinh kem"),
    ("fill", r"fill_report|dien thieu|notfound|khong dien duoc"),
    ("pipeline", r"traceback|exception|internal|valueerror|keyerror|indexerror|attributeerror|pipeline"),
)]


def fold(text: str) -> str:
    """Chữ thường, bỏ dấu tiếng Việt (đ → d) để khớp quy tắc / tìm kiếm."""
    text = unicodedata.normalize("NFD", str(text or "")).replace("đ", "d").replace("Đ", "D")
    return "".join(ch for ch in text if unicodedata.category(ch) != "Mn").lower()


def classify(code: str | None, message: str | None, kind: str | None = None) -> str:
    if kind == "page:stuck":
        return "stuck"
    if kind == "fill:notfound":
        return "fill"
    hay = fold(f"{code or ''} {message or ''}")
    for key, pat in _RULES:
        if pat.search(hay):
            return key
    if kind and kind.startswith("client:") and "error" in kind:
        return "extension"
    return "unknown"


_UUID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")
_HEX = re.compile(r"\b[0-9a-f]{12,}\b")
_REQ = re.compile(r"\b(req|conv|dos|at)_[0-9a-z]+\b")
_URL = re.compile(r"https?://([^/\s\"']+)[^\s\"']*")
_QUOTED = re.compile(r"[\"“'][^\"”']{1,120}[\"”']")
_NUM = re.compile(r"\d+([.,:/]\d+)*")
_SPACE = re.compile(r"\s+")


def normalize(message: str | None) -> str:
    """Bỏ phần thay đổi theo từng lần (mã, số, url, đoạn trích) để hai lỗi cùng gốc ra cùng chuỗi."""
    text = fold(message or "")
    text = _URL.sub(r"<\1>", text)
    text = _UUID.sub("<id>", text)
    text = _REQ.sub("<id>", text)
    text = _HEX.sub("<id>", text)
    text = _QUOTED.sub("'…'", text)
    text = _NUM.sub("#", text)
    return _SPACE.sub(" ", text).strip()[:240]


# Lỗi hạ tầng / mạng / phiên giống nhau ở mọi thủ tục → gom chung, không tách theo thủ tục.
_CROSS_PROCEDURE = {"infra", "network", "session", "quota", "user"}


def fingerprint(*, kind: str | None, code: str | None, message: str | None, category: str,
                procedure: str | None) -> str:
    scope = "*" if category in _CROSS_PROCEDURE else (procedure or "-")
    raw = "|".join((kind or "", (code or "").upper(), normalize(message), scope))
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def match_known(issues: list[dict], *, code: str | None, message: str | None, procedure: str | None,
                category: str | None = None) -> dict | None:
    """Lỗi đã biết đầu tiên khớp. ``match``: regex trên mã + thông điệp đã bỏ dấu; regex hỏng thì so chuỗi con."""
    hay = fold(f"{code or ''} {message or ''}")
    for issue in issues:
        if issue.get("procedure") and procedure and issue["procedure"] != procedure:
            continue
        if issue.get("procedure") and not procedure:
            continue
        if issue.get("category") and category and issue["category"] != category:
            continue
        pat = fold(issue.get("match") or "").strip()
        if not pat:
            continue
        try:
            ok = re.search(pat, hay) is not None
        except re.error:
            ok = pat in hay
        if ok:
            return issue
    return None
