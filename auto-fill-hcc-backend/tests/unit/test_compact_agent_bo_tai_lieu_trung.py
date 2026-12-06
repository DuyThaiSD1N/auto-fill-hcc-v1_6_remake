from app.pipelines._shared.compact_agent import runner


async def test_tep_trung_chu_ocr_chi_gui_llm_mot_ban(monkeypatch):
    calls = []

    async def ocr(files, **kwargs):
        texts = {"a.pdf": "TO KHAI\nho ten", "b.pdf": "CAN CUOC", "a-lan-2.pdf": "TO KHAI\nho ten"}
        return [{"name": f["name"], "type": f.get("type"), "text": texts[f["name"]]} for f in files]

    async def chat(messages, **kwargs):
        calls.append(messages[-1]["content"])
        return '{"fields": []}'

    from app.services import ocr as ocr_service
    monkeypatch.setattr(ocr_service, "ocr_per_file", ocr)
    monkeypatch.setattr(runner.client, "chat", chat)
    files = {"": [{"name": n, "type": "application/pdf"} for n in ("a.pdf", "b.pdf", "a-lan-2.pdf")]}

    result = await runner.run(files, fields=[], allowed=set(), comp_by_name={})

    assert len(calls) == 1
    assert calls[0].count("TO KHAI") == 1 and "CAN CUOC" in calls[0] and "a-lan-2.pdf" not in calls[0]
    # Trace / extracted vẫn đủ mọi tệp.
    assert result["extracted"]["documents"] == ["a.pdf", "b.pdf", "a-lan-2.pdf"]
