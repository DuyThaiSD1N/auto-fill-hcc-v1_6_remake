"""Tra cú bấm nộp (click_id) đã ghi cho hồ sơ khác: truy vấn đúng điều kiện, thiếu khoá thì không tra."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.dossiers import repo


@pytest.fixture
def db(monkeypatch):
    fake = MagicMock()
    fake.dossiers.find_one = AsyncMock(return_value={"_id": "c-truoc"})
    monkeypatch.setattr(repo, "get_db", lambda: fake)
    # conftest chặn hàm này cho test flow; ở đây cần hàm thật.
    monkeypatch.setattr(repo, "click_recorded_elsewhere", _REAL)
    return fake


_REAL = repo.click_recorded_elsewhere


async def test_cung_click_id_o_ho_so_khac_thi_bao_da_ghi(db):
    assert await repo.click_recorded_elsewhere("c1", "c-moi") is True
    query = db.dossiers.find_one.call_args.args[0]
    assert query["submit_events.id"] == "c1" and query["_id"] == {"$ne": "c-moi"}
    assert "$gte" in query["submit_clicked_at"]


async def test_thieu_click_id_hoac_loi_mongo_thi_coi_nhu_chua_ghi(db):
    assert await repo.click_recorded_elsewhere("", "c-moi") is False
    assert await repo.click_recorded_elsewhere(None, "c-moi") is False
    db.dossiers.find_one.assert_not_called()
    db.dossiers.find_one = AsyncMock(side_effect=RuntimeError("mongo"))
    assert await repo.click_recorded_elsewhere("c1", "c-moi") is False
