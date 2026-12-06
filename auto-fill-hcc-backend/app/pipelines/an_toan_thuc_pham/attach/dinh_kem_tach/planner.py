"""Đính kèm cấp GCN cơ sở đủ điều kiện ATTP (Bộ Y tế, 1.013855) — chế độ TÁCH giấy tờ theo cài đặt.

Cán bộ hay scan cả bộ hồ sơ (Đơn + GCN đăng ký kinh doanh + thuyết minh + giấy sức khỏe…) thành MỘT PDF, còn planner
không tách phân loại NGUYÊN TỆP nên cả bộ rơi vào một dòng. ``plan_tach_theo_trang`` (dùng chung cho các thủ tục cổng
Bộ có planner phân loại nguyên tệp: ATTP, dược, khám chữa bệnh, GCNKNCM…):

1. OCR tệp gốc một lần, chia chữ theo mốc "Trang i/N".
2. LLM chia giấy theo TRANG trong MỘT lượt (khung chia trang của khai sinh Cổng DVC quốc gia mới: tiêu đề từng trang,
   hỏi lại ranh giới mâu thuẫn; hai mặt CCCD là một giấy). Không sót trang: trang không ai nhận, kể cả trang LLM gọi
   là trắng (ảnh chân dung OCR cũng rỗng), gộp vào giấy liền trước.
3. Cắt mỗi giấy thành PDF con rồi chạy CHÍNH planner không tách trên các PDF con (chữ OCR nạp sẵn qua
   ``ocr.preset_texts``, không OCR lần hai) → mỗi giấy vào đúng dòng như khi tải riêng từng giấy.
4. Đổi kế hoạch về tệp gốc bằng ``sourceSegments`` (extension cắt đúng trang); tệp chỉ có một giấy đính nguyên tệp.

Tệp không OCR được (Word…) đưa nguyên cho planner. Số trang PDF lệch số trang OCR → không cắt tệp đó. OCR không ra
chữ / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc (dùng lại chữ OCR đã có).
"""

import base64
import re
import time
import unicodedata
from collections.abc import Callable
from pathlib import Path

import fitz  # pymupdf

from app.config import settings
from app.pipelines._shared import fold
from app.pipelines.khai_sinh_dvc_moi.attach.dinh_kem_tach.planner import (
    _OCR_TYPES,
    _by_page_titles,
    _confirm_starts,
    _disputed_starts,
    _page_titles,
    _pages,
    _segments,
)
from app.process.schemas import FileItem
from app.services.llm import client
from app.pipelines._shared.documents import dedupe_identical_files, page_head_tail

from ..dinh_kem_khong_tach.planner import plan as plan_without_split
from .prompt import GIAY_TO, SYSTEM_PROMPT, TRANG_TRANG, build_user_prompt


_RETRY_TEMPERATURE = 0.4


def _chia_giay_max_tokens(pages_by_file: dict[int, list[str]]) -> int:
    """Output chỉ có tiêu đề trang + ranh giới giấy (không phân loại) nên ngắn: thực đo ≤5 trang tối đa ~250 token,
    hồ sơ dài ~70 token/trang. Trần chung ``_max_tokens`` (220/trang, sàn 1200) để lượt lặp vô tận chạy 15–50 s mới bị
    cắt; trần sát hơn (vẫn gấp ~2 lần thực đo) cắt sớm để lần hỏi lại bắt đầu nhanh."""
    return max(600, min(6000, sum(len(p) for p in pages_by_file.values()) * 120))


@dedupe_identical_files
async def chia_giay(pages_by_file: dict[int, list[str]], system_prompt: str) -> list[dict]:
    """Một lượt LLM chia giấy theo trang (+ lượt xác nhận ranh giới mâu thuẫn) → phần tử "documents" đã chỉnh."""
    payload = [{"fileIndex": i, "pages": [{"page": n + 1, "text": page_head_tail(t)} for n, t in enumerate(pages)]}
               for i, pages in pages_by_file.items()]
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": build_user_prompt(payload)},
    ]
    data: dict = {}
    for attempt in range(2):  # JSON hỏng / rỗng → hỏi lại một lần
        # Lần hỏi lại tăng nhiệt độ: lỗi thường do model lặp vô tận trong "tep" (bịa fileIndex vượt số tệp / chép
        # lại một mục) tới trần token; gửi y đầu vào ở cùng nhiệt độ dễ lặp lại đúng chỗ đó.
        raw = await client.chat(messages, temperature=_RETRY_TEMPERATURE if attempt else None,
                                max_tokens=_chia_giay_max_tokens(pages_by_file),
                                enable_thinking=settings.agent_reasoning)
        try:
            data = client.extract_json_block(raw)
        except Exception:  # noqa: BLE001
            if attempt:
                raise
            continue
        if any(isinstance(d, dict) and d.get("pages") for d in data.get("documents") or []):
            break
    documents = [d for d in data.get("documents") or [] if isinstance(d, dict)]
    if not documents:
        raise RuntimeError("LLM không chia được giấy tờ nào")
    titles = _page_titles(pages_by_file, data.get("tep"))
    disputed = _disputed_starts(documents, titles)
    confirmed = await _confirm_starts(pages_by_file, disputed) if disputed else set()
    return _by_page_titles(documents, titles, {(f, p) for f, p, _ in disputed} - confirmed)


def _pdf_bytes(file: dict) -> bytes | None:
    header, sep, payload = str(file.get("dataUrl") or "").partition(",")
    if not sep or "pdf" not in (header.lower() + str(file.get("type") or "").lower()):
        return None
    try:
        return base64.b64decode(payload)
    except ValueError:
        return None


def _so_trang_pdf(raw: bytes | None) -> int | None:
    if raw is None:
        return None
    try:
        with fitz.open(stream=raw, filetype="pdf") as doc:
            return doc.page_count
    except Exception:  # noqa: BLE001 — PDF hỏng thì không cắt, đính nguyên tệp
        return None


def _cat_pdf(raw: bytes, pages: list[int]) -> str:
    """PDF con gồm đúng các trang (0-based, theo thứ tự) → data URL."""
    with fitz.open(stream=raw, filetype="pdf") as doc, fitz.open() as out:
        for page in pages:
            out.insert_pdf(doc, from_page=page, to_page=page)
        data = out.tobytes(garbage=3, deflate=True)
    return "data:application/pdf;base64," + base64.b64encode(data).decode("ascii")


def _ghep_trang(pages: list[str]) -> str:
    """Chữ các trang của một giấy, giữ mốc trang như dịch vụ OCR để planner đọc như một tệp thật."""
    return "\n".join(f"───── Trang {n + 1}/{len(pages)} ─────\n{page}" for n, page in enumerate(pages))


def giu_moi_trang(pages_by_file: dict[int, list[str]], segments: list[dict]) -> list[dict]:
    """``_segments`` bỏ trang LLM gọi là trắng mà OCR gần như không có chữ — trang ảnh chân dung / ảnh chụp cũng OCR
    rỗng như vậy. Không bỏ trang nào: trang bị bỏ gộp vào giấy liền trước của cùng tệp (đầu tệp → giấy liền sau)."""
    for index, pages in pages_by_file.items():
        own = [s for s in segments if s["fileIndex"] == index]
        if not own:
            segments.append({"fileIndex": index, "pages": list(range(len(pages))), "doc": {}})
            continue
        taken = {p for s in own for p in s["pages"]}
        for page in range(len(pages)):
            if page in taken:
                continue
            before = [s for s in own if s["pages"][0] < page]
            target = max(before, key=lambda s: s["pages"][0]) if before else min(own, key=lambda s: s["pages"][0])
            target["pages"] = sorted([*target["pages"], page])
    return sorted(segments, key=lambda s: (s["fileIndex"], s["pages"][0]))


def build_doan(raw_files: list[dict], pages_by_file: dict[int, list[str]], segments: list[dict]) -> list[dict]:
    """Giấy đã chia → tệp ảo cho planner: {source, pages (0-based; None = cả tệp), name, file, text}.

    Tệp chỉ có một giấy, ảnh, tệp không OCR / không có chữ, PDF lệch số trang OCR → một tệp ảo là chính tệp gốc."""
    by_file: dict[int, list[dict]] = {}
    for segment in segments:
        by_file.setdefault(segment["fileIndex"], []).append(segment)
    doan: list[dict] = []
    for index, file in enumerate(raw_files):
        pages = pages_by_file.get(index)
        parts = by_file.get(index) or []
        raw = _pdf_bytes(file) if len(parts) > 1 else None
        if raw is None or _so_trang_pdf(raw) != len(pages or []):
            # text None: planner nhận đúng chữ OCR gốc của tệp (plan_tach_theo_trang nạp sẵn).
            name = str((parts[0]["doc"].get("documentName") if parts else "") or "")
            doan.append({"source": index, "pages": None, "name": name, "file": file, "text": None})
            continue
        stem = Path(str(file.get("name") or f"tep-{index + 1}")).stem
        for part in parts:
            chosen = part["pages"]
            label = f"{chosen[0] + 1}" if len(chosen) == 1 else f"{chosen[0] + 1}-{chosen[-1] + 1}"
            doan.append({
                "source": index,
                "pages": list(chosen),
                "name": str(part["doc"].get("documentName") or ""),
                "file": {**file, "name": f"{stem}_trang_{label}.pdf", "type": "application/pdf",
                         "dataUrl": _cat_pdf(raw, chosen)},
                "text": _ghep_trang([pages[p] for p in chosen]),
            })
    return doan


def _nguon(item: dict, doan: list[dict]) -> list[tuple[int, list[int] | None, int]]:
    """(tệp gốc, trang 0-based hoặc None = cả tệp, chỉ số tệp ảo) mà một mục kế hoạch lấy từ các tệp ảo."""
    out: list[tuple[int, list[int] | None, int]] = []
    for ref in item.get("sourceSegments") or []:
        v = int(ref["fileIndex"])
        part, rel = doan[v], ref.get("pageIndexes")
        if part["pages"] is None:
            out.append((part["source"], rel, v))
        else:
            out.append((part["source"], list(part["pages"]) if rel is None else [part["pages"][k] for k in rel], v))
    if out:
        return out
    merged = item.get("sourceFileIndexes") or []
    for v in (merged if len(merged) > 1 else [item["fileIndex"]]):
        out.append((doan[int(v)]["source"], doan[int(v)]["pages"], int(v)))
    return out


def ve_tep_goc(attachments: list[dict], doan: list[dict], names: list[str]) -> tuple[list[dict], list[str]]:
    """Kế hoạch trên tệp ảo → kế hoạch trên tệp gốc; trả kèm tên các giấy planner không đính (nếu có)."""
    out: list[dict] = []
    used: set[int] = set()
    for item in attachments:
        sources = _nguon(item, doan)
        used.update(v for _, _, v in sources)
        mapped = {k: v for k, v in item.items() if k not in ("sourceSegments", "sourceFileIndexes")}
        mapped["fileIndex"] = sources[0][0]
        mapped["fileName"] = names[sources[0][0]]
        if all(pages is None for _, pages, _ in sources):
            files = list(dict.fromkeys(source for source, _, _ in sources))
            if len(files) > 1:
                mapped["sourceFileIndexes"] = files
        else:
            mapped["sourceSegments"] = [{"fileIndex": source, "pageIndexes": pages} for source, pages, _ in sources]
        out.append(mapped)
    bo_qua = [_nhan(names[part["source"]], part["pages"]) for v, part in enumerate(doan) if v not in used]
    return out, bo_qua


_MAX_TEN = 45

# Mục đầu tiêu đề: "B. TỔNG KẾT BỆNH ÁN", "II/ …", "1) …". Không nhận "-" ("X-QUANG" không phải mục).
_MUC_DAU = re.compile(r"^(?:[A-ZĐ]|[IVX]+|\d{1,2})\s*[.)/:]\s*(?=\S)")
# Chữ viết tắt có nguyên âm, viết hoa giữ nguyên (chữ không có nguyên âm như CCCD, BHXH tự giữ).
_VIET_TAT = {"bhyt", "gdyk", "ttyt", "ubnd", "hiv", "mri", "ecg", "adn", "dna"}
_CACH_VIET = {"xquang": "X-quang", "x-quang": "X-quang"}


def _chu_thuong(word: str) -> str:
    if fold(word) in _CACH_VIET:
        return _CACH_VIET[fold(word)]
    return word if _giu_viet_tat(word) else word.lower()


def _giu_viet_tat(word: str) -> bool:
    core = re.sub(r"[^a-z0-9]", "", fold(word))
    if not core or any(ch.isdigit() for ch in core) or core in _VIET_TAT:
        return bool(core)
    # Tiếng Việt mọi tiếng đều có nguyên âm; tiếng chỉ có "y" thì ngắn (KỸ, MỸ, LÝ) — viết tắt như TTYT dài hơn.
    return not re.search(r"[aeiou]", core) and ("y" not in core or len(core) >= 3)


def ten_giay_de_doc(name: str) -> str:
    """``chuan_hoa`` cho ``dat_ten_theo_giay``: tên giấy của bước chia trang là tiêu đề IN HOA chép từ giấy, có khi kèm
    mục ("B. TỔNG KẾT BỆNH ÁN") → tên tệp dễ đọc "Tổng kết bệnh án". Bỏ mục đầu; bỏ ký tự hỏng tên tệp, kể cả dấu chấm
    (extension cắt đuôi tệp theo dấu chấm cuối: "B. TỔNG KẾT" thành "B.pdf"); tiêu đề toàn chữ hoa → viết hoa chữ đầu,
    chữ viết tắt (CCCD, BHYT, số hiệu) giữ nguyên. Tên đã có chữ thường giữ cách viết của LLM."""
    text = unicodedata.normalize("NFC", re.sub(r"\s+", " ", str(name or ""))).strip()
    text = _MUC_DAU.sub("", text)
    text = re.sub(r"\s+", " ", re.sub(r'[\\/:*?"<>|.]+', " ", text)).strip(" ,;-")
    letters = [ch for ch in text if ch.isalpha()]
    if letters and all(ch.isupper() for ch in letters):
        text = " ".join(_chu_thuong(w) for w in text.split(" "))
        text = text[:1].upper() + text[1:]
    if len(text) > _MAX_TEN:  # cắt ở ranh giới chữ, không để "… khuyết t"
        text = text[:_MAX_TEN + 1].rsplit(" ", 1)[0][:_MAX_TEN].strip(" ,;-")
    return text


def dat_ten_theo_giay(result: dict, chuan_hoa: Callable[[str], str] | None = None,
                      giu_ten: Callable[[dict], bool] | None = None) -> dict:
    """Cho planner không đọc chữ (đặt tên theo tên tệp / tên trung tính): mục đính MỘT giấy đã cắt lấy documentName là
    tên giấy của bước chia trang (``extracted.tachGiayTo``). ``chuan_hoa``: hàm làm sạch tên theo luật ô tên của cổng.
    ``giu_ten``: mục planner đã đặt tên đúng (vd Đơn mẫu đã nhận ra) thì giữ, tên đó vẫn tính khi chống trùng.
    Tên rỗng / mục đính cả tệp giữ nguyên; tên trùng đánh số "… 2" theo thứ tự giấy (extension coi trùng tên là đã
    đính)."""
    by_part = {}
    for part in (result.get("extracted") or {}).get("tachGiayTo") or []:
        if isinstance(part.get("pages"), list):
            name = re.sub(r"\s+", " ", str(part.get("name") or "")).strip()
            if fold(name).replace(" ", "_") in (TRANG_TRANG, GIAY_TO):
                name = ""  # LLM chép mã docType vào tên (tệp cắt thành "blank_page.pdf") → giữ tên planner
            by_part[(part.get("fileName"), tuple(part["pages"]))] = (chuan_hoa(name) if chuan_hoa and name else name)
    items = result.get("attachments") or []
    moi: dict[int, str] = {}
    for k, item in enumerate(items):
        segments = item.get("sourceSegments") or []
        if (giu_ten and giu_ten(item)) or len(segments) != 1 or segments[0].get("pageIndexes") is None:
            continue
        name = (by_part.get((item.get("fileName"), tuple(p + 1 for p in segments[0]["pageIndexes"]))) or "")
        name = name[:_MAX_TEN].strip()
        if name:
            moi[k] = name
    # So trùng với tên các mục giữ nguyên + tên đã đặt, không với tên cũ của chính các mục được đổi.
    used = {fold(str(i.get("documentName") or "")) for k, i in enumerate(items) if k not in moi}
    for k, name in moi.items():
        candidate, n = name, 2
        while fold(candidate) in used:
            candidate = f"{name[:_MAX_TEN - 3].strip()} {n}"
            n += 1
        used.add(fold(candidate))
        items[k]["documentName"] = candidate
    return result


def _nhan(name: str, pages: list[int] | None) -> str:
    return name if pages is None else f"{name} (trang {', '.join(str(p + 1) for p in pages)})"


async def plan_tach_theo_trang(plan_fn, system_prompt: str, files: list[FileItem], options: dict | None = None,
                               session: dict | None = None) -> dict:
    """Chia giấy theo trang rồi chạy ``plan_fn`` (planner không tách của thủ tục) trên từng giấy đã cắt."""
    from app.services import ocr

    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl, "role": f.role} for f in files]
    names = [f["name"] for f in raw_files]
    pairs = [(i, f) for i, f in enumerate(raw_files) if f.get("type") in _OCR_TYPES]
    errors: list[str] = []
    started = time.monotonic()
    ocr_results = await ocr.ocr_per_file([f for _, f in pairs]) if pairs else []
    ocr_ms = int((time.monotonic() - started) * 1000)
    texts: dict[str, str] = {}
    pages_by_file: dict[int, list[str]] = {}
    for (index, file), result in zip(pairs, ocr_results):
        text = str(result.get("text") or "")
        texts[file["dataUrl"]] = text
        if result.get("error"):
            errors.append(f"OCR {file.get('name')}: {result['error']}")
        elif text.strip():
            pages_by_file[index] = _pages(text)

    started = time.monotonic()
    try:
        if not pages_by_file:
            raise RuntimeError("không đọc được chữ của tệp nào")
        documents = await chia_giay(pages_by_file, system_prompt)
    except Exception as exc:  # noqa: BLE001 — chia giấy hỏng thì đính nguyên tệp như chế độ không tách
        with ocr.preset_texts({k: v for k, v in texts.items() if v.strip()}):
            result = await plan_fn(files, options, session)
        result["errors"] = [f"attachment_agent (tách): {exc} — đính nguyên tệp.", *errors,
                            *(result.get("errors") or [])]
        return result
    split_ms = int((time.monotonic() - started) * 1000)

    doan = build_doan(raw_files, pages_by_file, giu_moi_trang(pages_by_file, _segments(pages_by_file, documents)))
    virtual = [FileItem(**part["file"]) for part in doan]
    # Nạp sẵn chữ cho MỌI tệp ảo đã OCR (kể cả chữ rỗng / lỗi) → planner không OCR lại; tệp Word để planner tự đọc.
    preset = {}
    for part in doan:
        url = part["file"]["dataUrl"]
        if part["text"] is not None:
            preset[url] = part["text"]
        elif url in texts:
            preset[url] = texts[url]
    with ocr.preset_texts(preset):
        result = await plan_fn(virtual, options, session)

    result.pop("replaceFiles", None)  # chỉ số tệp ảo; các planner dùng khung này không nén tệp
    attachments, bo_qua = ve_tep_goc(result.get("attachments") or [], doan, names)
    result["attachments"] = attachments
    if bo_qua:
        errors.append("Giấy chưa được đính (planner không xếp dòng): " + ", ".join(bo_qua) + ".")
    result["errors"] = [*errors, *(result.get("errors") or [])]
    result["extracted"] = {
        **(result.get("extracted") or {}),
        "documents": names,
        "tachGiayTo": [{"fileName": names[part["source"]], "name": part["name"],
                        "pages": "cả tệp" if part["pages"] is None else [p + 1 for p in part["pages"]]}
                       for part in doan],
        "attachmentMode": "split",
    }
    stats = dict(result.get("stats") or {})
    stats["ocr_latency_ms"] = int(stats.get("ocr_latency_ms") or 0) + ocr_ms
    stats["llm_latency_ms"] = int(stats.get("llm_latency_ms") or 0) + split_ms
    stats["total_latency_ms"] = int(stats.get("total_latency_ms") or 0) + ocr_ms + split_ms
    result["stats"] = stats
    return result


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
