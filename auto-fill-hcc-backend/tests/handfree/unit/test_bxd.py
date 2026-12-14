"""Cổng Bộ Xây dựng (dvc.moc.gov.vn) — dẫn đủ 4 bước (chat/bxd, cờ supportsBxdFlow), thủ tục đầu: GPXD cấp mới.

Mỗi bước có câu hướng dẫn + nút đi tiếp + lệnh nói "bước tiếp theo"; công dân tự bấm trên trang thì page_status mang
wizardStep đưa trợ lý sang câu của bước mới. Extension cũ (không cờ) giữ nguyên luồng cũ."""
from unittest.mock import AsyncMock

import pytest

from app.channels.handfree.chat import bxd, field_review, flow, pipeline_runner, store, tracing
from app.channels.handfree.chat import script_vi as vi
from app.channels.handfree.chat.intents import Intent

KEY = "cap-giay-phep-xay-dung-moi-nha-o-rieng-le"
CAPS = {"supportsFieldReview": True, "supportsFlowV2": True, "supportsBxdFlow": True}
MISSING = {"filled": 30, "optional": 3, "required": 2}
FULL = {"filled": 35, "optional": 0, "required": 0}
RECEIVING = [{"name": "receivingKind", "value": "Nhận trực tiếp",
              "options": ["Nhận trực tiếp", "Nhận qua dịch vụ bưu chính"]}]


@pytest.fixture(autouse=True)
def _no_io(monkeypatch):
    monkeypatch.setattr(pipeline_runner, "spawn", lambda coro: None)
    monkeypatch.setattr(pipeline_runner, "run_attach", lambda *a, **k: ("run_attach", a))
    monkeypatch.setattr(tracing, "set_report", AsyncMock())
    monkeypatch.setattr(flow.conv_store, "save", AsyncMock())


def _conv(state, caps=CAPS, **extra):
    conv = store.new_conversation()
    conv.update({"procedure_key": KEY, "state": state, "client_capabilities": dict(caps),
                 "auth_user": {"id": "u1"}, "upload_session_id": "s1", "auto_attach_after_fill": True,
                 "fields": [{"name": "data[fullname]", "comp": "dom-input", "value": "A"}]})
    conv.update(extra)
    return conv


async def _turn(conv, kind, value, payload=None):
    return await flow.handle_turn(conv, Intent(kind, value, payload or {}))


async def _page(conv, step, **ctx):
    return await _turn(conv, "event", "page_status", {"wizardStep": step, **ctx})


def _sends(reply):
    return [c["send"] for c in reply.chips]


def _trails(reply):
    return [a["md"] for a in reply.actions if a.get("type") == "trail_message"]


def _steps(reply):
    return [a for a in reply.actions if a.get("type") == "pipeline_steps"]


def _proc():
    return flow.get_procedure(KEY)


def test_chi_bat_khi_extension_khai_co_va_khong_phai_tieng_mong():
    assert bxd.enabled(_conv("filling"), _proc())
    assert not bxd.enabled(_conv("filling", caps={"supportsFieldReview": True}), _proc())
    assert not bxd.enabled(_conv("filling", lang="hmong"), _proc())
    # Bản chỉ có bộ đọc eForm / SurveyJS không đọc được tờ khai Form.io → không bật vòng bổ sung ô.
    assert not field_review.active(_conv("filling", caps={"supportsFieldReview": True}), _proc())
    assert field_review.active(_conv("filling"), _proc())


def test_cau_hinh_bo_sung_o_doc_dau_bat_buoc_cua_form_io():
    from app.channels.handfree.chat.field_review import registry

    cfg = registry.get(KEY)
    assert cfg["required"] == () and cfg["noAsk"] == ("tenHoSo",)


@pytest.mark.parametrize("key, no_ask", [
    ("dieu-chinh-giay-phep-xay-dung", ("tenHoSo",)), ("sua-chua-cai-tao-gpxd-nha-o-rieng-le", ("tenHoSo",)),
    ("cung-cap-thong-tin-quy-hoach", ("tenHoSo", "AuthorityApplicantPhoneNumber")),
    ("cap-moi-chung-chi-hanh-nghe-moi-gioi-bat-dong-san", ("tenHoSo",)),
    ("cap-phep-long-duong-via-he", ("tenHoSo", "AuthorityApplicantPhoneNumber")),
    ("cho-thue-thue-mua-nha-o-xa-hoi", ("tenHoSo", "AuthorityApplicantPhoneNumber")),
    ("dang-ky-nha-o-xa-hoi-tuyen-quang", ("tenHoSo", "AuthorityApplicantPhoneNumber")),
    ("cap-giay-phep-chat-ha-cay-xanh", ("tenHoSo", "AuthorityApplicantPhoneNumber")),
    ("chap-thuan-dau-noi-tam", ("tenHoSo", "AuthorityApplicantPhoneNumber")),
    ("cap-giay-phep-thi-cong-cong-trinh-tren-duong-bo-dang-khai-thac", ("tenHoSo", "AuthorityApplicantPhoneNumber")),
    ("dang-ky-lai-phuong-tien-chuyen-quyen-so-huu-khong-doi-co-quan", ("tenHoSo", "AuthorityApplicantPhoneNumber")),
    ("xoa-dang-ky-phuong-tien-thuy", ("tenHoSo", "AuthorityApplicantPhoneNumber", "nguoiDaiDien", "dongSoHuu")),
    ("dang-ky-phuong-tien-lan-dau-chua-khai-thac", ("tenHoSo", "AuthorityApplicantPhoneNumber", "note",
                                                    "noidungyeucaugiaiquyet", "ownerFullname", "kinhgui1",
                                                    "noiDungXacNhan", "sign")),
    # Cổng Bộ Y tế cùng nền iGate (stepper 4 bước, tờ khai Form.io) → cùng luồng.
    ("cap-giay-chung-nhan-co-so-du-dieu-kien-an-toan-thuc-pham", ("ghiChu",)),
    ("dieu-chinh-huu-tri-xa-hoi", ("ghiChu",)),
    ("thuc-hien-tro-cap-xa-hoi-nhan-cham-soc-nuoi-duong-hang-thang", ("ghiChu",)),
    ("tiep-nhan-doi-tuong-can-bao-ve-khan-cap-vao-co-so-tro-giup-xa-hoi", ("ghiChu",)),
    ("tiep-nhan-doi-tuong-bao-tro-xa-hoi-co-hoan-canh-dac-biet-kho-khan-vao-co-so-tro-giup-xa-hoi", ("ghiChu",)),
    ("ho-tro-mai-tang-huu-tri-xa-hoi", ("ghiChu",)), ("ho-tro-mai-tang-1116910", ("ghiChu",)),
    # Cổng Bộ Nội vụ (bước 3 tên "Thông tin bổ sung").
    ("di-chuyen-ho-so-nguoi-huong-tro-cap", ("ghiChu",)), ("tro-cap-tho-cung-liet-si", ("ghiChu",)),
    ("uu-dai-ncc-tu-tran", ("ghiChu",)),
    ("cap-lai-to-quoc-ghi-cong", ("ghiChu",)), ("cap-bo-sung-cap-lai-giay-chung-nhan-nguoi-co-cong", ("ghiChu",)),
    ("bo-sung-than-nhan-liet-si", ("ghiChu",)), ("tham-vieng-mo-liet-si", ("ghiChu",)),
    ("giai-quyet-che-do-khang-chien", ("ghiChu",)), ("sua-doi-thong-tin-ho-so-nguoi-co-cong", ("ghiChu",)),
    ("cong-nhan-che-do-khang-chien-nhiem-chat-doc-hoa-hoc", ("ghiChu",)),
    ("giai-quyet-che-do-mai-tang-cuu-chien-binh-2002307", ("ghiChu",)),
    ("giai-quyet-che-do-mai-tang-thanh-nien-xung-phong-thoi-ky-chong-phap", ("ghiChu",)),
    ("cap-giay-xac-nhan-than-nhan-nguoi-co-cong", ("ghiChu",)),
    ("giai-quyet-che-do-tro-cap-uu-dai-than-nhan-liet-si", ("ghiChu",)),
    ("giai-quyet-che-do-ho-tro-theo-hoc-dai-hoc", ("ghiChu",)),
    ("mai-tang-dan-cong-hoa-tuyen", ("ghiChu",)), ("dang-ky-noi-quy-lao-dong", ("ghiChu",)),
    # Cổng Bộ Y tế nộp tại Sở, có hộp thoại "Chọn trường hợp giải quyết" như GPXD.
    ("cap-lai-dieu-chinh-gcn-du-dieu-kien-kinh-doanh-duoc-so-y-te", ("ghiChu",)), ("dang-ky-hanh-nghe", ("ghiChu",)),
    ("cap-moi-giay-phep-hanh-nghe-chuyen-tiep", ("ghiChu",)), ("dieu-chinh-giay-phep-hanh-nghe-chuyen-tiep", ("ghiChu",)),
    ("cap-lai-giay-phep-hanh-nghe-truoc-2024", ("ghiChu",)),
    ("cap-moi-giay-phep-hoat-dong-kham-benh-chua-benh", ("ghiChu",)), ("dieu-chinh-giay-phep-hoat-dong-kcb", ("ghiChu",)),
    ("cap-chung-chi-hanh-nghe-duoc", ("ghiChu",)), ("cong-bo-co-so-du-dieu-kien-tiem-chung", ("ghiChu",)),
    ("cap-lai-chung-chi-hanh-nghe-duoc", ("ghiChu",)),
    ("cap-gcn-du-dieu-kien-kinh-doanh-duoc-so-y-te", ("ghiChu",)),
    ("tham-dinh-danh-gia-thuc-hanh-tot-co-so-phan-phoi-thuoc", ("ghiChu",)),
    # Cổng Bộ GD&ĐT (dvc.moet.gov.vn), cùng nền iGate.
    ("cap-ban-sao-van-bang-so-goc", ("tenHoSo",)), ("mien-giam-hoc-phi-gdnn-dai-hoc-tu-thuc", ("tenHoSo",)),
    # Cổng Bộ Xây dựng, nộp tại Sở Xây dựng / UBND xã.
    ("gia-han-giay-phep-xay-dung", ("tenHoSo", "AuthorityApplicantPhoneNumber")),
    ("tham-dinh-bcnckt", ("tenHoSo", "AuthorityApplicantPhoneNumber")),
    ("cap-bo-sung-xe-tap-lai-cap-lai-giay-phep-xe-tap-lai", ("tenHoSo", "AuthorityApplicantPhoneNumber")),
    ("cap-cap-lai-phu-hieu-xe-kinh-doanh-van-tai", ("tenHoSo", "AuthorityApplicantPhoneNumber")),
    ("cap-moi-chung-chi-hanh-nghe-xay-dung", ("tenHoSo", "AuthorityApplicantPhoneNumber", "note",
                                               "noidungyeucaugiaiquyet", "ownerFullname", "kinhGui",
                                               "soThongBao", "ngayCapThongBao", "noiCapThongBao")),
    ("gia-han-luu-hanh-phuong-tien-lao", ("tenHoSo", "AuthorityApplicantPhoneNumber")),
    # Bảng phương tiện chọn từ hồ sơ xe của tài khoản: không hỏi từng cột.
    ("cap-giay-phep-lien-van-viet-lao", ("tenHoSo", "AuthorityApplicantPhoneNumber", "LoaiPhuongTien", "BienSoXe",
                                         "MauSon", "NienHanSuDung", "HinhThucHoatDong", "CuaKhau", "NhanHieu",
                                         "NamSanXuat", "SoChoNgoi", "SoKhung", "NgayCap", "NgayHetHan", "SoMay")),
    # Bản ba nước: thêm khối tuyến cố định / loại hình (chỉ xe chở khách tuyến cố định), không hỏi.
    ("cap-giay-phep-lien-van-viet-lao-campuchia", (
        "tenHoSo", "AuthorityApplicantPhoneNumber",
        "LoaiHinhKinhDoanhQuocTe1", "T_TuyenVanTaiQuocTe", "tuyendi", "diemden", "benxedi", "tinhdi", "benxeden", "tinhden",
        "culy", "hanhtrinh", "thongbao", "congvan", "ngaycongvan",
        "LoaiPhuongTien", "BienSoXe", "MauSon", "NienHanSuDung", "HinhThucHoatDong", "CuaKhau", "NhanHieu",
        "NamSanXuat", "SoChoNgoi", "SoKhung", "NgayCap", "NgayHetHan", "SoMay")),
])
def test_thu_tuc_bxd_khac_cung_luong_4_buoc_va_cung_cau_hinh_bo_sung_o(key, no_ask):
    from app.channels.handfree.chat.field_review import registry

    proc = flow.get_procedure(key)
    assert proc["bxdFlow"] == _proc()["bxdFlow"]
    conv = _conv("filling", procedure_key=key)
    assert bxd.enabled(conv, proc) and field_review.active(conv, proc)
    assert not bxd.enabled(_conv("filling", caps={"supportsFieldReview": True}, procedure_key=key), proc)
    assert registry.get(key)["required"] == () and registry.get(key)["noAsk"] == no_ask


@pytest.mark.parametrize("key", [
    "ho-tro-co-so-san-xuat-thiet-hai-dich-benh-dong-vat",
    "hoa-giai-tranh-chap-dat-dai",
    "cap-lai-chung-chi-hanh-nghe-thu-y",
    "cap-gcn-attp-nong-lam-thuy-san",
    "gia-han-chung-chi-hanh-nghe-thu-y",
    "cap-giay-phep-khai-thac-thuy-san",
])
def test_cong_nnmt_can_them_co_rieng_ban_cu_giu_luong_cu(key):
    """Cổng NN&MT (dichvucongnnmt.mae.gov.vn): bản extension cũ đã khai supportsBxdFlow nhưng content/bxd/*.js chưa
    chạy trên host này → thiếu supportsBxdFlowMae thì không bật luồng 4 bước, không bật bổ sung ô."""
    from app.channels.handfree.chat import tu_phap_v2
    from app.channels.handfree.chat.field_review import registry

    proc = flow.get_procedure(key)
    assert proc["bxdFlow"]["resultGroups"] == _proc()["bxdFlow"]["resultGroups"]
    old = _conv("filling", procedure_key=key)
    assert not bxd.enabled(old, proc) and not field_review.active(old, proc) and not tu_phap_v2.enabled(old, proc)
    new = _conv("filling", caps={**old["client_capabilities"], "supportsBxdFlowMae": True}, procedure_key=key)
    assert bxd.enabled(new, proc) and field_review.active(new, proc) and tu_phap_v2.enabled(new, proc)
    assert registry.get(key)["required"] == () and registry.get(key)["noAsk"] == ("ghiChu",)


@pytest.mark.parametrize("key", [
    "thong-bao-phat-trien-nguon-dien-mat-troi-mai-nha",
    "thong-bao-sua-doi-bo-sung-noi-dung-chuong-trinh-khuyen-mai",
    "dang-ky-khuyen-mai-may-rui-mot-tinh",
])
def test_cong_bo_cong_thuong_can_co_rieng_ban_cu_giu_luong_cu(key):
    """Cổng Bộ Công Thương (dichvucong-tthc.moit.gov.vn): bản extension cũ chưa chạy content/bxd/*.js trên host này →
    thiếu supportsBxdFlowMoit thì không bật luồng 4 bước, không bật bổ sung ô."""
    from app.channels.handfree.chat import tu_phap_v2
    from app.channels.handfree.chat.field_review import registry

    proc = flow.get_procedure(key)
    assert proc["bxdFlow"]["resultGroups"] == _proc()["bxdFlow"]["resultGroups"]
    old = _conv("filling", caps={**CAPS, "supportsBxdFlowMae": True}, procedure_key=key)
    assert not bxd.enabled(old, proc) and not field_review.active(old, proc) and not tu_phap_v2.enabled(old, proc)
    new = _conv("filling", caps={**old["client_capabilities"], "supportsBxdFlowMoit": True}, procedure_key=key)
    assert bxd.enabled(new, proc) and field_review.active(new, proc) and tu_phap_v2.enabled(new, proc)
    assert registry.get(key)["required"] == ()
    assert registry.get(key)["noAsk"] == ("noidungyeucaugiaiquyet", "taxCode", "ownertaxCode")


@pytest.mark.parametrize("key", [
    "thong-bao-phat-trien-nguon-dien-mat-troi-mai-nha",
    "thong-bao-sua-doi-bo-sung-noi-dung-chuong-trinh-khuyen-mai",
    "dang-ky-khuyen-mai-may-rui-mot-tinh",
    "cap-lai-giay-chung-nhan-du-dieu-kien-an-toan-thuc-pham",
    "cap-gcn-attp-cong-thuong",
])
def test_cong_bo_cong_thuong_hieu_dung_buoc_iGate(key):
    """Extension mới báo wizardStep trên host Bộ Công Thương: bước 1 là kê khai, bước 2 là đính kèm (không theo mặc
    định tư pháp 1 chủ hồ sơ / 2 kê khai / 3 đính kèm). Bản cũ không báo bước → vẫn dựa formKind / bảng đính kèm."""
    proc = flow.get_procedure(key)
    assert flow._resolve_page_docs_target(proc, {"wizardStep": 1}) == "declaration"
    assert flow._resolve_page_docs_target(proc, {"wizardStep": 2}) == "attachment"
    assert flow._resolve_page_docs_target(proc, {"formKind": "standard"}) == "declaration"
    assert flow._resolve_page_docs_target(proc, {"attachmentTarget": True}) == "attachment"


_TUYEN_QUANG = [
    "dang-ky-dat-dai-lan-dau-tuyen-quang",
    "dinh-chinh-gcn-cap-lan-dau-sai-sot-tuyen-quang",
    "giao-thue-chuyen-muc-dich-dat-giao-rung-gia-han-tuyen-quang",
]


@pytest.mark.parametrize("key", _TUYEN_QUANG)
def test_cong_tuyen_quang_can_co_rieng_ban_cu_giu_luong_cu(key):
    """Cổng tỉnh Tuyên Quang (dichvucong.tuyenquang.gov.vn, nền iGate): bản extension cũ chưa đọc bước stepper / chưa
    chạy content/bxd/*.js trên host này → thiếu supportsBxdFlowTuyenQuang thì không bật luồng 4 bước, không bổ sung ô."""
    from app.channels.handfree.chat import tu_phap_v2
    from app.channels.handfree.chat.field_review import registry

    proc = flow.get_procedure(key)
    assert proc["bxdFlow"]["resultGroups"] == _proc()["bxdFlow"]["resultGroups"]
    old = _conv("filling", caps={**CAPS, "supportsBxdFlowMae": True, "supportsBxdFlowMoit": True}, procedure_key=key)
    assert not bxd.enabled(old, proc) and not field_review.active(old, proc) and not tu_phap_v2.enabled(old, proc)
    new = _conv("filling", caps={**old["client_capabilities"], "supportsBxdFlowTuyenQuang": True}, procedure_key=key)
    assert bxd.enabled(new, proc) and field_review.active(new, proc) and tu_phap_v2.enabled(new, proc)
    config = registry.get(key)
    assert config["required"] == ()
    # Ô ghi chú, tên hồ sơ, tổ chức và khối người ủy quyền không hỏi công dân; ô cá nhân vẫn hỏi.
    assert {"tenHoSo", "fullname1", "agency1", "Hovaten"} <= set(config["noAsk"])
    assert not {"fullname", "identityNumber", "birthday", "phoneNumber", "ownerFullname"} & set(config["noAsk"])
    # Bước 1 là kê khai, bước 2 là đính kèm (stepper iGate), không theo mặc định tư pháp.
    assert flow._resolve_page_docs_target(proc, {"wizardStep": 1}) == "declaration"
    assert flow._resolve_page_docs_target(proc, {"wizardStep": 2}) == "attachment"


@pytest.mark.parametrize("key", [
    "dang-ky-dat-dai-lan-dau-khanh-hoa",
    "giao-thue-chuyen-muc-dich-dat-khanh-hoa",
    "cap-doi-gcn-khanh-hoa",
    "dang-ky-bien-dong-chuyen-nhuong-thua-ke-tang-cho-khanh-hoa",
    "dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-khanh-hoa",
    "xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-khanh-hoa",
    "dinh-chinh-gcn-da-cap-khanh-hoa",
    "tinh-tien-su-dung-dat-nd-50-2026-khanh-hoa",
    "dinh-chinh-gcn-cap-lan-dau-sai-sot-khanh-hoa",
    "xac-nhan-dieu-kien-dien-tich-nha-o-dang-ky-thuong-tru-khanh-hoa",
])
def test_cong_khanh_hoa_can_co_rieng_ban_cu_giu_luong_cu(key):
    """Cổng tỉnh Khánh Hòa (dichvucong.khanhhoa.gov.vn, nền iGate): bản extension cũ chưa đọc trang chọn trường hợp /
    chưa chạy content/bxd/*.js trên host này → thiếu supportsBxdFlowKhanhHoa thì không bật luồng 4 bước, không bổ sung ô."""
    from app.channels.handfree.chat import tu_phap_v2
    from app.channels.handfree.chat.field_review import registry

    proc = flow.get_procedure(key)
    assert proc["bxdFlow"]["resultGroups"] == _proc()["bxdFlow"]["resultGroups"]
    old = _conv("filling", caps={**CAPS, "supportsBxdFlowTuyenQuang": True}, procedure_key=key)
    assert not bxd.enabled(old, proc) and not field_review.active(old, proc) and not tu_phap_v2.enabled(old, proc)
    new = _conv("filling", caps={**old["client_capabilities"], "supportsBxdFlowKhanhHoa": True}, procedure_key=key)
    assert bxd.enabled(new, proc) and field_review.active(new, proc) and tu_phap_v2.enabled(new, proc)
    config = registry.get(key)
    assert config["required"] == () and "noidungyeucaugiaiquyet" in config["noAsk"]
    assert not {"fullname", "identityNumber", "birthday", "phoneNumber", "ownerFullname"} & set(config["noAsk"])
    assert flow._resolve_page_docs_target(proc, {"wizardStep": 1}) == "declaration"
    assert flow._resolve_page_docs_target(proc, {"wizardStep": 2}) == "attachment"


def test_tinh_tien_su_dung_dat_khanh_hoa_hoi_phuong_xa_nguoi_nop():
    """1.115148 Khánh Hòa: form KHÔNG phải template ba khối — data[district] là ô "Phường/xã" bắt buộc → vẫn hỏi."""
    from app.channels.handfree.chat.field_review import registry

    config = registry.get("tinh-tien-su-dung-dat-nd-50-2026-khanh-hoa")
    assert "district" not in config["noAsk"] and "village" in config["noAsk"]


_KH_CAPS = {**CAPS, "supportsBxdFlowKhanhHoa": True}


@pytest.mark.parametrize("key", ["dang-ky-dat-dai-lan-dau-lam-dong", "dang-ky-dien-tich-tang-them-lam-dong",
                                 "giao-thue-dat-giao-rung-gia-han-su-dung-dat",
                                 "tinh-tien-su-dung-dat-nd-50-2026-lam-dong"])
def test_cong_lam_dong_can_co_rieng_ban_cu_giu_luong_cu(key):
    """Cổng tỉnh Lâm Đồng (dichvucong.lamdong.gov.vn, nền iGate): bản extension cũ chưa chạy content/bxd/*.js trên host
    này → thiếu supportsBxdFlowLamDong thì không bật luồng 4 bước, không bổ sung ô (cờ Khánh Hòa không mở được)."""
    from app.channels.handfree.chat import tu_phap_v2
    from app.channels.handfree.chat.field_review import registry

    proc = flow.get_procedure(key)
    assert proc["bxdFlow"]["resultGroups"] == _proc()["bxdFlow"]["resultGroups"]
    old = _conv("filling", caps=_KH_CAPS, procedure_key=key)
    assert not bxd.enabled(old, proc) and not field_review.active(old, proc) and not tu_phap_v2.enabled(old, proc)
    new = _conv("filling", caps={**_KH_CAPS, "supportsBxdFlowLamDong": True}, procedure_key=key)
    assert bxd.enabled(new, proc) and field_review.active(new, proc) and tu_phap_v2.enabled(new, proc)
    config = registry.get(key)
    assert config["required"] == () and {"ghiChu", "organization"} <= set(config["noAsk"])
    # data[district]/[district1] trên form Lâm Đồng là ô Phường/Xã → vẫn hỏi khi trống.
    assert not {"district", "district1"} & set(config["noAsk"])
    assert not {"fullname", "identityNumber", "birthday", "phoneNumber", "ownerFullname"} & set(config["noAsk"])
    assert flow._resolve_page_docs_target(proc, {"wizardStep": 1}) == "declaration"
    assert flow._resolve_page_docs_target(proc, {"wizardStep": 2}) == "attachment"


_LD_CAPS = {**_KH_CAPS, "supportsBxdFlowLamDong": True}


@pytest.mark.parametrize("key", ["dang-ky-dat-dai-lan-dau-ninh-binh", "giao-thue-chuyen-muc-dich-dat-ninh-binh",
                                 "cap-doi-gcn-ninh-binh", "dang-ky-bien-dong-dat-dai-ninh-binh",
                                 "dinh-chinh-da-cap-ninh-binh", "dinh-chinh-gcn-da-cap-ninh-binh",
                                 "tach-thua-hop-thua-dat-ninh-binh"])
def test_cong_ninh_binh_can_co_rieng_ban_cu_giu_luong_cu(key):
    """Cổng tỉnh Ninh Bình (dichvucong.ninhbinh.gov.vn, nền iGate): bản extension cũ chưa chạy content/bxd/*.js trên host
    này → thiếu supportsBxdFlowNinhBinh thì không bật luồng 4 bước, không bổ sung ô (cờ Khánh Hòa / Lâm Đồng không mở)."""
    from app.channels.handfree.chat import tu_phap_v2
    from app.channels.handfree.chat.field_review import registry

    proc = flow.get_procedure(key)
    assert proc["bxdFlow"]["resultGroups"] == _proc()["bxdFlow"]["resultGroups"]
    old = _conv("filling", caps=_LD_CAPS, procedure_key=key)
    assert not bxd.enabled(old, proc) and not field_review.active(old, proc) and not tu_phap_v2.enabled(old, proc)
    new = _conv("filling", caps={**_LD_CAPS, "supportsBxdFlowNinhBinh": True}, procedure_key=key)
    assert bxd.enabled(new, proc) and field_review.active(new, proc) and tu_phap_v2.enabled(new, proc)
    config = registry.get(key)
    assert config["required"] == () and "organization" in config["noAsk"]
    if key == "tach-thua-hop-thua-dat-ninh-binh":
        # Form tách/hợp thửa (quy trình "Phi địa giới") không có ô Nội dung yêu cầu / Ghi chú; khối tổ chức, tư cách người
        # nộp, Tỉnh/TP thửa đất (cổng khoá) không hỏi; Phường/Xã người nộp (village) và thửa đất (village2) vẫn hỏi.
        assert {"taxCode", "address1", "TuCachNguoiNopHoSo", "province2"} <= set(config["noAsk"])
        assert not {"village", "village2", "SoThuaDat", "SoToBanDo"} & set(config["noAsk"])
    else:
        assert {"noidungyeucaugiaiquyet", "note"} <= set(config["noAsk"])
    # data[district] trên form Ninh Bình là ô Phường/Xã người nộp → vẫn hỏi khi trống.
    assert "district" not in config["noAsk"]
    assert not {"fullname", "identityNumber", "birthday", "phoneNumber", "ownerFullname"} & set(config["noAsk"])
    assert flow._resolve_page_docs_target(proc, {"wizardStep": 1}) == "declaration"
    assert flow._resolve_page_docs_target(proc, {"wizardStep": 2}) == "attachment"


@pytest.mark.parametrize("key", [
    "dang-ky-dat-dai-lan-dau-khanh-hoa",
    "giao-thue-chuyen-muc-dich-dat-khanh-hoa",
    "cap-doi-gcn-khanh-hoa",
    "dang-ky-bien-dong-chuyen-nhuong-thua-ke-tang-cho-khanh-hoa",
])
async def test_cong_khanh_hoa_dan_du_4_buoc_bo_sung_o_sang_thanh_phan_nhan_ket_qua_nop(key):
    """4 thủ tục Khánh Hòa đầu (09/11/2026) từng khai wizard thường: điền xong không có vòng bổ sung ô, không nút "Sang
    Thành phần hồ sơ", đính xong không nút sang "Hình thức nhận kết quả", bước nhận kết quả không đọc lựa chọn, không nút
    "Nộp hồ sơ". Nay cùng luồng 4 bước với Tuyên Quang."""
    filled = _conv("filling", caps=_KH_CAPS, procedure_key=key, flow2_card="fill")
    missing = await _turn(filled, "action", "fill_report", {"filled": 20, "notFound": [], "review": MISSING})
    assert _sends(missing)[:2] == ["__action:field_review_start", "__action:bxd_next"]
    full = await _turn(_conv("filling", caps=_KH_CAPS, procedure_key=key, flow2_card="fill"), "action", "fill_report",
                       {"filled": 25, "notFound": [], "review": FULL})
    assert full.chips[0] == {"label": vi.BXD_ATTACH_CHIP, "send": "__action:bxd_next", "solid": True, "cta": True}

    attaching = _conv("attaching", caps=_KH_CAPS, procedure_key=key, docs_target="attachment", bxd={"at": 2},
                      flow2_card="attach", attach_plan=[{"fileName": "don.pdf", "componentIndex": 1}],
                      attach_action_in_progress=True)
    attached = await _turn(attaching, "action", "attach_report", {"attached": 1, "skipped": 0, "errors": []})
    assert attached.chips[-1] == {"label": vi.BXD_RESULT_CHIP, "send": "__action:bxd_next", "solid": True, "cta": True}
    assert (await _turn(attaching, "action", "bxd_next")).actions == [{"type": "bxd_next", "expect": 3}]

    done = _conv("done", caps=_KH_CAPS, procedure_key=key, bxd={"at": 2})
    scan = next(a for a in (await _page(done, 3)).actions if a["type"] == "bxd_result_scan")
    assert scan["groups"] == [{"name": "receivingKind", "label": "Hình thức nhận kết quả"}]
    report = await _turn(done, "action", "bxd_result_report", {"groups": RECEIVING})
    assert report.cards and _sends(report) == [bxd.SUBMIT_SEND]
    assert (await _turn(done, "action", "bxd_submit")).actions == [{"type": "bxd_submit"}]


def test_co_cong_tinh_igate_qua_duoc_whitelist_cua_router():
    """Cờ cổng tỉnh iGate phải lọt qua whitelist client_capabilities — thiếu dòng ở router thì cờ bị lọc mất và luồng 4
    bước của thủ tục khai bxdFlow.capability đó không bao giờ bật (test gán cờ thẳng vào hội thoại không bắt được)."""
    from app.channels.handfree.chat import router
    from app.channels.handfree.procedure_registry import PROCEDURES

    caps = router._clean_client_capabilities({"supportsBxdFlowTuyenQuang": True, "supportsBxdFlowKhanhHoa": True})
    assert caps["supportsBxdFlowTuyenQuang"] is True and caps["supportsBxdFlowKhanhHoa"] is True
    assert router._clean_client_capabilities({})["supportsBxdFlowKhanhHoa"] is False
    assert router._clean_client_capabilities({"supportsBxdFlowLamDong": True})["supportsBxdFlowLamDong"] is True
    assert router._clean_client_capabilities({"supportsBxdFlowNinhBinh": True})["supportsBxdFlowNinhBinh"] is True
    assert router._clean_client_capabilities({"supportsBxdFlowQuangTri": True})["supportsBxdFlowQuangTri"] is True
    capabilities = {(p.get("bxdFlow") or {}).get("capability") for p in PROCEDURES} - {None}
    assert capabilities <= set(router._clean_client_capabilities({}))


@pytest.mark.parametrize("key", ["xac-dinh-muc-do-khuyet-tat", "doi-cap-lai-giay-xac-nhan-khuyet-tat"])
def test_khuyet_tat_cung_luong_4_buoc_khong_hoi_bang_dang_va_muc_do_khuyet_tat(key):
    from app.channels.handfree.chat.field_review import registry

    proc = flow.get_procedure(key)
    assert proc["bxdFlow"] == _proc()["bxdFlow"]
    assert bxd.enabled(_conv("filling", procedure_key=key), proc)
    no_ask = set(registry.get(key)["noAsk"])
    assert {"ghiChu", "khuyetTatRadio", "khuyetTatRadio7", "mucDoRadio1", "mucDoRadio10"} <= no_ask
    # Ô thông tin người khuyết tật vẫn được hỏi.
    assert "NktHoTen" not in no_ask and "LydoCapdoiCaplaiMa" not in no_ask


# ── Bước 1: thông tin hồ sơ ──

def test_du_lieu_dien_ve_thi_the_chang_dien_va_tat_chu_giai_cu():
    conv = _conv("filling", flow2_card="fill")
    reply = flow._fill_fields_reply(conv)
    fill = next(a for a in reply.actions if a["type"] == "fill_fields")
    assert fill["noLegend"] is True and fill["fieldReview"]["noAsk"] == ["tenHoSo"]
    assert _steps(reply) == [{"type": "pipeline_steps", "active": 1}]


async def test_con_o_bat_buoc_thi_bo_sung_la_nut_chinh_sang_thanh_phan_nho():
    conv = _conv("filling", flow2_card="fill")
    reply = await _turn(conv, "action", "fill_report", {"filled": 30, "notFound": [], "review": MISSING})
    assert _steps(reply) == [{"type": "pipeline_steps", "active": 2, "done": True}]
    (trail,) = _trails(reply)
    assert "🟥 **2 ô bắt buộc**" in trail
    assert _sends(reply)[:2] == ["__action:field_review_start", "__action:bxd_next"]
    assert reply.chips[1]["solid"] is False and not reply.chips[1].get("cta")


async def test_du_o_bat_buoc_thi_nut_sang_thanh_phan_to_va_noi_duoc_buoc_tiep_theo():
    conv = _conv("filling", flow2_card="fill")
    reply = await _turn(conv, "action", "fill_report", {"filled": 35, "notFound": [], "review": FULL})
    (trail,) = _trails(reply)
    assert trail.startswith("✓ Tờ khai đã đủ các ô bắt buộc.") and "**Sang Thành phần hồ sơ**" in trail
    assert reply.chips[0] == {"label": vi.BXD_ATTACH_CHIP, "send": "__action:bxd_next", "solid": True, "cta": True}
    said = flow.next_step_by_voice(conv, "sang bước tiếp theo", {"wizardStep": 1})
    assert said == Intent("action", "bxd_next", {"voice": True})
    moving = await _turn(conv, "action", "bxd_next", {"voice": True})
    action = moving.actions[0]
    assert action["type"] == "bxd_next" and action["expect"] == 2 and action["fieldReview"]["noAsk"] == ["tenHoSo"]


async def test_cong_chan_vi_con_o_trong_thi_moi_bo_sung():
    conv = _conv("attaching", bxd={"at": 1})
    reply = await _turn(conv, "action", "bxd_step_report",
                        {"ok": False, "expect": 2, "step": 1, "message": "",
                         "stats": {"filled": 20, "optional": 1, "required": 4}})
    assert "**4 ô bắt buộc**" in reply.display_md
    assert _sends(reply) == ["__action:field_review_start", "__action:bxd_next"]


async def test_dang_hoi_o_khong_bat_buoc_ma_noi_di_tiep_thi_bam_tiep_tuc():
    conv = _conv("attaching", bxd={"at": 1},
                 field_review={"running": True, "stats": {"filled": 30, "optional": 2, "required": 0},
                               "current": {"key": "email", "label": "Email", "where": "", "kind": "text",
                                           "options": [], "required": False}})
    reply = field_review._proceed(conv, _proc(), conv["field_review"])
    assert [a["type"] for a in reply.actions] == ["field_review_stop", "bxd_next"]
    assert reply.actions[1]["expect"] == 2


# ── Bước 2: thành phần hồ sơ ──

async def test_sang_thanh_phan_thi_flow_cu_lo_dinh_kem():
    conv = _conv("attaching", bxd={"at": 1}, pipeline_status="waiting_attachment_page")
    reply = await _page(conv, 2, attachmentTarget=True)
    assert vi.BXD_RESULT_READING["md"] != reply.display_md
    assert conv["bxd"]["at"] == 2


async def test_dinh_xong_thi_nut_sang_hinh_thuc_nhan_ket_qua():
    conv = _conv("attaching", docs_target="attachment", bxd={"at": 2}, flow2_card="attach",
                 attach_plan=[{"fileName": "don.pdf", "componentIndex": 12}], attach_action_in_progress=True)
    reply = await _turn(conv, "action", "attach_report", {"attached": 1, "skipped": 0, "errors": []})
    assert _trails(reply) == [vi.BXD_ATTACH_NEXT["md"]]
    assert _steps(reply) == [{"type": "pipeline_steps", "active": 1, "done": True}]
    assert reply.chips[-1] == {"label": vi.BXD_RESULT_CHIP, "send": "__action:bxd_next", "solid": True, "cta": True}
    nxt = await _turn(conv, "action", "bxd_next")
    assert nxt.actions == [{"type": "bxd_next", "expect": 3}]


async def test_cong_khong_cho_qua_thanh_phan_thi_bao_loi_cong_va_cho_thu_lai():
    conv = _conv("done", bxd={"at": 2})
    reply = await _turn(conv, "action", "bxd_step_report",
                        {"ok": False, "expect": 3, "step": 2, "message": "Vui lòng đính kèm đủ hồ sơ bắt buộc"})
    assert "**Hình thức nhận kết quả**: *Vui lòng đính kèm đủ hồ sơ bắt buộc*" in reply.display_md
    assert _sends(reply) == ["__action:bxd_next"]


# ── Bước 3: hình thức nhận kết quả + nộp ──

async def test_sang_buoc_nhan_ket_qua_thi_doc_lua_chon_tren_trang_va_hien_the():
    conv = _conv("done", bxd={"at": 2})
    reply = await _page(conv, 3)
    scan = next(a for a in reply.actions if a["type"] == "bxd_result_scan")
    assert scan["groups"] == [{"name": "receivingKind", "label": "Hình thức nhận kết quả"}]
    again = await _page(conv, 3)
    assert again.display_md == ""
    report = await _turn(conv, "action", "bxd_result_report", {"groups": RECEIVING})
    assert "đang chọn: **Nhận trực tiếp**" in report.display_md
    assert "giấy nào" not in report.display_md, "chỉ một ô cách nhận: không nói đổi giấy nào"
    (card,) = report.cards
    assert [o["selected"] for o in card["rows"][0]["options"]] == [True, False]
    assert card["rows"][0]["options"][1]["send"].startswith("__action:bxd_result_pick:")
    assert _trails(report) == [vi.BXD_SUBMIT_GUIDE["md"]]
    assert _sends(report) == [bxd.SUBMIT_SEND]
    pick = await _turn(conv, "action", "bxd_result_pick", {"name": "receivingKind",
                                                           "value": "Nhận qua dịch vụ bưu chính"})
    assert pick.actions[0]["type"] == "bxd_result_set"
    # Đổi cách nhận xong vẫn nhắc tích ô cam đoan (nguyên văn) + nhập mã xác nhận — câu cuối trước khi nộp.
    changed = await _turn(conv, "action", "bxd_result_report",
                          {"groups": RECEIVING, "changed": {"name": "receivingKind", "value": "Nhận qua dịch vụ bưu chính",
                                                            "ok": True}})
    assert changed.display_md.startswith("✓ Đã đổi **Hình thức nhận kết quả** sang **Nhận qua dịch vụ bưu chính**.")
    assert _trails(changed) == [vi.BXD_SUBMIT_GUIDE["md"]]
    assert "đúng sự thật và đồng ý chịu trách nhiệm trước pháp luật về lời khai trên" in vi.BXD_SUBMIT_GUIDE["md"]
    assert "**Mã xác nhận**" in vi.BXD_SUBMIT_GUIDE["md"]
    assert "nhập mã xác nhận" in changed.tts_text
    assert _sends(changed) == [bxd.SUBMIT_SEND]
    failed = await _turn(conv, "action", "bxd_result_report",
                         {"groups": RECEIVING, "changed": {"name": "receivingKind", "value": "Nhận qua dịch vụ bưu chính",
                                                           "ok": False}})
    assert _trails(failed) == [vi.BXD_SUBMIT_GUIDE["md"]]


async def test_bam_nut_nop_thi_bam_nop_ho_so_ngay_noi_thi_hoi_xac_nhan():
    conv = _conv("done", bxd={"at": 3})
    reply = await _turn(conv, "action", "bxd_submit")
    assert reply.actions == [{"type": "bxd_submit"}]
    intent = flow.next_step_by_voice(conv, "nộp hồ sơ đi", None)
    assert intent == Intent("action", "bxd_next", {"voice": True})
    ask = await flow.handle_turn(conv, intent)
    assert "chắc chắn **nộp hồ sơ**" in ask.display_md
    yes = await _turn(conv, "confirm", "yes")
    assert yes.actions == [{"type": "bxd_submit"}]


async def test_chua_cam_doan_chua_nhap_ma_hoac_cong_bao_loi_thi_bao():
    conv = _conv("done", bxd={"at": 3})
    missing = await _turn(conv, "action", "bxd_submit_report", {"clicked": False, "missing": ["camDoan", "captcha"]})
    assert ("**tích ô Tôi chắc chắn… ở cuối trang và gõ mã xác nhận theo chữ trong ảnh cạnh ô mã**"
            in missing.display_md)
    failed = await _turn(conv, "action", "bxd_submit_report", {"clicked": True, "message": "Mã xác nhận không đúng"})
    assert "**chưa nộp được**: *Mã xác nhận không đúng*" in failed.display_md
    assert _sends(failed) == [bxd.SUBMIT_SEND]
    ok = await _turn(conv, "action", "bxd_submit_report", {"clicked": True, "message": ""})
    assert ok.display_md == "" and not ok.chips


async def test_quay_lai_thong_tin_ho_so_thi_nhac_sua_xong_bam_sang_thanh_phan():
    conv = _conv("done", bxd={"at": 2})
    reply = await _page(conv, 1)
    assert reply.display_md == vi.BXD_BACK_TO_FORM["md"]
    assert _sends(reply)[0] == "__action:bxd_next"


# ── Bản cũ ──

async def test_extension_cu_khong_co_co_thi_giu_luong_cu():
    old = {"supportsFieldReview": True, "supportsFlowV2": True}
    conv = _conv("filling", caps=old)
    reply = await _turn(conv, "action", "fill_report", {"filled": 27, "notFound": [], "review": None})
    assert "__action:bxd_next" not in _sends(reply) and not _steps(reply)
    conv = _conv("done", caps=old)
    page = await _page(conv, 3)
    assert page.display_md != vi.BXD_RESULT_READING["md"]
    assert flow.next_step_by_voice(conv, "bước tiếp theo", {"wizardStep": 3}) is None


def test_canh_bao_thieu_tep_moi_y_mot_dong_khong_trung_khong_cat_giua_chu():
    long = "Chưa có tệp cho dòng 'Hồ sơ thiết kế xây dựng' (STT 4) — " + "công dân bổ sung giấy tờ này " * 12
    conv = _conv("attaching", attach_errors=["Chưa có tệp cho dòng 'Giấy tờ hợp pháp về đất đai' (STT 2).",
                                             "Chưa có tệp cho dòng 'Giấy tờ hợp pháp về đất đai' (STT 2).", long])
    note = flow.attach_skipped_note(conv)
    lines = note.split("\n\n⚠️ ")
    assert len(lines) == 2
    assert lines[1].endswith("…") and len(lines[1]) <= 241 and not lines[1][:-1].endswith(" ")
    assert "này…" in lines[1] or lines[1][:-1].split()[-1] in long.split()


async def test_o_sdt_cua_luong_4_buoc_chi_nhan_so_di_dong_10_so():
    conv = _conv("filling", flow2_card="fill")
    await _turn(conv, "action", "fill_report", {"filled": 30, "notFound": [], "review": MISSING})
    await _turn(conv, "action", "field_review_start")
    field = {"key": "data[phoneNumber]", "name": "phoneNumber", "kind": "text", "label": "SĐT (Không sử dụng SĐT bàn)",
             "section": "THÔNG TIN NGƯỜI NỘP HỒ SƠ", "required": True, "options": [], "value": ""}
    await _turn(conv, "event", "field_review_focus", {"field": field, "stats": MISSING})
    assert conv["field_review"]["current"]["mobile_only"] is True


def test_luong_4_buoc_bat_thi_tat_doan_nhan_ket_qua_cua_guided_steps_cu():
    # Thủ tục Bộ Y tế khai cả guidedSteps (resultMethods) lẫn bxdFlow: hai luồng cùng dẫn bước nhận kết quả → hai thẻ,
    # chọn ở thẻ cũ thì mất nút Nộp hồ sơ. Extension cũ (không cờ supportsBxdFlow) vẫn giữ đoạn guided cũ.
    from app.channels.handfree.chat import guided_steps

    key = "cap-giay-chung-nhan-co-so-du-dieu-kien-an-toan-thuc-pham"
    proc = flow.get_procedure(key)
    old_caps = {"supportsGuidedSteps": True, "supportsResultMethod": True, "supportsIgateResultStep": True}
    assert guided_steps.result_flow_enabled(_conv("done", caps=old_caps, procedure_key=key), proc)
    assert not guided_steps.result_flow_enabled(_conv("done", caps={**old_caps, **CAPS}, procedure_key=key), proc)


def test_dong_dinh_kem_so_0_noi_ten_dong_khong_noi_stt_0():
    """Planner để componentIndex 0 (dòng duy nhất, FE khớp theo tên) → câu báo nói tên dòng, không "STT 0"."""
    line = flow._attachment_plan_line({"fileName": "don.pdf", "componentIndex": 0, "target": "attp-row",
                                       "componentName": "Đơn đề nghị hỗ trợ theo từng loại hình cơ sở sản xuất"})
    assert line == "- **don.pdf** → Đơn đề nghị hỗ trợ theo từng loại hình cơ sở sản xuất"
    assert flow._attachment_plan_line({"fileName": "x.pdf", "componentIndex": 2}) == "- **x.pdf** → STT 2"


@pytest.mark.parametrize("key", ["giao-thue-chuyen-muc-dich-dat-quang-tri", "dang-ky-dat-dai-lan-dau-quang-tri",
                                 "tinh-tien-su-dung-dat-nd-50-2026-quang-tri", "dinh-chinh-gcn-cap-lan-dau-sai-sot-quang-tri",
                                 "xac-nhan-dieu-kien-dien-tich-nha-o-dang-ky-thuong-tru-quang-tri",
                                 "dang-ky-dat-dai-lan-dau-to-chuc-quang-tri",
                                 "thu-hoi-gcn-cap-lan-dau-khong-dung-quy-dinh-quang-tri",
                                 "thu-hoi-gcn-da-cap-khong-dung-quy-dinh-quang-tri",
                                 "giao-dat-o-khong-dau-gia-quang-tri",
                                 "dang-ky-bien-dong-chuyen-nhuong-thua-ke-tang-cho-quang-tri",
                                 "xoa-dang-ky-bien-phap-bao-dam-quang-tri", "dang-ky-bien-phap-bao-dam-quang-tri",
                                 "xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-quang-tri",
                                 "dang-ky-bien-dong-doi-ten-nguoi-su-dung-dat-quang-tri",
                                 "tach-thua-hop-thua-dat-quang-tri", "cap-doi-gcn-quyen-su-dung-dat-quang-tri",
                                 "cap-doi-gcn-do-dac-lai-quang-tri",
                                 "dinh-chinh-gcn-da-cap-quang-tri",
                                 "dang-ky-bien-dong-chuyen-muc-dich-sdd-khong-xin-phep-quang-tri",
                                 "dang-ky-thay-doi-bien-phap-bao-dam-quang-tri",
                                 "chap-thuan-chu-truong-dau-tu-ubnd-tinh-quang-tri",
                                 "dieu-chinh-du-an-dau-tu-bql-quang-tri",
                                 "chap-thuan-dieu-chinh-chu-truong-dau-tu-ubnd-tinh-quang-tri",
                                 "chap-thuan-chu-truong-dau-tu-bql-quang-tri",
                                 "dang-ky-cap-gcn-dien-tich-tang-them-thay-doi-ranh-gioi-quang-tri",
                                 "dang-ky-bien-dong-thoa-thuan-thanh-vien-ho-gia-dinh-quang-tri",
                                 "cap-doi-gcn-va-dang-ky-tai-san-gan-lien-thua-dat-quang-tri",
                                 "cap-doi-gcn-va-dang-ky-bien-dong-doi-ten-quang-tri",
                                 "tach-thua-hop-thua-dong-thoi-chuyen-quyen-su-dung-dat-quang-tri"])
def test_cong_quang_tri_can_co_rieng_ban_cu_giu_luong_cu(key):
    """Cổng tỉnh Quảng Trị (dichvucong.quangtri.gov.vn, nền iGate): thiếu supportsBxdFlowQuangTri thì không bật luồng 4
    bước, không bổ sung ô (cờ các tỉnh khác không mở)."""
    from app.channels.handfree.chat import tu_phap_v2
    from app.channels.handfree.chat.field_review import registry

    proc = flow.get_procedure(key)
    # Cùng ô cách nhận như các cổng iGate khác + mục ô tích "Đăng ký nhận thông báo…" (SMS / Zalo / Gmail) của Quảng
    # Trị.
    assert proc["bxdFlow"]["resultGroups"] == [*_proc()["bxdFlow"]["resultGroups"], QT_NOTIFY_GROUP]
    old_caps = {**_LD_CAPS, "supportsBxdFlowNinhBinh": True}
    old = _conv("filling", caps=old_caps, procedure_key=key)
    assert not bxd.enabled(old, proc) and not field_review.active(old, proc) and not tu_phap_v2.enabled(old, proc)
    new = _conv("filling", caps={**old_caps, "supportsBxdFlowQuangTri": True}, procedure_key=key)
    assert bxd.enabled(new, proc) and field_review.active(new, proc) and tu_phap_v2.enabled(new, proc)
    config = registry.get(key)
    assert config["required"] == ()
    assert {"noidungyeucaugiaiquyet", "checkCitizen"} <= set(config["noAsk"])
    # data[district]/[district1] trên form Quảng Trị là ô Phường/xã → vẫn hỏi khi trống.
    assert not {"district", "district1", "fullname", "identityNumber", "phoneNumber", "ownerFullname"} & set(
        config["noAsk"])
    assert flow._resolve_page_docs_target(proc, {"wizardStep": 1}) == "declaration"
    assert flow._resolve_page_docs_target(proc, {"wizardStep": 2}) == "attachment"


QT_KEY = "giao-thue-chuyen-muc-dich-dat-quang-tri"
QT_CAPS = {**_LD_CAPS, "supportsBxdFlowNinhBinh": True, "supportsBxdFlowQuangTri": True}
# Cổng Quảng Trị (cấu hình qbhFormOnlineFee): bước 3 "Đăng ký nhận kết quả và thanh toán phí, lệ phí", cách nhận là ba
# nút radio dưới tiêu đề "Hình thức nhận kết quả", mở trang chưa chọn nút nào; nhãn nhận trực tiếp mang nguyên tên cơ
# quan. Dưới đó là mục ô tích "Đăng ký nhận thông báo về việc giải quyết hồ sơ" (SMS / Zalo / Gmail).
QT_DIRECT = "Nhận trực tiếp tại Trung tâm hành chính công hoặc Bộ phận một cửa của UBND phường Đồng Thuận"
QT_POST = "Đăng ký nhận hồ sơ tại nhà qua dịch vụ bưu chính(cá nhân, tổ chức thanh toán cước phí khi nhận kết quả)"
QT_NOTIFY_GROUP = {"name": "notify", "label": "Đăng ký nhận thông báo về việc giải quyết hồ sơ", "multi": True}
QT_SMS, QT_ZALO, QT_GMAIL = (f"Đăng ký nhận thông báo qua {x}" for x in ("SMS", "Zalo", "Gmail"))


def _qt_groups(value="", ticked=()):
    return [{"name": "receivingKind", "present": True, "radio": True, "value": value, "fixed": False, "place": "",
             "options": [QT_DIRECT, QT_POST, "Nhận trực tuyến"]},
            {"name": "notify", "present": True, "multi": True, "value": "; ".join(ticked), "values": list(ticked),
             "fixed": False, "place": "", "options": [QT_SMS, QT_ZALO, QT_GMAIL]}]


async def test_quang_tri_radio_chua_chon_thi_moi_chon_nhan_du_chu_va_nhac_nut_nop_trong_khung_chat():
    conv = _conv("done", caps=QT_CAPS, procedure_key=QT_KEY, bxd={"at": 2})
    assert bxd.enabled(conv, flow.get_procedure(QT_KEY))
    reply = await _page(conv, 3)
    scan = next(a for a in reply.actions if a["type"] == "bxd_result_scan")
    assert scan["groups"][1] == QT_NOTIFY_GROUP
    report = await _turn(conv, "action", "bxd_result_report", {"groups": _qt_groups()})
    assert report.display_md.startswith(vi.BXD_RESULT_EMPTY["md"])
    assert "Muốn đổi" not in report.display_md
    # Mục nhận thông báo: chưa tích ô nào → mời tích, nêu gọn SMS / Zalo / Gmail (bỏ phần chữ đầu chung).
    assert ("🔔 **Đăng ký nhận thông báo về việc giải quyết hồ sơ**: chưa tích ô nào. Công dân muốn nhận tin báo qua "
            "**SMS / Zalo / Gmail**") in report.display_md
    assert "qua SMS, Zalo, Gmail" in report.tts_text
    (card,) = report.cards
    receive, notify = card["rows"]
    # Nhãn ~100 ký tự giữ nguyên văn (không cắt ở 80) → bấm chọn gửi đúng chữ cho extension khớp radio.
    assert [o["label"] for o in receive["options"]] == [QT_DIRECT, QT_POST, "Nhận trực tuyến"]
    assert not any(o["selected"] for o in receive["options"])
    assert notify["multi"] and [o["label"] for o in notify["options"]] == [QT_SMS, QT_ZALO, QT_GMAIL]
    assert _trails(report) == [vi.BXD_SUBMIT_GUIDE_RADIO["md"]]
    assert "trên trang" not in vi.BXD_SUBMIT_GUIDE_RADIO["md"].split("rồi bấm")[-1]
    assert _sends(report) == [bxd.SUBMIT_SEND]
    pick = await _turn(conv, "action", "bxd_result_pick", {"name": "receivingKind", "value": QT_DIRECT})
    assert pick.actions[0] == {"type": "bxd_result_set", "name": "receivingKind", "value": QT_DIRECT,
                               "groups": [{"name": "receivingKind", "label": "Hình thức nhận kết quả"},
                                          QT_NOTIFY_GROUP]}
    changed = await _turn(conv, "action", "bxd_result_report",
                          {"groups": _qt_groups(QT_DIRECT), "changed": {"name": "receivingKind", "value": QT_DIRECT,
                                                                       "ok": True}})
    assert changed.display_md.startswith(f"✓ Đã đổi **Hình thức nhận kết quả** sang **{QT_DIRECT}**.")
    assert _trails(changed) == [vi.BXD_SUBMIT_GUIDE_RADIO["md"]]
    again = await _turn(conv, "action", "bxd_result_report", {"groups": _qt_groups(QT_DIRECT)})
    assert f"đang chọn: **{QT_DIRECT}**" in again.display_md


async def test_quang_tri_chon_buu_chinh_thi_bao_dien_du_cac_o_vua_hien_ra():
    conv = _conv("done", caps=QT_CAPS, procedure_key=QT_KEY, bxd={"at": 3})
    await _turn(conv, "action", "bxd_result_report", {"groups": _qt_groups()})
    fields = ["Tên", "Số điện thoại", "Email", "Tỉnh/TP (bắt buộc)", "Phường/xã", "Địa chỉ chi tiết"]
    changed = await _turn(conv, "action", "bxd_result_report",
                          {"groups": _qt_groups(QT_POST), "missing": fields,
                           "changed": {"name": "receivingKind", "value": QT_POST, "ok": True}})
    assert changed.display_md.startswith(f"✓ Đã đổi **Hình thức nhận kết quả** sang **{QT_POST}**.")
    assert ("✍️ Công dân tự điền thêm ở mục **Hình thức nhận kết quả** trên trang: **Tên, Số điện thoại, Email, "
            "Tỉnh/TP (bắt buộc), Phường/xã, Địa chỉ chi tiết** ạ.") in changed.display_md


async def test_quang_tri_bam_o_nhan_thong_bao_la_tich_bam_lai_la_bo_tich():
    conv = _conv("done", caps=QT_CAPS, procedure_key=QT_KEY, bxd={"at": 3})
    await _turn(conv, "action", "bxd_result_report", {"groups": _qt_groups(QT_DIRECT)})
    pick = await _turn(conv, "action", "bxd_result_pick", {"name": "notify", "value": QT_SMS})
    assert pick.actions[0]["type"] == "bxd_result_set" and pick.actions[0]["value"] == QT_SMS
    on = await _turn(conv, "action", "bxd_result_report",
                     {"groups": _qt_groups(QT_DIRECT, [QT_SMS]), "changed": {"name": "notify", "value": QT_SMS,
                                                                            "ok": True}})
    assert on.display_md.startswith(f"✓ Đã tích **{QT_SMS}**.")
    (card,) = on.cards
    assert [o["selected"] for o in card["rows"][1]["options"]] == [True, False, False]
    assert [o["selected"] for o in card["rows"][0]["options"]] == [True, False, False]
    # Thẻ chọn nhiều vẫn cho bấm lại ô đã tích (bỏ tích) → BE vẫn gửi lệnh cho extension.
    again = await _turn(conv, "action", "bxd_result_pick", {"name": "notify", "value": QT_SMS})
    assert again.actions[0]["value"] == QT_SMS
    off = await _turn(conv, "action", "bxd_result_report",
                      {"groups": _qt_groups(QT_DIRECT), "changed": {"name": "notify", "value": QT_SMS, "ok": True}})
    assert off.display_md.startswith(f"✓ Đã bỏ tích **{QT_SMS}**.")
    failed = await _turn(conv, "action", "bxd_result_report",
                         {"groups": _qt_groups(QT_DIRECT),
                          "changed": {"name": "notify", "value": QT_ZALO, "ok": False}})
    assert failed.display_md.startswith(f"⚠️ Tôi chưa tích được **{QT_ZALO}**")
    summary = await _turn(conv, "action", "bxd_result_report", {"groups": _qt_groups(QT_DIRECT, [QT_SMS, QT_GMAIL])})
    assert "🔔 **Đăng ký nhận thông báo về việc giải quyết hồ sơ**: đang tích **SMS, Gmail**" in summary.display_md


async def test_quang_tri_ban_extension_cu_khong_doc_muc_thong_bao_thi_the_chi_con_cach_nhan():
    conv = _conv("done", caps=QT_CAPS, procedure_key=QT_KEY, bxd={"at": 3})
    old = [_qt_groups()[0], {"name": "notify", "present": False}]
    report = await _turn(conv, "action", "bxd_result_report", {"groups": old})
    assert report.display_md == vi.BXD_RESULT_EMPTY["md"]
    assert [row["name"] for row in report.cards[0]["rows"]] == ["receivingKind"]


async def test_quang_tri_nop_khi_chua_chon_cach_nhan_hoac_thieu_o_buu_chinh_thi_nhac():
    conv = _conv("done", caps=QT_CAPS, procedure_key=QT_KEY, bxd={"at": 3})
    missing = await _turn(conv, "action", "bxd_submit_report",
                          {"clicked": False, "missing": ["nhanKetQua", "camDoan", "captcha"]})
    assert ("**chọn hình thức nhận kết quả (bấm một cách nhận ở thẻ bên dưới), tích ô Tôi chắc chắn… ở cuối trang "
            "và gõ mã xác nhận theo chữ trong ảnh cạnh ô mã**" in missing.display_md)
    assert _sends(missing) == [bxd.SUBMIT_SEND]
    post = await _turn(conv, "action", "bxd_submit_report",
                       {"clicked": False, "missing": ["oTrong", "captcha"], "fields": ["Tỉnh/TP"]})
    assert "**điền / chọn ô Tỉnh/TP trên trang và gõ mã xác nhận theo chữ trong ảnh cạnh ô mã**" in post.display_md


async def test_o_chon_mat_select_van_nhac_nut_nop_hoso_tren_trang():
    conv = _conv("done", bxd={"at": 3})
    report = await _turn(conv, "action", "bxd_result_report", {"groups": RECEIVING})
    assert _trails(report) == [vi.BXD_SUBMIT_GUIDE["md"]]


async def test_quang_tri_nop_khi_chua_chon_cach_nhan_thi_dua_lai_the_cach_nhan():
    conv = _conv("done", caps=QT_CAPS, procedure_key=QT_KEY, bxd={"at": 3})
    await _turn(conv, "action", "bxd_result_report", {"groups": _qt_groups()})
    missing = await _turn(conv, "action", "bxd_submit_report", {"clicked": False, "missing": ["nhanKetQua"]})
    assert missing.cards and missing.cards[0]["rows"][0]["name"] == "receivingKind"
    camdoan = await _turn(conv, "action", "bxd_submit_report", {"clicked": False, "missing": ["camDoan"]})
    assert not camdoan.cards


async def test_bam_duoc_ma_trang_khong_sang_buoc_thi_bao_cong_chua_nhan_kem_o_to_do():
    conv = _conv("done", bxd={"at": 3})
    stuck = await _turn(conv, "action", "bxd_submit_report",
                        {"clicked": True, "message": "", "moved": False, "invalid": ["Chọn hình thức thanh toán"]})
    assert "Cổng **chưa nhận hồ sơ**" in stuck.display_md
    assert "ô cần xem lại: **Chọn hình thức thanh toán**" in stuck.display_md
    assert _sends(stuck) == [bxd.SUBMIT_SEND]
    no_fields = await _turn(conv, "action", "bxd_submit_report", {"clicked": True, "message": "", "moved": False})
    assert "chưa nhận hồ sơ" in no_fields.display_md and "ô cần xem lại" not in no_fields.display_md
    # Đã sang bước thành công, hoặc extension bản cũ không gửi moved → im lặng chờ watcher như trước.
    moved = await _turn(conv, "action", "bxd_submit_report", {"clicked": True, "message": "", "moved": True})
    old = await _turn(conv, "action", "bxd_submit_report", {"clicked": True, "message": ""})
    assert moved.display_md == "" and old.display_md == "" and not old.chips


# ── Sửa tự do trên tờ khai Form.io (thủ tục Bộ Y tế, FREE_EDIT, cờ supportsFieldFreeEditFormio) ──

import json as _json

from app.channels.handfree.chat import router as _router
from app.channels.handfree.chat.field_review import agent as _fr_agent
from app.channels.handfree.chat.field_review.v2 import coordinator as _coordinator
from app.channels.handfree.chat.field_review.v2 import specialist as _specialist

BYT_EDIT_KEYS = (
    "dieu-chinh-huu-tri-xa-hoi", "cap-giay-chung-nhan-co-so-du-dieu-kien-an-toan-thuc-pham",
    "cap-lai-dieu-chinh-gcn-du-dieu-kien-kinh-doanh-duoc-so-y-te", "cap-gcn-du-dieu-kien-kinh-doanh-duoc-so-y-te",
    "tham-dinh-danh-gia-thuc-hanh-tot-co-so-phan-phoi-thuoc", "dang-ky-hanh-nghe",
    "dieu-chinh-giay-phep-hanh-nghe-chuyen-tiep", "cap-moi-giay-phep-hanh-nghe-chuyen-tiep",
    "cap-moi-giay-phep-hoat-dong-kham-benh-chua-benh", "cap-lai-giay-phep-hanh-nghe-truoc-2024",
    "dieu-chinh-giay-phep-hoat-dong-kcb", "cap-chung-chi-hanh-nghe-duoc", "cap-lai-chung-chi-hanh-nghe-duoc",
    "cong-bo-co-so-du-dieu-kien-tiem-chung", "xac-dinh-muc-do-khuyet-tat", "doi-cap-lai-giay-xac-nhan-khuyet-tat",
    "ho-tro-mai-tang-1116910", "ho-tro-mai-tang-huu-tri-xa-hoi",
    "thuc-hien-tro-cap-xa-hoi-nhan-cham-soc-nuoi-duong-hang-thang",
    "tiep-nhan-doi-tuong-can-bao-ve-khan-cap-vao-co-so-tro-giup-xa-hoi",
    "tiep-nhan-doi-tuong-bao-tro-xa-hoi-co-hoan-canh-dac-biet-kho-khan-vao-co-so-tro-giup-xa-hoi",
)
# Bộ Nội vụ (14/12/2026): cùng bộ đọc Form.io (dichvucongbnv.moha.gov.vn), cùng cờ extension.
BNV_EDIT_KEYS = (
    "bo-sung-than-nhan-liet-si", "cap-bo-sung-cap-lai-giay-chung-nhan-nguoi-co-cong", "cap-lai-to-quoc-ghi-cong",
    "dang-ky-noi-quy-lao-dong", "di-chuyen-ho-so-nguoi-huong-tro-cap", "giai-quyet-che-do-khang-chien",
    "mai-tang-dan-cong-hoa-tuyen", "sua-doi-thong-tin-ho-so-nguoi-co-cong", "tham-vieng-mo-liet-si",
    "tro-cap-tho-cung-liet-si", "uu-dai-ncc-tu-tran", "cong-nhan-che-do-khang-chien-nhiem-chat-doc-hoa-hoc",
    "giai-quyet-che-do-mai-tang-cuu-chien-binh-2002307",
    "giai-quyet-che-do-mai-tang-thanh-nien-xung-phong-thoi-ky-chong-phap",
    "cap-giay-xac-nhan-than-nhan-nguoi-co-cong", "giai-quyet-che-do-tro-cap-uu-dai-than-nhan-liet-si",
    "giai-quyet-che-do-ho-tro-theo-hoc-dai-hoc",
)
EDIT_CAPS = {**CAPS, "supportsFieldFreeEdit": True, "supportsFieldFreeEditFormio": True}
SAY_EDIT = "sửa ngày sinh của người khuyết tật là ngày 11 tháng 12 năm 2010"
NKT_BIRTH = {"key": "NktNgaySinh", "name": "NktNgaySinh", "role": "", "kind": "date", "label": "Ngày sinh",
             "group": "", "section": "Thông tin người khuyết tật", "required": True, "options": [],
             "value": "11/12/2001"}
NOP_BIRTH = {**NKT_BIRTH, "key": "ngaySinh", "name": "ngaySinh", "section": "Thông tin người nộp hồ sơ",
             "value": "01/02/1980", "locked": True}


class _FakeLLM:
    def __init__(self):
        self.replies = {"field_review_coordinator": [], "field_review_specialist": []}
        self.calls = []

    def plan(self, kind, **data):
        self.replies["field_review_coordinator"].append(_json.dumps({"quyet_dinh": kind, **data}, ensure_ascii=False))

    def value(self, *items):
        self.replies["field_review_specialist"].append(_json.dumps({"o": list(items)}, ensure_ascii=False))

    async def __call__(self, messages, temperature=None, max_tokens=None, enable_thinking=False, *, purpose=None):
        self.calls.append((purpose, messages))
        return self.replies[purpose].pop(0)


@pytest.fixture
def edit_llm(monkeypatch):
    fake = _FakeLLM()
    monkeypatch.setattr(_coordinator, "llm_chat", fake)
    monkeypatch.setattr(_specialist, "llm_chat", fake)
    monkeypatch.setattr(_fr_agent, "interpret", AsyncMock(side_effect=AssertionError("không được rơi về luồng cũ")))
    return fake


def _edit_conv(key="xac-dinh-muc-do-khuyet-tat", caps=EDIT_CAPS, state="reviewing", at=1, **extra):
    """Điền xong tờ khai Form.io, trang còn ở bước 1 Thông tin hồ sơ, đủ ô bắt buộc."""
    keep = [{"label": "🔁 Điền lại thông tin", "send": "__action:refill"}]
    return _conv(state, caps=caps, procedure_key=key, bxd={"at": at},
                 field_review={"stats": {**FULL, "empty": 0}, "chips": keep, "ready_said": True}, **extra)


def _next_of(reply):
    return next(a for a in reply.actions if a.get("type") == "field_review_next")


def test_sua_tu_do_bat_cho_thu_tuc_bo_y_te_form_io():
    from app.channels.handfree.chat.field_review import registry

    assert len(BNV_EDIT_KEYS) == len(set(BNV_EDIT_KEYS)) == 17
    for key in BYT_EDIT_KEYS + BNV_EDIT_KEYS:
        cfg = registry.get(key)
        assert cfg["freeEdit"] is True and cfg["vocabulary"], key
        assert not cfg.get("v2"), key  # vòng "Bổ sung ô còn thiếu" vẫn là bản 1
        assert field_review.bxd(flow.get_procedure(key)), key
    # Thủ tục Form.io bộ khác chưa khai FREE_EDIT.
    assert not registry.get(KEY).get("freeEdit")
    assert _router._clean_client_capabilities({"supportsFieldFreeEditFormio": True})["supportsFieldFreeEditFormio"] is True
    assert _router._clean_client_capabilities({})["supportsFieldFreeEditFormio"] is False


def test_form_io_chi_mo_luot_sua_khi_con_o_buoc_thong_tin_ho_so_va_extension_co_co():
    for key in BYT_EDIT_KEYS + BNV_EDIT_KEYS:
        assert field_review.route_edit(_edit_conv(key), flow.get_procedure(key), SAY_EDIT), key
    proc = flow.get_procedure("xac-dinh-muc-do-khuyet-tat")
    # Extension chỉ có cờ SurveyJS / eForm: bộ đọc Form.io cũ còn tự nhảy con trỏ → không mở.
    caps = {k: v for k, v in EDIT_CAPS.items() if k != "supportsFieldFreeEditFormio"}
    assert not field_review.route_edit(_edit_conv(caps={**caps, "supportsFieldFreeEditEform": True}), proc, SAY_EDIT)
    # Đính kèm tự chạy ("attaching") mà trang còn ở bước 1 → sửa được; sang Thành phần hồ sơ / nhận kết quả → không.
    assert field_review.route_edit(_edit_conv(state="attaching"), proc, SAY_EDIT)
    assert not field_review.route_edit(_edit_conv(at=2), proc, SAY_EDIT)
    assert not field_review.route_edit(_edit_conv(at=3, state="done"), proc, SAY_EDIT)
    # Đã đính xong rồi quay lại bước 1 → sửa tiếp được.
    assert field_review.route_edit(_edit_conv(state="done"), proc, SAY_EDIT)
    assert not field_review.route_edit(_edit_conv(submit_clicked_at="x"), proc, SAY_EDIT)
    assert not field_review.route_edit(_edit_conv(lang="hmong"), proc, SAY_EDIT)
    assert not field_review.route_edit(_edit_conv(state="filling"), proc, SAY_EDIT)
    # Thủ tục Bộ Xây dựng (Form.io) chưa khai FREE_EDIT.
    assert not field_review.route_edit(_edit_conv(KEY), _proc(), SAY_EDIT)


def test_tu_vung_sua_tu_do_bo_noi_vu_phan_biet_nguoi_nop_chu_ho_so_va_nguoi_trong_mau_khai():
    from app.channels.handfree.chat.field_review import registry

    for key in BNV_EDIT_KEYS:
        vocab = registry.get(key)["vocabulary"]
        assert "người nộp hồ sơ" in vocab and "chủ hồ sơ" in vocab, key
    assert "người cùng đi" in registry.get("tham-vieng-mo-liet-si")["vocabulary"]
    assert "Mục 1" in registry.get("uu-dai-ncc-tu-tran")["vocabulary"]
    assert "doanh nghiệp" in registry.get("dang-ky-noi-quy-lao-dong")["vocabulary"]


async def test_ket_qua_dien_form_io_nhac_sua_duoc_bang_loi():
    conv = _conv("filling", caps=EDIT_CAPS, procedure_key="xac-dinh-muc-do-khuyet-tat", flow2_card="fill")
    reply = await _turn(conv, "action", "fill_report", {"filled": 35, "notFound": [], "review": FULL})
    assert any(vi.FR_EDIT_HINT["md"] in md for md in _trails(reply))


async def test_noi_sua_o_tren_form_io_thi_sua_dung_o_roi_hien_lai_nut_sang_thanh_phan(edit_llm):
    conv = _edit_conv()
    store.push_history(conv, "user", SAY_EDIT)
    start = await _turn(conv, "action", "field_review_edit", {"text": SAY_EDIT})
    first = _next_of(start)
    assert first["catalog"] is True and first["noAutoFocus"] is True and "focus" not in first
    assert not edit_llm.calls

    edit_llm.plan("chuyen_mon", ten_o_duoc_neu="ngày sinh của người khuyết tật", co_loi_sua=True, co_gia_tri=True,
                  o=[{"ma": "o2", "viec": "sua"}])
    edit_llm.value({"ma": "o2", "ket_qua": "gia_tri", "gia_tri": "11/12/2010"})
    arrived = await _turn(conv, "event", "field_review_focus",
                          {"field": None, "stats": dict(FULL), "catalog": [dict(NOP_BIRTH), dict(NKT_BIRTH)]})
    prompt = edit_llm.calls[0][1][-1]["content"]
    assert '"người khuyết tật"' in prompt  # từ vựng của thủ tục
    apply = _next_of(arrived)
    assert apply["apply"] == {"key": "NktNgaySinh", "value": "11/12/2010"} and apply["noAutoFocus"] is True

    done = await _turn(conv, "event", "field_review_focus",
                       {"applied": {"key": "NktNgaySinh", "ok": True}, "field": None, "stats": dict(FULL)})
    leads = [a["md"] for a in done.actions if a.get("type") == "lead_message"]
    assert leads[0].startswith("✏️ Đã sửa **Ngày sinh**") and "11/12/2010" in leads[0]
    assert {"type": "field_review_stop"} in done.actions
    # Hết lượt sửa: nút đi tiếp của Form.io (Sang Thành phần hồ sơ) như trước khi sửa; lượt sửa đóng.
    assert "__action:bxd_next" in _sends(done)
    assert not conv["field_review"].get("running") and not conv["field_review"].get("edit")


async def test_noi_sua_o_cong_khoa_tren_form_io_thi_bao_khong_sua_duoc(edit_llm):
    conv = _edit_conv()
    say = "sửa ngày sinh của người nộp hồ sơ là 01/02/1981"
    store.push_history(conv, "user", say)
    await _turn(conv, "action", "field_review_edit", {"text": say})
    edit_llm.plan("chuyen_mon", ten_o_duoc_neu="ngày sinh người nộp", co_loi_sua=True, co_gia_tri=True,
                  o=[{"ma": "o1", "viec": "sua"}])
    reply = await _turn(conv, "event", "field_review_focus",
                        {"field": None, "stats": dict(FULL), "catalog": [dict(NOP_BIRTH), dict(NKT_BIRTH)]})
    assert "🔒" in reply.display_md or any("🔒" in a.get("md", "") for a in reply.actions)
    assert not any(a.get("type") == "field_review_next" and a.get("apply") for a in reply.actions)
