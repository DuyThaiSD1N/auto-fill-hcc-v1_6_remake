"""Tự khám phá cấu hình bổ sung ô theo thủ tục.

Mỗi ``app/pipelines/<tên>/handfree/field_review.py`` (thủ tục dùng chung pipeline mà tờ khai khác tên ô thì thêm
``field_review_<biến thể>.py`` cùng thư mục) khai ``PROCEDURE_KEYS``, ``REQUIRED`` (tên ô bắt buộc trên
tờ khai), tuỳ chọn ``NO_SECTION`` (ô không thuộc phần nào — hỏi không kèm tên phần), ``NO_ASK`` (ô không hỏi,
không tô, không đếm), ``ZERO_IS_EMPTY`` (ô cổng để sẵn 0: còn 0 mà công dân chưa trả lời thì coi là trống),
``TEXT_DATES`` (ô chữ nhận ngày dd/mm/yyyy | mm/yyyy | yyyy: hỏi như ô ngày, ghi dạng chữ) và ``LOOKUP`` (ô kích
hoạt tra cứu CSDL của cổng: điền xong chờ cổng đổ dữ liệu rồi mới tìm ô kế tiếp), ``COPY_QUANTITY`` (cặp ô
"Đề nghị cấp bản sao" Có/Không + ô số lượng cổng chỉ dựng sau khi chọn Có: nói "có, ba bản" là điền cả hai),
``OTHER_TEXT`` ({ô tích: (lựa chọn "Khác", tên ô ghi chữ đi kèm)} — ô ghi chữ cổng chỉ dựng sau khi tích "Khác" và không
nằm trong danh sách hỏi: công dân nói một giá trị ngoài các lựa chọn thì tích "Khác" rồi ghi đúng lời đó vào ô đi kèm),
``NESTED`` (tên khối x-select-area chứa thông tin một người — ô con không có thẻ x-* riêng: extension tách từng ô con,
ô chọn không tên mang khóa "<khối>#<nhãn>"; cần extension có cờ supportsFieldReviewNested, trừ khi khai thêm
``NESTED_OPTIONAL = True``: bản đọc cũ coi cả khối là một ô vẫn dùng được), ``HMONG`` + ``HMONG_LABELS`` (bật vòng hỏi ở
chế độ tiếng Mông; {tên ô: (nhãn Mông, tên phần Mông)} cho lời đọc), ``REQUIRED_ONLY`` (chỉ bổ sung ô bắt buộc).
Vòng bổ sung bản 2 (``FIELD_REVIEW_V2 = True``) thêm ``VOCABULARY`` (cách người dân gọi các phần) và ``GROUPS`` (cụm ô hỏi
liền nhau, hỏi gộp một câu; khối địa chỉ tự là một cụm). ``FREE_EDIT = True``: sửa ô bất kỳ bằng lời / gõ sau khi điền
(agent của bản 2 + ``VOCABULARY``), không cần đang trong vòng hỏi; vòng hỏi ô trống giữ nguyên bản đang khai.
Thủ tục không có file này thì không bật vòng bổ sung. Lỗi cấu hình hoặc trùng key được phát hiện ngay lúc khởi động.
"""
from importlib import import_module
from pathlib import Path


def _names(module_name: str, value, attr: str) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)) or not all(isinstance(v, str) and v.strip() for v in value):
        raise RuntimeError(f"{module_name}.{attr} phải là danh sách tên ô")
    return tuple(value)


def _discover() -> dict[str, dict]:
    configs: dict[str, dict] = {}
    pipelines_dir = Path(__file__).resolve().parents[4] / "pipelines"
    for config_path in sorted(pipelines_dir.glob("*/handfree/field_review*.py")):
        module_name = f"app.pipelines.{config_path.parent.parent.name}.handfree.{config_path.stem}"
        module = import_module(module_name)
        procedure_keys = getattr(module, "PROCEDURE_KEYS", None)
        if not procedure_keys:
            raise RuntimeError(f"{module_name} thiếu PROCEDURE_KEYS")
        config = {
            "required": _names(module_name, getattr(module, "REQUIRED", None), "REQUIRED"),
            "noSection": _names(module_name, getattr(module, "NO_SECTION", ()), "NO_SECTION"),
            "noAsk": _names(module_name, getattr(module, "NO_ASK", ()), "NO_ASK"),
            "zeroIsEmpty": _names(module_name, getattr(module, "ZERO_IS_EMPTY", ()), "ZERO_IS_EMPTY"),
            "textDates": _names(module_name, getattr(module, "TEXT_DATES", ()), "TEXT_DATES"),
            "lookup": _names(module_name, getattr(module, "LOOKUP", ()), "LOOKUP"),
        }
        mirror = _names(module_name, getattr(module, "MIRROR", ()), "MIRROR")
        if mirror:
            if not all(item.count("=") == 1 and all(item.split("=")) for item in mirror):
                raise RuntimeError(f"{module_name}.MIRROR phải là các chuỗi 'ô trả lời=ô ghi kèm'")
            config["mirror"] = mirror
        nested = _names(module_name, getattr(module, "NESTED", ()), "NESTED")
        if nested:
            config["nested"] = nested
        # Khối lồng không bắt buộc extension mới: bản đọc cũ coi cả khối là một ô (hỏi ô đầu) vẫn chạy được.
        nested_optional = getattr(module, "NESTED_OPTIONAL", False)
        if not isinstance(nested_optional, bool):
            raise RuntimeError(f"{module_name}.NESTED_OPTIONAL phải là True/False")
        if nested_optional:
            config["nestedOptional"] = True
        copy_quantity = _names(module_name, getattr(module, "COPY_QUANTITY", ()), "COPY_QUANTITY")
        if copy_quantity:
            if len(copy_quantity) != 2:
                raise RuntimeError(f"{module_name}.COPY_QUANTITY phải là cặp (ô Có/Không, ô số lượng)")
            config["copyQuantity"] = copy_quantity
        other_text = getattr(module, "OTHER_TEXT", {})
        if not isinstance(other_text, dict) or not all(
            isinstance(k, str) and k.strip() and isinstance(v, (list, tuple)) and len(v) == 2
            and all(isinstance(x, str) and x.strip() for x in v) for k, v in other_text.items()
        ):
            raise RuntimeError(f"{module_name}.OTHER_TEXT phải là {{ô tích: (lựa chọn Khác, ô ghi chữ)}}")
        if other_text:
            config["otherText"] = {k: tuple(v) for k, v in other_text.items()}
        # REQUIRED_ONLY = True: chỉ bổ sung ô bắt buộc — ô không bắt buộc còn trống không đếm, không hỏi; hết ô bắt buộc là
        # xong vòng bổ sung.
        required_only = getattr(module, "REQUIRED_ONLY", False)
        if not isinstance(required_only, bool):
            raise RuntimeError(f"{module_name}.REQUIRED_ONLY phải là True/False")
        if required_only:
            config["requiredOnly"] = True
        # Vòng bổ sung bản 2 (agent điều phối + agent chuyên môn) bật theo từng thủ tục.
        v2 = getattr(module, "FIELD_REVIEW_V2", False)
        if not isinstance(v2, bool):
            raise RuntimeError(f"{module_name}.FIELD_REVIEW_V2 phải là True/False")
        if v2:
            config["v2"] = True
        # FREE_EDIT = True: điền xong, công dân nói / gõ "sửa ô X là …" bất cứ lúc nào (không cần đang trong vòng hỏi ô
        # trống) → trợ lý sửa đúng ô đó bằng agent của vòng bản 2 (VOCABULARY dùng chung). Không đổi vòng hỏi ô trống:
        # thủ tục không khai FIELD_REVIEW_V2 thì vòng đó vẫn là bản 1.
        free_edit = getattr(module, "FREE_EDIT", False)
        if not isinstance(free_edit, bool):
            raise RuntimeError(f"{module_name}.FREE_EDIT phải là True/False")
        if free_edit:
            config["freeEdit"] = True
        # Vòng bổ sung bản 2: cách người dân gọi các phần / người của thủ tục, nạp vào prompt agent điều phối.
        vocabulary = getattr(module, "VOCABULARY", "")
        if not isinstance(vocabulary, str):
            raise RuntimeError(f"{module_name}.VOCABULARY phải là chuỗi")
        if vocabulary.strip():
            config["vocabulary"] = vocabulary.strip()
        # Vòng bổ sung bản 2: cụm ô hỏi liền nhau, hỏi gộp một câu — ((tên cụm, (tên ô, …)), …).
        groups = getattr(module, "GROUPS", ())
        if not isinstance(groups, (list, tuple)) or not all(
            isinstance(g, (list, tuple)) and len(g) == 2 and isinstance(g[0], str) and g[0].strip()
            and _names(module_name, g[1], "GROUPS") for g in groups
        ):
            raise RuntimeError(f"{module_name}.GROUPS phải là ((tên cụm, (tên ô, …)), …)")
        names = [name for _, members in groups for name in members]
        if len(names) != len(set(names)):
            raise RuntimeError(f"{module_name}.GROUPS có ô nằm trong hai cụm")
        if groups:
            config["groups"] = tuple((title.strip(), tuple(members)) for title, members in groups)
        # Chế độ tiếng Mông: HMONG = True bật vòng hỏi ở chế độ Mông; HMONG_LABELS = {tên ô: (nhãn Mông, tên phần Mông)}
        # cho lời đọc Mông (nhãn trên tờ khai là tiếng Việt).
        hmong = getattr(module, "HMONG", False)
        hmong_labels = getattr(module, "HMONG_LABELS", {})
        if not isinstance(hmong, bool) or not isinstance(hmong_labels, dict) or not all(
            isinstance(k, str) and k.strip() and isinstance(v, (list, tuple)) and len(v) == 2
            and isinstance(v[0], str) and v[0].strip() and isinstance(v[1], str) for k, v in hmong_labels.items()
        ):
            raise RuntimeError(f"{module_name}.HMONG phải là True/False, HMONG_LABELS là {{tên ô: (nhãn, phần)}}")
        if hmong:
            if not hmong_labels:
                raise RuntimeError(f"{module_name}.HMONG = True cần HMONG_LABELS")
            config["hmong"] = True
            config["hmongLabels"] = {k: (v[0].strip(), v[1].strip()) for k, v in hmong_labels.items()}
        for raw_key in procedure_keys:
            procedure_key = str(raw_key or "").strip()
            if not procedure_key:
                raise RuntimeError(f"{module_name} chứa procedure key rỗng")
            if procedure_key in configs:
                raise RuntimeError(f"Trùng cấu hình bổ sung ô cho {procedure_key}")
            configs[procedure_key] = config
    return configs


_CONFIGS = _discover()


def get(procedure_key: str) -> dict | None:
    return _CONFIGS.get(str(procedure_key or ""))
