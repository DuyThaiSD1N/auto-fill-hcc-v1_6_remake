from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.process.schemas import FileItem


class AttachmentPlanReq(BaseModel):
    procedure: str
    options: dict[str, Any] = Field(default_factory=dict)
    files: list[FileItem]


class AttachmentSourceSegment(BaseModel):
    """Một phần trang lấy từ file gốc để FE dựng lại tài liệu đính kèm.

    `pageIndexes` dùng chỉ số 0-based đúng với pdf-lib. Khi None, FE dùng toàn bộ file.
    Tách riêng contract này khỏi `sourceFileIndexes` để không đổi nghĩa gộp nguyên file đã có.
    """

    fileIndex: int = Field(ge=0)
    pageIndexes: list[Annotated[int, Field(ge=0)]] | None = None


class WalletPick(BaseModel):
    """Tệp có sẵn trong Ví cá nhân của cổng (Bộ Tư pháp): FE mở ví của dòng và bấm "Chọn" thay vì tải lên."""
    id: str
    name: str = ""
    tab: Literal["uploaded", "issued"] = "uploaded"


class AttachmentPlanItem(BaseModel):
    fileIndex: int
    # Các file gốc (theo thứ tự) FE sẽ GỘP thành 1 PDF cho item này; None/1 phần tử = file lẻ.
    sourceFileIndexes: list[int] | None = None
    # Các đoạn trang (theo thứ tự) FE sẽ trích rồi gộp thành 1 PDF. Chỉ planner cần tách tài liệu
    # trong cùng một PDF mới trả field này; planner cũ không bị thay đổi hành vi.
    sourceSegments: list[AttachmentSourceSegment] | None = None
    fileName: str
    documentName: str
    componentName: str = ""
    # "supplementary": ô đính kèm bổ sung ngoài danh mục (vd cổng Bắc Ninh: fsfile...fileDinhKem)
    # — FE gán file vào input bổ sung, không cần componentName.
    # "attp-row": bảng-checkbox Angular CDK (vd ATTP cấp lại — Bộ Công Thương): mỗi dòng có checkbox +
    # radio Bản chính/Bản sao + ô upload; FE khớp dòng theo componentName, tick + chọn loaiBan + set file.
    # "add-document-dialog": cổng Angular có nút "Thêm giấy tờ"; FE chọn componentName trong modal,
    # tạo dòng mới rồi dùng lại engine attp-row để upload.
    # "bca-row": Cổng DVC Bộ Công an (đăng ký tạm trú / thường trú / điều chỉnh thông tin cư trú) — mục "Hồ sơ đính
    # kèm" ngay trên trang kê khai; FE (attachFilesByBcaPlan) mở nhóm theo groupIndex/groupLabel (hoặc lấy bảng hiện
    # sẵn khi bcaPlainTable), tìm dòng chứa rowKey hoặc thêm dòng khi newRow.
    target: Literal["existing", "new", "fixed-slot", "supplementary", "attp-row", "add-document-dialog", "bca-row"]
    componentIndex: int | None = None
    needsAddComponent: bool
    detectedType: str | None = None
    # Quan hệ hồ sơ khi một batch Chứng thực chữ ký được chia thành nhiều tab. Các planner khác
    # không trả ba field này nên hợp đồng cũ vẫn giữ nguyên.
    bundleId: str | None = None
    bundleRole: Literal["signature_document", "identity"] | None = None
    # shared: một giấy tùy thân dùng chung và chỉ đính ở tab đầu; matched: giấy tùy thân khớp riêng
    # với người ký của bundle.
    identityScope: Literal["shared", "matched"] | None = None
    # Chế độ tách hồ sơ (đa tab): engine mặc định ép mọi tệp về STT1; True = giữ đúng dòng kế hoạch
    # (chứng thực giao dịch: dòng "Dự thảo giao dịch"). Extension cũ không đọc → không gửi splitMode.
    keepPlannedRow: bool | None = None
    # Dùng cho target "fixed-slot" (vd Hỗ trợ mai táng): chỉ định ô upload cố định trên form.
    slotKey: str | None = None
    slotIndex: int | None = None
    slotName: str | None = None
    # Bảng thành phần chia NHÁNH/NHÓM (cổng iGate VNPT Lào Cai: "a) Đối với trường hợp…", "(1) Hồ sơ đề nghị…"):
    # FE khoanh các dòng dưới tiêu đề nhóm (sectionHeader, đã fold) rồi khớp dòng theo slotKeywords (đã fold),
    # tick checkbox dòng khi tickRow. KHÔNG khai ở đây thì response_model lược mất → FE không tìm được ô.
    sectionHeader: str | None = None
    slotKeywords: list[str] | None = None
    tickRow: bool | None = None
    # FE chỉ gán thẳng file vào input, KHÔNG bấm option "Chọn tệp tin" (cổng iGate VNPT mở hộp thoại file OS).
    noChooserClick: bool | None = None
    # Ô "Số bản" của dòng fixed-slot (vd số trang Giấy chứng nhận); FE ghi khi có (setFixedSlotRowCopies).
    soBan: int | None = None
    # Ô DỰ PHÒNG khi cổng chặn tổng dung lượng của một loại giấy tờ (khai sinh liên thông:
    # "không được quá 2.6MB"). FE chỉ dùng khi cổng THẬT SỰ báo quá dung lượng — không phải
    # đường đi mặc định. Planner chỉ gắn cho giấy tờ được phép dời ô.
    fallbackSlotKey: str | None = None
    fallbackSlotIndex: int | None = None
    fallbackSlotName: str | None = None
    # Với một số cổng, cùng một dòng giấy tờ chỉ nhận một file mỗi lần bấm "Chọn tệp tin".
    # FE sẽ mở lại đúng slot và upload từng file thay vì gộp nhiều file vào một input.
    repeatUpload: bool | None = None
    # Dùng cho đăng ký hộ kinh doanh (cổng HkdOnline): loại tài liệu cổng — "BUSREGFRM" | "OTHERS".
    # FE tự suy attId (ô modal khai báo) + droptypleValue (ô "Loại đính kèm") từ category.
    category: str | None = None
    # Dùng cho target "attp-row": chọn radio "Bản chính"/"Bản sao" trên dòng giấy tờ.
    loaiBan: str | None = None
    # Số bản khai trong modal "Thêm giấy tờ" trước khi dòng upload được tạo.
    quantity: int | None = Field(default=None, ge=1)
    # Dùng cho target "add-document-dialog": modal "Thêm giấy tờ" không tạo được dòng (cổng không có
    # loại giấy tờ này trong danh mục…) thì FE ĐÍNH CHUNG tệp vào dòng attp-row có tên này thay vì bỏ.
    fallbackComponentName: str | None = None
    # Dùng cho target "add-document-dialog" khi ô "Giấy tờ" của modal là DANH SÁCH CHỌN cố định (cổng
    # Quảng Ngãi): FE chọn mục đầu tiên chứa một gợi ý (thứ tự cụ thể → chung). Không khai ở đây thì
    # response_model lược mất.
    formOptionHints: list[str] | None = None
    # Dùng cho engine attp-row: các dòng cổng TICK SẴN nhưng hồ sơ không có giấy tờ (vd "Giấy phép lao
    # động … đối với người nước ngoài") → FE BỎ TICK nếu dòng chưa có tệp và không nằm trong kế hoạch.
    untickRows: list[str] | None = None
    # Engine attp-row: cổng tick sẵn MỌI dòng → trước khi đính FE bấm "Chọn/Bỏ chọn tất cả" cho tới khi
    # không còn dòng nào tick (chỉ khi chưa dòng nào có tệp), rồi tick lại dòng sắp đính.
    untickUnplannedRows: bool | None = None
    # Target "bca-row" (Cổng DVC Bộ Công an). KHÔNG khai ở đây thì response_model lược mất → FE không mở được nhóm
    # giấy tờ / không tìm được dòng.
    groupIndex: int | None = None
    groupLabel: str | None = None
    rowKey: str | None = None
    newRow: bool | None = None
    # Thủ tục một trường hợp: bảng giấy tờ hiện sẵn (#tblGiayToDinhKem), không có nhóm để bấm.
    bcaPlainTable: bool | None = None
    # Ô phụ của dòng: {"kind": Loại giấy tờ, "count": Số lượng, "note": Ghi chú}.
    rowFields: dict[str, str] | None = None
    # Mục dùng nguyên một tệp lấy từ Ví cá nhân (chỉ khi extension gửi options.walletFiles — app/attachments/wallet_pick.py).
    walletPick: WalletPick | None = None
    # Trang nộp Cổng DVC quốc gia (SurveyJS): chọn option chứa chữ này ở ô "Chọn trường hợp thực hiện" TRƯỚC khi đính
    # (vd đăng ký thành lập hộ kinh doanh: giấy ủy quyền nộp hồ sơ cần dòng của trường hợp ủy quyền); nhiều option cùng
    # chứa chữ thì lấy option có executionCasePrefer (đã fold). KHÔNG khai ở đây thì response_model lược mất → extension
    # không chọn trường hợp, giấy rơi về dòng dự phòng.
    executionCase: str | None = None
    executionCasePrefer: str | None = None
    # Cổng Bộ Tư pháp (Chứng thực bản sao): nhãn chọn ở cột "Loại chứng thực" của dòng sau khi đính, vd "Chứng thực
    # điện tử". Server đặt theo tài khoản (chung_thuc_ban_sao/attach/stt1_virtual.py); gắn trên TỪNG mục nên tách hồ
    # sơ đa tab thì mỗi tab tự mang theo. None = giữ lựa chọn của cổng.
    certificationType: str | None = None


class AttachmentPlanResp(BaseModel):
    attachments: list[AttachmentPlanItem]
    extracted: dict[str, Any] = Field(default_factory=dict)
    stats: dict[str, Any] = Field(default_factory=dict)
    errors: list[str] = Field(default_factory=list)
    # Mã hỗ trợ (request_id) trả về FE để cán bộ copy. KHÔNG khai báo ở đây thì response_model
    # sẽ LƯỢC MẤT field router gắn vào result → FE không hiện được chip mã hỗ trợ.
    requestId: str | None = None
    # Directive hotfix (chỉ Chứng thực bản sao, tài khoản Đà Nẵng/Hải Châu): yêu cầu extension
    # chèn 1 file ẢO (copy đổi tên của file thật) vào ô STT1. Không khai ở đây thì response_model
    # lược mất → extension không nhận được directive. None với mọi trường hợp khác.
    stt1VirtualCopy: dict[str, Any] | None = None
    # Bản nén thay tệp gốc vượt giới hạn dung lượng của cổng (Cổng DVC quốc gia mới < 2 MB), khóa = fileIndex
    # dạng chuỗi, giá trị {name, type, dataUrl, ...}. Extension thay tệp trước khi đính. None = không thay.
    replaceFiles: dict[str, dict[str, Any]] | None = None
    # True = kế hoạch rỗng CÓ CHỦ Ý theo cấu hình tài khoản (vd TTHN phường Đông Hà chỉ đính ủy quyền mà hồ sơ
    # không có ủy quyền): extension coi như đính xong, không báo "Chưa đính kèm được". None với mọi trường hợp khác.
    nothingToAttach: bool | None = None
    # Ô trên trang kê khai mà bước đính kèm điền luôn (hộ chiếu 1.001456: ô Ảnh chân dung `filename46`, comp
    # "bca-photo", value {name, type, dataUrl}). Extension gửi xuống trang bằng lệnh fillFields trước khi đính.
    # Mang ảnh base64 → không ghi vào trace. None = không có.
    pageFields: list[dict[str, Any]] | None = None


class ClientAttachmentFileMeta(BaseModel):
    """Metadata file do extension tự đính; tuyệt đối không chứa nội dung file."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    type: str = "application/octet-stream"
    role: str = "attachment"
    size: int = Field(default=0, ge=0)


class ClientAttachmentTraceReq(BaseModel):
    """Ghi trace cho case đính kèm hoàn toàn tại trình duyệt."""

    procedure: str
    options: dict[str, Any] = Field(default_factory=dict)
    files: list[ClientAttachmentFileMeta]
    attachments: list[AttachmentPlanItem]


class ClientAttachmentTraceResp(BaseModel):
    requestId: str
