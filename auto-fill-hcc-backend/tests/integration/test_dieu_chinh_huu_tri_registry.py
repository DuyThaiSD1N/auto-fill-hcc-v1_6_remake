from app.pipelines.dieu_chinh_huu_tri_xa_hoi.attach import plan as attach_plan
from app.pipelines.dieu_chinh_huu_tri_xa_hoi.process import run as process_run
from app.procedures.registry import get_attach_pipeline, get_pipeline, get_procedure


def test_registry_uses_dieu_chinh_huu_tri_pipeline():
    proc = get_procedure("dieu-chinh-huu-tri-xa-hoi")

    assert get_pipeline("dieu-chinh-huu-tri-xa-hoi") is process_run
    assert get_attach_pipeline("dieu-chinh-huu-tri-xa-hoi") is attach_plan
    assert proc["mode"] == "agent"
    assert proc["hasAttachmentStep"] is True
    assert proc["label"] == "Thực hiện trợ cấp hưu trí xã hội"
    assert proc["detect"]["textIncludes"] == [proc["label"]]
    assert "người đề nghị" in proc["uploadHint"]


def test_tro_ly_tach_giay_cung_co_voi_loi():
    from app.channels.handfree.procedure_registry import get_procedure as get_tro_ly

    assert get_procedure("dieu-chinh-huu-tri-xa-hoi")["supportsSplitDocuments"] is True
    assert get_tro_ly("dieu-chinh-huu-tri-xa-hoi")["supportsSplitDocuments"] is True
