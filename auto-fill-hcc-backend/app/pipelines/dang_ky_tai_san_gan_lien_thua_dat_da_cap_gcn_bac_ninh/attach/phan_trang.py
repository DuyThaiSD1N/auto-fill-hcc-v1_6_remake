"""Đọc bộ hồ sơ theo TRANG cho 1.115474 Bắc Ninh — dùng chung cho chế độ tách và không tách.

Dùng lại OCR song song + cắt trang của 1.011442 cùng cổng (``ocr_files``, ``split_pages``, ``is_blank``) và khung chia
giấy của 1.115462 (``documents_from_starts`` / ``segment_documents`` / ``read_documents`` viết lại theo bảng nhãn của
thủ tục này); chỉ viết riêng prompt chia giấy, bảng nhãn và từ khoá dự phòng:

1. OCR song song (PDF dài cắt tối đa 6 phần), đánh lại "Trang i/n" theo tệp gốc.
2. LLM đọc đầu từng trang trong MỘT lượt, trả trang MỞ mỗi giấy + loại giấy. Giấy kéo dài tới trang mở giấy kế tiếp
   nên không sót / chồng trang.
3. LLM lỗi → đọc tiêu đề đầu trang bằng từ khoá (``keyword_documents``).
"""

import json
import re

from app.config import settings
from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_bac_ninh.attach.phan_trang import (
    OCR_TYPES,
    fold,
    is_blank,
    ocr_files,
    split_pages,
)
from app.services.llm import client

from . import catalog

__all__ = ["OCR_TYPES", "ocr_files", "split_pages", "is_blank", "read_documents"]

_PAGE_HEAD_CHARS = 700

SEGMENT_SYSTEM_PROMPT = f"""
<persona>
Bạn chia bộ hồ sơ scan của thủ tục "Đăng ký tài sản gắn liền với thửa đất đã được cấp Giấy chứng nhận / đăng ký thay
đổi về tài sản gắn liền với đất" (cổng dịch vụ công tỉnh Bắc Ninh) thành từng GIẤY TỜ và gán loại cho mỗi giấy. Mỗi tệp
gồm các trang theo thứ tự, mỗi trang kèm phần đầu chữ OCR.
</persona>

<loai_giay>
{catalog.llm_options()}
</loai_giay>

<rules>
1. Trang 1 của mỗi tệp luôn mở một giấy. Mỗi giấy kéo dài tới trước trang mở giấy kế tiếp.
2. Trang MỞ GIẤY MỚI khi là trang đầu của văn bản KHÁC: có quốc hiệu / tên cơ quan ban hành và tiêu đề riêng (ĐƠN ĐĂNG
   KÝ BIẾN ĐỘNG, GIẤY CHỨNG NHẬN, GIẤY PHÉP XÂY DỰNG, SƠ ĐỒ NHÀ Ở, MẢNH TRÍCH ĐO, GIẤY ỦY QUYỀN...), là thẻ căn cước,
   hoặc cùng loại nhưng khác người / khác số hiệu.
3. Đơn Mẫu 18 gồm các trang mục I–V, trang ký "Người viết đơn", trang "XÁC NHẬN CỦA ỦY BAN NHÂN DÂN CẤP XÃ" và trang
   "Hướng dẫn kê khai đơn" → MỘT giấy don_18, không mở giấy mới. Đơn NHẮC tới Giấy chứng nhận, Giấy phép xây dựng, Sơ
   đồ nhà ở, Mảnh trích đo (mục II, IV) nhưng KHÔNG phải các giấy đó.
4. Giấy chứng nhận gồm trang chứng nhận / sơ đồ thửa + trang "Những thay đổi sau khi cấp Giấy chứng nhận" → MỘT giấy gcn.
5. Giấy phép xây dựng gồm trang giấy phép + trang "CHỦ ĐẦU TƯ PHẢI THỰC HIỆN CÁC NỘI DUNG SAU ĐÂY" / "ĐIỀU CHỈNH/GIA HẠN
   GIẤY PHÉP" + "BẢN VẼ KÈM THEO GIẤY PHÉP XÂY DỰNG" → MỘT giấy giay_to_tai_san.
6. "SƠ ĐỒ NHÀ Ở, CÔNG TRÌNH XÂY DỰNG" → so_do_nha (KHÔNG phải bản vẽ kèm giấy phép xây dựng, KHÔNG phải "Sơ đồ thửa
   đất" trong Giấy chứng nhận). "MẢNH TRÍCH ĐO BẢN ĐỒ ĐỊA CHÍNH" → trich_do.
7. Trang lời chứng chứng thực chữ ký ngay sau Giấy ủy quyền → CÙNG giấy dai_dien. Mặt trước + mặt sau CCCD của cùng một
   người là MỘT giấy. Trang trắng / chỉ vài chữ rời rạc thuộc giấy liền trước.
8. Không chắc có phải giấy mới không → KHÔNG tách. Không chắc loại → "khac".
9. Chỉ dùng chữ OCR, không dùng tên tệp. Trả DUY NHẤT một JSON object, không markdown, không giải thích.
</rules>

<output_contract>
{{"giayTo":[{{"fileIndex":0,"trangDau":1,"loai":"don_18","ten":"Đơn đăng ký biến động đất đai"}},
{{"fileIndex":0,"trangDau":4,"loai":"gcn","ten":"Giấy chứng nhận quyền sử dụng đất"}}]}}
"trangDau" đếm từ 1 trong tệp; "loai" là đúng một nhãn trong <loai_giay>; "ten" là TIÊU ĐỀ in trên giấy, viết hoa
chữ đầu như câu thường (≤ 45 ký tự, không ngoặc, không dấu chấm), cụ thể theo nội dung, hai giấy khác nhau không trùng tên.
</output_contract>
""".strip()


def _page_head(page: str) -> str:
    if is_blank(page):
        return "(trang trắng / mặt sau, không có nội dung)"
    return re.sub(r"\s+", " ", page).strip()[:_PAGE_HEAD_CHARS]


def build_segment_user_prompt(pages_by_file: dict[int, list[str]]) -> str:
    payload = [
        {"fileIndex": i, "soTrang": len(pages), "trang": [{"trang": n + 1, "ocr": _page_head(t)} for n, t in enumerate(pages)]}
        for i, pages in pages_by_file.items()
    ]
    return "HỒ SƠ:\n" + json.dumps(payload, ensure_ascii=False)


def documents_from_starts(pages_by_file: dict[int, list[str]], starts: list[dict]) -> list[dict]:
    """[{fileIndex, trangDau, loai, ten}] → giấy {fileIndex, pages (0-based), label, name}; phủ đủ mọi trang.

    Trang 1 luôn mở giấy (thiếu thì giấy đầu kéo về trang 1); trang mở giấy là trang trắng / ngoài tệp bị bỏ."""
    by_file: dict[int, dict[int, dict]] = {}
    for item in starts:
        if not isinstance(item, dict):
            continue
        try:
            file_index = int(item.get("fileIndex"))
            # Model đôi khi trả khoá tiếng Anh (pages / docType / title) thay cho trangDau / loai / ten.
            page = int(item.get("trangDau") or (item.get("pages") or [0])[0]) - 1
        except (TypeError, ValueError):
            continue
        pages = pages_by_file.get(file_index)
        if not pages or not 0 <= page < len(pages):
            continue
        if page > 0 and is_blank(pages[page]):
            continue
        by_file.setdefault(file_index, {}).setdefault(page, {
            "label": catalog.normalize(item.get("loai") or item.get("docType")),
            "name": " ".join(str(item.get("ten") or item.get("title") or "").split())[:60],
        })
    documents: list[dict] = []
    for file_index, pages in pages_by_file.items():
        marks = by_file.get(file_index) or {}
        if marks and 0 not in marks:
            first = min(marks)
            marks = {0: marks.pop(first), **marks}
        if not marks:
            marks = {0: {"label": "khac", "name": ""}}
        order = sorted(marks)
        for first, end in zip(order, [*order[1:], len(pages)]):
            documents.append({"fileIndex": file_index, "pages": list(range(first, end)), **marks[first]})
    return documents


async def segment_documents(pages_by_file: dict[int, list[str]]) -> list[dict]:
    """Một lượt LLM chia + gán loại cho mọi giấy của mọi tệp. Lỗi (JSON hỏng hai lần / rỗng) → raise."""
    messages = [
        {"role": "system", "content": SEGMENT_SYSTEM_PROMPT},
        {"role": "user", "content": build_segment_user_prompt(pages_by_file)},
    ]
    total = sum(len(p) for p in pages_by_file.values())
    starts: list = []
    for attempt in range(2):  # JSON hỏng → hỏi lại một lần
        raw = await client.chat(messages, temperature=0, max_tokens=max(400, min(3000, 200 + 60 * total)),
                                enable_thinking=settings.agent_reasoning)
        try:
            parsed = client.extract_json_block(raw)
            starts = parsed.get("giayTo") or parsed.get("documents") or []
        except Exception:  # noqa: BLE001
            if attempt:
                raise
            continue
        if starts:
            break
    if not starts:
        raise ValueError("LLM không trả giấy tờ nào")
    return documents_from_starts(pages_by_file, starts)


# ── Dự phòng: tiêu đề đầu trang ──

# Trang tiếp của Đơn (mục II–V, hướng dẫn kê khai, xác nhận UBND xã), của GPXD (nghĩa vụ chủ đầu tư, bản vẽ kèm theo),
# của GCN (những thay đổi sau khi cấp), của Giấy ủy quyền (lời chứng) — nhắc tên giấy khác nhưng không mở giấy mới.
_CONTINUATION = (
    "noi dung bien dong", "giay to lien quan den noi dung bien dong", "cam ket cua chu su dung dat",
    "huong dan ke khai don", "xac nhan cua uy ban nhan dan",
    "chu dau tu phai thuc hien", "ban ve kem theo giay phep",
    "nhung thay doi sau khi cap",
    "loi chung chung thuc", "chung thuc chu ky",
)


def keyword_page_label(page: str) -> str | None:
    """Nhãn nếu ĐẦU trang là tiêu đề mở một giấy; None = trang tiếp của giấy trước."""
    h = fold(page)[:450]
    if not h or is_blank(page):
        return None
    if "don dang ky bien dong" in h or "mau so 18" in h:
        return "don_18"
    if any(m in h for m in _CONTINUATION):
        return None
    if "so do nha o" in h or "so do nha, cong trinh" in h:
        return "so_do_nha"
    if "manh trich do" in h or "trich do ban do dia chinh" in h:
        return "trich_do"
    if "giay phep xay dung" in h or "hop dong mua ban nha" in h:
        return "giay_to_tai_san"
    if "gia han thoi han so huu nha o" in h:
        return "gia_han_so_huu"
    if "ho so thiet ke" in h:
        return "thiet_ke_dat_nn"
    if "giay uy quyen" in h or "van ban uy quyen" in h or "hop dong uy quyen" in h:
        return "dai_dien"
    if "giay chung nhan" in h and "quyen su dung dat" in h:
        return "gcn"
    if any(m in h for m in ("can cuoc cong dan", "citizen identity", "identity card", "personal identification",
                            "chung minh nhan dan", "idvnm")):
        return "cccd"
    return None


def keyword_label_by_filename(name: str) -> str:
    h = fold(name)
    flat = re.sub(r"[^a-z0-9]+", "", h)
    if any(k in flat for k in ("cccd", "cancuoc", "cmnd")):
        return "cccd"
    if "uyquyen" in flat:
        return "dai_dien"
    if "sodonha" in flat:
        return "so_do_nha"
    if "trichdo" in flat:
        return "trich_do"
    if any(k in flat for k in ("gpxd", "giayphepxaydung", "giayphep")):
        return "giay_to_tai_san"
    if "don" in h.split() or "mau18" in flat or "mauso18" in flat or "dondangky" in flat:
        return "don_18"
    if any(k in flat for k in ("gcn", "sodo", "sohong", "chungnhan")):
        return "gcn"
    return "khac"


def keyword_documents(pages_by_file: dict[int, list[str]], names: dict[int, str] | None = None) -> list[dict]:
    starts: list[dict] = []
    for file_index, pages in pages_by_file.items():
        for n, page in enumerate(pages):
            label = keyword_page_label(page)
            if label is None and n == 0:
                label = keyword_label_by_filename((names or {}).get(file_index, ""))
            if label is not None:
                starts.append({"fileIndex": file_index, "trangDau": n + 1, "loai": label, "ten": ""})
    return documents_from_starts(pages_by_file, starts)


async def read_documents(raw_files: list[dict]) -> tuple[dict[int, list[str]], list[dict], list[str], dict]:
    """OCR + chia giấy cho mọi tệp → (trang theo tệp, giấy, lỗi, thống kê). Tệp không OCR được → một giấy nhãn theo
    tên tệp. ``documents[*]["source"]`` = "llm" | "keyword" | "filename"."""
    import time

    errors: list[str] = []
    pairs = [(i, f) for i, f in enumerate(raw_files) if f.get("type") in OCR_TYPES]
    t0 = time.monotonic()
    results = await ocr_files([f for _, f in pairs]) if pairs else []
    ocr_ms = int((time.monotonic() - t0) * 1000)
    pages_by_file: dict[int, list[str]] = {}
    for (index, file), result in zip(pairs, results):
        if result.get("error"):
            errors.append(f"OCR {file.get('name')}: {result['error']}")
        text = str(result.get("text") or "")
        if text.strip():
            pages_by_file[index] = split_pages(text)

    names = {i: str(f.get("name") or "") for i, f in enumerate(raw_files)}
    t1 = time.monotonic()
    documents: list[dict] = []
    source = "llm"
    if pages_by_file:
        try:
            documents = await segment_documents(pages_by_file)
        except Exception as exc:  # noqa: BLE001 — LLM lỗi thì đọc tiêu đề đầu trang
            errors.append(f"attachment_agent: {exc}")
            documents = keyword_documents(pages_by_file, names)
            source = "keyword"
    llm_ms = int((time.monotonic() - t1) * 1000)
    for doc in documents:
        doc["source"] = source
    for i, name in names.items():
        if i not in pages_by_file:
            documents.append({"fileIndex": i, "pages": None, "label": keyword_label_by_filename(name), "name": "",
                              "source": "filename"})
    documents.sort(key=lambda d: (d["fileIndex"], (d["pages"] or [0])[0]))
    stats = {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms}
    return pages_by_file, documents, errors, stats
