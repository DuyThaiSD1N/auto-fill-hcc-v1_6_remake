from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.deps import require_auth
from app.dashboard.categories import CATEGORIES, category_of_procedure
from app.dossiers.rating_card import RATING_CARD
from app.procedures.ke_khai_links import (
    KE_KHAI_LINKS,
    account_province_slug,
    link_province_slugs,
    procedure_province_slugs,
    visible_in_province,
    with_agency_so_toggles,
    with_ke_khai_detect_urls,
    with_province_only,
)
from app.form_snapshots.step_rules import portal_step_rules
from app.procedures.agency_level import with_agency_level
from app.procedures.bca import for_role
from app.procedures.portal_submit import portal_submit_rules
from app.procedures.registry import public_list, with_account_attach_off, without_tam_an
from app.config import settings
from app.page_snapshots import relay as page_snapshots

router = APIRouter(prefix="/api/v1", tags=["procedures"])

_bearer = HTTPBearer(auto_error=False)


async def _optional_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict | None:
    # Có gửi token thì token phải hợp lệ (401 để extension refresh rồi gọi lại), không gửi thì
    # coi như khách — extension bản cũ gọi trơn trước khi đăng nhập.
    if not creds or not creds.credentials:
        return None
    return await require_auth(creds)


@router.get("/procedures")
async def procedures(user: dict = Depends(require_auth)):
    # portalSubmit đi ghép ở đây thay vì đẻ endpoint riêng: popup đã gọi /procedures ngay khi
    # mở panel, và luật nhận nút nộp cũng là config theo cổng như detect/label. Extension bản
    # cũ bỏ qua khóa lạ nên không vỡ.
    # ratingCard đi cùng vì lý do y hệt: câu chữ phiếu đánh giá là config server-driven, và
    # Handfree đã dùng chính bộ này qua đường chat. Một nguồn, hai kênh.
    # Thủ tục riêng của tỉnh (provinceOnly) chỉ trả cho tài khoản đúng tỉnh — lọc ở đây nên
    # extension không thấy, không tự nhận diện được thủ tục tỉnh khác.
    # Tài khoản Bộ Công an chỉ nhận thủ tục Bộ Công an: không thấy, không tự nhận diện thủ tục khác.
    # Thủ tục tạm ẩn (registry.TAM_AN_KEYS) không trả về: extension không thấy, không tự nhận diện trang.
    listed = for_role(with_province_only(without_tam_an(public_list()), procedure_province_slugs), user.get("role"))
    # Thủ tục tắt đính kèm theo phường của tài khoản (registry.ATTACH_OFF_BY_WARD): hasAttachmentStep False → popup ẩn
    # nút "Đính kèm".
    listed = with_account_attach_off(listed, user)
    return {
        "procedures": with_ke_khai_detect_urls(
            visible_in_province(listed, account_province_slug(user))
        ),
        "portalSubmit": portal_submit_rules(),
        "portalStep": portal_step_rules(),
        "ratingCard": RATING_CARD,
        # Chụp trang cổng ở các mốc hồ sơ (POST /dossiers/{id}/page-snapshots), chung cờ với handfree; bản cũ không đọc.
        "pageSnapshot": {"enabled": page_snapshots.enabled(), "maxPerDossier": settings.handfree_page_snapshot_max},
    }


# Danh mục link kê khai: chỉ là URL công khai trên Cổng DVC quốc gia, KHÔNG kèm dữ liệu hồ sơ.
# Để mở (không require_auth) vì extension dựng ô "Đi đến thủ tục" ngay lúc mở panel, trước cả khi
# cán bộ đăng nhập — giữ đúng hành vi hồi danh mục còn đóng gói trong extension. Có token thì lọc
# thủ tục riêng của tỉnh theo tài khoản như /procedures; extension nạp lại sau khi đăng nhập.
@router.get("/procedures/ke-khai-links")
async def ke_khai_links(user: dict | None = Depends(_optional_user)):
    # Thủ tục "Sở hoặc UBND xã" (agencyLevelByAccount): trải sẵn nhánh theo tài khoản vào selectSo /
    # submitCardIncludes cho Auto Fill bản cũ chỉ đọc các trường đó; bản mới tự chọn lại theo xã đang chọn trên popup.
    shown = without_tam_an(KE_KHAI_LINKS)
    if user is None:
        links, _ = with_agency_so_toggles([with_agency_level(link, "", "") for link in shown], None)
        return {"links": _with_category(links), "categories": CATEGORIES}
    by_key = {str(p.get("key") or ""): p for p in public_list()}
    links = with_province_only(shown, lambda link: link_province_slugs(link, by_key))
    links = [with_agency_level(link, user.get("role"), user.get("xa")) for link in for_role(links, user.get("role"))]
    # Lựa chọn "Phường/ Xã | Sở" (đất đai Quảng Trị cấp tỉnh): chỉ tài khoản cấp xã của đúng tỉnh; bảng đi kèm một lần.
    links, toggles = with_agency_so_toggles(visible_in_province(links, account_province_slug(user)), user)
    return {"links": _with_category(links), "agencySoToggles": toggles, "categories": CATEGORIES}


def _with_category(links: list[dict]) -> list[dict]:
    """Gắn lĩnh vực quầy cho từng link: bảng ghim dịch vụ theo máy của Auto Fill lọc theo lĩnh vực. Bản cũ bỏ qua khoá lạ."""
    out = []
    for link in links:
        category = category_of_procedure(str(link.get("key") or ""), [str(link.get("code") or "")])
        out.append({**link, "category": category} if category else link)
    return out
