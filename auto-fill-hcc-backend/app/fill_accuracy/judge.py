"""Chấm theo lô các ô cán bộ đổi giá trị sau khi trợ lý điền: agent phân tích → agent kết luận. Ô xoá trắng, ô chỉ khác
định dạng được phân loại trước (không gọi LLM); còn lại để LLM phân định vì so chuỗi không phân biệt được viết tắt với đọc sai."""

import logging

from app.services.llm import client

from .prompt import (
    ANALYZE_PROMPT,
    CONCLUDE_PROMPT,
    EVIDENCE,
    build_analyze_prompt,
    build_conclude_prompt,
    classify,
)

logger = logging.getLogger("app.fill_accuracy")

BATCH = 10
_ANALYZE_TOKENS_PER_ITEM = 70
_CONCLUDE_TOKENS_PER_ITEM = 70
_FLAGS = ("cung_thong_tin", "them_chi_tiet", "giong_ky_tu", "sai_loai")


async def _ask(system: str, user: str, max_tokens: int, key: str) -> list[dict]:
    raw = await client.chat([{"role": "system", "content": system}, {"role": "user", "content": user}],
                            temperature=0, max_tokens=max_tokens, purpose="fill_accuracy")
    rows = client.extract_json_block(raw).get(key) or []
    return [row for row in rows if isinstance(row, dict)]


async def judge(items: list[dict]) -> dict[str, dict]:
    """``items`` cùng shape với ``build_analyze_prompt``; trả {id: {loai, nhận định đã chốt, soat_sua}}. Mục LLM không trả / trả lạ thì vắng mặt."""
    out: dict[str, dict] = {}
    for start in range(0, len(items), BATCH):
        batch = items[start:start + BATCH]
        wanted = {str(i["id"]) for i in batch}
        analysis = {}
        for row in await _ask(ANALYZE_PROMPT, build_analyze_prompt(batch),
                              200 + _ANALYZE_TOKENS_PER_ITEM * len(batch), "phan_tich"):
            rid = str(row.get("id"))
            if rid in wanted and row.get("can_cu") in EVIDENCE:
                analysis[rid] = {"can_cu": row["can_cu"], **{f: row.get(f) is True for f in _FLAGS}}
        analyzed = [i for i in batch if str(i["id"]) in analysis]
        if analyzed:
            for row in await _ask(CONCLUDE_PROMPT, build_conclude_prompt(analyzed, analysis),
                                  200 + _CONCLUDE_TOKENS_PER_ITEM * len(analyzed), "ket_luan"):
                rid = str(row.get("id"))
                if rid in analysis and row.get("can_cu") in EVIDENCE:
                    flags = {"can_cu": row["can_cu"], **{f: row.get(f) is True for f in _FLAGS}}
                    changed = sorted(k for k in flags if flags[k] != analysis[rid][k])
                    out[rid] = {"loai": classify(flags), **flags, "soat_sua": changed}
        missing = wanted - out.keys()
        if missing:
            logger.warning("[fill_accuracy] LLM bỏ sót %d/%d mục", len(missing), len(batch))
    return out
