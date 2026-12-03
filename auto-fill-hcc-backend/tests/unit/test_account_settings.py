"""Cài đặt theo tài khoản (GET/PATCH /api/v1/account/settings).

Điểm sống còn: tài khoản CHƯA từng lưu phải nhận giá trị mặc định = hành vi cũ (đổi tên tệp),
và PATCH chỉ ghi khoá đã khai báo — không để client ghi tuỳ ý vào document user.
"""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.account_settings import service
from app.account_settings.router import router
from app.core.deps import require_auth

USER_ID = "64b000000000000000000001"


class _FakeUsers:
    def __init__(self, doc: dict):
        self.doc = doc
        self.calls: list[dict] = []

    async def find_one_and_update(self, flt, update, projection=None, return_document=None):
        self.calls.append(update)
        for path, value in update["$set"].items():
            head, key = path.split(".", 1)
            self.doc.setdefault(head, {})[key] = value
        return self.doc


@pytest.fixture()
def make_client(monkeypatch):
    def _make(user: dict):
        users = _FakeUsers(dict(user))

        class _Db:
            pass

        db = _Db()
        db.users = users
        monkeypatch.setattr(service, "get_db", lambda: db)
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[require_auth] = lambda: {"id": USER_ID, **user}
        return TestClient(app), users

    return _make


def test_tai_khoan_chua_luu_nhan_mac_dinh_doi_ten(make_client):
    c, _ = make_client({"username": "a"})
    assert c.get("/api/v1/account/settings").json() == {"renameAttachmentFiles": True, "submitterFromDeclaration": False, "reuseWalletDocuments": False,
                                                        "fontScale": 1.0, "ttsVoiceVi": "",
                                                        "ttsVoiceHmong": "", "ttsTempo": None,
                                                        "citizenSurveyMau01": True, "citizenSurveyMau01Available": False,
                                                        "dvcRatingAssist": False, "dvcRatingAssistAvailable": False}


def test_gia_tri_da_luu_duoc_tra_ve(make_client):
    c, _ = make_client({"username": "a", "account_settings": {"renameAttachmentFiles": False}})
    assert c.get("/api/v1/account/settings").json() == {"renameAttachmentFiles": False, "submitterFromDeclaration": False, "reuseWalletDocuments": False,
                                                        "fontScale": 1.0, "ttsVoiceVi": "",
                                                        "ttsVoiceHmong": "", "ttsTempo": None,
                                                        "citizenSurveyMau01": True, "citizenSurveyMau01Available": False,
                                                        "dvcRatingAssist": False, "dvcRatingAssistAvailable": False}


def test_patch_ghi_dung_khoa_va_tra_ve_ban_day_du(make_client):
    c, users = make_client({"username": "a"})
    r = c.patch("/api/v1/account/settings", json={"renameAttachmentFiles": False})
    assert r.status_code == 200 and r.json() == {"renameAttachmentFiles": False, "submitterFromDeclaration": False, "reuseWalletDocuments": False,
                                                        "fontScale": 1.0, "ttsVoiceVi": "",
                                                        "ttsVoiceHmong": "", "ttsTempo": None,
                                                        "citizenSurveyMau01": True, "citizenSurveyMau01Available": False,
                                                        "dvcRatingAssist": False, "dvcRatingAssistAvailable": False}
    assert users.calls == [{"$set": {"account_settings.renameAttachmentFiles": False}}]


def test_patch_khoa_la_bi_bo_qua(make_client):
    c, users = make_client({"username": "a"})
    r = c.patch("/api/v1/account/settings", json={"role": "admin", "xyz": 1})
    assert r.status_code == 200 and r.json() == {"renameAttachmentFiles": True, "submitterFromDeclaration": False, "reuseWalletDocuments": False,
                                                        "fontScale": 1.0, "ttsVoiceVi": "",
                                                        "ttsVoiceHmong": "", "ttsTempo": None,
                                                        "citizenSurveyMau01": True, "citizenSurveyMau01Available": False,
                                                        "dvcRatingAssist": False, "dvcRatingAssistAvailable": False}
    assert users.calls == [], "không có khoá hợp lệ thì không ghi DB"


def test_patch_sai_kieu_bi_tu_choi(make_client):
    c, users = make_client({"username": "a"})
    r = c.patch("/api/v1/account/settings", json={"renameAttachmentFiles": "khong"})
    assert r.status_code == 422 and users.calls == []


def test_lay_nguoi_nop_theo_to_khai_mac_dinh_tat_va_luu_duoc(make_client):
    c, users = make_client({"username": "a"})
    assert c.get("/api/v1/account/settings").json()["submitterFromDeclaration"] is False
    r = c.patch("/api/v1/account/settings", json={"submitterFromDeclaration": True})
    assert r.status_code == 200 and r.json()["submitterFromDeclaration"] is True
    assert users.calls == [{"$set": {"account_settings.submitterFromDeclaration": True}}]


def test_dung_lai_giay_to_vi_ca_nhan_mac_dinh_tat_va_bat_duoc(make_client):
    c, users = make_client({"username": "a"})
    assert c.get("/api/v1/account/settings").json()["reuseWalletDocuments"] is False
    r = c.patch("/api/v1/account/settings", json={"reuseWalletDocuments": True})
    assert r.status_code == 200 and r.json()["reuseWalletDocuments"] is True
    assert users.calls == [{"$set": {"account_settings.reuseWalletDocuments": True}}]


def test_co_chu_mac_dinh_100_phan_tram_va_luu_duoc(make_client):
    c, users = make_client({"username": "a"})
    assert c.get("/api/v1/account/settings").json()["fontScale"] == 1.0
    r = c.patch("/api/v1/account/settings", json={"fontScale": 1.15})
    assert r.status_code == 200 and r.json()["fontScale"] == 1.15
    assert users.calls == [{"$set": {"account_settings.fontScale": 1.15}}]


@pytest.mark.parametrize("value", [0.5, 0.85, 1.35, 3, "to"])
def test_co_chu_ngoai_khoang_90_130_bi_tu_choi(make_client, value):
    """Ngoài khoảng này khung Trợ lý 400px vỡ bố cục (quá to) hoặc chữ phụ dưới 10px (quá nhỏ)."""
    c, users = make_client({"username": "a"})
    r = c.patch("/api/v1/account/settings", json={"fontScale": value})
    assert r.status_code == 422 and users.calls == []


def test_giong_va_toc_do_doc_mac_dinh_rong_va_luu_duoc(make_client):
    c, users = make_client({"username": "a"})
    got = c.get("/api/v1/account/settings").json()
    assert got["ttsVoiceVi"] == "" and got["ttsVoiceHmong"] == "" and got["ttsTempo"] is None
    r = c.patch("/api/v1/account/settings", json={"ttsVoiceVi": "thanhtruc-south", "ttsTempo": 1.1})
    assert r.status_code == 200 and r.json()["ttsVoiceVi"] == "thanhtruc-south" and r.json()["ttsTempo"] == 1.1


@pytest.mark.parametrize("body", [{"ttsVoiceVi": "x y"}, {"ttsVoiceVi": "a\"b"}, {"ttsTempo": 3}])
def test_giong_toc_do_sai_bi_tu_choi(make_client, body):
    c, users = make_client({"username": "a"})
    assert c.patch("/api/v1/account/settings", json=body).status_code == 422 and users.calls == []


def test_phieu_mau01_chi_tai_khoan_ninh_binh_thay_cong_tac_va_tat_duoc(make_client):
    c, users = make_client({"username": "nb", "tinh": "Ninh Bình"})
    got = c.get("/api/v1/account/settings").json()
    assert got["citizenSurveyMau01"] is True and got["citizenSurveyMau01Available"] is True
    r = c.patch("/api/v1/account/settings", json={"citizenSurveyMau01": False})
    assert r.status_code == 200 and r.json()["citizenSurveyMau01"] is False
    # Sau PATCH vẫn biết là tài khoản Ninh Bình (công tắc không biến mất khỏi Cài đặt).
    assert r.json()["citizenSurveyMau01Available"] is True
    assert users.calls == [{"$set": {"account_settings.citizenSurveyMau01": False}}]


def test_co_available_chi_doc_khong_ghi_duoc(make_client):
    c, users = make_client({"username": "qt", "tinh": "Quảng Trị"})
    r = c.patch("/api/v1/account/settings", json={"citizenSurveyMau01Available": True})
    assert r.status_code == 200 and r.json()["citizenSurveyMau01Available"] is False
    assert users.calls == []


def test_danh_gia_tren_cong_dvc_chi_bac_ninh_mac_dinh_theo_don_vi(make_client):
    c, users = make_client({"username": "a", "tinh": "Tỉnh Bắc Ninh", "xa": "Phường Việt Yên"})
    body = c.get("/api/v1/account/settings").json()
    assert body["dvcRatingAssistAvailable"] is True and body["dvcRatingAssist"] is False  # Việt Yên mặc định tắt
    r = c.patch("/api/v1/account/settings", json={"dvcRatingAssist": True})
    assert r.status_code == 200 and r.json()["dvcRatingAssist"] is True
    assert users.calls == [{"$set": {"account_settings.dvcRatingAssist": True}}]
    c, _ = make_client({"username": "b", "tinh": "Tỉnh Bắc Ninh", "xa": "Phường Bắc Giang"})
    assert c.get("/api/v1/account/settings").json()["dvcRatingAssist"] is True
