import asyncio

import httpx

from app.config import settings
from app.services.llm import client


class _Resp:
    status_code = 200
    text = ""

    def json(self):
        return {"choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}], "usage": {}}


def _capture(monkeypatch):
    seen = []

    class _Client:
        def __init__(self, *, timeout, verify):
            seen.append(timeout.read)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, json, headers):
            return _Resp()

    monkeypatch.setattr(httpx, "AsyncClient", _Client)
    return seen


def _call():
    return client._chat_vllm([{"role": "user", "content": "x"}], 0, 10, False, base_url="https://llm.test/v1", model="m")


def test_timeout_rieng_chi_ap_trong_khoi_with(monkeypatch):
    seen = _capture(monkeypatch)
    monkeypatch.setattr(settings, "llm_timeout_ms", 60000)

    async def run():
        with client.timeout_ms(120000):
            await _call()
        await _call()

    asyncio.run(run())
    assert seen == [120.0, 60.0]
