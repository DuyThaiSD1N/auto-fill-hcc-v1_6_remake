from datetime import datetime, timedelta, timezone

import pytest

from app.pipelines._shared.compact_agent import runner
from app.pipelines.dang_ky_bien_phap_bao_dam_bac_ninh import process as bien_phap_bao_dam


class _Coll:
    def __init__(self):
        self.docs = {}

    async def find_one(self, query):
        return self.docs.get(query["_id"])

    async def replace_one(self, query, doc, upsert=False):
        self.docs[query["_id"]] = doc


class _Db:
    def __init__(self):
        self.llm_reuse = _Coll()


@pytest.fixture
def setup(monkeypatch):
    db = _Db()
    calls = []

    async def ocr(files, max_tokens=None):
        return [{"name": f["name"], "type": f.get("type"), "text": f"chu {f['name']}"} for f in files]

    async def chat(messages, **kwargs):
        calls.append(messages)
        return '{"fields": [{"name": "element_47783", "value": "X"}]}'

    from app.services import ocr as ocr_service
    monkeypatch.setattr(ocr_service, "ocr_per_file", ocr)
    monkeypatch.setattr(runner.client, "chat", chat)
    monkeypatch.setattr(runner, "get_db", lambda: db)
    return db, calls


FILES = {"": [{"name": "a.pdf", "type": "application/pdf"}]}


async def test_luot_uy_quyen_dung_lai_cau_tra_loi_llm_cua_luot_don(setup):
    _db, calls = setup
    await bien_phap_bao_dam.run(FILES, {})
    await bien_phap_bao_dam.run(FILES, {"purpose": "authorized_person"})
    assert len(calls) == 1


async def test_luot_don_luon_goi_llm_moi(setup):
    _db, calls = setup
    await bien_phap_bao_dam.run(FILES, {})
    await bien_phap_bao_dam.run(FILES, {})
    assert len(calls) == 2


async def test_doi_giay_hoac_qua_30_phut_thi_goi_lai(setup):
    db, calls = setup
    await bien_phap_bao_dam.run(FILES, {})
    await bien_phap_bao_dam.run({"": [{"name": "b.pdf", "type": "application/pdf"}]}, {"purpose": "authorized_person"})
    assert len(calls) == 2
    for doc in db.llm_reuse.docs.values():
        doc["at"] = datetime.now(timezone.utc) - timedelta(minutes=31)
    await bien_phap_bao_dam.run(FILES, {"purpose": "authorized_person"})
    assert len(calls) == 3


async def test_khong_doc_duoc_kho_van_goi_llm(setup, monkeypatch):
    _db, calls = setup

    def broken():
        raise RuntimeError("mongo chưa kết nối")

    monkeypatch.setattr(runner, "get_db", broken)
    result = await bien_phap_bao_dam.run(FILES, {"purpose": "authorized_person"})
    assert len(calls) == 1 and not [e for e in result.get("errors") or [] if e.startswith("agent")]


# --- Chỉ điền theo tờ khai theo xã (TO_KHAI_ONLY_BY_WARD, Xã Tân Mỹ Quảng Trị, 10/12/2026) ---

from app.procedures import registry  # noqa: E402

_TAN_MY = {"tinh": "Tỉnh Quảng Trị", "xa": "Xã Tân Mỹ"}


def test_xa_tan_my_quang_tri_bat_co_chi_theo_to_khai():
    opts = registry.with_account_to_khai_only({"a": 1}, _TAN_MY, "dieu-chinh-huu-tri-xa-hoi")
    assert opts == {"a": 1, "chiTheoToKhai": True}


def test_tan_my_tinh_khac_xa_khac_thu_tuc_ngoai_bang_khong_bat_va_bo_co_client_gui():
    client = {"chiTheoToKhai": True}
    assert registry.with_account_to_khai_only(client, {"tinh": "Tuyên Quang", "xa": "Xã Tân Mỹ"},
                                              "dieu-chinh-huu-tri-xa-hoi") == {}
    assert registry.with_account_to_khai_only(client, {"tinh": "Quảng Trị", "xa": "Xã Tân Mỹ Đông"},
                                              "dieu-chinh-huu-tri-xa-hoi") == {}
    # Thủ tục riêng tỉnh khác (Bắc Ninh, Đà Nẵng) và thủ tục cấp Sở không khai.
    for key in ("ho-tro-chi-phi-hoa-tang-bac-ninh", "ho-tro-chi-phi-van-chuyen-nguoi-tu-vong-den-co-so-hoa-tang",
                "cap-chung-chi-hanh-nghe-duoc"):
        assert registry.with_account_to_khai_only(client, _TAN_MY, key) == {}


def test_bang_chi_theo_to_khai_du_25_thu_tuc_deu_co_pipeline():
    assert len(registry.TO_KHAI_ONLY_BY_WARD) == 25
    for key in registry.TO_KHAI_ONLY_BY_WARD:
        assert registry.get_pipeline(key) is not None, key


async def test_co_chi_theo_to_khai_noi_quy_tac_cuoi_prompt(setup):
    _db, calls = setup
    await bien_phap_bao_dam.run(FILES, {})
    await bien_phap_bao_dam.run(FILES, {"chiTheoToKhai": True})
    assert "CHỈ LẤY THEO TỜ KHAI" not in calls[0][0]["content"]
    system = calls[1][0]["content"]
    assert "CHỈ LẤY THEO TỜ KHAI" in system
    assert system.index("CHỈ LẤY THEO TỜ KHAI") > system.index("QUY TẮC BÓC TÁCH CỦA THỦ TỤC NÀY")
