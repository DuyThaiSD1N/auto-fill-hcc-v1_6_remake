import pytest

from app.channels.handfree.flow_profiles import resolve_flow_profile
from app.channels.handfree.procedure_registry import (
    get_attach_pipeline,
    get_owner_info_pipeline,
    get_pipeline,
    is_allowed_in_province,
    public_list,
)
from app.procedures import ke_khai_links as core_ke_khai_links
from app.procedures import registry as core_registry


def test_tu_phap_profile_materializes_owner_wizard_without_mutating_raw_entry():
    raw = {"key": "thu-tuc-moi", "flowProfile": "tu-phap", "mode": "agent"}

    resolved = resolve_flow_profile(raw)

    assert "ownerInfo" not in raw and "wizard" not in raw
    assert resolved["needsAgencySelect"] is True
    assert resolved["hasAttachmentStep"] is True
    assert resolved["wizard"] == {
        "ownerStep": 1,
        "declarationStep": 2,
        "attachmentStep": 3,
        "resultStep": 4,
    }
    fields = resolved["ownerInfo"]["fields"]
    assert fields["Owner_PhoneNumber"]["name"] == "soDienThoai"
    assert fields["Owner_DetailedAddress"]["name"] == "diaChiThuongTru"
    assert resolved["executionSubject"] == {
        "enabled": True,
        "default": "self",
        "options": [
            {
                "key": "self",
                "label": "Làm thủ tục cho bản thân",
                    "shortLabel": "cho bản thân",
                "portalValue": "null",
            },
            {
                "key": "authorized_person",
                "label": "Người khác ủy quyền",
                    "shortLabel": "do người khác ủy quyền",
                "portalValue": "canhan",
            },
            {
                "key": "enterprise_authorized",
                "label": "Doanh nghiệp ủy quyền",
                    "shortLabel": "do doanh nghiệp ủy quyền",
                "portalValue": "",
            },
            {
                "key": "other_person",
                "label": "Làm thủ tục cho người khác",
                    "shortLabel": "cho người khác",
                "portalValue": "",
            },
            {
                "key": "organization_representative",
                "label": "Đại diện cơ quan, tổ chức",
                    "shortLabel": "với tư cách đại diện cơ quan, tổ chức",
                "portalValue": "",
            },
        ],
    }
    authorization = resolved["authorizationInfo"]
    assert authorization["activeWhen"] == {"executionSubject": "authorized_person"}
    assert authorization["sectionLabel"] == "Thông tin ủy quyền cá nhân"
    assert authorization["fields"]["Authorization_GrantorFullName"]["name"] == "hoTen"
    assert authorization["fields"]["Authorization_GrantorDateOfBirth"]["comp"] == "owner-date"


def test_tu_phap_profile_allows_narrow_procedure_override():
    resolved = resolve_flow_profile({
        "key": "thu-tuc-khac-control",
        "flowProfile": "tu-phap",
        "ownerInfo": {
            "fields": {
                "Owner_PhoneNumber": {"name": "phoneNumber"},
            },
        },
    })

    phone = resolved["ownerInfo"]["fields"]["Owner_PhoneNumber"]
    assert phone["name"] == "phoneNumber"
    assert phone["key"] == "phoneNumber" and phone["comp"] == "owner-input"
    assert resolved["ownerInfo"]["fields"]["Owner_IssueDate"]["comp"] == "owner-date"


def test_unknown_flow_profile_fails_fast():
    with pytest.raises(ValueError, match="flowProfile không tồn tại"):
        resolve_flow_profile({"key": "sai-profile", "flowProfile": "khong-co"})


def test_tu_phap_profile_rejects_invalid_execution_subject_default():
    with pytest.raises(ValueError, match="executionSubject không hợp lệ"):
        resolve_flow_profile({
            "key": "sai-doi-tuong",
            "flowProfile": "tu-phap",
            "executionSubject": {"default": "khong-ton-tai"},
        })


def test_tu_phap_profile_rejects_authorization_subject_outside_declared_options():
    with pytest.raises(ValueError, match="authorizationInfo không hợp lệ"):
        resolve_flow_profile({
            "key": "sai-nhanh-uy-quyen",
            "flowProfile": "tu-phap",
            "authorizationInfo": {
                "activeWhen": {"executionSubject": "doanhnghiep"},
            },
        })


def test_registered_procedures_use_their_declared_flow_family():
    procedures = {procedure["key"]: procedure for procedure in public_list()}

    linked_birth = procedures.pop("khai-sinh-dang-ky")
    assert linked_birth.get("flowProfile") is None
    # Liên thông khai tử: cùng cổng lienthong (Angular) với liên thông khai sinh, nhận theo URL.
    linked_death = procedures.pop("khai-tu-lien-thong")
    assert linked_death.get("flowProfile") is None
    assert linked_death["detect"]["urlIncludes"] == ["lienthong.dichvucong.gov.vn/#/ke-khai/1.006714"]
    business = procedures.pop("dang-ky-kinh-doanh")
    assert business.get("flowProfile") is None
    assert business["businessWorkflow"] == "create"
    assert len(business["pages"]) == 8
    # Cổng ĐKKD qua mạng (14/12): 3 thủ tục thành lập công ty, máy điền doanh nghiệp, không profile tư pháp.
    for key, entity in (("thanh-lap-cong-ty-tnhh-mot-thanh-vien", "LLC1"),
                        ("thanh-lap-cong-ty-tnhh-hai-thanh-vien", "LLC2"),
                        ("thanh-lap-cong-ty-co-phan", "SC")):
        enterprise = procedures.pop(key)
        assert enterprise.get("flowProfile") is None, key
        assert enterprise["businessWorkflow"] == "create", key
        assert enterprise["enterpriseFlow"]["registrationType"] == "NEW", key
        assert enterprise["requiresCapability"] == "supportsEnterpriseFlow", key
        assert enterprise["pages"], key
    # Cổng Bộ NN&MT: không dùng profile tư pháp — wizard riêng (kê khai 1, đính kèm 2)
    # + luồng chọn cơ quan 2 tầng (DVCQG chỉ tỉnh → trang MAE chọn Sở + trường hợp).
    mae_fishing = procedures.pop("cap-giay-phep-khai-thac-thuy-san")
    assert mae_fishing.get("flowProfile") is None
    assert mae_fishing["agencyProvinceOnly"] is True
    assert mae_fishing["maePortal"] is True
    assert mae_fishing["wizard"]["declarationStep"] == 1
    assert mae_fishing["wizard"]["attachmentStep"] == 2
    # Đăng ký tàu cá / chấp thuận đóng mới, cải hoán tàu cá: cùng khung chọn cơ quan với giấy phép khai thác.
    for key in ("cap-gcn-dang-ky-tau-ca", "cap-van-ban-chap-thuan-tau-ca", "cap-lai-chung-chi-hanh-nghe-thu-y",
                "gia-han-chung-chi-hanh-nghe-thu-y", "xoa-dang-ky-tau-ca"):
        mae_vessel = procedures.pop(key)
        assert mae_vessel.get("flowProfile") is None, key
        assert mae_vessel["agencyProvinceOnly"] is True and mae_vessel["maePortal"] is True, key
        assert mae_vessel["agencyDeptLabel"] == "Sở Nông nghiệp và Môi trường", key
        assert mae_vessel["wizard"] == mae_fishing["wizard"], key
    # Bộ GD&ĐT: cùng nền iGate (wizard 1/2) nhưng KHÔNG có trang chọn nơi/loại;
    # DVCQG chọn Tỉnh + toggle "Sở" rồi lấy Sở đầu tiên (agencySoFirst).
    moet_diploma = procedures.pop("cap-ban-sao-van-bang-so-goc")
    assert moet_diploma.get("flowProfile") is None
    assert moet_diploma["agencyProvinceOnly"] is True
    assert moet_diploma["agencySoFirst"] is True
    assert "maePortal" not in moet_diploma
    assert moet_diploma["wizard"]["declarationStep"] == 1
    assert moet_diploma["wizard"]["attachmentStep"] == 2
    # Miễn, giảm học phí (1.014335): cùng cổng GD&ĐT, cùng wizard với văn bằng nhưng giải quyết ở UBND CẤP XÃ
    # nơi sinh viên thường trú → DVCQG chọn đủ Tỉnh + Xã, không gạt toggle "Sở", không có trang chọn nơi/loại.
    moet_fee = procedures.pop("mien-giam-hoc-phi-gdnn-dai-hoc-tu-thuc")
    assert moet_fee.get("flowProfile") is None
    assert moet_fee["needsAgencySelect"] is True
    assert "agencyProvinceOnly" not in moet_fee and "agencySoFirst" not in moet_fee
    assert "maePortal" not in moet_fee
    assert moet_fee["wizard"] == moet_diploma["wizard"]
    # Bộ Xây dựng (NOXH): cùng khuôn agencySoFirst + wizard iGate như văn bằng, nay đi luồng chung
    # "xay-dung" (hộp thoại "Chọn trường hợp giải quyết" đọc từ cổng).
    moc_housing = procedures.pop("cho-thue-thue-mua-nha-o-xa-hoi")
    assert moc_housing["flowProfile"] == "xay-dung"
    assert moc_housing["agencyProvinceOnly"] is True
    assert moc_housing["agencySoFirst"] is True
    assert moc_housing["maePortal"] is True
    assert moc_housing["wizard"]["declarationStep"] == 1
    assert moc_housing["wizard"]["attachmentStep"] == 2
    tq_noxh = procedures.pop("dang-ky-nha-o-xa-hoi-tuyen-quang")
    assert tq_noxh["provinceOnly"] == ["tuyenquang"]
    assert tq_noxh["flowProfile"] == "xay-dung"
    assert tq_noxh["needsAgencySelect"] is True
    assert tq_noxh["hasAttachmentStep"] is True
    assert len(tq_noxh["requiredDocs"]) == 7
    from app.channels.handfree.chat.procedure_picker.agent import procedures_for
    assert "dang-ky-nha-o-xa-hoi-tuyen-quang" in {item["key"] for item in procedures_for("tuyenquang")}
    assert "dang-ky-nha-o-xa-hoi-tuyen-quang" not in {item["key"] for item in procedures_for("laichau")}
    # Bộ Y tế (trợ cấp hưu trí xã hội): CÙNG wizard iGate 1 kê khai / 2 đính kèm, nhưng bước
    # chọn cơ quan lại giống tư pháp — DVCQG chọn ĐỦ Tỉnh + Xã rồi vào thẳng trang kê khai,
    # KHÔNG gạt toggle "Sở". Đây là điểm phân biệt với ba cổng bộ ở trên.
    # Bộ Xây dựng (cấp phép xây dựng mới): cũng wizard iGate 1/2 + chọn cơ quan Tỉnh+Xã, nhưng
    # cổng còn chèn HỘP THOẠI "Chọn trường hợp giải quyết" → maePortal + variants. Trợ lý hỏi
    # trường hợp ngay tại hộp thoại đó, nên variants phải có ít nhất 2 option kèm token khớp.
    moc_permit = procedures.pop("cap-giay-phep-xay-dung-moi-nha-o-rieng-le")
    assert moc_permit["flowProfile"] == "xay-dung"
    assert moc_permit["needsAgencySelect"] is True
    assert moc_permit["maePortal"] is True
    assert "agencyProvinceOnly" not in moc_permit
    assert "agencySoFirst" not in moc_permit
    assert moc_permit["wizard"]["declarationStep"] == 1
    assert moc_permit["wizard"]["attachmentStep"] == 2
    variant_options = moc_permit["variants"]["options"]
    assert [o["key"] for o in variant_options] == ["nha_o_rieng_le", "cong_trinh"]
    assert all(o.get("label") and o.get("portalMatch") for o in variant_options)

    # Các thủ tục khác của cổng Bộ Xây dựng: cùng luồng chung "xay-dung", cùng hộp thoại.
    moc_by_key = {}
    for key in ("dieu-chinh-giay-phep-xay-dung", "sua-chua-cai-tao-gpxd-nha-o-rieng-le",
                "sua-chua-cai-tao-gpxd-cong-trinh",
                "cung-cap-thong-tin-quy-hoach", "cap-phep-long-duong-via-he",
                "cap-giay-phep-lien-van-viet-lao", "cap-giay-phep-chat-ha-cay-xanh",
                "cap-giay-phep-lien-van-viet-lao-campuchia",
                "chap-thuan-dau-noi-tam", "cap-giay-phep-thi-cong-cong-trinh-tren-duong-bo-dang-khai-thac",
                "gia-han-luu-hanh-phuong-tien-lao",
                "dang-ky-lai-phuong-tien-chuyen-quyen-so-huu-khong-doi-co-quan", "xoa-dang-ky-phuong-tien-thuy",
                "cap-moi-chung-chi-hanh-nghe-moi-gioi-bat-dong-san", "gia-han-giay-phep-xay-dung",
                "tham-dinh-bcnckt", "cap-bo-sung-xe-tap-lai-cap-lai-giay-phep-xe-tap-lai",
                "cap-cap-lai-phu-hieu-xe-kinh-doanh-van-tai", "cap-giay-phep-kinh-doanh-van-tai-bang-xe-o-to",
                "cap-moi-chung-chi-hanh-nghe-xay-dung", "dang-ky-phuong-tien-lan-dau-chua-khai-thac"):
        moc_other = moc_by_key[key] = procedures.pop(key)
        assert moc_other["flowProfile"] == "xay-dung", key
        assert moc_other["maePortal"] is True, key
        assert moc_other["maeDialogChoice"]["enabled"] is True, key
    # ke_khai_links khai selectSo cho gia hạn xe Lào / đăng ký lại phương tiện thủy → chọn Sở Xây dựng; đấu nối
    # tạm thì không → chọn đủ Tỉnh + Xã như lòng đường, vỉa hè.
    for key in ("gia-han-luu-hanh-phuong-tien-lao", "dang-ky-lai-phuong-tien-chuyen-quyen-so-huu-khong-doi-co-quan",
                "cap-moi-chung-chi-hanh-nghe-moi-gioi-bat-dong-san", "tham-dinh-bcnckt",
                "cap-bo-sung-xe-tap-lai-cap-lai-giay-phep-xe-tap-lai", "cap-cap-lai-phu-hieu-xe-kinh-doanh-van-tai",
                "cap-giay-phep-lien-van-viet-lao-campuchia", "cap-giay-phep-kinh-doanh-van-tai-bang-xe-o-to",
                "cap-moi-chung-chi-hanh-nghe-xay-dung"):
        moc_so = moc_by_key[key]
        assert moc_so["agencyProvinceOnly"] is True and moc_so["agencySoFirst"] is True, key
        assert moc_so["agencyDeptLabel"] == "Sở Xây dựng", key
    # Xóa đăng ký phương tiện thủy (2.001659): ke_khai không selectSo (cổng ghi cả Sở Xây dựng lẫn UBND xã) → Tỉnh + Xã.
    # Đăng ký phương tiện thủy lần đầu (1.004088): người dùng chốt chọn Phường/Xã như bình thường.
    for key in ("chap-thuan-dau-noi-tam", "xoa-dang-ky-phuong-tien-thuy", "dang-ky-phuong-tien-lan-dau-chua-khai-thac",
                "cap-giay-phep-thi-cong-cong-trinh-tren-duong-bo-dang-khai-thac"):
        moc_ward = moc_by_key[key]
        assert "agencyProvinceOnly" not in moc_ward and "agencySoFirst" not in moc_ward, key

    byt_pension = procedures.pop("dieu-chinh-huu-tri-xa-hoi")
    assert byt_pension.get("flowProfile") is None
    assert byt_pension["needsAgencySelect"] is True
    assert "agencyProvinceOnly" not in byt_pension
    assert "agencySoFirst" not in byt_pension
    assert "maePortal" not in byt_pension
    assert byt_pension["wizard"]["declarationStep"] == 1
    assert byt_pension["wizard"]["attachmentStep"] == 2
    # ATTP Bộ Y tế: chuyển radio DVCQG sang Sở rồi chọn đúng thẻ Sở Y tế ở trang kết quả.
    byt_food_safety = procedures.pop("cap-giay-chung-nhan-co-so-du-dieu-kien-an-toan-thuc-pham")
    assert byt_food_safety.get("flowProfile") is None
    assert byt_food_safety["wizard"] == byt_pension["wizard"]
    # Sở hay UBND xã theo tài khoản — chi tiết ở test_agency_card_dvcqg.py.
    assert byt_food_safety["agencyLevelByAccount"]["so"]["agencyCardIncludes"] == "Cơ quan thực hiện: Sở Y tế"
    assert byt_food_safety["agencyLevelByAccount"]["xa"]["agencyCardIncludes"] == "Cơ quan thực hiện: UBND"
    assert byt_food_safety["hideRepeatableHint"] is True
    assert len(byt_food_safety["shortLabel"]) >= 30
    # Cổng Bộ Y tế nộp tại SỞ Y tế (dược 1.014104, đăng ký hành nghề 1.012275, điều chỉnh GPHN chuyển
    # tiếp 1.012292, cấp mới GPHN chuyển tiếp 1.012289): DVCQG chọn Tỉnh rồi
    # gạt toggle "Sở", sau đó cổng mở hộp thoại "Chọn trường hợp giải quyết" như Bộ Xây dựng →
    # dùng luồng chung "xay-dung".
    for key in ("cap-lai-dieu-chinh-gcn-du-dieu-kien-kinh-doanh-duoc-so-y-te", "dang-ky-hanh-nghe",
                "dieu-chinh-giay-phep-hanh-nghe-chuyen-tiep", "cap-moi-giay-phep-hanh-nghe-chuyen-tiep",
                "cap-moi-giay-phep-hoat-dong-kham-benh-chua-benh", "cap-lai-giay-phep-hanh-nghe-truoc-2024",
                "dieu-chinh-giay-phep-hoat-dong-kcb", "cap-chung-chi-hanh-nghe-duoc",
                "cap-lai-chung-chi-hanh-nghe-duoc", "cong-bo-co-so-du-dieu-kien-tiem-chung", "cap-gcn-du-dieu-kien-kinh-doanh-duoc-so-y-te",
                "tham-dinh-danh-gia-thuc-hanh-tot-co-so-phan-phoi-thuoc"):
        byt_so = procedures.pop(key)
        assert byt_so["flowProfile"] == "xay-dung", key
        assert byt_so["agencyProvinceOnly"] is True, key
        assert byt_so["agencySoFirst"] is True, key
        assert byt_so["agencyDeptLabel"] == "Sở Y tế", key
        assert byt_so["maePortal"] is True, key
        assert byt_so["maeDialogChoice"]["enabled"] is True, key
        assert byt_so["wizard"]["declarationStep"] == 1, key
        assert byt_so["wizard"]["attachmentStep"] == 2, key
    # Trợ cấp xã hội hàng tháng: cùng cổng Bộ Y tế, cùng cách chọn cơ quan với hưu trí, nhưng bảng
    # thành phần hồ sơ là bảng NHIỀU DÒNG tích chọn → không được dồn hết tệp vào một dòng.
    byt_allowance = procedures.pop("tro-cap-xa-hoi-hang-thang")
    assert byt_allowance.get("flowProfile") is None
    assert byt_allowance["needsAgencySelect"] is True
    assert "agencyProvinceOnly" not in byt_allowance
    assert "agencySoFirst" not in byt_allowance
    assert "maePortal" not in byt_allowance
    assert byt_allowance["wizard"] == byt_pension["wizard"]
    assert byt_allowance["hasAttachmentStep"] is True
    assert "hideRepeatableHint" not in byt_allowance
    assert byt_allowance["detect"]["urlScope"] == ["dichvucongbyt.moh.gov.vn"]
    # Tên hai thủ tục gần trùng: dấu hiệu nhận trang phải là cụm CHỈ thủ tục này có.
    assert byt_allowance["detect"]["textIncludes"] == ["chăm sóc, nuôi dưỡng hàng tháng"]
    # Bản NĐ 335 (1.116909) của trợ cấp xã hội: cùng khung, bảng 2 dòng (không dồn tệp); tên gần trùng
    # nên dấu hiệu nhận trang của mỗi bên KHÔNG được khớp nhãn bên kia.
    byt_allowance_335 = procedures.pop("thuc-hien-tro-cap-xa-hoi-nhan-cham-soc-nuoi-duong-hang-thang")
    assert byt_allowance_335.get("flowProfile") is None
    assert byt_allowance_335["needsAgencySelect"] is True
    assert "agencyProvinceOnly" not in byt_allowance_335 and "agencySoFirst" not in byt_allowance_335
    assert byt_allowance_335["wizard"] == byt_pension["wizard"]
    assert byt_allowance_335["hasAttachmentStep"] is True
    assert "hideRepeatableHint" not in byt_allowance_335
    assert byt_allowance_335["detect"]["urlIncludes"][0] == "maThuTuc=1.116909"
    for marker, other in ((byt_allowance_335, byt_allowance), (byt_allowance, byt_allowance_335)):
        phrase = marker["detect"]["textIncludes"][0].lower()
        assert phrase in marker["label"].lower()
        assert phrase not in other["label"].lower(), "dấu hiệu nhận trang trùng sang thủ tục kia"
    assert byt_allowance_335["shortLabel"] != byt_allowance["shortLabel"]
    assert len(byt_allowance_335["shortLabel"]) >= 30
    # Tiếp nhận đối tượng cần bảo vệ khẩn cấp (1.116908, NĐ 335): cùng khung 1.116909, bảng 2 dòng (Tờ khai
    # Mẫu 04 / Biên bản tiếp nhận) nên không dồn tệp; dấu hiệu nhận trang không trùng hai thủ tục trợ cấp.
    byt_emergency = procedures.pop("tiep-nhan-doi-tuong-can-bao-ve-khan-cap-vao-co-so-tro-giup-xa-hoi")
    assert byt_emergency.get("flowProfile") is None
    assert byt_emergency["needsAgencySelect"] is True
    assert "agencyProvinceOnly" not in byt_emergency and "agencySoFirst" not in byt_emergency
    assert byt_emergency["wizard"] == byt_allowance_335["wizard"]
    assert byt_emergency["bxdFlow"] == byt_allowance_335["bxdFlow"]
    assert byt_emergency["hasAttachmentStep"] is True
    assert "hideRepeatableHint" not in byt_emergency
    assert byt_emergency["detect"]["urlScope"] == ["dichvucongbyt.moh.gov.vn"]
    assert byt_emergency["detect"]["urlIncludes"][0] == "maThuTuc=1.116908"
    phrase = byt_emergency["detect"]["textIncludes"][0].lower()
    assert phrase in byt_emergency["label"].lower()
    for other in (byt_allowance, byt_allowance_335):
        assert phrase not in other["label"].lower(), "dấu hiệu nhận trang trùng sang thủ tục kia"
    assert len(byt_emergency["shortLabel"]) >= 30
    # Tiếp nhận đối tượng bảo trợ xã hội có hoàn cảnh đặc biệt khó khăn (1.116907): cùng form + Tờ khai Mẫu 04 với
    # 1.116908, bảng một dòng tờ khai; hai bên nhận trang bằng cụm không trùng nhãn bên kia.
    byt_hardship = procedures.pop("tiep-nhan-doi-tuong-bao-tro-xa-hoi-co-hoan-canh-dac-biet-kho-khan-vao-co-so-tro-giup-xa-hoi")
    assert byt_hardship.get("flowProfile") is None
    assert byt_hardship["needsAgencySelect"] is True
    assert "agencyProvinceOnly" not in byt_hardship and "agencySoFirst" not in byt_hardship
    assert byt_hardship["wizard"] == byt_emergency["wizard"]
    assert byt_hardship["bxdFlow"] == byt_emergency["bxdFlow"]
    assert byt_hardship["hasAttachmentStep"] is True
    assert byt_hardship["detect"]["urlScope"] == ["dichvucongbyt.moh.gov.vn"]
    assert byt_hardship["detect"]["urlIncludes"][0] == "maThuTuc=1.116907"
    for marker, other in ((byt_hardship, byt_emergency), (byt_emergency, byt_hardship)):
        marker_phrase = marker["detect"]["textIncludes"][0].lower()
        assert marker_phrase in marker["label"].lower()
        assert marker_phrase not in other["label"].lower(), "dấu hiệu nhận trang trùng sang thủ tục kia"
    assert byt_hardship["shortLabel"] != byt_emergency["shortLabel"]
    assert len(byt_hardship["shortLabel"]) >= 30
    # Hỗ trợ mai táng: cùng khung hưu trí, bảng CHỈ MỘT DÒNG nên vẫn dồn tệp (hideRepeatableHint).
    byt_funeral = procedures.pop("ho-tro-mai-tang-huu-tri-xa-hoi")
    assert byt_funeral.get("flowProfile") is None
    assert byt_funeral["needsAgencySelect"] is True
    assert byt_funeral["wizard"] == byt_pension["wizard"]
    assert byt_funeral["hideRepeatableHint"] is True
    # Mai táng cho đối tượng BẢO TRỢ xã hội: cùng khung, chỉ khác nhóm đối tượng.
    byt_funeral_social = procedures.pop("ho-tro-mai-tang-1116910")
    assert byt_funeral_social.get("flowProfile") is None
    assert byt_funeral_social["needsAgencySelect"] is True
    assert byt_funeral_social["wizard"] == byt_pension["wizard"]
    assert byt_funeral_social["hideRepeatableHint"] is True
    # Ba nhãn dùng chung chữ với nhau ("trợ cấp hưu trí xã hội" / "mai táng") → dấu hiệu nhận trang
    # phải ghép đủ cả hai vế, nếu không hai thủ tục mai táng nhận nhầm sang nhau.
    assert byt_funeral["detect"]["textIncludes"] == ["mai táng đối với đối tượng hưởng trợ cấp hưu trí"]
    assert byt_funeral_social["detect"]["textIncludes"] == ["mai táng cho đối tượng bảo trợ xã hội"]
    for marker in (byt_funeral, byt_funeral_social):
        other = byt_funeral_social if marker is byt_funeral else byt_funeral
        phrase = marker["detect"]["textIncludes"][0].lower()
        assert phrase in marker["label"].lower()
        assert phrase not in other["label"].lower(), "dấu hiệu nhận trang trùng sang thủ tục kia"
    assert "mai táng" not in byt_pension["label"]
    # Tên hiển thị trên danh sách phải nói RÕ nhóm đối tượng, không rút gọn thành "Hỗ trợ mai táng".
    for entry in (byt_funeral, byt_funeral_social, byt_allowance, byt_pension):
        assert len(entry["shortLabel"]) >= 30, entry["shortLabel"]
    assert byt_funeral["shortLabel"] != byt_funeral_social["shortLabel"]
    # Xác định mức độ khuyết tật: CÙNG cổng nhưng bước đính kèm là các Ô CỐ ĐỊNH (fixed-slot của
    # pipelines/khuyet_tat) → dồn hết tệp vào một ô là sai ô, nên KHÔNG được bật hideRepeatableHint.
    byt_disability = procedures.pop("xac-dinh-muc-do-khuyet-tat")
    assert byt_disability.get("flowProfile") is None
    assert byt_disability["needsAgencySelect"] is True
    assert byt_disability["wizard"] == byt_pension["wizard"]
    assert "hideRepeatableHint" not in byt_disability
    assert byt_disability["supportsSplitDocuments"] is True  # PDF gộp cắt theo trang, mỗi giấy vào đúng ô
    assert byt_disability["detect"]["urlIncludes"][0] == "maThuTuc=1.001699"
    assert len(byt_disability["shortLabel"]) >= 30
    # Đổi, cấp lại Giấy xác nhận khuyết tật: CÙNG eForm Mẫu số 01 nhưng bảng thành phần hồ sơ chỉ
    # MỘT dòng → ngược với thủ tục trên, phải bật hideRepeatableHint.
    byt_disability_reissue = procedures.pop("doi-cap-lai-giay-xac-nhan-khuyet-tat")
    assert byt_disability_reissue.get("flowProfile") is None
    assert byt_disability_reissue["needsAgencySelect"] is True
    assert byt_disability_reissue["wizard"] == byt_pension["wizard"]
    assert byt_disability_reissue["hideRepeatableHint"] is True
    assert byt_disability_reissue["detect"]["urlIncludes"][0] == "maThuTuc=1.001653"
    reissue_phrase = byt_disability_reissue["detect"]["textIncludes"][0].lower()
    assert reissue_phrase in byt_disability_reissue["label"].lower()
    assert reissue_phrase not in byt_disability["label"].lower(), "dấu hiệu nhận trang trùng sang thủ tục kia"
    assert byt_disability_reissue["shortLabel"] != byt_disability["shortLabel"]
    # Bộ Nội vụ: chọn cơ quan HAI BƯỚC — DVCQG bật "Sở" (agencySoFirst) rồi hộp thoại cổng bộ
    # (maePortal) chọn Sở Nội vụ; hộp thoại không có trường hợp giải quyết nên KHÔNG có variants.
    moha_move = procedures.pop("di-chuyen-ho-so-nguoi-huong-tro-cap")
    assert moha_move.get("flowProfile") is None
    assert moha_move["needsAgencySelect"] is True
    assert moha_move["agencyProvinceOnly"] is True and moha_move["agencySoFirst"] is True
    assert moha_move["maePortal"] is True and moha_move["agencyDeptLabel"] == "Sở Nội vụ"
    assert "variants" not in moha_move
    assert "hideRepeatableHint" not in moha_move
    # CÙNG cổng Bộ Nội vụ nhưng giải quyết ở CẤP XÃ: DVCQG chọn đủ Tỉnh + Xã (không
    # agencyProvinceOnly/agencySoFirst), hộp thoại cổng bộ gạt radio "Phường/Xã".
    # Chi tiết hành vi cấp xã nằm ở test_mae_agency_cap_xa.py; ở đây chỉ chốt hình dạng entry.
    # ATTP nông, lâm, thủy sản (Bộ NN&MT, 2.001827) cùng khuôn cấp xã trên trang MAE.
    # Sửa đổi thông tin hồ sơ người có công: cùng khuôn cấp Sở với di chuyển hồ sơ.
    moha_edit = procedures.pop("sua-doi-thong-tin-ho-so-nguoi-co-cong")
    for field in ("needsAgencySelect", "agencyProvinceOnly", "agencySoFirst", "maePortal", "agencyDeptLabel",
                  "wizard"):
        assert moha_edit[field] == moha_move[field], field
    assert moha_edit.get("flowProfile") is None and "maeAgencyLevel" not in moha_edit
    for moha_ward_key in ("uu-dai-ncc-tu-tran", "tro-cap-tho-cung-liet-si", "cap-gcn-attp-nong-lam-thuy-san",
                          "cap-lai-to-quoc-ghi-cong", "cap-bo-sung-cap-lai-giay-chung-nhan-nguoi-co-cong",
                          "bo-sung-than-nhan-liet-si", "tham-vieng-mo-liet-si", "giai-quyet-che-do-khang-chien",
                          "mai-tang-dan-cong-hoa-tuyen", "ho-tro-co-so-san-xuat-thiet-hai-dich-benh-dong-vat",
                          "hoa-giai-tranh-chap-dat-dai", "cong-nhan-che-do-khang-chien-nhiem-chat-doc-hoa-hoc",
                          "giai-quyet-che-do-mai-tang-cuu-chien-binh-2002307", "cap-giay-xac-nhan-than-nhan-nguoi-co-cong",
                          "giai-quyet-che-do-mai-tang-thanh-nien-xung-phong-thoi-ky-chong-phap",
                          "giai-quyet-che-do-tro-cap-uu-dai-than-nhan-liet-si",
                          "giai-quyet-che-do-ho-tro-theo-hoc-dai-hoc"):
        moha_ward = procedures.pop(moha_ward_key)
        assert moha_ward.get("flowProfile") is None
        assert moha_ward["needsAgencySelect"] is True
        assert "agencyProvinceOnly" not in moha_ward and "agencySoFirst" not in moha_ward
        assert moha_ward["maePortal"] is True and moha_ward["maeAgencyLevel"] == "ward"
        assert "agencyDeptLabel" not in moha_ward, "cấp xã thì không có tên Sở để đọc"
        assert moha_ward["wizard"] == moha_move["wizard"]
        assert "variants" not in moha_ward
        assert "hideRepeatableHint" not in moha_ward
        assert len(moha_ward["shortLabel"]) >= 30
    # HkdOnline nhánh THAY ĐỔI: cùng cổng với thành lập mới nhưng workflow "change"
    # (wizard 4 bước + pageOrder động), không dùng profile tư pháp.
    business_change = procedures.pop("dang-ky-thay-doi-noi-dung-ho-kinh-doanh")
    assert business_change.get("flowProfile") is None
    assert business_change["businessWorkflow"] == "change"
    assert len(business_change["pages"]) == 7
    # Chấm dứt hoạt động: CÙNG wizard "Chọn loại đăng ký thay đổi" với nhánh thay đổi (radio
    # DISSOLU) nên cũng dừng ở màn tra cứu mã số; chỉ khác workflow + chỉ có 2 trang phải điền.
    business_dissolution = procedures.pop("cham-dut-hoat-dong-ho-kinh-doanh")
    assert business_dissolution.get("flowProfile") is None
    assert business_dissolution["businessWorkflow"] == "dissolution"
    assert len(business_dissolution["pages"]) == 2
    # Tạm ngừng (radio SUSPEN) đi chung wizard với chấm dứt; cấp lại GCN rẽ ngay ở màn chọn loại
    # đăng ký (radio REI). Cả hai dừng ở màn tra cứu mã số, chỉ 2 trang phải điền.
    for business_key, workflow in (("tam-ngung-kinh-doanh", "suspension"),
                                   ("cap-lai-cap-doi-gcn-ho-kinh-doanh", "reissue")):
        business_two_page = procedures.pop(business_key)
        assert business_two_page.get("flowProfile") is None
        assert business_two_page["businessWorkflow"] == workflow
        assert len(business_two_page["pages"]) == 2
    # Cổng tỉnh Bắc Ninh (Liferay eForm 2 tab cùng trang): không profile tư pháp, không wizard;
    # tỉnh chọn cố định Bắc Ninh + toggle "Sở" (agencySoFirst), điền xong tự đính kèm ngay.
    for bn_key in ("dang-ky-bien-phap-bao-dam-bac-ninh", "xoa-dang-ky-bien-phap-bao-dam-bac-ninh",
                   "dinh-chinh-gcn-da-cap-bac-ninh", "dang-ky-bien-dong-dat-dai-bac-ninh",
                   "tach-hop-thua-dat-bac-ninh", "cap-doi-gcn-bac-ninh",
                   "dang-ky-bien-dong-chuyen-nhuong-bac-ninh"):
        bn_secured = procedures.pop(bn_key)
        assert bn_secured.get("flowProfile") is None
        assert bn_secured["samePageAttach"] is True
        assert bn_secured["agencyProvince"] == "Bắc Ninh"
        assert bn_secured["agencyProvinceOnly"] is True
        assert bn_secured["agencySoFirst"] is True
        assert "wizard" not in bn_secured and "maePortal" not in bn_secured
    # 1.115470: ke_khai_links chỉ provinceOnlyAgency (không selectSo) → không gạt toggle "Sở".
    bn_thoa_thuan = procedures.pop("dang-ky-bien-dong-thoa-thuan-bac-ninh")
    assert bn_thoa_thuan["samePageAttach"] is True
    assert bn_thoa_thuan["agencyProvince"] == "Bắc Ninh"
    assert bn_thoa_thuan["agencyProvinceOnly"] is True
    assert not bn_thoa_thuan.get("agencySoFirst")
    assert "wizard" not in bn_thoa_thuan and "maePortal" not in bn_thoa_thuan
    # 1.115443: ke_khai_links không provinceOnlyAgency / selectSo → chọn đủ Tỉnh + Phường/Xã.
    bn_lan_dau = procedures.pop("dang-ky-dat-dai-lan-dau-bac-ninh")
    assert bn_lan_dau["samePageAttach"] is True
    assert bn_lan_dau["agencyProvince"] == "Bắc Ninh"
    assert bn_lan_dau["needsAgencySelect"] is True
    assert not bn_lan_dau.get("agencyProvinceOnly")
    assert not bn_lan_dau.get("agencySoFirst")
    assert "wizard" not in bn_lan_dau and "maePortal" not in bn_lan_dau
    # 1.115447: ke_khai_links cũng không provinceOnlyAgency / selectSo → chọn đủ Tỉnh + Phường/Xã.
    bn_thu_hoi = procedures.pop("thu-hoi-gcn-cap-sai-bac-ninh")
    assert bn_thu_hoi["samePageAttach"] is True
    assert bn_thu_hoi["agencyProvince"] == "Bắc Ninh"
    assert bn_thu_hoi["needsAgencySelect"] is True
    assert not bn_thu_hoi.get("agencyProvinceOnly")
    assert not bn_thu_hoi.get("agencySoFirst")
    assert "wizard" not in bn_thu_hoi and "maePortal" not in bn_thu_hoi
    # 1.115446: ke_khai_links cũng không provinceOnlyAgency / selectSo → chọn đủ Tỉnh + Phường/Xã.
    bn_sai_sot = procedures.pop("dinh-chinh-sai-sot-bac-ninh")
    assert bn_sai_sot["samePageAttach"] is True
    assert bn_sai_sot["agencyProvince"] == "Bắc Ninh"
    assert bn_sai_sot["needsAgencySelect"] is True
    assert not bn_sai_sot.get("agencyProvinceOnly")
    assert not bn_sai_sot.get("agencySoFirst")
    assert "wizard" not in bn_sai_sot and "maePortal" not in bn_sai_sot
    # 1.115438: ke_khai_links cũng không provinceOnlyAgency / selectSo → chọn đủ Tỉnh + Phường/Xã.
    bn_giao_thue = procedures.pop("giao-thue-chuyen-muc-dich-dat-bac-ninh")
    assert bn_giao_thue["samePageAttach"] is True
    assert bn_giao_thue["agencyProvince"] == "Bắc Ninh"
    assert bn_giao_thue["needsAgencySelect"] is True
    assert not bn_giao_thue.get("agencyProvinceOnly")
    assert not bn_giao_thue.get("agencySoFirst")
    assert "wizard" not in bn_giao_thue and "maePortal" not in bn_giao_thue
    # 1.014589: attach-only (cổng tự điền nhân thân từ VNeID), chọn đủ Tỉnh + Phường/Xã.
    bn_cao_tuoi = procedures.pop("ho-tro-nguoi-cao-tuoi-bac-ninh")
    assert bn_cao_tuoi["mode"] == "attach"
    assert bn_cao_tuoi["samePageAttach"] is True
    assert bn_cao_tuoi["agencyProvince"] == "Bắc Ninh"
    assert bn_cao_tuoi["needsAgencySelect"] is True
    assert not bn_cao_tuoi.get("agencyProvinceOnly")
    assert not bn_cao_tuoi.get("agencySoFirst")
    assert "wizard" not in bn_cao_tuoi and "maePortal" not in bn_cao_tuoi
    # 1.115148 (11/12): attach-only như 1.014589, khối ủy quyền = chủ hồ sơ, chọn đủ Tỉnh + Phường/Xã.
    bn_tien_sdd = procedures.pop("tinh-tien-su-dung-dat-nd-50-2026-bac-ninh")
    assert bn_tien_sdd["mode"] == "attach"
    assert bn_tien_sdd["samePageAttach"] is True
    assert bn_tien_sdd["agencyProvince"] == "Bắc Ninh"
    assert bn_tien_sdd["needsAgencySelect"] is True
    assert not bn_tien_sdd.get("agencyProvinceOnly")
    assert not bn_tien_sdd.get("agencySoFirst")
    assert "wizard" not in bn_tien_sdd and "maePortal" not in bn_tien_sdd
    # 1.014582: điền đơn (bn-input theo NAME element_757xx) + đính kèm, chọn đủ Tỉnh + Phường/Xã.
    bn_hoa_tang = procedures.pop("ho-tro-chi-phi-hoa-tang-bac-ninh")
    assert bn_hoa_tang["mode"] == "agent"
    assert bn_hoa_tang["samePageAttach"] is True
    assert bn_hoa_tang["agencyProvince"] == "Bắc Ninh"
    assert bn_hoa_tang["needsAgencySelect"] is True
    assert not bn_hoa_tang.get("agencyProvinceOnly")
    assert not bn_hoa_tang.get("agencySoFirst")
    assert "wizard" not in bn_hoa_tang and "maePortal" not in bn_hoa_tang
    # 1.014632: điền đơn Mẫu 02 (bn-input theo NAME element_762xx) + đính kèm, chọn đủ Tỉnh + Phường/Xã.
    bn_noxh = procedures.pop("dang-ky-nha-o-xa-hoi-bac-ninh")
    assert bn_noxh["mode"] == "agent"
    assert bn_noxh["samePageAttach"] is True
    assert bn_noxh["agencyProvince"] == "Bắc Ninh"
    assert bn_noxh["needsAgencySelect"] is True
    assert bn_noxh["detect"]["urlScope"] == ["dichvucong.bacninh.gov.vn"]
    assert not bn_noxh.get("agencyProvinceOnly")
    assert not bn_noxh.get("agencySoFirst")
    assert "wizard" not in bn_noxh and "maePortal" not in bn_noxh
    # 1.115476: cùng thủ tục đính chính 1.115436 nhưng như 1.115470 — chỉ chọn Tỉnh, không gạt "Sở".
    bn_dinh_chinh_476 = procedures.pop("dinh-chinh-gcn-da-cap-1115476-bac-ninh")
    assert bn_dinh_chinh_476["samePageAttach"] is True
    assert bn_dinh_chinh_476["agencyProvince"] == "Bắc Ninh"
    assert bn_dinh_chinh_476["agencyProvinceOnly"] is True
    assert not bn_dinh_chinh_476.get("agencySoFirst")
    assert bn_dinh_chinh_476["provinceOnly"] == ["bacninh"]
    assert "wizard" not in bn_dinh_chinh_476 and "maePortal" not in bn_dinh_chinh_476
    # 1.115465 cấp lại GCN do bị mất: như 1.115476 (chỉ chọn Tỉnh, không gạt "Sở") + khối ủy quyền = chủ hồ sơ.
    bn_cap_lai = procedures.pop("cap-lai-giay-chung-nhan-do-bi-mat-bac-ninh")
    assert bn_cap_lai.get("flowProfile") is None
    assert bn_cap_lai["samePageAttach"] is True
    assert bn_cap_lai["agencyProvince"] == "Bắc Ninh"
    assert bn_cap_lai["agencyProvinceOnly"] is True
    assert not bn_cap_lai.get("agencySoFirst")
    assert bn_cap_lai["provinceOnly"] == ["bacninh"]
    assert bn_cap_lai["bacNinhAuthorizedPerson"]["subjectOption"] == "Cá nhân khác là Công dân Việt Nam"
    assert "wizard" not in bn_cap_lai and "maePortal" not in bn_cap_lai
    # 1.011442 đăng ký thay đổi BPBĐ: như đăng ký / xóa (chọn Tỉnh + gạt "Sở"); khối ủy quyền mặc định "Doanh nghiệp"
    # (ngân hàng cấp Giấy giới thiệu).
    bn_thay_doi = procedures.pop("dang-ky-thay-doi-bien-phap-bao-dam-bac-ninh")
    assert bn_thay_doi.get("flowProfile") is None
    assert bn_thay_doi["samePageAttach"] is True
    assert bn_thay_doi["agencyProvince"] == "Bắc Ninh"
    assert bn_thay_doi["agencyProvinceOnly"] is True and bn_thay_doi["agencySoFirst"] is True
    assert bn_thay_doi["provinceOnly"] == ["bacninh"]
    assert bn_thay_doi["bacNinhAuthorizedPerson"]["subjectOption"] == "Doanh nghiệp"
    assert "wizard" not in bn_thay_doi and "maePortal" not in bn_thay_doi
    # 1.115460 đổi tên / thay đổi thông tin người SDĐ: tích Sở như 1.011442 (chọn Tỉnh + gạt "Sở"); khối ủy quyền = chủ hồ
    # sơ như 1.115465.
    bn_doi_ten = procedures.pop("dang-ky-bien-dong-doi-ten-nguoi-su-dung-dat-bac-ninh")
    assert bn_doi_ten.get("flowProfile") is None
    assert bn_doi_ten["samePageAttach"] is True
    assert bn_doi_ten["agencyProvince"] == "Bắc Ninh"
    assert bn_doi_ten["agencyProvinceOnly"] is True and bn_doi_ten["agencySoFirst"] is True
    assert bn_doi_ten["provinceOnly"] == ["bacninh"]
    assert bn_doi_ten["bacNinhAuthorizedPerson"]["subjectOption"] == "Cá nhân khác là Công dân Việt Nam"
    assert "wizard" not in bn_doi_ten and "maePortal" not in bn_doi_ten
    # 1.115462 xác nhận tiếp tục sử dụng đất nông nghiệp: chép thẻ 1.115460 (tích Sở, khối ủy quyền = chủ hồ sơ).
    bn_dat_nn = procedures.pop("xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-bac-ninh")
    assert bn_dat_nn.get("flowProfile") is None
    assert bn_dat_nn["samePageAttach"] is True
    assert bn_dat_nn["agencyProvince"] == "Bắc Ninh"
    assert bn_dat_nn["agencyProvinceOnly"] is True and bn_dat_nn["agencySoFirst"] is True
    assert bn_dat_nn["provinceOnly"] == ["bacninh"]
    assert bn_dat_nn["bacNinhAuthorizedPerson"]["subjectOption"] == "Cá nhân khác là Công dân Việt Nam"
    assert "wizard" not in bn_dat_nn and "maePortal" not in bn_dat_nn
    # 1.115474 đăng ký tài sản gắn liền với thửa đất đã cấp GCN: chép thẻ 1.115460 (tích Sở, ủy quyền đất đai = khối
    # doiTuongKhac* là chủ hồ sơ, trợ lý tự hỏi có người được ủy quyền không).
    bn_tai_san = procedures.pop("dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-bac-ninh")
    assert bn_tai_san.get("flowProfile") is None
    assert bn_tai_san["samePageAttach"] is True and bn_tai_san["supportsSplitDocuments"] is True
    assert bn_tai_san["agencyProvince"] == "Bắc Ninh"
    assert bn_tai_san["agencyProvinceOnly"] is True and bn_tai_san["agencySoFirst"] is True
    assert bn_tai_san["provinceOnly"] == ["bacninh"]
    assert bn_tai_san["bacNinhAuthorizedPerson"]["subjectOption"] == "Cá nhân khác là Công dân Việt Nam"
    assert bn_tai_san["bacNinhAuthorizedAsk"] is True
    assert "wizard" not in bn_tai_san and "maePortal" not in bn_tai_san

    # Đăng ký tạm trú (Cổng DVC Bộ Công an): một trang, đính kèm cùng trang, hỏi trước khi đính.
    bca_tam_tru = procedures.pop("dang-ky-tam-tru")
    assert bca_tam_tru.get("flowProfile") is None
    assert bca_tam_tru["bcaPortal"] is True and bca_tam_tru["samePageAttach"] is True
    assert bca_tam_tru["askBeforeAttach"] is True
    assert "wizard" not in bca_tam_tru and "maePortal" not in bca_tam_tru
    # Xóa đăng ký tạm trú: CÙNG trang tạm trú (TT=TAMTRU_06), cùng khuôn cổng + ô cam kết + đính kèm cùng trang, hỏi
    # trước khi đính (20/11/2026).
    bca_xoa_tam_tru = procedures.pop("xoa-dang-ky-tam-tru")
    for field in ("flowProfile", "bcaPortal", "submitCommitCheckbox", "samePageAttach", "askBeforeAttach",
                  "hasAttachmentStep", "docsAdjustRefill", "wizard", "maePortal", "provinceOnly"):
        assert bca_xoa_tam_tru.get(field) == bca_tam_tru.get(field), field
    assert bca_xoa_tam_tru["supportsSplitDocuments"] is True
    assert bca_xoa_tam_tru["detect"]["urlIncludes"] == ["TT=TAMTRU_06"]
    # Đăng ký thường trú (Cổng DVC Bộ Công an): như tạm trú — một trang, đính kèm cùng trang, hỏi trước khi đính.
    bca_thuong_tru = procedures.pop("dang-ky-thuong-tru")
    assert bca_thuong_tru.get("flowProfile") is None
    assert bca_thuong_tru["bcaPortal"] is True and bca_thuong_tru["samePageAttach"] is True
    assert bca_thuong_tru["askBeforeAttach"] is True and bca_thuong_tru["submitCommitCheckbox"] == "chkRULE"
    assert "wizard" not in bca_thuong_tru and "maePortal" not in bca_thuong_tru
    # Điều chỉnh thông tin về cư trú: CÙNG trang thường trú (TT=THUONGTRU_08), cùng khuôn luồng + cùng cờ extension.
    bca_dieu_chinh = procedures.pop("dieu-chinh-thong-tin-ve-cu-tru")
    for field in ("flowProfile", "bcaPortal", "requiresCapability", "samePageAttach", "askBeforeAttach",
                  "submitCommitCheckbox", "wizard", "maePortal", "provinceOnly"):
        assert bca_dieu_chinh.get(field) == bca_thuong_tru.get(field), field
    assert bca_dieu_chinh["detect"]["urlIncludes"] == ["TT=THUONGTRU_08"]
    # Xác nhận thông tin về cư trú: CÙNG trang thường trú (TT=THUONGTRU_09), cùng khuôn luồng + cùng cờ extension; đính
    # kèm cùng trang, điền xong hỏi rồi mới đính như tách hộ (ảnh user 24/11/2026).
    bca_xac_nhan = procedures.pop("xac-nhan-thong-tin-ve-cu-tru")
    for field in ("flowProfile", "bcaPortal", "requiresCapability", "samePageAttach", "askBeforeAttach",
                  "submitCommitCheckbox", "wizard", "maePortal", "provinceOnly"):
        assert bca_xac_nhan.get(field) == bca_thuong_tru.get(field), field
    assert bca_xac_nhan["hasAttachmentStep"] is True
    assert bca_xac_nhan["detect"]["urlIncludes"] == ["TT=THUONGTRU_09"]
    # Tách hộ: CÙNG trang thường trú (TT=THUONGTRU_05), cùng khuôn luồng + cùng cờ extension như điều chỉnh (điền xong
    # hỏi rồi mới đính kèm cùng trang — user 20/11/2026).
    bca_tach_ho = procedures.pop("tach-ho")
    for field in ("flowProfile", "bcaPortal", "requiresCapability", "samePageAttach", "askBeforeAttach",
                  "submitCommitCheckbox", "wizard", "maePortal", "provinceOnly"):
        assert bca_tach_ho.get(field) == bca_thuong_tru.get(field), field
    assert bca_tach_ho["detect"]["urlIncludes"] == ["TT=THUONGTRU_05"]
    # Xóa đăng ký thường trú: CÙNG trang thường trú (TT=THUONGTRU_02), cùng khuôn luồng + cùng cờ extension như tách
    # hộ; hỏi Trường hợp bằng nút như xóa tạm trú (24/11/2026).
    bca_xoa_thuong_tru = procedures.pop("xoa-dang-ky-thuong-tru")
    for field in ("flowProfile", "bcaPortal", "requiresCapability", "samePageAttach", "askBeforeAttach",
                  "submitCommitCheckbox", "docsAdjustRefill", "wizard", "maePortal", "provinceOnly"):
        assert bca_xoa_thuong_tru.get(field) == bca_tach_ho.get(field), field
    assert bca_xoa_thuong_tru["detect"]["urlIncludes"] == ["TT=THUONGTRU_02"]
    assert bca_xoa_thuong_tru["bcaCase"]["selectId"] == bca_xoa_tam_tru["bcaCase"]["selectId"]
    # Thông báo lưu trú (Cổng DVC Bộ Công an): một trang, không có mục đính kèm, người lưu trú thêm qua modal.
    bca_luu_tru = procedures.pop("thong-bao-luu-tru")
    assert bca_luu_tru.get("flowProfile") is None
    assert bca_luu_tru["bcaPortal"] is True and bca_luu_tru["bcaGuestList"] is True
    assert bca_luu_tru["hasAttachmentStep"] is False and "samePageAttach" not in bca_luu_tru
    assert "wizard" not in bca_luu_tru and "maePortal" not in bca_luu_tru
    # Cấp đổi thẻ căn cước (Cổng DVC Bộ Công an): một trang, không có mục đính kèm, cơ quan Công an tỉnh → xã.
    bca_can_cuoc = procedures.pop("cap-doi-the-can-cuoc")
    assert bca_can_cuoc.get("flowProfile") is None
    assert bca_can_cuoc["bcaPortal"] is True and bca_can_cuoc["requiresCapability"] == "supportsBcaCanCuoc"
    assert bca_can_cuoc["hasAttachmentStep"] is False and "samePageAttach" not in bca_can_cuoc
    assert "wizard" not in bca_can_cuoc and "maePortal" not in bca_can_cuoc
    # Cấp thẻ căn cước cho người dưới 14 tuổi (Cổng DVC Bộ Công an): cùng khuôn cấp đổi, cha/mẹ kê khai thay.
    bca_duoi_14 = procedures.pop("cap-the-can-cuoc-duoi-14-tuoi")
    for field in ("flowProfile", "bcaPortal", "bcaAgencyFromDocs", "requiresCapability", "hasAttachmentStep",
                  "samePageAttach", "wizard", "maePortal", "provinceOnly"):
        assert bca_duoi_14.get(field) == bca_can_cuoc.get(field), field
    # Cấp thẻ căn cước cho người từ đủ 14 tuổi (Cổng DVC Bộ Công an): cùng khuôn dưới 14 tuổi.
    bca_tu_14 = procedures.pop("cap-the-can-cuoc-tu-du-14-tuoi")
    for field in ("flowProfile", "bcaPortal", "bcaAgencyFromDocs", "requiresCapability", "hasAttachmentStep",
                  "samePageAttach", "wizard", "maePortal", "provinceOnly"):
        assert bca_tu_14.get(field) == bca_duoi_14.get(field), field
    # Cấp lại thẻ căn cước: CÙNG trang với cấp đổi (chỉ khác TT=CAP_LAI), cùng khuôn luồng.
    bca_cap_lai = procedures.pop("cap-lai-the-can-cuoc")
    for field in ("flowProfile", "bcaPortal", "bcaAgencyFromDocs", "requiresCapability", "hasAttachmentStep",
                  "samePageAttach", "wizard", "maePortal", "provinceOnly"):
        assert bca_cap_lai.get(field) == bca_can_cuoc.get(field), field
    assert bca_cap_lai["detect"]["urlScope"] == bca_can_cuoc["detect"]["urlScope"]
    assert bca_cap_lai["detect"]["urlIncludes"] == ["TT=CAP_LAI"]
    # Đăng ký xe lần đầu (cổng dichvucong.bocongan.gov.vn, eForm Nth — KHÔNG phải cổng căn cước): luồng chung một trang;
    # từ 24/11 bước đính kèm là ba ô ảnh đầu trang (bcaPagePhotos, cờ extension supportsBcaPagePhotos); toàn quốc.
    bca_xe = procedures.pop("dang-ky-xe-lan-dau-san-xuat-lap-rap-trong-nuoc")
    assert bca_xe.get("flowProfile") is None and bca_xe["requiresCapability"] == "supportsBcaPagePhotos"
    assert bca_xe["hasAttachmentStep"] is True and bca_xe["bcaPagePhotos"] is True
    assert "bcaPortal" not in bca_xe and "provinceOnly" not in bca_xe
    assert "wizard" not in bca_xe and "maePortal" not in bca_xe and "needsAgencySelect" not in bca_xe
    assert bca_xe["detect"]["urlScope"] == ["dichvucong.bocongan.gov.vn"]
    # Đăng ký xe lần đầu xe NHẬP KHẨU 1.013066 (20/11): cùng cổng, cùng khuôn trợ lý với xe lắp ráp trong nước (mở thẳng
    # trang chọn trường hợp, luồng trang 1 Lai Châu, cùng cờ extension); detect thêm mã in trên trang.
    bca_xe_nk = procedures.pop("dang-ky-xe-lan-dau-nhap-khau")
    for field in ("flowProfile", "bcaPortal", "wizard", "maePortal", "needsAgencySelect", "provinceOnly",
                  "laiChauFeeStep", "agencyDirectSubmit"):
        assert bca_xe_nk.get(field) == bca_xe.get(field), field
    assert bca_xe_nk["detect"]["urlScope"] == bca_xe["detect"]["urlScope"] and bca_xe_nk["detect"]["codeOnPage"] is True
    # Khác (user 24/11): có bước "Đính kèm giấy tờ" = ba ô ảnh đầu trang kê khai, cùng trang (như thị thực, hỏi trước khi
    # đính), không có bảng Thành phần hồ sơ; cờ extension riêng biết gắn ô ảnh ở bước đính kèm.
    assert bca_xe_nk["hasAttachmentStep"] is True and bca_xe_nk["bcaPagePhotos"] is True
    assert bca_xe_nk["askBeforeAttach"] is True and bca_xe_nk["docsAdjustRefill"] is True
    assert bca_xe_nk["supportsSplitDocuments"] is True and bca_xe_nk["requiresCapability"] == "supportsBcaPagePhotos"
    # Đăng ký sang tên, di chuyển xe 2.000076 (20/11): cùng khuôn trợ lý với xe nhập khẩu (mở thẳng trang chọn trường
    # hợp, luồng trang 1 Lai Châu), nhưng không đính kèm, cờ extension như xe lắp ráp trong nước.
    bca_sang_ten = procedures.pop("dang-ky-sang-ten-di-chuyen-xe-cap-tinh")
    for field in ("flowProfile", "bcaPortal", "wizard", "maePortal", "needsAgencySelect", "provinceOnly",
                  "agencyDirectSubmit"):
        assert bca_sang_ten.get(field) == bca_xe_nk.get(field), field
    # Đăng ký xe lần đầu có bước gắn ô ảnh từ 24/11; sang tên vẫn không đính kèm, cờ extension cũ.
    assert bca_sang_ten["hasAttachmentStep"] is False and bca_sang_ten["requiresCapability"] == "supportsBcaDangKyXe"
    assert bca_sang_ten["detect"]["urlScope"] == bca_xe["detect"]["urlScope"]
    # Thêm: ô "Cơ quan giải quyết hồ sơ" hiện sau khi chọn Loại xe → trợ lý tự chọn theo tỉnh (user 20/11).
    assert {k: v for k, v in bca_sang_ten["laiChauFeeStep"].items()
            if k != "caseAgencyByProvince"} == bca_xe_nk["laiChauFeeStep"]
    assert bca_sang_ten["laiChauFeeStep"]["caseAgencyByProvince"]["afterPick"] is True
    # Thu hồi chứng nhận đăng ký xe, biển số xe 2.001485 (20/11): khuôn trợ lý y hệt sang tên xe (mở thẳng trang chọn
    # trường hợp, luồng trang 1 Lai Châu + tự chọn cơ quan theo tỉnh, cùng cờ extension, không đính kèm).
    bca_thu_hoi = procedures.pop("thu-hoi-chung-nhan-dang-ky-bien-so-xe-cap-tinh")
    for field in ("flowProfile", "bcaPortal", "wizard", "maePortal", "needsAgencySelect", "provinceOnly",
                  "hasAttachmentStep", "requiresCapability", "agencyDirectSubmit", "laiChauFeeStep"):
        assert bca_thu_hoi.get(field) == bca_sang_ten.get(field), field
    assert bca_thu_hoi["detect"]["urlScope"] == bca_xe["detect"]["urlScope"]
    # Thu hồi cấp xã 1.010919 / tại Cục 2.000311 (20/11): cùng mẫu kê khai, pipeline riêng; khuôn trợ lý như xe nhập khẩu
    # (không tự chọn cơ quan theo tỉnh — cơ quan là công an xã / Cục CSGT); không đính kèm như xe lắp ráp trong nước.
    for key in ("thu-hoi-chung-nhan-dang-ky-bien-so-xe-cap-xa", "thu-hoi-chung-nhan-dang-ky-bien-so-xe-tai-cuc"):
        level = procedures.pop(key)
        for field in ("flowProfile", "bcaPortal", "wizard", "maePortal", "needsAgencySelect", "provinceOnly",
                      "agencyDirectSubmit", "laiChauFeeStep"):
            assert level.get(field) == bca_xe_nk.get(field), (key, field)
        for field in ("hasAttachmentStep", "requiresCapability"):
            assert level.get(field) == bca_sang_ten.get(field), (key, field)
        assert level["detect"] == bca_thu_hoi["detect"]
    # Đăng ký mẫu con dấu mới (cùng cổng, cùng khuôn đăng ký xe): mở thẳng trang chọn trường hợp, cờ riêng của extension.
    bca_con_dau = procedures.pop("dang-ky-mau-con-dau")
    for field in ("flowProfile", "bcaPortal", "wizard", "maePortal", "needsAgencySelect", "provinceOnly"):
        assert bca_con_dau.get(field) == bca_xe.get(field), field
    # Khác đăng ký xe: có trang đính kèm (bảng Thành phần hồ sơ eForm Nth), có tách giấy.
    assert bca_con_dau["hasAttachmentStep"] is True and bca_con_dau["supportsSplitDocuments"] is True
    # Trang chọn trường hợp dẫn như đăng ký xe, thêm câu nói rõ phải chọn gì; điền xong nhắc nhận kết quả rồi đính kèm.
    assert {k: v for k, v in bca_con_dau["laiChauFeeStep"].items()
            if k not in ("caseHint", "caseAgencyByProvince")} == bca_xe["laiChauFeeStep"]
    assert bca_con_dau["laiChauFeeStep"]["caseHint"] and bca_con_dau["resultMethodHint"] is True
    assert bca_con_dau["detect"]["urlScope"] == bca_xe["detect"]["urlScope"]
    assert bca_con_dau["requiresCapability"] == "supportsBcaConDau"
    # Cấp hộ chiếu phổ thông (cùng cổng, cùng khuôn mẫu con dấu): có đính kèm + tách, cờ riêng; nơi nhận hộ chiếu điền theo
    # tờ khai nên không nhắc nhận kết quả.
    bca_ho_chieu = procedures.pop("cap-ho-chieu-pho-thong-o-trong-nuoc")
    for field in ("flowProfile", "bcaPortal", "wizard", "maePortal", "needsAgencySelect", "provinceOnly",
                  "hasAttachmentStep", "supportsSplitDocuments"):
        assert bca_ho_chieu.get(field) == bca_con_dau.get(field), field
    # Thêm: trợ lý tự chọn ô cơ quan theo tỉnh công dân chọn lúc đầu, chỉ hỏi Trường hợp giải quyết (user 18/11).
    assert {k: v for k, v in bca_ho_chieu["laiChauFeeStep"].items()
            if k not in ("caseHint", "caseAgencyByProvince")} == bca_xe["laiChauFeeStep"]
    assert bca_ho_chieu["laiChauFeeStep"]["caseAgencyByProvince"]["label"] == "Cơ quan giải quyết hồ sơ"
    # Mẫu con dấu cũng tự chọn ô cơ quan theo tỉnh như hộ chiếu (user 20/11); Lai Châu, đăng ký xe thì KHÔNG.
    assert bca_con_dau["laiChauFeeStep"]["caseAgencyByProvince"] == bca_ho_chieu["laiChauFeeStep"]["caseAgencyByProvince"]
    assert "caseAgencyByProvince" not in bca_xe["laiChauFeeStep"]
    assert "resultMethodHint" not in bca_ho_chieu and bca_ho_chieu["requiresCapability"] == "supportsBcaHoChieu"
    # Cấp thị thực cho người nước ngoài (cùng cổng, cùng khuôn hộ chiếu): tự chọn cơ quan theo tỉnh như hộ chiếu; nơi
    # nhận thị thực giấy tờ không ghi → nhắc nhận kết quả như mẫu con dấu; cờ riêng.
    bca_thi_thuc = procedures.pop("cap-thi-thuc-cho-nguoi-nuoc-ngoai-tai-viet-nam")
    for field in ("flowProfile", "bcaPortal", "wizard", "maePortal", "needsAgencySelect", "provinceOnly",
                  "hasAttachmentStep", "supportsSplitDocuments"):
        assert bca_thi_thuc.get(field) == bca_ho_chieu.get(field), field
    same_step = {k: v for k, v in bca_ho_chieu["laiChauFeeStep"].items() if k != "caseHint"}
    assert {k: v for k, v in bca_thi_thuc["laiChauFeeStep"].items() if k != "caseHint"} == same_step
    assert bca_thi_thuc["resultMethodHint"] is True and bca_thi_thuc["requiresCapability"] == "supportsBcaThiThuc"
    # Cấp thẻ tạm trú (cùng cổng, cùng khuôn thị thực, cùng bộ ô Tỉnh → Phường/xã nên dùng chung cờ): nộp thẳng như thị thực.
    bca_the_tam_tru = procedures.pop("cap-the-tam-tru-cho-nguoi-nuoc-ngoai-tai-viet-nam")
    for field in ("flowProfile", "bcaPortal", "wizard", "maePortal", "needsAgencySelect", "provinceOnly",
                  "hasAttachmentStep", "supportsSplitDocuments", "resultMethodHint", "requiresCapability",
                  "agencyDirectSubmit"):
        assert bca_the_tam_tru.get(field) == bca_thi_thuc.get(field), field
    assert bca_the_tam_tru["bcaTthcCode"] == "1.003460" and bca_thi_thuc["bcaTthcCode"] == "1.001194"
    # Trình báo mất hộ chiếu cấp xã (cùng cổng, cùng bộ ô Tỉnh → Phường/xã như thị thực, nộp thẳng như thị thực): tự chọn
    # ô "Tỉnh/Thành phố" theo tỉnh như hộ chiếu (user 19/11); nơi nhận kết quả không có trên form → không nhắc.
    bca_trinh_bao = procedures.pop("trinh-bao-mat-ho-chieu-pho-thong-cap-xa")
    for field in ("flowProfile", "bcaPortal", "wizard", "maePortal", "needsAgencySelect", "provinceOnly",
                  "hasAttachmentStep", "supportsSplitDocuments", "requiresCapability", "agencyDirectSubmit"):
        assert bca_trinh_bao.get(field) == bca_thi_thuc.get(field), field
    assert {k: v for k, v in bca_trinh_bao["laiChauFeeStep"].items()
            if k not in ("caseHint", "caseAgencyByProvince")} == bca_xe["laiChauFeeStep"]
    assert bca_trinh_bao["laiChauFeeStep"]["caseAgencyByProvince"] == {"label": "Tỉnh/Thành phố", "prefer": "cong an"}
    assert bca_trinh_bao["bcaTthcCode"] == "1.010386" and "resultMethodHint" not in bca_trinh_bao
    # Trình báo mất hộ chiếu CẤP TỈNH (20/11, pipeline lõi riêng): khuôn trợ lý như bản cấp xã, ô cơ quan ở trang chọn
    # trường hợp tự chọn theo tỉnh như hộ chiếu (cùng Phòng QLXNC cấp tỉnh — SUY, chưa thấy trang thật).
    bca_trinh_bao_tinh = procedures.pop("trinh-bao-mat-ho-chieu-pho-thong-cap-tinh")
    for field in ("flowProfile", "bcaPortal", "wizard", "maePortal", "needsAgencySelect", "provinceOnly",
                  "hasAttachmentStep", "supportsSplitDocuments", "requiresCapability", "agencyDirectSubmit"):
        assert bca_trinh_bao_tinh.get(field) == bca_trinh_bao.get(field), field
    assert bca_trinh_bao_tinh["laiChauFeeStep"]["caseAgencyByProvince"] == \
        bca_ho_chieu["laiChauFeeStep"]["caseAgencyByProvince"]
    assert bca_trinh_bao_tinh["bcaTthcCode"] == "1.001445" and "resultMethodHint" not in bca_trinh_bao_tinh

    # Đợt 26/10. Nội quy lao động (Bộ Nội vụ): cùng khuôn cấp Sở với sửa đổi thông tin hồ sơ người có công.
    moha_labor = procedures.pop("dang-ky-noi-quy-lao-dong")
    for field in ("needsAgencySelect", "agencyProvinceOnly", "agencySoFirst", "maePortal", "agencyDeptLabel",
                  "wizard", "bxdFlow"):
        assert moha_labor[field] == moha_edit[field], field
    assert moha_labor.get("flowProfile") is None and "provinceOnly" not in moha_labor
    # Trò chơi điện tử (Bộ VHTTDL, engine liz): DVCQG chọn đủ Tỉnh + Xã, không khóa tỉnh.
    game = procedures.pop("cap-gcn-diem-tro-choi-dien-tu-cong-cong")
    assert game.get("flowProfile") is None and game["needsAgencySelect"] is True
    assert "agencyProvinceOnly" not in game and "agencySoFirst" not in game and "provinceOnly" not in game
    assert "dichvucong.bvhttdl.gov.vn" in game["detect"]["urlScope"]
    # Mã địa phương: khóa đúng tỉnh tài khoản, chọn đủ Tỉnh + Xã của tỉnh đó.
    for key, slug, host in (
        ("ho-tro-chi-phi-van-chuyen-nguoi-tu-vong-den-co-so-hoa-tang", "danang", "dichvucong.danang.gov.vn"),
        ("dang-ky-lap-dat-su-dung-nuoc-sach", "laichau", "dichvucong.laichau.gov.vn"),
        ("chuyen-doi-ten-hop-dong-nuoc-sach", "laichau", "dichvucong.laichau.gov.vn"),
        ("dang-ky-cap-giay-chung-nhan-doi-voi-toan-bo-dien-tich-dat-lai-chau", "laichau", "dichvucong.laichau.gov.vn"),
        ("chuyen-muc-dich-su-dung-dat-mien-nui-lai-chau", "laichau", "dichvucong.laichau.gov.vn"),
        ("giao-dat-cho-thue-dat-lai-chau", "laichau", "dichvucong.laichau.gov.vn"),
        ("to-chuc-kinh-te-nhan-chuyen-nhuong-qsdd-du-an-lai-chau", "laichau", "dichvucong.laichau.gov.vn"),
        ("thu-hoi-gcn-cap-lan-dau-khong-dung-quy-dinh-cap-lai-lai-chau", "laichau", "dichvucong.laichau.gov.vn"),
        # 27/11: key lõi không mang đuôi tỉnh ("dinh-chinh-sai-sot") hoặc urlScope "laichau.gov.vn" như lõi.
        ("dinh-chinh-sai-sot", "laichau", "dichvucong.laichau.gov.vn"),
        ("dang-ky-dat-dai-tai-san-lan-dau-nguoi-o-nuoc-ngoai", "laichau", "laichau.gov.vn"),
        ("ho-tro-mai-tang-dan-toc-thieu-so-lai-chau", "laichau", "laichau.gov.vn"),
    ):
        local = procedures.pop(key)
        assert local["provinceOnly"] == [slug], key
        assert local.get("flowProfile") is None and local["needsAgencySelect"] is True, key
        assert not local.get("agencyProvinceOnly"), key
        assert "agencySoFirst" not in local, key
        assert host in local["detect"]["urlScope"], key
        assert is_allowed_in_province(local, slug) and not is_allowed_in_province(local, "bacninh"), key
    # Cổng Lai Châu nộp tại SỞ (ke_khai_links selectSo): DVCQG chọn Tỉnh Lai Châu, gạt "Sở", thẻ đầu.
    lai_chau_so = procedures.pop("cap-lai-giay-chung-nhan-do-bi-mat-lai-chau")
    assert lai_chau_so["provinceOnly"] == ["laichau"] and lai_chau_so.get("flowProfile") is None
    assert lai_chau_so["needsAgencySelect"] is True and lai_chau_so["agencyProvince"] == "Lai Châu"
    assert lai_chau_so["agencyProvinceOnly"] is True and lai_chau_so["agencySoFirst"] is True
    assert "dichvucong.laichau.gov.vn" in lai_chau_so["detect"]["urlScope"]
    assert is_allowed_in_province(lai_chau_so, "laichau") and not is_allowed_in_province(lai_chau_so, "bacninh")

    # Cổng iGate Tuyên Quang: khóa tỉnh, DVCQG chọn đủ Tỉnh + Xã, rồi luồng chung "xay-dung" (hộp thoại "Chọn trường hợp
    # giải quyết" đọc từ cổng + stepper 4 bước). Mỗi quy trình một form → caseOptions ép form iLis/VBDLIS cho pipeline.
    for key, forms in (
        ("dang-ky-dat-dai-lan-dau-tuyen-quang", {"ilis", "vbdlis"}),
        ("dinh-chinh-gcn-cap-lan-dau-sai-sot-tuyen-quang", {"ilis"}),
        ("giao-thue-chuyen-muc-dich-dat-giao-rung-gia-han-tuyen-quang", {"vbdlis"}),
    ):
        tuyen_quang = procedures.pop(key)
        assert tuyen_quang["provinceOnly"] == ["tuyenquang"], key
        assert tuyen_quang["flowProfile"] == "xay-dung" and tuyen_quang["maePortal"] is True, key
        assert tuyen_quang["maeDialogChoice"] == {"enabled": True}, key
        assert tuyen_quang["needsAgencySelect"] is True and tuyen_quang["agencyProvince"] == "Tuyên Quang", key
        assert "agencyProvinceOnly" not in tuyen_quang and "agencySoFirst" not in tuyen_quang, key
        assert tuyen_quang["detect"]["urlScope"] == ["tuyenquang.gov.vn"], key
        assert tuyen_quang["bxdFlow"]["capability"] == "supportsBxdFlowTuyenQuang", key
        assert {rule["options"].get("quyTrinh") for rule in tuyen_quang["caseOptions"]} - {None} == forms, key
        assert tuyen_quang["caseOptions"][-1] == {"match": "", "options": {}}, key
        assert is_allowed_in_province(tuyen_quang, "tuyenquang"), key
        assert not is_allowed_in_province(tuyen_quang, "khanhhoa"), key

    # Cổng iGate Khánh Hòa: cả 10 thủ tục đi luồng chung "xay-dung" như Tuyên Quang (trang "Chọn trường hợp giải quyết"
    # đọc từ cổng + stepper 4 bước), cùng một form mọi quy trình. 1.013978 / 1.013949 / 1.115148 (24/11, UBND phường
    # xã): DVCQG chọn đủ Tỉnh + Xã; 7 thủ tục còn lại: DVCQG chỉ chọn Tỉnh (ke_khai_links provinceOnlyAgency) + thẻ Chi
    # nhánh VPĐK theo xã.
    kh_ward_level = ("dang-ky-dat-dai-lan-dau-khanh-hoa", "giao-thue-chuyen-muc-dich-dat-khanh-hoa",
                     "tinh-tien-su-dung-dat-nd-50-2026-khanh-hoa",
                     # 25/11: 1.012796 quy trình "(Cấp Xã)", cơ quan UBND phường/xã.
                     "dinh-chinh-gcn-cap-lan-dau-sai-sot-khanh-hoa",
                     # 27/11: 1.013314 quy trình 1.013314.H32.01, cơ quan UBND phường/xã.
                     "xac-nhan-dieu-kien-dien-tich-nha-o-dang-ky-thuong-tru-khanh-hoa")
    # 14/12/2026: 5 thủ tục sang trang DVCQG riêng Khánh Hòa, cơ quan Văn phòng Đăng ký đất đai Khánh Hòa (tách thửa cùng
    # đợt nhưng giữ bảng chi nhánh theo xã ở nhánh riêng).
    kh_vpdk = ("cap-doi-gcn-khanh-hoa", "xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-khanh-hoa",
               "dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-khanh-hoa",
               "dang-ky-bien-dong-chuyen-nhuong-thua-ke-tang-cho-khanh-hoa", "dinh-chinh-gcn-da-cap-khanh-hoa")
    for key in (*kh_ward_level,
                "cap-doi-gcn-khanh-hoa",
                "dang-ky-bien-dong-chuyen-nhuong-thua-ke-tang-cho-khanh-hoa",
                "dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-khanh-hoa",
                "xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-khanh-hoa",
                "dinh-chinh-gcn-da-cap-khanh-hoa",
                # 01/12: 1.011441 đăng ký biện pháp bảo đảm, Chi nhánh VPĐK đất đai theo xã.
                "dang-ky-bien-phap-bao-dam-khanh-hoa",
                # 01/12: 1.011443 xóa đăng ký biện pháp bảo đảm, Chi nhánh VPĐK đất đai theo xã.
                "xoa-dang-ky-bien-phap-bao-dam-khanh-hoa",
                # 02/12: 1.011442 đăng ký thay đổi biện pháp bảo đảm, Chi nhánh VPĐK đất đai theo xã.
                "dang-ky-thay-doi-bien-phap-bao-dam-khanh-hoa",
                # 03/12: 1.012784 tách thửa hoặc hợp thửa đất — DVCQG gạt "Sở" rồi thẻ Chi nhánh VPĐK đất đai theo xã.
                "tach-thua-hop-thua-dat-khanh-hoa"):
        kh = procedures.pop(key)
        assert kh["provinceOnly"] == ["khanhhoa"], key
        assert kh["flowProfile"] == "xay-dung" and kh["maePortal"] is True, key
        # 1.115148: trang chọn trường hợp có ô "Cấp thực hiện" → chọn cấp xã + UBND phường/xã của tài khoản.
        level = {"levelMatch": "xa", "agencyByWard": True} if key == "tinh-tien-su-dung-dat-nd-50-2026-khanh-hoa" else {}
        assert kh["maeDialogChoice"] == {"enabled": True, **level}, key
        assert kh["wizard"] == {"ownerStep": 5, "declarationStep": 1, "attachmentStep": 2, "resultStep": 4}, key
        assert kh["needsAgencySelect"] is True and kh["agencyProvince"] == "Khánh Hòa", key
        if key in kh_ward_level:
            assert "agencySoFirst" not in kh, key
            assert "agencyProvinceOnly" not in kh and "agencyCardIncludesByWard" not in kh, key
        elif key in kh_vpdk or key == "tach-thua-hop-thua-dat-khanh-hoa":
            # 14/12/2026: trang DVCQG riêng Khánh Hòa (QĐ 4365/QĐ-UBND Phụ lục II), cơ quan "Văn phòng Đăng ký đất đai Khánh
            # Hòa" — gạt "Sở", giữ cơ quan cổng điền sẵn; trang iGate in mã mới → codeOnPage. 15/12/2026: bấm thẻ Sở NN&MT
            # tỉnh Khánh Hòa (lật "Sau" khi trang 1 không có); tài khoản phường/xã bấm thẻ Chi nhánh VPĐK đất đai của xã
            # (agencyLevelByAccount, xã vắng bảng về thẻ Sở).
            assert kh["agencyProvinceOnly"] is True and kh["agencySoFirst"] is True, key
            assert "agencySoByProvince" not in kh, key
            assert kh["agencyCardIncludes"] == "Sở Nông nghiệp và Môi trường - tỉnh Khánh Hòa", key
            assert "agencyCardIncludesByWard" not in kh and kh["detect"]["codeOnPage"] is True, key
            assert kh["agencyLevelByAccount"]["xa"]["agencyCardIncludesByWard"]["Phường Nha Trang"] == (
                "Chi nhánh Văn phòng Đăng ký đất đai Nha Trang"), key
        else:
            # 07/12/2026: cổng chuyển 8 thủ tục về Sở — gạt "Sở", chọn Sở NN&MT, bấm thẻ Sở NN&MT. 15/12/2026: tài khoản
            # phường/xã bấm thẻ Chi nhánh VPĐK đất đai của xã (agencyLevelByAccount), xã vắng bảng về thẻ Sở.
            assert kh["agencyProvinceOnly"] is True and kh["agencySoFirst"] is True, key
            assert kh["agencySoByProvince"] == {"khanhhoa": "Sở Nông nghiệp và Môi trường - tỉnh Khánh Hòa"}, key
            assert kh["agencyCardIncludes"] == "Sở Nông nghiệp và Môi trường - tỉnh Khánh Hòa", key
            assert "agencyCardIncludesByWard" not in kh and kh["agencyLevelByAccount"]["so"] == {
                "agencyCardIncludesByWard": {}}, key
        assert kh["detect"]["urlScope"] == ["khanhhoa.gov.vn"], key
        assert kh["bxdFlow"]["capability"] == "supportsBxdFlowKhanhHoa", key
        assert not any(rule["options"].get("quyTrinh") for rule in kh.get("caseOptions") or []), key
        assert is_allowed_in_province(kh, "khanhhoa") and not is_allowed_in_province(kh, "tuyenquang"), key

    # Cổng iGate Lâm Đồng (12/11): 1.116360 / 1.116356 do UBND cấp xã giải quyết → DVCQG chọn đủ Tỉnh + Xã, rồi luồng
    # chung "xay-dung" như Khánh Hòa; cờ extension riêng supportsBxdFlowLamDong.
    for key in ("dang-ky-dat-dai-lan-dau-lam-dong", "dang-ky-dien-tich-tang-them-lam-dong",
                "giao-thue-dat-giao-rung-gia-han-su-dung-dat", "tinh-tien-su-dung-dat-nd-50-2026-lam-dong"):
        ld = procedures.pop(key)
        assert ld["provinceOnly"] == ["lamdong"], key
        assert ld["flowProfile"] == "xay-dung" and ld["maePortal"] is True, key
        # 1.115148: trang chọn trường hợp có ô "Cấp thực hiện" → chọn cấp xã + UBND phường/xã của tài khoản.
        level = {"levelMatch": "xa", "agencyByWard": True} if key == "tinh-tien-su-dung-dat-nd-50-2026-lam-dong" else {}
        assert ld["maeDialogChoice"] == {"enabled": True, **level}, key
        assert ld["wizard"] == {"ownerStep": 5, "declarationStep": 1, "attachmentStep": 2, "resultStep": 4}, key
        assert ld["needsAgencySelect"] is True and ld["agencyProvince"] == "Lâm Đồng", key
        assert "agencyProvinceOnly" not in ld and "agencySoFirst" not in ld, key
        assert ld["detect"]["urlScope"] == ["lamdong.gov.vn"], key
        assert ld["bxdFlow"]["capability"] == "supportsBxdFlowLamDong", key
        assert is_allowed_in_province(ld, "lamdong") and not is_allowed_in_province(ld, "khanhhoa"), key

    # Cổng iGate Ninh Bình (26/11): 6 thủ tục đất đai, luồng chung "xay-dung" như Lâm Đồng, cờ extension riêng
    # supportsBxdFlowNinhBinh. 1.013978 / 1.013949 / 1.012796 (UBND phường/xã) chọn đủ Tỉnh + Xã; 1.012783 / 1.013831 /
    # 1.012790 (Chi nhánh VPĐK) chỉ chọn Tỉnh như bản Khánh Hòa cùng mã. 1.012784 tách/hợp thửa (27/11) cơ quan UBND
    # phường/xã (quy trình "Phi địa giới") → chọn đủ Tỉnh + Xã.
    nb_ward_level = ("dang-ky-dat-dai-lan-dau-ninh-binh", "giao-thue-chuyen-muc-dich-dat-ninh-binh",
                     "dinh-chinh-gcn-da-cap-ninh-binh", "tach-thua-hop-thua-dat-ninh-binh")
    for key in (*nb_ward_level, "cap-doi-gcn-ninh-binh", "dang-ky-bien-dong-dat-dai-ninh-binh",
                "dinh-chinh-da-cap-ninh-binh"):
        nb = procedures.pop(key)
        assert nb["provinceOnly"] == ["ninhbinh"], key
        assert nb["flowProfile"] == "xay-dung" and nb["maePortal"] is True, key
        assert nb["maeDialogChoice"] == {"enabled": True}, key
        assert nb["wizard"] == {"ownerStep": 5, "declarationStep": 1, "attachmentStep": 2, "resultStep": 4}, key
        assert nb["needsAgencySelect"] is True and nb["agencyProvince"] == "Ninh Bình", key
        assert "agencySoFirst" not in nb and "agencyCardIncludesByWard" not in nb, key
        if key in nb_ward_level:
            assert "agencyProvinceOnly" not in nb, key
        else:
            assert nb["agencyProvinceOnly"] is True, key
        assert nb["detect"]["urlScope"] == ["dichvucong.ninhbinh.gov.vn"], key
        assert nb["bxdFlow"]["capability"] == "supportsBxdFlowNinhBinh", key
        assert nb["keKhaiUrl"] == next(link["url"] for link in core_ke_khai_links.KE_KHAI_LINKS
                                       if link["key"] == key), key
        assert is_allowed_in_province(nb, "ninhbinh") and not is_allowed_in_province(nb, "khanhhoa"), key

    # Cổng iGate Quảng Trị (29/11): 1.013949 + 1.013978 cấp UBND phường/xã, luồng chung "xay-dung" như Ninh Bình, cờ
    # extension riêng supportsBxdFlowQuangTri, chọn đủ Tỉnh + Xã.
    for key in ("giao-thue-chuyen-muc-dich-dat-quang-tri", "dang-ky-dat-dai-lan-dau-quang-tri",
                "tinh-tien-su-dung-dat-nd-50-2026-quang-tri", "dinh-chinh-gcn-cap-lan-dau-sai-sot-quang-tri",
                "xac-nhan-dieu-kien-dien-tich-nha-o-dang-ky-thuong-tru-quang-tri",
                "dang-ky-dat-dai-lan-dau-to-chuc-quang-tri", "thu-hoi-gcn-cap-lan-dau-khong-dung-quy-dinh-quang-tri",
                "giao-dat-o-khong-dau-gia-quang-tri"):
        qt = procedures.pop(key)
        assert qt["provinceOnly"] == ["quangtri"], key
        assert qt["flowProfile"] == "xay-dung" and qt["maePortal"] is True, key
        # 1.013949 (01/12): ~44 trường hợp giải quyết dài → thẻ hỏi 3 ý ngắn (maeDialogChoice.facets).
        assert bool(qt["maeDialogChoice"].get("facets")) == (key == "giao-thue-chuyen-muc-dich-dat-quang-tri"), key
        assert {k: v for k, v in qt["maeDialogChoice"].items() if k != "facets"} == {"enabled": True}, key
        assert qt["wizard"] == {"ownerStep": 5, "declarationStep": 1, "attachmentStep": 2, "resultStep": 4}, key
        assert qt["needsAgencySelect"] is True and qt["agencyProvince"] == "Quảng Trị", key
        assert "agencyProvinceOnly" not in qt and "agencySoFirst" not in qt and "agencyCardIncludesByWard" not in qt
        assert qt["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri", key
        assert qt["keKhaiUrl"] == next(link["url"] for link in core_ke_khai_links.KE_KHAI_LINKS
                                       if link["key"] == key), key
        assert is_allowed_in_province(qt, "quangtri") and not is_allowed_in_province(qt, "ninhbinh"), key
    # 1.013831 Quảng Trị (29/11): Chi nhánh VPĐK đất đai → DVCQG chỉ chọn Tỉnh như bản Ninh Bình cùng mã.
    for qt_key in ("dang-ky-bien-dong-chuyen-nhuong-thua-ke-tang-cho-quang-tri", "xoa-dang-ky-bien-phap-bao-dam-quang-tri",
                   "dang-ky-bien-phap-bao-dam-quang-tri", "xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-quang-tri",
                   "dang-ky-bien-dong-doi-ten-nguoi-su-dung-dat-quang-tri", "tach-thua-hop-thua-dat-quang-tri",
                   "cap-doi-gcn-quyen-su-dung-dat-quang-tri", "dinh-chinh-gcn-da-cap-quang-tri",
                   "cap-doi-gcn-do-dac-lai-quang-tri",
                   "dang-ky-bien-dong-chuyen-muc-dich-sdd-khong-xin-phep-quang-tri",
                   "dang-ky-thay-doi-bien-phap-bao-dam-quang-tri",
                   "dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-quang-tri",
                   "thu-hoi-gcn-da-cap-khong-dung-quy-dinh-quang-tri",
                   "dang-ky-cap-gcn-dien-tich-tang-them-thay-doi-ranh-gioi-quang-tri",
                   "dang-ky-bien-dong-thoa-thuan-thanh-vien-ho-gia-dinh-quang-tri",
                   "cap-doi-gcn-va-dang-ky-tai-san-gan-lien-thua-dat-quang-tri",
                   "cap-doi-gcn-va-dang-ky-bien-dong-doi-ten-quang-tri",
                   "tach-thua-hop-thua-dong-thoi-chuyen-quyen-su-dung-dat-quang-tri"):
        qt_province = procedures.pop(qt_key)
        assert qt_province["provinceOnly"] == ["quangtri"] and qt_province["flowProfile"] == "xay-dung"
        assert qt_province["needsAgencySelect"] is True and qt_province["agencyProvinceOnly"] is True
        assert qt_province["agencyProvince"] == "Quảng Trị" and "agencySoFirst" not in qt_province
        assert qt_province["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
        assert qt_province["wizard"] == {"ownerStep": 5, "declarationStep": 1, "attachmentStep": 2, "resultStep": 4}
    # 1.009645 Quảng Trị (05/12): nộp Sở Tài chính → DVCQG chọn Tỉnh, gạt "Sở", ô thứ hai Sở Tài chính (ke_khai_links
    # selectSo + soAgencyByProvince); cùng cổng iGate Quảng Trị.
    qt_so = procedures.pop("chap-thuan-chu-truong-dau-tu-ubnd-tinh-quang-tri")
    assert qt_so["provinceOnly"] == ["quangtri"] and qt_so["flowProfile"] == "xay-dung"
    assert qt_so["needsAgencySelect"] is True and qt_so["agencyProvinceOnly"] is True and qt_so["agencySoFirst"] is True
    assert qt_so["agencySoByProvince"] == {"quangtri": "Sở Tài chính"} and qt_so["agencyDeptLabel"] == "Sở Tài chính"
    assert qt_so["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert qt_so["wizard"] == {"ownerStep": 5, "declarationStep": 1, "attachmentStep": 2, "resultStep": 4}
    assert is_allowed_in_province(qt_so, "quangtri") and not is_allowed_in_province(qt_so, "ninhbinh")
    # 1.009759 Quảng Trị (07/12): nộp Ban quản lý khu kinh tế → gạt "Sở", để trống ô "Chọn Sở", bấm thẻ của Ban.
    qt_bql = procedures.pop("dieu-chinh-du-an-dau-tu-bql-quang-tri")
    # 1.009646, 1.009748 Quảng Trị (07/12): cùng cách chọn cơ quan với 1.009759.
    assert {k: v for k, v in procedures.pop("chap-thuan-chu-truong-dau-tu-bql-quang-tri").items()
            if k in ("provinceOnly", "flowProfile", "agencyProvinceOnly", "agencySoFirst", "agencyCardIncludes", "bxdFlow",
                     "wizard")} == {k: v for k, v in qt_bql.items()
                                    if k in ("provinceOnly", "flowProfile", "agencyProvinceOnly", "agencySoFirst",
                                             "agencyCardIncludes", "bxdFlow", "wizard")}
    assert {k: v for k, v in procedures.pop("chap-thuan-dieu-chinh-chu-truong-dau-tu-ubnd-tinh-quang-tri").items()
            if k in ("provinceOnly", "flowProfile", "agencyProvinceOnly", "agencySoFirst", "agencyCardIncludes", "bxdFlow",
                     "wizard")} == {k: v for k, v in qt_bql.items()
                                    if k in ("provinceOnly", "flowProfile", "agencyProvinceOnly", "agencySoFirst",
                                             "agencyCardIncludes", "bxdFlow", "wizard")}
    assert qt_bql["provinceOnly"] == ["quangtri"] and qt_bql["flowProfile"] == "xay-dung"
    assert qt_bql["needsAgencySelect"] is True and qt_bql["agencyProvinceOnly"] is True and qt_bql["agencySoFirst"] is True
    assert "agencySoByProvince" not in qt_bql
    assert qt_bql["agencyDeptLabel"] == qt_bql["agencyCardIncludes"] == "Ban quản lý khu kinh tế"
    assert qt_bql["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert qt_bql["wizard"] == {"ownerStep": 5, "declarationStep": 1, "attachmentStep": 2, "resultStep": 4}
    assert is_allowed_in_province(qt_bql, "quangtri") and not is_allowed_in_province(qt_bql, "ninhbinh")

    # DVCQG chỉ chọn Tỉnh + gạt "Sở" rồi chọn đúng Sở; không trang chọn nơi/loại của cổng bộ. Cổng Bộ Công Thương
    # cùng stepper iGate với cổng NN&MT → khai wizard như mae_fishing; các cổng còn lại không wizard.
    moit = {"cap-lai-giay-chung-nhan-du-dieu-kien-an-toan-thuc-pham",
            "cap-gcn-attp-cong-thuong",
            "thong-bao-sua-doi-bo-sung-noi-dung-chuong-trinh-khuyen-mai",
            "dang-ky-khuyen-mai-may-rui-mot-tinh",
            "thong-bao-phat-trien-nguon-dien-mat-troi-mai-nha",
            "cap-lai-giay-phep-khai-thac-khoang-san"}
    moit_agency_page = {"thong-bao-sua-doi-bo-sung-noi-dung-chuong-trinh-khuyen-mai", "cap-gcn-attp-cong-thuong",
                        "dang-ky-khuyen-mai-may-rui-mot-tinh", "cap-lai-giay-phep-khai-thac-khoang-san"}
    for key, dept in (
        ("thong-bao-san-pham-quang-cao-bang-ron", "Sở Văn hóa, Thể thao và Du lịch"),
        ("cap-giay-phep-xuat-ban-tai-lieu-khong-kinh-doanh", "Sở Văn hóa, Thể thao và Du lịch"),
        ("cap-giay-phep-ban-tin", "Sở Văn hóa, Thể thao và Du lịch"),
        ("sua-doi-bo-sung-giay-phep-thiet-lap-trang-thong-tin-dien-tu-tong-hop", "Sở Văn hóa, Thể thao và Du lịch"),
        ("chap-thuan-thay-doi-noi-dung-giay-phep-xuat-ban-ban-tin", "Sở Văn hóa, Thể thao và Du lịch"),
        ("dang-cai-to-chuc-giai-thi-dau-vo-dich-tung-mon-the-thao-cap-tinh", "Sở Văn hóa, Thể thao và Du lịch"),
        ("cap-giay-chung-nhan-du-dieu-kien-kinh-doanh-hoat-dong-the-thao", "Sở Văn hóa, Thể thao và Du lịch"),
        ("cap-giay-phep-thiet-lap-trang-thong-tin-dien-tu-tong-hop", "Sở Văn hóa, Thể thao và Du lịch"),
        ("cong-nhan-diem-du-lich", "Sở Văn hóa, Thể thao và Du lịch"),
        ("cong-nhan-hang-co-so-luu-tru-du-lich", "Sở Văn hóa, Thể thao và Du lịch"),
        ("cap-chung-chi-hanh-nghe-bao-quan-tu-bo-phuc-hoi-di-tich", "Sở Văn hóa, Thể thao và Du lịch"),
        ("cap-lai-chung-chi-hanh-nghe-bao-quan-tu-bo-phuc-hoi-di-tich", "Sở Văn hóa, Thể thao và Du lịch"),
        ("to-chuc-bieu-dien-nghe-thuat", "Sở Văn hóa, Thể thao và Du lịch"),
        ("cap-giay-chung-nhan-khoa-cap-nhat-kien-thuc-huong-dan-vien-du-lich", "Sở Văn hóa, Thể thao và Du lịch"),
        ("cap-the-huong-dan-vien-du-lich-noi-dia", "Sở Văn hóa, Thể thao và Du lịch"),
        ("cap-the-huong-dan-vien-du-lich-quoc-te", "Sở Văn hóa, Thể thao và Du lịch"),
        ("cap-the-huong-dan-vien-du-lich-tai-diem-da-nang", "Sở Văn hóa, Thể thao và Du lịch"),
        ("cap-doi-the-huong-dan-vien-du-lich-da-nang", "Sở Văn hóa, Thể thao và Du lịch"),
        ("cap-lai-the-huong-dan-vien-du-lich-da-nang", "Sở Văn hóa, Thể thao và Du lịch"),
        ("cap-lai-giay-chung-nhan-du-dieu-kien-an-toan-thuc-pham", "Sở Công Thương"),
        ("cap-gcn-attp-cong-thuong", "Sở Công Thương"),
        ("thong-bao-sua-doi-bo-sung-noi-dung-chuong-trinh-khuyen-mai", "Sở Công Thương"),
        ("dang-ky-khuyen-mai-may-rui-mot-tinh", "Sở Công Thương"),
        ("cap-lai-giay-phep-khai-thac-khoang-san", "Sở Công Thương"),
        ("chia-tach-sap-nhap-hop-nhat-hoi-cap-tinh", "Sở Nội vụ"),
        ("bao-cao-to-chuc-dai-hoi-hoi-cap-tinh", "Sở Nội vụ"),
        ("thong-bao-ket-qua-dai-hoi-phe-duyet-dieu-le-hoi-cap-tinh", "Sở Nội vụ"),
    ):
        so_level = procedures.pop(key)
        assert so_level.get("flowProfile") is None and so_level["needsAgencySelect"] is True, key
        assert so_level["agencyProvinceOnly"] is True and so_level["agencySoFirst"] is True, key
        assert so_level["agencyDeptLabel"] == dept, key
        # Khuyến mại, cấp GCN ATTP: cổng Bộ Công Thương còn trang "Cơ quan thực hiện" (Tỉnh → Sở tự điền → Đồng ý).
        assert so_level.get("maePortal") is (True if key in moit_agency_page else None), key
        assert so_level.get("wizard") == (mae_fishing["wizard"] if key in moit else None), key
    # DVCQG chọn đủ Tỉnh + Xã, không gạt "Sở", không wizard iGate.
    for key in ("thong-bao-phat-trien-nguon-dien-mat-troi-mai-nha", "xet-tuyen-vien-chuc", "xet-tuyen-cong-chuc",
                "thi-tuyen-cong-chuc", "xac-nhan-dieu-kien-dien-tich-nha-o-dang-ky-thuong-tru"):
        ward_level = procedures.pop(key)
        assert ward_level.get("flowProfile") is None and ward_level["needsAgencySelect"] is True, key
        assert "agencyProvinceOnly" not in ward_level and "agencySoFirst" not in ward_level, key
        assert "maePortal" not in ward_level, key
        assert ward_level.get("wizard") == (mae_fishing["wizard"] if key in moit else None), key

    # Trang nộp một trang của Cổng DVC quốc gia: không wizard, không modal bản thân/ủy quyền,
    # không bước chủ hồ sơ; detect giống hệt core.
    core_detect = {procedure["key"]: procedure["detect"] for procedure in core_registry.PROCEDURES}
    # 24/11: + cấp Phiếu lý lịch tư pháp 3.000333 (Công an tỉnh, cùng trang nộp một trang SurveyJS).
    # 27/11: + đăng ký thành lập hộ kinh doanh 1.001612 bản Cổng DVC quốc gia (cấp xã, cùng trang một trang).
    for key in ("khai-sinh-dang-ky-thuong", "trich-luc-ks", "khai-tu", "thay-doi-cai-chinh-ho-tich",
                "xac-nhan-tinh-trang-hon-nhan", "cap-phieu-ly-lich-tu-phap-cong-an-cap-tinh",
                "dang-ky-thanh-lap-ho-kinh-doanh"):
        single_page = procedures.pop(key)
        assert single_page["flowProfile"] == "tu-phap-moi"
        assert single_page["singlePageDossier"] is True
        assert single_page["needsAgencySelect"] is True and single_page["hasAttachmentStep"] is True
        assert "wizard" not in single_page and "executionSubject" not in single_page
        assert "ownerInfo" not in single_page
        assert single_page["detect"] == core_detect[key]
        assert get_owner_info_pipeline(key) is None

    # Đặc thù Quảng Ninh (attach-only): DVCQG chọn tỉnh Quảng Ninh rồi cổng tỉnh dichvucong.quangninh.gov.vn bấm
    # "Nộp hồ sơ" đúng dòng + chọn chi nhánh trong modal (provincePortalFlow). Detect y hệt lõi; chỉ tài khoản QN.
    for key in [k for k, p in procedures.items() if p.get("provinceOnly") == ["quangninh"]]:
        qn = procedures.pop(key)
        assert qn.get("flowProfile") is None and qn["mode"] == "attach", key
        assert qn["needsAgencySelect"] is True and qn["agencyProvince"] == "Quảng Ninh", key
        assert qn["provincePortalFlow"]["host"] == "dichvucong.quangninh.gov.vn", key
        assert "wizard" not in qn and "maePortal" not in qn, key
        assert qn["detect"] == core_detect[key], key
        assert is_allowed_in_province(qn, "quangninh") and not is_allowed_in_province(qn, "bacninh"), key

    assert procedures
    assert {
        key for key, procedure in procedures.items()
        if procedure.get("flowProfile") != "tu-phap"
    } == set()

    attach_only = {
        "chung-thuc-ban-sao", "chung-thuc-chu-ky", "chung-thuc-giao-dich-tai-san",
        "chung-thuc-chu-ky-nguoi-dich-ctv", "chung-thuc-chu-ky-nguoi-dich-khong-ctv",
        "chung-thuc-phan-chia-di-san",
        "chung-thuc-sua-doi-bo-sung-huy-bo-giao-dich", "chung-thuc-tu-choi-nhan-di-san",
        "chung-thuc-di-chuc", "cap-ban-sao-so-goc", "bau-to-truong-to-hoa-giai",
        "cap-ban-sao-chung-thuc-tu-ban-chinh-hop-dong-giao-dich", "nhap-quoc-tich-viet-nam-o-trong-nuoc",
    }
    for key, procedure in procedures.items():
        owner_enabled = procedure["ownerInfo"]["enabled"]
        assert owner_enabled is (key not in attach_only)
        assert procedure["needsAgencySelect"] is True
        assert procedure["hasAttachmentStep"] is True
        assert procedure["executionSubject"]["default"] == "self"
        assert [
            option["portalValue"] for option in procedure["executionSubject"]["options"]
        ] == ["null", "canhan", "", "", ""]
        assert get_owner_info_pipeline(key) is not None


def test_all_handfree_procedures_delegate_business_core_to_autofill_registry():
    procedures = public_list()
    # 14 thủ tục đặc thù Quảng Ninh (01/11) đếm riêng: chốt đủ 14 + cùng cấu hình cổng tỉnh với Auto Fill ở
    # tests/unit/test_agency_fill_plan.py::test_quang_ninh_cung_cau_hinh_cong_tinh_voi_auto_fill. Mốc dưới không cộng.
    assert all(get_attach_pipeline(p["key"]) for p in procedures if p.get("provinceOnly") == ["quangninh"])
    procedures = [p for p in procedures if p.get("provinceOnly") != ["quangninh"]]
    # So với mốc 21 ban đầu: +1 "khai-sinh-dang-ky-thuong" (khai sinh đơn lẻ),
    # +1 "chung-thuc-giao-dich-tai-san", +1 "chung-thuc-chu-ky-nguoi-dich-ctv" (attach-only)
    # +1 "dieu-chinh-huu-tri-xa-hoi" (Bộ Y tế), +1 "cham-dut-hoat-dong-ho-kinh-doanh"
    # +1 "cap-giay-phep-xay-dung-moi-nha-o-rieng-le" (Bộ Xây dựng)
    # +4 cổng Bộ Y tế dùng lại core sẵn có: "tro-cap-xa-hoi-hang-thang",
    # "ho-tro-mai-tang-huu-tri-xa-hoi", "ho-tro-mai-tang" (nay là "ho-tro-mai-tang-1116910"), "xac-dinh-muc-do-khuyet-tat";
    # +3 cổng Bộ Nội vụ: "di-chuyen-ho-so-nguoi-huong-tro-cap" (cấp Sở),
    # "uu-dai-ncc-tu-tran" + "tro-cap-tho-cung-liet-si" (cấp xã);
    # +1 cổng Bộ Y tế "cap-giay-chung-nhan-co-so-du-dieu-kien-an-toan-thuc-pham" (ATTP);
    # +2 attach-only tư pháp "chung-thuc-phan-chia-di-san", "chung-thuc-sua-doi-bo-sung-huy-bo-giao-dich";
    # +5 cổng Bộ Xây dựng (luồng chung "xay-dung"): điều chỉnh GPXD, sửa chữa cải tạo, thông tin
    # quy hoạch, thẩm định BCNCKT, lòng đường vỉa hè; +1 liên vận Việt Nam - Lào (cùng luồng).
    # (Trước khi thêm liên vận danh sách thực tế đã là 42, số cũ 41 chưa được cập nhật.)
    # +1 attach-only tư pháp "chung-thuc-tu-choi-nhan-di-san".
    # +1 attach-only tư pháp "chung-thuc-di-chuc".
    # +1 attach-only tư pháp "cap-ban-sao-so-goc".
    # +1 attach-only tư pháp "bau-to-truong-to-hoa-giai".
    # +1 "khai-tu-lien-thong"; +1 tư pháp chọn Sở "yeu-cau-tro-giup-phap-ly".
    # +1 tư pháp "xac-nhan-thong-tin-ho-tich"; +2 HkdOnline "tam-ngung-kinh-doanh",
    # "cap-lai-cap-doi-gcn-ho-kinh-doanh".
    # +1 cổng Bộ Y tế "doi-cap-lai-giay-xac-nhan-khuyet-tat" (1.001653).
    # +1 cổng Bộ Y tế "thuc-hien-tro-cap-xa-hoi-nhan-cham-soc-nuoi-duong-hang-thang" (1.116909).
    # +3 tư pháp: "dang-ky-cham-dut-giam-ho", "chung-thuc-chu-ky-nguoi-dich-khong-ctv" (attach-only),
    # "cap-chung-chi-hanh-nghe-luat-su-mien-dao-tao-tap-su" (chọn Sở).
    # +2 hộ tịch "khai-sinh-ket-hop-nhan-cha-me-con", "dang-ky-nuoi-con-nuoi-trong-nuoc".
    # +1 cổng Bắc Ninh "dinh-chinh-gcn-da-cap-bac-ninh".
    # +1 cổng Bắc Ninh "dang-ky-bien-dong-thoa-thuan-bac-ninh" (1.115470).
    # +1 cổng Bắc Ninh "dang-ky-bien-dong-dat-dai-bac-ninh" (1.115468).
    # +1 cổng Bắc Ninh "tach-hop-thua-dat-bac-ninh" (1.115458).
    # +1 cổng Bắc Ninh "cap-doi-gcn-bac-ninh" (1.115464).
    # +1 cổng Bắc Ninh "dang-ky-dat-dai-lan-dau-bac-ninh" (1.115443).
    # +1 cổng Bắc Ninh "thu-hoi-gcn-cap-sai-bac-ninh" (1.115447).
    # +1 cổng Bắc Ninh "dinh-chinh-sai-sot-bac-ninh" (1.115446).
    # +1 cổng Bắc Ninh "giao-thue-chuyen-muc-dich-dat-bac-ninh" (1.115438).
    # +1 cổng Bắc Ninh "dang-ky-bien-dong-chuyen-nhuong-bac-ninh" (1.013831).
    # +2 cổng Bộ Y tế cấp Sở (luồng "xay-dung"): "cap-lai-dieu-chinh-gcn-du-dieu-kien-kinh-doanh-duoc-so-y-te"
    # (1.014104), "dang-ky-hanh-nghe" (1.012275).
    # +1 cổng Bộ Y tế cấp Sở "dieu-chinh-giay-phep-hanh-nghe-chuyen-tiep" (1.012292).
    # +1 cổng Bắc Ninh attach-only "ho-tro-nguoi-cao-tuoi-bac-ninh" (1.014589).
    # +1 cổng Bắc Ninh "ho-tro-chi-phi-hoa-tang-bac-ninh" (1.014582): điền đơn + đính kèm.
    # +1 cổng Bắc Ninh "dang-ky-nha-o-xa-hoi-bac-ninh" (1.014632): điền đơn Mẫu 02 + đính kèm.
    # +1 cổng Bộ Y tế cấp Sở "cap-moi-giay-phep-hanh-nghe-chuyen-tiep" (1.012289).
    # +1 cổng Bộ Xây dựng "cap-giay-phep-chat-ha-cay-xanh" (1.002693): tỉnh → Sở, xã → Phường/Xã.
    # +1 cổng Bộ Y tế cấp Sở "cap-moi-giay-phep-hoat-dong-kham-benh-chua-benh" (1.012278).
    # +1 cổng Bộ NN&MT cấp xã "cap-gcn-attp-nong-lam-thuy-san" (2.001827).
    # +1 cổng Bộ Xây dựng "sua-chua-cai-tao-gpxd-cong-trinh" (1.013229, nhánh công trình).
    # +1 cổng Bộ NN&MT "cap-gcn-dang-ky-tau-ca" (số cũ 80 chưa cộng thủ tục này).
    # +1 cổng Bộ Nội vụ cấp xã "cap-lai-to-quoc-ghi-cong" (1.010778).
    # +6 cổng Bộ Nội vụ: cấp xã "cap-bo-sung-cap-lai-giay-chung-nhan-nguoi-co-cong" (1.010814),
    # "bo-sung-than-nhan-liet-si" (1.010825), "tham-vieng-mo-liet-si" (1.013750),
    # "giai-quyet-che-do-khang-chien" (1.010819), "mai-tang-dan-cong-hoa-tuyen" (1.014359);
    # cấp Sở "sua-doi-thong-tin-ho-so-nguoi-co-cong" (1.010826).
    # +3 cổng Bộ Xây dựng (luồng chung "xay-dung"): "chap-thuan-dau-noi-tam" (1.000314),
    # "gia-han-luu-hanh-phuong-tien-lao" (1.002063), "dang-ky-lai-phuong-tien-chuyen-quyen-so-huu-khong-doi-co-quan"
    # (1.004002).
    # +4 cổng Bộ Y tế cấp Sở (luồng "xay-dung"): "cap-lai-giay-phep-hanh-nghe-truoc-2024" (1.012290),
    # "dieu-chinh-giay-phep-hoat-dong-kcb" (1.012280), "cap-chung-chi-hanh-nghe-duoc" (1.014092),
    # "cong-bo-co-so-du-dieu-kien-tiem-chung" (2.000655); +1 cổng Bộ NN&MT "cap-van-ban-chap-thuan-tau-ca" (1.004344).
    # +4 đợt 4 (25/10): "cap-lai-chung-chi-hanh-nghe-thu-y" (1.005319, NN&MT cấp Sở),
    # "ho-tro-co-so-san-xuat-thiet-hai-dich-benh-dong-vat" (1.013997, NN&MT cấp xã),
    # "mien-giam-hoc-phi-gdnn-dai-hoc-tu-thuc" (1.014335, GD&ĐT cấp xã),
    # "cap-moi-chung-chi-hanh-nghe-moi-gioi-bat-dong-san" (1.012906, Sở Xây dựng).
    # +5 đợt 26/10: "dang-ky-noi-quy-lao-dong" (2.001955, Sở Nội vụ), "cap-gcn-diem-tro-choi-dien-tu-cong-cong"
    # (1.013792, Bộ VHTTDL), "ho-tro-chi-phi-van-chuyen-nguoi-tu-vong-den-co-so-hoa-tang" (3.000721, Đà Nẵng),
    # "dang-ky-lap-dat-su-dung-nuoc-sach" (3.000598) + "chuyen-doi-ten-hop-dong-nuoc-sach" (3.000600, Lai Châu).
    # +1 cổng Bộ Công an "dang-ky-tam-tru" (1.004194); +1 cổng Bắc Ninh "dinh-chinh-gcn-da-cap-1115476-bac-ninh".
    # +19 đợt 01/11: Sở VHTTDL (quảng cáo băng-rôn, xuất bản tài liệu, thẻ hướng dẫn viên), Sở Công Thương (cấp lại
    # GCN ATTP, sửa đổi khuyến mại), Sở Nội vụ (3 thủ tục hội), Bộ Xây dựng (gia hạn GPXD, thẩm định BCNCKT, xe tập
    # lái, phù hiệu xe), NN&MT (gia hạn CCHN thú y, xóa đăng ký tàu cá), cấp xã (điện mặt trời mái nhà, xét tuyển
    # viên chức, xét tuyển / thi tuyển công chức, xác nhận diện tích nhà ở đăng ký thường trú).
    # +1 cổng Bộ VHTTDL chọn Sở "cap-chung-chi-hanh-nghe-bao-quan-tu-bo-phuc-hoi-di-tich" (1.001822).
    # +1 Sở Công Thương "cap-gcn-attp-cong-thuong" (2.000591, cấp GCN ATTP lần đầu).
    # +1 cổng Bộ VHTTDL chọn Sở "cap-lai-chung-chi-hanh-nghe-bao-quan-tu-bo-phuc-hoi-di-tich" (1.002003).
    # +1 cổng Bộ VHTTDL chọn Sở "to-chuc-bieu-dien-nghe-thuat" (1.009397).
    # +2 cổng iGate Khánh Hòa "dang-ky-dat-dai-lan-dau-khanh-hoa" (1.013978), "giao-thue-chuyen-muc-dich-dat-khanh-hoa"
    # (1.013949).
    # +3 cổng iGate Tuyên Quang "dang-ky-dat-dai-lan-dau-tuyen-quang" (1.013978),
    # "dinh-chinh-gcn-cap-lan-dau-sai-sot-tuyen-quang" (1.012796),
    # "giao-thue-chuyen-muc-dich-dat-giao-rung-gia-han-tuyen-quang" (1.013949).
    # +1 cổng Bộ NN&MT cấp xã "hoa-giai-tranh-chap-dat-dai" (1.012812).
    # +1 tư pháp chọn Sở "dang-ky-tham-du-kiem-tra-ket-qua-tap-su-hanh-nghe-cong-chung" (1.013818; attach-only,
    #    11/11/2026 chuyển sang điền eForm Mẫu TP-TSCC-10 như thủ tục luật sư).
    # +1 cổng iGate Khánh Hòa "cap-doi-gcn-khanh-hoa" (1.012783).
    # +1 cổng iGate Khánh Hòa "dang-ky-bien-dong-chuyen-nhuong-thua-ke-tang-cho-khanh-hoa" (1.013831).
    # +1 cổng iGate Khánh Hòa "dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-khanh-hoa" (1.013995, luồng "xay-dung").
    # +1 cổng iGate Khánh Hòa "xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-khanh-hoa" (1.013947, luồng "xay-dung").
    # +1 cổng Bộ Xây dựng "dang-ky-nha-o-xa-hoi-tuyen-quang" (1.014632): điền 2 form + đính kèm 7 dòng.
    # +1 cổng Bộ VHTTDL chọn Sở "cap-giay-chung-nhan-khoa-cap-nhat-kien-thuc-huong-dan-vien-du-lich" (1.004605).
    # +1 cổng Lai Châu "dang-ky-cap-giay-chung-nhan-doi-voi-toan-bo-dien-tich-dat-lai-chau" (1.115590).
    # +1 cổng Lai Châu "chuyen-muc-dich-su-dung-dat-mien-nui-lai-chau" (1.115578).
    # +1 cổng Lai Châu "giao-dat-cho-thue-dat-lai-chau" (1.115577).
    # +1 cổng Lai Châu chọn Sở "cap-lai-giay-chung-nhan-do-bi-mat-lai-chau" (1.115557).
    # +1 cổng Bộ Y tế "tiep-nhan-doi-tuong-can-bao-ve-khan-cap-vao-co-so-tro-giup-xa-hoi" (1.116908).
    # +1 cổng Bộ Y tế "tiep-nhan-doi-tuong-bao-tro-xa-hoi-co-hoan-canh-dac-biet-kho-khan-vao-co-so-tro-giup-xa-hoi" (1.116907).
    # +3 cổng Bộ VHTTDL chọn Sở (10/11): thẻ HDV tại điểm "cap-the-huong-dan-vien-du-lich-tai-diem-da-nang" (1.001440),
    # cấp đổi "cap-doi-the-huong-dan-vien-du-lich-da-nang" (1.001432), cấp lại "cap-lai-the-huong-dan-vien-du-lich-da-nang"
    # (1.004614); +1 Sở Công Thương "dang-ky-khuyen-mai-may-rui-mot-tinh" (2.000004); +1 cổng Bộ Xây dựng
    # "xoa-dang-ky-phuong-tien-thuy" (2.001659).
    # +1 cổng Bộ VHTTDL chọn Sở (10/11): thẻ HDV quốc tế "cap-the-huong-dan-vien-du-lich-quoc-te" (1.004628).
    # +1 cổng Bắc Ninh (10/11) "cap-lai-giay-chung-nhan-do-bi-mat-bac-ninh" (1.115465).
    # +1 cổng iGate Khánh Hòa (10/11) "dinh-chinh-gcn-da-cap-khanh-hoa" (1.012790, luồng "xay-dung").
    # +1 hộ tịch (12/11) "khai-sinh-nuoc-ngoai" (2.000528; 13/11 chuyển sang luồng "tu-phap" — cổng thật là Bộ Tư pháp).
    # +2 cổng iGate Lâm Đồng (12/11) "dang-ky-dat-dai-lan-dau-lam-dong" (1.116360),
    # "dang-ky-dien-tich-tang-them-lam-dong" (1.116356), luồng "xay-dung".
    # +1 cổng iGate Lâm Đồng (12/11) "giao-thue-dat-giao-rung-gia-han-su-dung-dat" (1.116366), luồng "xay-dung".
    # +1 cổng Bắc Ninh (12/11) "dang-ky-thay-doi-bien-phap-bao-dam-bac-ninh" (1.011442).
    # +1 cổng Bộ Công an (16/11) "thong-bao-luu-tru" (2.001159).
    # +1 cổng Bộ Công an (16/11) "dang-ky-thuong-tru" (1.004222).
    # +1 cổng Bộ Công an (16/11) "cap-doi-the-can-cuoc" (2.001195).
    # +1 cổng Bộ Công an (16/11) "cap-the-can-cuoc-duoi-14-tuoi" (1.012549 / 1.014062).
    # +1 cổng Bộ Công an dichvucong.bocongan.gov.vn (16/11) "dang-ky-xe-lan-dau-san-xuat-lap-rap-trong-nuoc" (1.012575).
    # +1 cổng Bộ Công an (16/11) "cap-lai-the-can-cuoc" (2.001194).
    # +1 cổng Bộ Công an (16/11) "cap-the-can-cuoc-tu-du-14-tuoi" (2.000200 / 1.014061).
    # +1 cổng Bộ Công an (16/11) "dieu-chinh-thong-tin-ve-cu-tru" (1.010039).
    # +1 cổng Bộ Công an (16/11) "xac-nhan-thong-tin-ve-cu-tru" (1.010041).
    # +1 tư pháp chọn Sở (18/11) "dang-ky-hoat-dong-trung-tam-tu-van-phap-luat" (1.000627, eForm TP-TVPL-01-sđ).
    # +1 tư pháp chọn Sở (18/11) "dang-ky-hanh-nghe-luat-su-voi-tu-cach-ca-nhan" (1.002153, eForm TP-LS-05-sđ).
    # +1 cổng Bộ Y tế cấp Sở (18/11) "cap-gcn-du-dieu-kien-kinh-doanh-duoc-so-y-te" (1.014076, luồng "xay-dung").
    # +1 cổng Bộ Công an dichvucong.bocongan.gov.vn (18/11) "dang-ky-mau-con-dau" (2.001428).
    # +1 cổng Bộ Công an dichvucong.bocongan.gov.vn (18/11) "cap-ho-chieu-pho-thong-o-trong-nuoc" (1.001456).
    # +1 cổng Bộ Công an dichvucong.bocongan.gov.vn (18/11) "cap-thi-thuc-cho-nguoi-nuoc-ngoai-tai-viet-nam" (1.001194).
    # +1 cổng Bộ Công an dichvucong.bocongan.gov.vn (19/11) "cap-the-tam-tru-cho-nguoi-nuoc-ngoai-tai-viet-nam" (1.003460).
    # +1 cổng Bộ Công an dichvucong.bocongan.gov.vn (19/11) "trinh-bao-mat-ho-chieu-pho-thong-cap-xa" (1.010386).
    # +1 cổng Bộ Nội vụ (19/11) "cong-nhan-che-do-khang-chien-nhiem-chat-doc-hoa-hoc" (1.010816): tỉnh → Sở, xã → xã.
    # +1 cổng Bộ Xây dựng (19/11) "cap-giay-phep-lien-van-viet-lao-campuchia" (1.002877): toàn quốc, chọn Sở Xây dựng.
    # +1 cổng iGate Lâm Đồng (19/11) "tinh-tien-su-dung-dat-nd-50-2026-lam-dong" (1.115148), luồng "xay-dung".
    # +1 cổng Bộ Công an dichvucong.bocongan.gov.vn (20/11) "trinh-bao-mat-ho-chieu-pho-thong-cap-tinh" (1.001445).
    # +1 cổng Bộ Công an (20/11) "tach-ho" (1.010038), cùng trang thường trú TT=THUONGTRU_05.
    # +1 cổng Bộ Công an (20/11) "xoa-dang-ky-tam-tru" (1.010028), cùng trang tạm trú TT=TAMTRU_06.
    # +1 cổng Bộ Công an dichvucong.bocongan.gov.vn (20/11) "dang-ky-xe-lan-dau-nhap-khau" (1.013066).
    # +1 cổng Bộ Công an dichvucong.bocongan.gov.vn (20/11) "dang-ky-sang-ten-di-chuyen-xe-cap-tinh" (2.000076).
    # +1 cổng Bộ Công an dichvucong.bocongan.gov.vn (20/11) "thu-hoi-chung-nhan-dang-ky-bien-so-xe-cap-tinh" (2.001485).
    # +2 cổng Bộ Công an (20/11) "thu-hoi-chung-nhan-dang-ky-bien-so-xe-cap-xa" (1.010919), "…-tai-cuc" (2.000311).
    # +1 cổng Bắc Ninh (21/11) "dang-ky-bien-dong-doi-ten-nguoi-su-dung-dat-bac-ninh" (1.115460).
    # +1 cổng Bộ Công an (24/11) "xoa-dang-ky-thuong-tru" (1.003197), cùng trang thường trú TT=THUONGTRU_02.
    # +1 hộ tịch (24/11) "khai-tu-nuoc-ngoai" (1.001766), luồng "tu-phap" (cổng Bộ Tư pháp, eForm khai tử 2053).
    # +1 hộ tịch (24/11) "khai-tu-luu-dong" (1.000419), luồng "tu-phap" (cổng Bộ Tư pháp, eForm khai tử cùng mẫu 2053).
    # +1 cổng Bắc Ninh (24/11) "xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-bac-ninh" (1.115462).
    # +1 cổng Bộ Xây dựng (24/11) "cap-giay-phep-thi-cong-cong-trinh-tren-duong-bo-dang-khai-thac" (1.013061), luồng "xay-dung",
    #    ke_khai không selectSo → chọn Tỉnh + Xã như đấu nối tạm.
    # +1 cổng iGate Khánh Hòa (24/11) "tinh-tien-su-dung-dat-nd-50-2026-khanh-hoa" (1.115148), luồng "xay-dung".
    # +1 Bộ Công an (24/11) "cap-phieu-ly-lich-tu-phap-cong-an-cap-tinh" (3.000333), luồng "tu-phap-moi" chỉ chọn Tỉnh.
    # +1 cổng Lai Châu (25/11) "to-chuc-kinh-te-nhan-chuyen-nhuong-qsdd-du-an-lai-chau" (1.115591).
    # +1 cổng iGate Khánh Hòa (25/11) "dinh-chinh-gcn-cap-lan-dau-sai-sot-khanh-hoa" (1.012796), luồng "xay-dung".
    # +1 cổng Bộ Nội vụ (26/11) "giai-quyet-che-do-mai-tang-cuu-chien-binh-2002307" (2.002307), cấp xã.
    # +6 cổng iGate Ninh Bình (26/11) đất đai: "dang-ky-dat-dai-lan-dau-ninh-binh" (1.013978),
    #    "giao-thue-chuyen-muc-dich-dat-ninh-binh" (1.013949), "cap-doi-gcn-ninh-binh" (1.012783),
    #    "dang-ky-bien-dong-dat-dai-ninh-binh" (1.013831), "dinh-chinh-da-cap-ninh-binh" (1.012790),
    #    "dinh-chinh-gcn-da-cap-ninh-binh" (1.012796), luồng "xay-dung".
    # +1 Cổng DVC quốc gia (27/11) "dang-ky-thanh-lap-ho-kinh-doanh" (1.001612), luồng "tu-phap-moi" chọn Tỉnh + Xã;
    #    bản HkdOnline "dang-ky-kinh-doanh" giữ nguyên.
    # +1 cổng iGate Ninh Bình (27/11) "tach-thua-hop-thua-dat-ninh-binh" (1.012784), luồng "xay-dung", chọn Tỉnh + Xã.
    # +3 cổng Lai Châu (27/11) "dinh-chinh-sai-sot" (1.115585), "dang-ky-dat-dai-tai-san-lan-dau-nguoi-o-nuoc-ngoai"
    #    (1.115583), "ho-tro-mai-tang-dan-toc-thieu-so-lai-chau" (2.002862), chọn Tỉnh + Xã.
    # +1 cổng iGate Khánh Hòa (27/11) "xac-nhan-dieu-kien-dien-tich-nha-o-dang-ky-thuong-tru-khanh-hoa" (1.013314),
    #    luồng "xay-dung", chọn Tỉnh + Xã.
    # +1 cổng iGate Quảng Trị (29/11) "giao-thue-chuyen-muc-dich-dat-quang-tri" (1.013949), luồng "xay-dung", chọn Tỉnh + Xã.
    # +1 cổng iGate Quảng Trị (29/11) "dang-ky-dat-dai-lan-dau-quang-tri" (1.013978), luồng "xay-dung", chọn Tỉnh + Xã.
    # +1 cổng iGate Quảng Trị (29/11) "tinh-tien-su-dung-dat-nd-50-2026-quang-tri" (1.115148), luồng "xay-dung".
    # +1 cổng iGate Quảng Trị (29/11) "dinh-chinh-gcn-cap-lan-dau-sai-sot-quang-tri" (1.012796), luồng "xay-dung".
    # +1 cổng iGate Quảng Trị (29/11) "xac-nhan-dieu-kien-dien-tich-nha-o-dang-ky-thuong-tru-quang-tri" (1.013314), luồng "xay-dung".
    # +1 cổng iGate Quảng Trị (29/11) "dang-ky-dat-dai-lan-dau-to-chuc-quang-tri" (1.012753), luồng "xay-dung", chọn Tỉnh + Xã.
    # +1 cổng iGate Quảng Trị (29/11) "thu-hoi-gcn-cap-lan-dau-khong-dung-quy-dinh-quang-tri" (1.012818), luồng "xay-dung".
    # +1 cổng Bộ Nội vụ (29/11) "cap-giay-xac-nhan-than-nhan-nguoi-co-cong" (1.010833), cấp xã.
    # +1 cổng iGate Quảng Trị (29/11) "dang-ky-bien-dong-chuyen-nhuong-thua-ke-tang-cho-quang-tri" (1.013831), luồng "xay-dung", chỉ chọn Tỉnh.
    # +1 cổng iGate Quảng Trị (29/11) "xoa-dang-ky-bien-phap-bao-dam-quang-tri" (1.011443), luồng "xay-dung", chỉ chọn Tỉnh.
    # +1 cổng iGate Quảng Trị (29/11) "dang-ky-bien-phap-bao-dam-quang-tri" (1.011441), luồng "xay-dung", chỉ chọn Tỉnh.
    # +1 cổng iGate Quảng Trị (30/11) "xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-quang-tri" (1.013947), luồng "xay-dung", chỉ chọn Tỉnh.
    # +1 cổng iGate Quảng Trị (30/11) "dang-ky-bien-dong-doi-ten-nguoi-su-dung-dat-quang-tri" (1.013833), luồng "xay-dung", chỉ chọn Tỉnh.
    # +1 cổng iGate Quảng Trị (30/11) "tach-thua-hop-thua-dat-quang-tri" (1.012784), luồng "xay-dung", chỉ chọn Tỉnh.
    # +1 cổng Bộ Nội vụ (30/11) "giai-quyet-che-do-tro-cap-uu-dai-than-nhan-liet-si" (1.010801), cấp xã.
    # +1 cổng Bộ Tư pháp (01/12) "cap-ban-sao-chung-thuc-tu-ban-chinh-hop-dong-giao-dich" (2.000942), attach-only tư pháp.
    # +1 cổng iGate Quảng Trị (01/12) "cap-doi-gcn-quyen-su-dung-dat-quang-tri" (1.012783), luồng "xay-dung", chỉ chọn Tỉnh.
    # +1 cổng iGate Quảng Trị (01/12) "dinh-chinh-gcn-da-cap-quang-tri" (1.012790), luồng "xay-dung", chỉ chọn Tỉnh.
    # +1 cổng iGate Quảng Trị (01/12) "dang-ky-bien-dong-chuyen-muc-dich-sdd-khong-xin-phep-quang-tri" (1.013992), luồng
    #    "xay-dung", chỉ chọn Tỉnh.
    # +1 cổng iGate Quảng Trị (01/12) "dang-ky-thay-doi-bien-phap-bao-dam-quang-tri" (1.011442), luồng "xay-dung", chỉ chọn
    #    Tỉnh.
    # +1 cổng iGate Khánh Hòa (01/12) "dang-ky-bien-phap-bao-dam-khanh-hoa" (1.011441), luồng "xay-dung", chỉ chọn Tỉnh +
    #    thẻ Chi nhánh VPĐK theo xã.
    # +1 cổng iGate Khánh Hòa (01/12) "xoa-dang-ky-bien-phap-bao-dam-khanh-hoa" (1.011443), luồng "xay-dung", chỉ chọn
    #    Tỉnh + thẻ Chi nhánh VPĐK theo xã.
    # +1 cổng iGate Quảng Trị (01/12) "dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-quang-tri" (1.013995), luồng
    #    "xay-dung", chỉ chọn Tỉnh.
    # +1 cổng Bộ Xây dựng (01/12) "cap-giay-phep-kinh-doanh-van-tai-bang-xe-o-to" (1.000703), luồng "xay-dung", Sở Xây
    #    dựng.
    # +1 cổng iGate Khánh Hòa (02/12) "dang-ky-thay-doi-bien-phap-bao-dam-khanh-hoa" (1.011442), luồng "xay-dung", chỉ
    #    chọn Tỉnh + thẻ Chi nhánh VPĐK theo xã.
    # +1 cổng Bộ Y tế cấp Sở (02/12) "tham-dinh-danh-gia-thuc-hanh-tot-co-so-phan-phoi-thuoc" (1.014203, luồng "xay-dung").
    # +1 cổng Bộ Xây dựng (02/12) "cap-moi-chung-chi-hanh-nghe-xay-dung" (1.013237), luồng "xay-dung", Sở Xây dựng.
    # +1 cổng iGate Quảng Trị (03/12) "giao-dat-o-khong-dau-gia-quang-tri" (1.013962), luồng "xay-dung", chọn Tỉnh + Xã.
    # +1 cổng iGate Quảng Trị (03/12) "thu-hoi-gcn-da-cap-khong-dung-quy-dinh-quang-tri" (1.012791), luồng "xay-dung", chỉ
    #    chọn Tỉnh.
    # +1 cổng iGate Khánh Hòa (03/12) "tach-thua-hop-thua-dat-khanh-hoa" (1.012784), luồng "xay-dung", chọn Tỉnh + gạt
    #    "Sở" + thẻ Chi nhánh VPĐK theo xã.
    # +1 cổng iGate Quảng Trị (05/12) "chap-thuan-chu-truong-dau-tu-ubnd-tinh-quang-tri" (1.009645), luồng "xay-dung", chọn
    #    Tỉnh + gạt "Sở" (Sở Tài chính).
    # +1 cổng iGate Quảng Trị (05/12) "dang-ky-cap-gcn-dien-tich-tang-them-thay-doi-ranh-gioi-quang-tri" (1.012781), luồng
    #    "xay-dung", chỉ chọn Tỉnh.
    # +1 cổng iGate Quảng Trị (05/12) "dang-ky-bien-dong-thoa-thuan-thanh-vien-ho-gia-dinh-quang-tri" (1.013980), luồng "xay-dung",
    #    chỉ chọn Tỉnh.
    # +1 cổng iGate Quảng Trị (05/12) "cap-doi-gcn-va-dang-ky-tai-san-gan-lien-thua-dat-quang-tri" (1.014367), luồng "xay-dung", chỉ
    #    chọn Tỉnh.
    # +1 cổng iGate Quảng Trị (05/12) "cap-doi-gcn-va-dang-ky-bien-dong-doi-ten-quang-tri" (1.014366), luồng "xay-dung", chỉ chọn
    #    Tỉnh.
    # +1 cổng iGate Quảng Trị (05/12) "tach-thua-hop-thua-dong-thoi-chuyen-quyen-su-dung-dat-quang-tri" (1.014365), luồng "xay-dung", chỉ
    #    chọn Tỉnh.
    # +1 cổng iGate Quảng Trị (07/12) "dieu-chinh-du-an-dau-tu-bql-quang-tri" (1.009759), luồng "xay-dung", chọn Tỉnh + gạt
    #    "Sở" (thẻ Ban quản lý khu kinh tế).
    # +1 cổng iGate Quảng Trị (07/12) "chap-thuan-dieu-chinh-chu-truong-dau-tu-ubnd-tinh-quang-tri" (1.009646), như 1.009759.
    # +1 cổng iGate Quảng Trị (07/12) "chap-thuan-chu-truong-dau-tu-bql-quang-tri" (1.009748), như 1.009759.
    # +1 hộ tịch (08/12) "thay-doi-cai-chinh-ho-tich-nuoc-ngoai" (2.000748), luồng "tu-phap" (cổng Bộ Tư pháp, eForm hộ
    #    tịch cùng bộ ô form cũ 1.004859).
    # +1 cổng iGate Quảng Trị (08/12) "cap-doi-gcn-do-dac-lai-quang-tri" (1.117058), luồng "xay-dung", chỉ chọn Tỉnh.
    # +1 cổng Bộ Nội vụ (08/12) "giai-quyet-che-do-ho-tro-theo-hoc-dai-hoc" (1.010821), cấp xã.
    # +1 cổng Lai Châu (08/12) "thu-hoi-gcn-cap-lan-dau-khong-dung-quy-dinh-cap-lai-lai-chau" (1.115586), chọn Tỉnh + Xã.
    # +1 cổng Bộ VHTTDL (08/12) "cap-giay-phep-ban-tin" (1.009374), DVCQG chọn Tỉnh + gạt Sở.
    # +1 cổng Bộ VHTTDL (08/12) "cong-nhan-hang-co-so-luu-tru-du-lich" (1.004594), DVCQG chọn Tỉnh + gạt Sở.
    # +1 cổng Bộ VHTTDL (08/12) "cong-nhan-diem-du-lich" (1.004528), DVCQG chọn Tỉnh + gạt Sở.
    # +1 cổng Bộ VHTTDL (08/12) "cap-giay-phep-thiet-lap-trang-thong-tin-dien-tu-tong-hop" (2.001098), DVCQG chọn Tỉnh + gạt Sở.
    # +1 cổng Bộ VHTTDL (08/12) "sua-doi-bo-sung-giay-phep-thiet-lap-trang-thong-tin-dien-tu-tong-hop" (1.005452), DVCQG chọn Tỉnh + gạt Sở.
    # +1 cổng Bộ Y tế cấp Sở (08/12) "cap-lai-chung-chi-hanh-nghe-duoc" (1.014100), luồng "xay-dung".
    # +1 cổng Bộ VHTTDL (10/12) "chap-thuan-thay-doi-noi-dung-giay-phep-xuat-ban-ban-tin" (1.009386), DVCQG chọn Tỉnh + gạt Sở.
    # +1 cổng Bộ VHTTDL (10/12) "dang-cai-to-chuc-giai-thi-dau-vo-dich-tung-mon-the-thao-cap-tinh" (1.001782), DVCQG chọn Tỉnh + gạt Sở.
    # +1 cổng Bộ VHTTDL (11/12) "cap-giay-chung-nhan-du-dieu-kien-kinh-doanh-hoat-dong-the-thao" (1.002396), DVCQG chọn Tỉnh + gạt Sở.
    # +1 cổng Bộ Nội vụ (11/12) "giai-quyet-che-do-mai-tang-thanh-nien-xung-phong-thoi-ky-chong-phap" (2.002308), cấp xã.
    # +1 cổng Bộ Công Thương (11/12) "cap-lai-giay-phep-khai-thac-khoang-san" (1.116659), DVCQG chọn Tỉnh + gạt Sở.
    # +1 cổng Bắc Ninh attach-only (11/12) "tinh-tien-su-dung-dat-nd-50-2026-bac-ninh" (1.115148), chọn Tỉnh + Phường/Xã.
    # +3 cổng ĐKKD qua mạng (14/12) "thanh-lap-cong-ty-tnhh-mot-thanh-vien" (2.001583), "thanh-lap-cong-ty-tnhh-hai-thanh-vien",
    # "thanh-lap-cong-ty-co-phan" (2.002043), máy điền doanh nghiệp (supportsEnterpriseFlow).
    # +1 cổng Bộ Tư pháp (14/12) "nhap-quoc-tich-viet-nam-o-trong-nuoc" (2.002039), attach-only tư pháp, DVCQG chọn Tỉnh +
    #    gạt Sở (Sở Tư pháp).
    # +1 cổng Bộ Tư pháp (14/12) "dang-ky-giam-sat-viec-giam-ho" (3.000323), eForm tư pháp, chọn Tỉnh + Xã.
    # +1 cổng Bắc Ninh (14/12) "dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-bac-ninh" (1.115474), tích Sở.
    # +1 cổng Bộ Xây dựng (14/12) "dang-ky-phuong-tien-lan-dau-chua-khai-thac" (1.004088), luồng "xay-dung", chọn Tỉnh + Xã.
    assert len(procedures) == 275

    for procedure in procedures:
        key = procedure["key"]
        assert get_pipeline(key) is core_registry.get_pipeline(key)
        assert get_attach_pipeline(key) is core_registry.get_attach_pipeline(key)
        if procedure.get("mode") != "attach":
            assert get_pipeline(key) is not None, key
        if procedure.get("hasAttachmentStep"):
            assert get_attach_pipeline(key) is not None, key


def test_thu_tuc_bac_ninh_hien_dung_ten_hanh_chinh_cua_registry_loi():
    # label = tên hành chính thật (bỏ tiền tố "[Tỉnh Bắc Ninh] " của lõi); shortLabel chỉ cắt gọn tên
    # đó, không diễn đạt lại ("Cấp đổi sổ đỏ") và không gắn "(Bắc Ninh)".
    core_label = {procedure["key"]: procedure["label"] for procedure in core_registry.PROCEDURES}
    bac_ninh = [p for p in public_list() if p["key"].endswith("-bac-ninh")]
    # +1 "dinh-chinh-gcn-da-cap-1115476-bac-ninh" (cùng thủ tục, khác trường hợp); +1 "cap-lai-giay-chung-nhan-do-bi-mat-bac-ninh".
    # +1 "dang-ky-thay-doi-bien-phap-bao-dam-bac-ninh" (12/11); +1 "dang-ky-bien-dong-doi-ten-nguoi-su-dung-dat-bac-ninh"
    # (21/11); +1 "xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-bac-ninh" (24/11); +1 "tinh-tien-su-dung-dat-nd-50-2026-bac-ninh"
    # (11/12); +1 "dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-bac-ninh" (14/12).
    assert len(bac_ninh) == 22
    for procedure in bac_ninh:
        assert core_label[procedure["key"]] == "[Tỉnh Bắc Ninh] " + procedure["label"], procedure["key"]
        short = procedure.get("shortLabel", "")
        assert "Bắc Ninh" not in short and "sổ" not in short.lower(), procedure["key"]
