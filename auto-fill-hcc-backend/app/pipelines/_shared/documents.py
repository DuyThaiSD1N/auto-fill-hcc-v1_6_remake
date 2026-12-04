"""Shared document helpers that do not import OCR/LLM stacks."""
import functools
import re

# Vạch chia trang các provider OCR chèn vào: "───── Trang 3/24 ─────" / "--- Trang 3/24 ---".
_PAGE_SPLIT_RE = re.compile(r"[─\-]{3,}\s*Trang\s+\d+\s*/\s*\d+\s*[─\-]{3,}", re.IGNORECASE)


def split_ocr_pages(text: str) -> list[str]:
    """Tách OCR của MỘT tệp theo vạch chia trang; tệp không có vạch → một trang duy nhất."""
    raw = str(text or "")
    return [p for p in _PAGE_SPLIT_RE.split(raw) if p.strip()] or ([raw] if raw.strip() else [])


def first_ocr_pages(text: str, count: int) -> str:
    """Nguyên văn OCR của `count` trang đầu (cắt ngay trước vạch chia trang kế tiếp); ít trang hơn → giữ nguyên.

    Trang 1 có thể không mang vạch (provider chỉ chèn vạch từ trang 2) — khi đó vạch đầu tiên đã là trang 2.
    """
    raw = str(text or "")
    marks = list(_PAGE_SPLIT_RE.finditer(raw))
    if count <= 0 or not marks:
        return raw
    index = count if not raw[:marks[0].start()].strip() else count - 1
    return raw[:marks[index].start()] if index < len(marks) else raw


def page_head_tail(text: str, head: int = 1000, tail: int = 300) -> str:
    """Chữ một trang gửi LLM CHIA GIẤY: đầu trang (quốc hiệu + tiêu đề — đo trên OCR prod 99% tiêu đề nằm trong 1.000
    ký tự đầu) + cuối trang (dòng ký / ngày tháng / MRZ mặt sau thẻ — dấu hiệu trang thuộc giấy trước). Phần giữa
    trang không đổi ranh giới giấy mà chiếm phần lớn token ở hồ sơ dài."""
    value = str(text or "")
    if len(value) <= head + tail:
        return value
    return f"{value[:head]} … {value[-tail:]}"


def dedupe_identical_files(segment_fn):
    """Bọc hàm chia giấy ``fn(pages_by_file, ...) -> documents``: tệp có chữ OCR trùng hệt một tệp trước (cán bộ
    tải cùng một tệp hai lần) chỉ gửi LLM một bản, rồi chép cách chia của bản gốc sang tệp trùng — tệp trùng vẫn
    được đính đủ như trước, hồ sơ dài không tốn gấp đôi token."""
    @functools.wraps(segment_fn)
    async def wrapper(pages_by_file: dict[int, list[str]], *args, **kwargs):
        first_of: dict[tuple[str, ...], int] = {}
        copy_of: dict[int, int] = {}
        for index, pages in pages_by_file.items():
            copy_of_index = first_of.setdefault(tuple(pages), index)
            if copy_of_index != index:
                copy_of[index] = copy_of_index
        if not copy_of:
            return await segment_fn(pages_by_file, *args, **kwargs)
        documents = await segment_fn({i: p for i, p in pages_by_file.items() if i not in copy_of}, *args, **kwargs)

        def _index(doc: dict) -> int | None:
            try:
                return int(doc.get("fileIndex"))
            except (TypeError, ValueError):
                return None

        return [*documents, *({**doc, "fileIndex": index}
                              for index, source in copy_of.items() for doc in documents if _index(doc) == source)]
    return wrapper


def representative_excerpt(text: str, limit: int = 3000) -> str:
    """Trích đoạn ĐẠI DIỆN của một tệp nhiều trang để LLM phân loại, thay cho cắt N ký tự đầu.

    Tệp gộp nhiều trang (bộ hồ sơ thiết kế, bản vẽ scan) hay có vài trang đầu OCR ra chữ rác lặp
    lại hàng chục lần ("…CƠ QUAN… CÔNG AN…"); cắt ký tự đầu là LLM chỉ thấy rác rồi đoán bừa (đã
    gặp: bộ hồ sơ thiết kế 24 trang bị nhận là căn cước). Ở đây: bỏ dòng trùng lặp trên toàn tệp,
    rồi lấy phần ĐẦU của TỪNG trang (tiêu đề thường nằm đầu trang) chia đều theo hạn mức.
    """
    pages = split_ocr_pages(text)
    seen: set[str] = set()
    cleaned: list[str] = []
    for page in pages:
        lines = []
        for line in page.splitlines():
            line = re.sub(r"\s+", " ", line).strip()
            if not line or line in seen:
                continue
            seen.add(line)
            lines.append(line)
        if lines:
            cleaned.append(" ".join(lines))
    if not cleaned:
        return ""
    whole = " | ".join(cleaned)
    if len(whole) <= limit or len(cleaned) == 1:
        return whole if len(whole) <= limit else whole[:limit] + "..."
    # Chừa chỗ cho nhãn "[Trang n]" để đủ hạn mức vẫn phủ được tới trang cuối.
    per_page = max(80, limit // len(cleaned) - 14)
    parts, used = [], 0
    for index, page in enumerate(cleaned, start=1):
        chunk = page if len(page) <= per_page else page[:per_page] + "…"
        if used + len(chunk) > limit:
            break
        parts.append(f"[Trang {index}] {chunk}")
        used += len(chunk) + 12
    return " | ".join(parts)


def join_ocr_documents(documents: list[dict]) -> str:
    """Combine OCR text with file headers for trace/debug output."""
    parts = []
    for d in documents:
        name = d.get("name") or "(không tên)"
        provider = d.get("provider")
        header = f"{name} ({provider})" if provider else name
        text = (d.get("text") or "").strip()
        parts.append(f"===== {header} =====\n{text}")
    return "\n\n---\n\n".join(parts)
