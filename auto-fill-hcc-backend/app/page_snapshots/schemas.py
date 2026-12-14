import json
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

MAX_META_BYTES = 512 * 1024
MAX_FRAMES = 6
MAX_FRAME_BYTES = 3 * 1024 * 1024
# Ảnh màn hình tab cổng: extension chụp JPEG và tự bỏ ảnh quá 1,5 MB, chừa dư cho ảnh PNG / màn hình lớn.
MAX_SCREENSHOT_BYTES = 2 * 1024 * 1024
MAX_STEPLOG = 300
_MAX_PAGE_CHARS = 20_000
_MAX_STEP_CHARS = 1_000


def _json_len(value: Any) -> int:
    return len(json.dumps(value, ensure_ascii=False, default=str))


class SnapshotFrame(BaseModel):
    n: int = Field(ge=0, le=99)
    url: str = Field(default="", max_length=2000)
    truncated: bool = False


class PageSnapshotMeta(BaseModel):
    seq: int = Field(ge=0, le=100_000)
    trigger: Literal["step", "fill", "attach", "submit", "error", "stuck", "toast", "submitted", "bug_report"]
    at: int = Field(gt=0)
    url: str = Field(default="", max_length=2000)
    page: dict = Field(default_factory=dict)
    extVersion: str = Field(default="", max_length=32)
    kiosk: bool = False
    bugReportId: str = Field(default="", max_length=64)
    frames: list[SnapshotFrame] = Field(default_factory=list, max_length=MAX_FRAMES)
    steplog: list[dict] = Field(default_factory=list, max_length=MAX_STEPLOG)

    @field_validator("page")
    @classmethod
    def _page_small(cls, value: dict) -> dict:
        if _json_len(value) > _MAX_PAGE_CHARS:
            raise ValueError("page context quá dài")
        return value

    @field_validator("steplog")
    @classmethod
    def _steps_small(cls, value: list[dict]) -> list[dict]:
        if any(_json_len(step) > _MAX_STEP_CHARS for step in value):
            raise ValueError("dòng steplog quá dài")
        return value
