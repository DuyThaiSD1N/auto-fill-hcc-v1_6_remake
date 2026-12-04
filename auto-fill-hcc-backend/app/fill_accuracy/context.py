"""Đoạn chữ OCR quanh chỗ khớp gần nhất với một giá trị — căn cứ để LLM biết giấy tờ thực sự ghi gì ở ô đó."""

import difflib
import re

_WORD = re.compile(r"\S+")
_MIN_RATIO = 0.7
_PAD_WORDS = 8
_MAX_CHARS = 220


def _fold(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.casefold())


def ocr_snippet(value: str, ocr_texts: list[str]) -> str | None:
    """Cửa sổ từ trong OCR giống ``value`` nhất (≥ 70% ký tự), kèm vài từ hai bên; không đủ giống thì None."""
    target = _fold(value)
    if len(target) < 2:
        return None
    size = max(1, len(_WORD.findall(value)))
    best = (0.0, None, None)
    # Chuỗi thứ hai được SequenceMatcher lập chỉ mục một lần → đặt giá trị cần tìm ở đó, cửa sổ OCR đổi ở chuỗi thứ nhất.
    matcher = difflib.SequenceMatcher(None, "", target, autojunk=False)
    for text in ocr_texts:
        words = _WORD.findall(text or "")
        folded = [_fold(w) for w in words]
        for n in {max(1, size - 1), size, size + 1}:
            for i in range(0, max(1, len(words) - n + 1)):
                matcher.set_seq1("".join(folded[i:i + n]))
                if matcher.real_quick_ratio() <= best[0] or matcher.quick_ratio() <= best[0]:
                    continue
                ratio = matcher.ratio()
                if ratio > best[0]:
                    best = (ratio, words, (i, i + n))
    ratio, words, span = best
    if ratio < _MIN_RATIO or words is None:
        return None
    start, end = max(0, span[0] - _PAD_WORDS), min(len(words), span[1] + _PAD_WORDS)
    return " ".join(words[start:end])[:_MAX_CHARS]


def similarity(a: str, b: str) -> int:
    """Độ giống ký tự (%) sau khi bỏ hoa/thường, dấu câu, khoảng trắng — thông tin tham khảo cho LLM, không dùng để kết luận."""
    return round(difflib.SequenceMatcher(None, _fold(a), _fold(b), autojunk=False).ratio() * 100)
