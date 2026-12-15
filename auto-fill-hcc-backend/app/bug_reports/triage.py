"""Tự phân loại + gợi ý câu trả lời cho báo lỗi của xã (hệ thống support tự động, KH 12/2026).

Mỗi báo lỗi mới: gom căn cứ (nội dung, các lượt chạy của hồ sơ gắn kèm: mã lỗi, thời gian OCR/LLM, số ô không tìm thấy
trên trang) + các lỗi cũ đã xử lý (làm ví dụ) → LLM trả loại lỗi, chỗ phát sinh, câu trả lời cho người gửi, độ tin.
LLM lỗi thì dùng luật chữ, độ tin thấp → nằm ở hàng "Cần người xem". Không đổi trạng thái lỗi: admin bấm "Áp dụng".

Kết quả lưu ở `auto` trên báo lỗi. Người gửi chỉ thấy câu trả lời khi đủ độ tin (`confident`).
"""
from __future__ import annotations

import json
import logging
import re
import unicodedata

from app.config import settings

logger = logging.getLogger("app.bug_reports.triage")

# Loại lỗi → trạng thái báo lỗi khi admin bấm "Áp dụng" (web thống kê đọc bảng này qua trường `applyStatus`).
KINDS = {
    "loi_that": ("Lỗi thật của hệ thống", "doing"),
    "ocr": ("Lỗi đọc giấy tờ (OCR)", "ocr"),
    "khong_phai_loi": ("Không phải lỗi", "notbug"),
    "can_xem": ("Chưa đủ căn cứ", None),
}
WHERES = {
    "may_chu": "Máy chủ (backend / OCR / LLM)",
    "cong": "Cổng dịch vụ công",
    "tu_dong_dien": "Tự động điền / đính kèm",
    "du_lieu": "Giấy tờ / dữ liệu đầu vào",
    "nguoi_dung": "Thao tác của người dùng",
    "khac": "Chưa rõ",
}
_EXAMPLES = 30
_SLOW_OCR_MS = 60_000
_SLOW_LLM_MS = 45_000


def fold(text: str | None) -> str:
    raw = unicodedata.normalize("NFD", str(text or "").lower()).replace("đ", "d")
    return "".join(c for c in raw if unicodedata.category(c) != "Mn")


def trace_signals(traces: list[dict]) -> dict:
    """Căn cứ từ các lượt chạy của hồ sơ — chỉ số đo và mã lỗi, không có chữ trên giấy tờ."""
    runs = []
    for t in traces[:10]:
        stats = t.get("stats") or {}
        report = t.get("report") or {}
        not_found = report.get("notFound")
        runs.append({
            "kind": t.get("kind"),
            "status": t.get("status"),
            "errorCode": t.get("error_code"),
            "errors": [str(e)[:160] for e in (t.get("errors") or [])[:3]],
            "ocrMs": stats.get("ocr_latency_ms"),
            "llmMs": stats.get("llm_latency_ms"),
            "fields": t.get("fields_count"),
            "notFound": len(not_found) if isinstance(not_found, list) else None,
        })
    failed = [r for r in runs if r["errorCode"] or (r["status"] not in (None, "ok", "success", "done"))]
    slow = [r for r in runs if (r["ocrMs"] or 0) > _SLOW_OCR_MS or (r["llmMs"] or 0) > _SLOW_LLM_MS]
    missing = [r for r in runs if r["notFound"]]
    return {"runs": runs, "failed": len(failed), "slow": len(slow), "notFound": sum(r["notFound"] or 0 for r in missing)}


# Luật chữ khi LLM không trả lời: thứ tự = ưu tiên. Độ tin thấp (≤ 0.6) để luôn chờ người xem.
_RULES = [
    (r"\b(ocr|doc sai|nhan sai|doc nham|sai chu|sai ten|sai ngay|anh mo|scan mo|khong doc)", "ocr", "du_lieu",
     "Có thể hệ thống đọc sai giấy tờ. Anh/chị kiểm tra lại ảnh scan (rõ, đủ trang, không nghiêng) rồi chạy lại."),
    (r"\b(khong vao duoc|khong ket noi|mat mang|loi mang|cham|treo|quay mai|load mai|timeout|502|503|504)", "loi_that",
     "may_chu", "Hệ thống ghi nhận có thể máy chủ đang chậm hoặc mất kết nối; đội kỹ thuật đang kiểm tra."),
    (r"\b(khong dien|dien sai|dien thieu|khong dinh kem|dinh kem sai|bo trong|khong tu dien)", "loi_that",
     "tu_dong_dien", "Đã ghi nhận lỗi điền/đính kèm tự động; đội kỹ thuật sẽ kiểm tra hồ sơ này."),
    (r"\b(cong bao loi|cong dich vu cong|vneid|dang nhap)", "can_xem", "cong",
     "Đã ghi nhận lỗi trên cổng dịch vụ công; đội kỹ thuật sẽ kiểm tra."),
]


def rule_triage(text: str, signals: dict) -> dict:
    """Phân loại bằng luật chữ + số đo lượt chạy. Dùng khi LLM lỗi và làm căn cứ gợi ý cho LLM."""
    if signals.get("failed"):
        return _result("loi_that", "may_chu", 0.6, "Lượt chạy của hồ sơ báo lỗi phía máy chủ.",
                       "Hệ thống ghi nhận lượt xử lý hồ sơ này bị lỗi; đội kỹ thuật đang kiểm tra.", "rule")
    if signals.get("slow"):
        return _result("loi_that", "may_chu", 0.55, "OCR/LLM của hồ sơ chạy chậm bất thường.",
                       "Hồ sơ này xử lý chậm do máy chủ đang tải cao; đội kỹ thuật đang kiểm tra.", "rule")
    folded = fold(text)
    for pattern, kind, where, reply in _RULES:
        if re.search(pattern, folded):
            return _result(kind, where, 0.5, "Khớp từ khoá trong nội dung báo lỗi.", reply, "rule")
    if signals.get("notFound"):
        return _result("loi_that", "tu_dong_dien", 0.5, f"{signals['notFound']} ô không tìm thấy trên trang cổng.",
                       "Đã ghi nhận lỗi điền tự động; đội kỹ thuật sẽ kiểm tra.", "rule")
    return _result("can_xem", "khac", 0.2, "Chưa đủ căn cứ để tự phân loại.", "", "rule")


def _result(kind: str, where: str, confidence: float, reason: str, reply: str, source: str) -> dict:
    kind = kind if kind in KINDS else "can_xem"
    where = where if where in WHERES else "khac"
    confidence = max(0.0, min(1.0, float(confidence)))
    if kind == "can_xem":
        confidence = min(confidence, 0.4)
    return {
        "kind": kind, "kindLabel": KINDS[kind][0], "applyStatus": KINDS[kind][1],
        "where": where, "whereLabel": WHERES[where],
        "confidence": round(confidence, 2),
        "confident": kind != "can_xem" and bool(reply.strip()) and confidence >= settings.bug_triage_min_confidence,
        "reason": reason.strip()[:500], "reply": reply.strip()[:1000], "source": source,
    }


SYSTEM = """Bạn là bộ phận hỗ trợ kỹ thuật của "Trợ lý nhân dân" — phần mềm tự đọc giấy tờ (OCR + LLM) rồi tự điền / đính kèm
hồ sơ thủ tục hành chính trên cổng dịch vụ công cho cán bộ phường/xã (Auto Fill) và người dân (trợ lý).
Nhiệm vụ: đọc một báo lỗi của cán bộ xã, phân loại và viết câu trả lời ngắn cho họ.

Loại lỗi (kind):
- "loi_that": lỗi của hệ thống cần đội kỹ thuật sửa (điền sai/thiếu ô, đính kèm sai dòng, máy chủ lỗi/chậm, cổng đổi giao diện).
- "ocr": hệ thống đọc sai chữ trên giấy tờ (tên, ngày, số) do ảnh mờ/viết tay/scan thiếu trang.
- "khong_phai_loi": thao tác chưa đúng, câu hỏi cách dùng, cổng dịch vụ công tự báo (ô bắt buộc người dùng phải tự nhập),
  hoặc hành vi đúng thiết kế.
- "can_xem": không đủ căn cứ, mơ hồ.
Chỗ phát sinh (where): "may_chu", "cong", "tu_dong_dien", "du_lieu", "nguoi_dung", "khac".

Quy tắc:
- Dựa vào căn cứ lượt chạy: errorCode/failed → máy chủ; ocrMs/llmMs rất lớn → chậm; notFound > 0 → ô không tìm thấy trên trang.
- Học theo các lỗi cũ đã xử lý (nếu nội dung gần giống, dùng cùng cách phân loại và câu trả lời).
- reply: tiếng Việt, xưng "anh/chị", 1–3 câu, nói rõ hệ thống đã ghi nhận gì và cán bộ nên làm gì tiếp. Không hứa thời hạn.
  Không bịa tính năng. kind="can_xem" thì reply có thể rỗng.
- confidence 0..1: chỉ ≥ 0.8 khi căn cứ rõ ràng.
Chỉ trả về MỘT JSON: {"kind": "...", "where": "...", "confidence": 0.0, "reason": "...", "reply": "..."}"""


def build_messages(report: dict, signals: dict, examples: list[dict]) -> list[dict]:
    dossier = report.get("dossier") or {}
    shots = [
        {"noiDung": (e.get("text") or e.get("title") or "")[:300], "ketLuan": e.get("status"),
         "ghiChu": (e.get("notbug_note") or "")[:300]}
        for e in examples if (e.get("text") or e.get("title"))
    ]
    user = {
        "baoLoi": {"tieuDe": report.get("title"), "noiDung": (report.get("text") or "")[:2000],
                   "thuTuc": dossier.get("procedure_label"), "kenh": dossier.get("experience"),
                   "coAnh": bool(report.get("images")), "coVideo": bool(report.get("video"))},
        "canCuLuotChay": signals,
        "loiCuDaXuLy": shots,
    }
    return [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": json.dumps(user, ensure_ascii=False, default=str)}]


def parse_reply(raw: str) -> dict | None:
    match = re.search(r"\{[\s\S]*\}", raw or "")
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except ValueError:
        return None
    if not isinstance(data, dict) or data.get("kind") not in KINDS:
        return None
    try:
        confidence = float(data.get("confidence") or 0)
    except (TypeError, ValueError):
        confidence = 0.0
    return _result(str(data.get("kind")), str(data.get("where") or "khac"), confidence,
                   str(data.get("reason") or ""), str(data.get("reply") or ""), "llm")


async def triage(report: dict, traces: list[dict], examples: list[dict]) -> dict:
    signals = trace_signals(traces)
    fallback = rule_triage(f"{report.get('title') or ''} {report.get('text') or ''}", signals)
    try:
        from app.services.llm.client import chat
        raw = await chat(build_messages(report, signals, examples[:_EXAMPLES]), temperature=0.0, max_tokens=600,
                         purpose="bug_triage")
        parsed = parse_reply(raw)
    except Exception as exc:  # noqa: BLE001 — LLM lỗi thì dùng luật chữ, không làm hỏng báo lỗi
        logger.warning("[bug_triage] LLM lỗi: %s %s", type(exc).__name__, exc)
        parsed = None
    result = parsed or fallback
    result["signals"] = {k: signals[k] for k in ("failed", "slow", "notFound")} | {"runs": len(signals["runs"])}
    return result


async def run_and_store(report_id) -> dict | None:
    """Chạy phân loại cho một báo lỗi và lưu vào `auto` (gọi nền sau khi tạo, hoặc admin bấm "Phân loại lại")."""
    from app.bug_reports import repo

    if not settings.bug_triage_enabled:
        return None
    doc = await repo.get(str(report_id))
    if doc is None:
        return None
    dossier_id = (doc.get("dossier") or {}).get("dossier_id")
    traces = await repo.trace_signals(dossier_id) if dossier_id else []
    examples = await repo.resolved_examples(_EXAMPLES)
    result = await triage(doc, traces, examples)
    result["at"] = repo.now()
    await repo.set_auto(doc["_id"], result)
    return result


def public_view(auto: dict | None, access: str) -> dict | None:
    """Phần `auto` theo vai trò: admin thấy đủ; người gửi chỉ thấy câu trả lời khi đủ độ tin; Tỉnh không thấy."""
    from app.bug_reports import rules

    if not auto:
        return None
    if access == rules.MANAGER:
        return {k: (rules.iso(v) if k == "at" else v) for k, v in auto.items()}
    if access == rules.REPORTER and auto.get("confident") and auto.get("reply"):
        return {"reply": auto["reply"], "kindLabel": auto.get("kindLabel"), "at": rules.iso(auto.get("at"))}
    return None
