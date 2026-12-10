import asyncio
import logging
import time
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends

from app.audit import service as audit
from app.core.deps import require_auth
from app.core.errors import AppError
from app.dossiers import repo as dossiers_repo
from app.dossiers.options import dossier_id_from_options
from app.monitor import persist as monitor_persist
from app.monitor import recorder as mon
from app.pipelines.cai_chinh_dvc_moi.process.mapper import (
    with_account_process_options as with_cai_chinh_account_process_options,
)
from app.pipelines.cap_giay_phep_xay_dung.process.mapper import (
    with_account_process_options as with_gpxd_account_process_options,
)
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import (
    with_account_process_options as with_dat_dai_lan_dau_khanh_hoa_account_process_options,
)
from app.pipelines.dang_ky_kinh_doanh.process.mapper import (
    with_account_process_options as with_hkd_account_process_options,
)
from app.pipelines.dang_ky_thanh_lap_ho_kinh_doanh.process.mapper import (
    with_account_process_options as with_hkd_dvcqg_account_process_options,
)
from app.pipelines.giao_thue_chuyen_muc_dich_dat_ninh_binh.process.mapper import (
    with_account_process_options as with_giao_dat_ninh_binh_account_process_options,
)
from app.pipelines.khai_sinh_dang_ky_lai.process.mapper import (
    with_account_process_options as with_khai_sinh_dang_ky_lai_account_process_options,
)
from app.pipelines.khai_sinh_lien_thong.process.mapper import (
    with_account_process_options as with_khai_sinh_lien_thong_account_process_options,
)
from app.pipelines.khuyet_tat.process.mapper import (
    with_account_process_options as with_khuyet_tat_account_process_options,
)
from app.pipelines.thong_bao_luu_tru.process.mapper import (
    with_account_process_options as with_thong_bao_luu_tru_account_process_options,
)
from app.pipelines.dang_ky_thuong_tru.process.mapper import (
    with_account_process_options as with_dang_ky_thuong_tru_account_process_options,
)
from app.pipelines.dieu_chinh_thong_tin_ve_cu_tru.process.mapper import (
    with_account_process_options as with_dieu_chinh_cu_tru_account_process_options,
)
from app.pipelines.xac_nhan_thong_tin_ve_cu_tru.process.mapper import (
    with_account_process_options as with_xac_nhan_cu_tru_account_process_options,
)
from app.pipelines.tach_ho.process.mapper import (
    with_account_process_options as with_tach_ho_account_process_options,
)
from app.pipelines.xoa_dang_ky_tam_tru.process.mapper import (
    with_account_process_options as with_xoa_tam_tru_account_process_options,
)
from app.pipelines.xoa_dang_ky_thuong_tru.process.mapper import (
    with_account_process_options as with_xoa_thuong_tru_account_process_options,
)
from app.pipelines.cap_doi_the_can_cuoc.process.mapper import (
    with_account_process_options as with_cap_doi_the_can_cuoc_account_process_options,
)
from app.pipelines.cap_the_can_cuoc_duoi_14_tuoi.process.mapper import (
    with_account_process_options as with_cap_the_can_cuoc_duoi_14_tuoi_account_process_options,
)
from app.pipelines.cap_the_can_cuoc_tu_du_14_tuoi.process.mapper import (
    with_account_process_options as with_cap_the_can_cuoc_tu_du_14_tuoi_account_process_options,
)
from app.pipelines.cap_lai_the_can_cuoc.process.mapper import (
    with_account_process_options as with_cap_lai_the_can_cuoc_account_process_options,
)
from app.pipelines.ho_tro_mai_tang.process.mapper import (
    with_account_process_options as with_mai_tang_account_process_options,
)
from app.pipelines.ho_tro_mai_tang_huu_tri_xa_hoi.process.mapper import (
    with_account_process_options as with_mai_tang_htxh_account_process_options,
)
from app.pipelines.thuc_hien_tro_cap_xa_hoi_nhan_cham_soc_nuoi_duong_hang_thang.process.mapper import (
    with_account_process_options as with_tro_cap_nhan_cham_soc_account_process_options,
)
from app.pipelines.xac_nhan_dieu_kien_dien_tich_nha_o_dang_ky_thuong_tru.process.mapper import (
    with_account_process_options as with_dien_tich_nha_o_account_process_options,
)
from app.pipelines.xac_nhan_tthn_dvc_moi.process.mapper import (
    with_account_process_options as with_tthn_account_process_options,
)
from app.process import requests_repo
from app.process.schemas import ProcessReq, ProcessResp
from app.process.service import execute_process, prepare_process
from app.procedures.registry import TO_KHAI_ONLY_OPTION, get_pipeline, get_procedure, with_account_to_khai_only
from app.review.access import create_review_capability
from app.second_pass import service as second_pass
from app.storage.files import save_request_files
from app.traces import repo as traces_repo
from app.traces.applicant import resolve_applicant_name
from app.traces.key_fields import count_key_fields
from app.traces.metadata import build_process_trace_attachments

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["process"])

@router.post("/process", response_model=ProcessResp)
async def process(body: ProcessReq, background: BackgroundTasks,
                  user: dict = Depends(require_auth)):
    handler_start = time.perf_counter()
    request_id = traces_repo.new_request_id()
    created_at = datetime.now(timezone.utc)
    purpose = (body.options or {}).get("purpose")
    rec = mon.start(
        "autofill", "autofill", request_id=request_id, procedure=body.procedure,
        user_id=user.get("id"), username=user.get("username"), name=user.get("name"),
        files=len(body.files), dossier_id=dossier_id_from_options(body.options),
        # Nút "Điền thông tin người ủy quyền" (Bắc Ninh) gọi lại với purpose riêng → Monitor tách được hai lượt.
        **({"purpose": purpose} if purpose else {}),
    )
    # Nhận + parse body + xác thực (chạy trước handler) — v2 bọc v1 thì v2 đã tự ghi phần này.
    if rec is not None and not any(sp.name == "pre.request" for sp in rec.spans):
        rec.add_span("pre.request", rec.origin, handler_start)

    proc = get_procedure(body.procedure)
    pipeline = get_pipeline(body.procedure)
    with mon.span("pre.prepare"):
        prepared = prepare_process(
            body,
            proc=proc,
            pipeline=pipeline,
            include_review=True,
        )
        # Cấu hình theo tài khoản (Đăk Cấm luôn chọn cá nhân lập thiết kế GPXD, Cam Đường lấy người chết
        # làm chủ hồ sơ mai táng hưu trí xã hội, Phương Liễu bỏ ngày bắt đầu kinh doanh hộ kinh doanh, Xuân
        # Hương để số lượng bản sao cải chính hộ tịch = 0 và chép nguyên văn ô nội dung (cả form cũ eForm), Đăk Bla
        # ghi nội dung yêu cầu chỉ bằng tên thủ
        # tục diện tích nhà ở thường trú) do server đặt từ `user`.
        prepared.pipeline_options = with_gpxd_account_process_options(
            prepared.pipeline_options, user, body.procedure
        )
        prepared.pipeline_options = with_mai_tang_htxh_account_process_options(
            prepared.pipeline_options, user, body.procedure
        )
        # Phường Nha Trang: hỗ trợ mai táng bảo trợ xã hội lấy người đề nghị trên tờ khai làm chủ hồ sơ.
        prepared.pipeline_options = with_mai_tang_account_process_options(
            prepared.pipeline_options, user, body.procedure
        )
        prepared.pipeline_options = with_hkd_account_process_options(
            prepared.pipeline_options, user, body.procedure
        )
        prepared.pipeline_options = with_hkd_dvcqg_account_process_options(
            prepared.pipeline_options, user, body.procedure
        )
        prepared.pipeline_options = with_cai_chinh_account_process_options(
            prepared.pipeline_options, user, body.procedure
        )
        prepared.pipeline_options = with_dien_tich_nha_o_account_process_options(
            prepared.pipeline_options, user, body.procedure
        )
        # 4 phường Đà Lạt: khai sinh liên thông chọn giám hộ thẻ BHYT = mẹ, nơi KCB = BV Sản Nhi Lâm Đồng.
        prepared.pipeline_options = with_khai_sinh_lien_thong_account_process_options(
            prepared.pipeline_options, user, body.procedure
        )
        # Phường Hiệp Hòa: đăng ký lại khai sinh có giấy ủy quyền thì người yêu cầu là bên ủy quyền.
        prepared.pipeline_options = with_khai_sinh_dang_ky_lai_account_process_options(
            prepared.pipeline_options, user, body.procedure
        )
        # Phường Yên Bái: trợ cấp xã hội + nhận chăm sóc lấy đối tượng hưởng trợ cấp vừa nộp vừa là chủ hồ sơ.
        prepared.pipeline_options = with_tro_cap_nhan_cham_soc_account_process_options(
            prepared.pipeline_options, user, body.procedure
        )
        # Xã Nghĩa Hưng: giao/thuê/chuyển mục đích đất Ninh Bình lấy chủ hồ sơ đứng luôn phần người nộp.
        prepared.pipeline_options = with_giao_dat_ninh_binh_account_process_options(
            prepared.pipeline_options, user, body.procedure
        )
        # Phường Nam Nha Trang: đăng ký đất đai lần đầu Khánh Hòa khai người nộp = chủ hồ sơ (người ủy quyền).
        prepared.pipeline_options = with_dat_dai_lan_dau_khanh_hoa_account_process_options(
            prepared.pipeline_options, user, body.procedure
        )
        # Tỉnh Khánh Hòa: xác định mức độ khuyết tật ghi sẵn ô Ghi chú bằng câu cố định.
        prepared.pipeline_options = with_khuyet_tat_account_process_options(
            prepared.pipeline_options, user, body.procedure
        )
        # Thông báo lưu trú: ô Cơ quan thực hiện bắt buộc — dự phòng theo xã/tỉnh tài khoản khi giấy không ghi.
        prepared.pipeline_options = with_thong_bao_luu_tru_account_process_options(
            prepared.pipeline_options, user, body.procedure
        )
        prepared.pipeline_options = with_dang_ky_thuong_tru_account_process_options(
            prepared.pipeline_options, user, body.procedure
        )
        prepared.pipeline_options = with_dieu_chinh_cu_tru_account_process_options(
            prepared.pipeline_options, user, body.procedure
        )
        prepared.pipeline_options = with_xac_nhan_cu_tru_account_process_options(
            prepared.pipeline_options, user, body.procedure
        )
        prepared.pipeline_options = with_tach_ho_account_process_options(
            prepared.pipeline_options, user, body.procedure
        )
        prepared.pipeline_options = with_xoa_tam_tru_account_process_options(
            prepared.pipeline_options, user, body.procedure
        )
        prepared.pipeline_options = with_xoa_thuong_tru_account_process_options(
            prepared.pipeline_options, user, body.procedure
        )
        prepared.pipeline_options = with_cap_doi_the_can_cuoc_account_process_options(
            prepared.pipeline_options, user, body.procedure
        )
        prepared.pipeline_options = with_cap_the_can_cuoc_duoi_14_tuoi_account_process_options(
            prepared.pipeline_options, user, body.procedure
        )
        prepared.pipeline_options = with_cap_the_can_cuoc_tu_du_14_tuoi_account_process_options(
            prepared.pipeline_options, user, body.procedure
        )
        prepared.pipeline_options = with_cap_lai_the_can_cuoc_account_process_options(
            prepared.pipeline_options, user, body.procedure
        )
        # Xã Bình Sơn, phường Đồng Thuận: xác nhận TTHN điền số đăng ký gốc của giấy khai tử kể cả khi nộp bản sao.
        prepared.pipeline_options = with_tthn_account_process_options(
            prepared.pipeline_options, user, body.procedure
        )
        # Xã Tân Mỹ (Quảng Trị): 25 thủ tục cấp xã văn hóa - xã hội chỉ điền theo tờ khai (TO_KHAI_ONLY_BY_WARD).
        prepared.pipeline_options = with_account_to_khai_only(prepared.pipeline_options, user, body.procedure)
    # Điền đợt 2: chỉ bản extension khai `fillSupports: ["secondPass"]` mới chạy. Luôn gán lại để client không tự
    # bật được bằng cách gửi sẵn khoá nội bộ này trong options. Chỉ điền theo tờ khai thì tắt (thanh tra soát với CCCD).
    fill_supports = (body.options or {}).get("fillSupports")
    prepared.pipeline_options["_secondPass"] = second_pass.wanted(
        user, isinstance(fill_supports, list) and second_pass.capability(proc) in fill_supports
    ) and not prepared.pipeline_options.get(TO_KHAI_ONLY_OPTION)
    # Bản biết ghi lại ô địa chỉ gộp ở đợt 2 (fillSupports có "secondPassArea"); thiếu → bản vá bỏ ô địa chỉ.
    prepared.pipeline_options["_secondPassArea"] = isinstance(fill_supports, list) and "secondPassArea" in fill_supports
    # Xã / phường của tài khoản quầy: gợi ý cho lớp soát khi tên xã trên giấy viết tắt hoặc đọc lệch.
    prepared.pipeline_options["counterWard"] = str(user.get("xa") or user.get("name") or "")
    total_bytes = prepared.total_bytes
    ocr_provider = prepared.ocr_provider
    if rec is not None:
        rec.count("bytes", total_bytes)

    try:
        result = await execute_process(prepared)
    except AppError:
        raise
    except Exception as e:  # noqa: BLE001
        if rec is not None:
            rec.set_outcome("error")
            rec.meta["steps_only"] = True  # lượt hỏng không ghi traces
            rec.meta["error_kind"] = "PIPELINE_ERROR"
            rec.error(f"PIPELINE_ERROR: {type(e).__name__}: {e}")
            rec.mark_wait_end()
            # Không đi qua BackgroundTasks: handler ném lỗi thì FastAPI không chạy background.
            monitor_persist.schedule(rec, request_id)
        # Lỗi pipeline: ghi audit/bản ghi lỗi ở NỀN (không chặn việc trả lỗi cho FE).
        background.add_task(_persist_error, request_id, created_at, user, body,
                            total_bytes, "PIPELINE_ERROR", rec)
        raise AppError("PIPELINE_ERROR", f"Lỗi xử lý: {e}", 500)

    # Pop dữ liệu rà soát khỏi result để không lọt ra FE (lưu ở nền bên dưới).
    review_data = result.pop("_review", None)
    review_token = create_review_capability(request_id) if review_data else None
    # Lượt soát chạy nền sau khi trả lượt điền đầu; trạng thái "đang soát" ghi trước để lượt hỏi đầu tiên đã thấy.
    second = result.pop("_second_pass", None)
    if second and not await second_pass.start(request_id, user["id"], second, result["fields"]):
        # Lượt soát không chạy: dọn tác vụ nền lượt đầu để dành cho nó (vd lượt đọc ảnh hộ kinh doanh).
        getattr(second, "cancel", lambda: None)()

    # TẤT CẢ việc lưu vết (disk + 4 lượt Mongo) đẩy sang NỀN: fields đã sẵn sàng ngay đây,
    # người dùng KHÔNG cần chờ audit/trace/finish ghi xong. Cắt phần "im lặng" sau OCR+LLM.
    background.add_task(_persist_success, request_id, created_at, user, body, proc,
                        total_bytes, ocr_provider, result, review_data, rec)

    response = {
        "sessionId": request_id,
        "requestId": request_id,
        "reviewToken": review_token,
        "fields": result["fields"],
        "extracted": result.get("extracted", {}),
        "stats": result.get("stats", {}),
        "errors": result.get("errors", []),
        "pages": result.get("pages"),
        "businessFlow": result.get("businessFlow"),
        "authorizedSubject": result.get("authorizedSubject"),
        "blocked": result.get("blocked"),
    }
    if rec is not None:
        for err in result.get("errors") or []:
            rec.error(err)
        if result.get("errors"):
            rec.set_outcome("partial")
        rec.output("response", response)
        rec.mark_wait_end()
    return response


async def _touch_dossier(dossier_id, user, procedure, proc, created_at, applicant_name=None) -> None:
    """Ghi/cập nhật hồ sơ Auto Fill trong `dossiers`. Không có dossierId (bản cũ) → bỏ qua."""
    if not dossier_id:
        return
    await dossiers_repo.upsert_started(
        dossier_id=dossier_id, user_id=str(user.get("id") or ""),
        username=user.get("username"), name=user.get("name"),
        procedure=procedure, procedure_label=proc.get("label"),
        province=user.get("tinh"), ward=user.get("xa"),
        started_at=created_at, experience="autofill", applicant_name=applicant_name,
    )


async def _persist_success(request_id, created_at, user, body, proc, total_bytes,
                           ocr_provider, result, review_data, rec=None) -> None:
    """Lưu vết 1 request thành công — chạy NỀN sau khi đã trả response.

    Toàn bộ best-effort: lỗi lưu KHÔNG ảnh hưởng kết quả người dùng đã nhận.
    """
    mon.bind(rec)
    try:
        await _persist_success_steps(request_id, created_at, user, body, proc, total_bytes,
                                     ocr_provider, result, review_data, rec)
    finally:
        monitor_persist.schedule(rec, request_id)


async def _persist_success_steps(request_id, created_at, user, body, proc, total_bytes,
                                 ocr_provider, result, review_data, rec) -> None:
    dossier_id = dossier_id_from_options(body.options)
    # 1) Dữ liệu rà soát bbox (nếu có) → LƯU ĐẦU TIÊN: FE gọi /review ngay sau khi điền xong form,
    #    ưu tiên ghi trước để card "Xem trên ảnh" kịp có dữ liệu (né đua với FE).
    if review_data:
        try:
            from app.review import store as review_store
            await asyncio.to_thread(review_store.save_review, request_id,
                                    review_data["sources"], review_data["images"])
        except Exception as e:  # noqa: BLE001
            logger.warning("Nền: lưu review thất bại (%s): %s", request_id, e)

    # 2) Lưu file xuống disk (đồng bộ → to_thread để không chặn event loop) + bản ghi request.
    doc_id: str | None = None
    files_meta: list[dict] = []
    try:
        with mon.span("persist.files", files=len(body.files)):
            files_meta = await asyncio.to_thread(save_request_files, request_id, created_at, body.files)
        with mon.span("persist.db"):
            doc_id = await requests_repo.create_request(
                request_id=request_id, created_at=created_at, user_id=user["id"],
                procedure=body.procedure, options=body.options or {}, files_meta=files_meta,
            )
    except Exception as e:  # noqa: BLE001
        logger.warning("Nền: lưu file/bản ghi request thất bại (%s): %s", request_id, e)

    # 3) Audit + finish + trace theo dõi.
    with mon.span("persist.db"):
        try:
            await audit.log_request(
                user_id=user["id"], request_id=request_id, procedure=body.procedure,
                files_count=len(body.files), total_bytes=total_bytes, status=200,
                stats=result.get("stats"),
            )
            await requests_repo.finish_request(
                doc_id, status="done", stats=result.get("stats"),
                fields_count=len(result.get("fields", [])),
                fields=result.get("fields", []),
                extracted=result.get("extracted", {}),
            )
            attachments = build_process_trace_attachments(files_meta)
            if not attachments:
                attachments = [{"name": f.name, "role": f.role, "sha256": None, "uses": 1}
                               for f in body.files]
            applicant_name = resolve_applicant_name(body.options or {}, result)
            kf_total, kf_filled = count_key_fields(body.procedure, result.get("fields", []))
            await traces_repo.create_trace(
                request_id=request_id, user_id=user["id"],
                username=user.get("username"), name=user.get("name"),
                applicant_name=applicant_name, attachments=attachments,
                stats_version=2, dossier_ids=[request_id],
                kind="autofill", key_fields_total=kf_total, key_fields_filled=kf_filled,
                stats=result.get("stats"), total_bytes=total_bytes,
                procedure=body.procedure, procedure_label=proc.get("label"),
                # Ưu tiên provider hiệu lực per-file từ pipeline ("both" nếu hỗn hợp); fallback theo option.
                ocr_provider=result.get("ocr_provider") or ocr_provider,
                ocr_text=result.get("ocr_text", ""), llm_output=result.get("llm_output"),
                fields_count=len(result.get("fields", [])), status="done",
                created_at=created_at,
                dossier_id=dossier_id,
                timing=monitor_persist.timing(rec),
                outcome=rec.outcome if rec is not None else None,
                errors=result.get("errors") or None,
            )
            # Mốc BẮT ĐẦU hồ sơ của Auto Fill = lượt process/đính kèm ĐẦU TIÊN (upsert_started chỉ
            # ghi started_at lần đầu). Extension bản cũ không gửi dossierId → bỏ qua, không vỡ.
            await _touch_dossier(dossier_id, user, body.procedure, proc, created_at, applicant_name)
        except Exception as e:  # noqa: BLE001
            logger.warning("Nền: ghi audit/trace thất bại (%s): %s", request_id, e)


async def _persist_error(request_id, created_at, user, body, total_bytes, error_code,
                         rec=None) -> None:
    """Lưu vết 1 request lỗi pipeline — chạy NỀN. Best-effort.

    Lượt lỗi KHÔNG ghi vào ``traces`` (cách đếm hồ sơ cũ dựa trên traces) — chi tiết lỗi cho
    web Monitor nằm ở ``trace_steps`` với ``outcome="error"`` (đặt lịch ngay trong handler).
    """
    try:
        files_meta = await asyncio.to_thread(save_request_files, request_id, created_at, body.files)
        doc_id = await requests_repo.create_request(
            request_id=request_id, created_at=created_at, user_id=user["id"],
            procedure=body.procedure, options=body.options or {}, files_meta=files_meta,
        )
        await audit.log_request(
            user_id=user["id"], request_id=request_id, procedure=body.procedure,
            files_count=len(body.files), total_bytes=total_bytes, status=500,
            error_code=error_code,
        )
        await requests_repo.finish_request(doc_id, status="error", error_code=error_code)
    except Exception as e:  # noqa: BLE001
        logger.warning("Nền: ghi bản ghi lỗi thất bại (%s): %s", request_id, e)
