"""Support tự động cho báo lỗi (app/bug_reports/triage.py): luật chữ, đọc JSON LLM, phần người gửi được thấy."""
import json

from app.bug_reports import rules, triage


def test_luot_chay_loi_thi_la_loi_may_chu():
    signals = triage.trace_signals([{"kind": "autofill", "status": "error", "error_code": "OCR_TIMEOUT",
                                     "stats": {"ocr_latency_ms": 1200}}])
    assert signals["failed"] == 1 and signals["slow"] == 0
    out = triage.rule_triage("điền không được", signals)
    assert (out["kind"], out["where"], out["applyStatus"]) == ("loi_that", "may_chu", "doing")
    assert out["confident"] is False  # luật chữ luôn để người xem


def test_tu_khoa_ocr_va_khong_du_can_cu():
    assert triage.rule_triage("Hệ thống đọc sai ngày sinh", triage.trace_signals([]))["kind"] == "ocr"
    vague = triage.rule_triage("xem giúp", triage.trace_signals([]))
    assert vague["kind"] == "can_xem" and vague["confidence"] <= 0.4 and not vague["confident"]


def test_o_khong_tim_thay_tren_trang_la_loi_tu_dong_dien():
    signals = triage.trace_signals([{"kind": "autofill", "status": "ok", "report": {"notFound": ["a", "b"]}}])
    out = triage.rule_triage("hồ sơ này", signals)
    assert out["where"] == "tu_dong_dien" and "2 ô" in out["reason"]


def test_doc_json_llm_va_chan_gia_tri_la():
    raw = 'Kết quả: {"kind": "khong_phai_loi", "where": "nguoi_dung", "confidence": 0.9, "reason": "r", "reply": "Anh/chị nhập ô X."}'
    out = triage.parse_reply(raw)
    assert out["kind"] == "khong_phai_loi" and out["applyStatus"] == "notbug" and out["confident"]
    assert triage.parse_reply('{"kind": "bua"}') is None
    assert triage.parse_reply("không có json") is None
    odd = triage.parse_reply('{"kind": "ocr", "where": "dau do", "confidence": "cao", "reply": "x"}')
    assert odd["where"] == "khac" and odd["confidence"] == 0 and not odd["confident"]
    # can_xem không bao giờ đủ độ tin dù LLM tự cho điểm cao
    assert not triage.parse_reply('{"kind": "can_xem", "confidence": 1, "reply": "x"}')["confident"]


async def test_llm_loi_thi_dung_luat_chu(monkeypatch):
    async def boom(*_a, **_k):
        raise RuntimeError("LLM sập")

    monkeypatch.setattr("app.services.llm.client.chat", boom)
    out = await triage.triage({"title": "t", "text": "máy chủ treo"}, [], [])
    assert out["source"] == "rule" and out["kind"] == "loi_that" and out["signals"]["runs"] == 0


async def test_llm_nhan_vi_du_loi_cu_va_can_cu(monkeypatch):
    seen = {}

    async def fake(messages, **_k):
        seen["user"] = json.loads(messages[1]["content"])
        return '{"kind": "ocr", "where": "du_lieu", "confidence": 0.85, "reason": "giống lỗi cũ", "reply": "Anh/chị scan lại."}'

    monkeypatch.setattr("app.services.llm.client.chat", fake)
    out = await triage.triage({"title": "t", "text": "sai tên", "dossier": {"procedure_label": "Khai sinh"}},
                              [{"kind": "autofill", "status": "ok", "stats": {"ocr_latency_ms": 90_000}}],
                              [{"text": "đọc sai ngày", "status": "ocr", "notbug_note": ""}])
    assert out["source"] == "llm" and out["confident"]
    assert seen["user"]["canCuLuotChay"]["slow"] == 1 and seen["user"]["loiCuDaXuLy"][0]["ketLuan"] == "ocr"
    assert seen["user"]["baoLoi"]["thuTuc"] == "Khai sinh"


def test_nguoi_gui_chi_thay_cau_tra_loi_du_do_tin():
    auto = {"kind": "ocr", "kindLabel": "Lỗi đọc giấy tờ (OCR)", "confident": True, "reply": "Scan lại.",
            "confidence": 0.9, "reason": "nội bộ", "at": None}
    assert triage.public_view(auto, rules.REPORTER) == {"reply": "Scan lại.", "kindLabel": "Lỗi đọc giấy tờ (OCR)", "at": None}
    assert triage.public_view({**auto, "confident": False}, rules.REPORTER) is None
    assert triage.public_view(auto, rules.VIEWER) is None
    assert triage.public_view(auto, rules.MANAGER)["reason"] == "nội bộ"


def test_link_review_va_agent_chi_khi_cau_hinh():
    assert rules.support_links("abc 1", "", "") == {"review": None, "agent": None}
    links = rules.support_links("abc 1", "https://viewer.test/", "https://agent.test")
    assert links == {"review": "https://viewer.test/dossiers/abc%201?tab=pages", "agent": "https://agent.test/agent"}
