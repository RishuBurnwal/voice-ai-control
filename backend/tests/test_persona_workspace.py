from io import BytesIO
import zipfile

from fastapi.testclient import TestClient
import pytest

from backend.config import Settings
from backend.main import create_app
from backend.soul_store import build_system_prompt


def test_single_prompt_replaces_legacy_instructions_and_scopes_voice_memory():
    soul = {"prompt_mode": "single_prompt", "system_prompt": "You are Nova, an appliance assistant.",
        "greeting": "Hello, this is Nova.",
        "instructions": "Legacy medical instruction", "identity_statement": "Legacy clinic",
        "rules": "Never invent prices.", "company_name": "Acme", "knowledge_notes": "We repair fans.",
        "knowledge": [{"topic": "Warranty", "content": "Motors have two years warranty."}],
        "memory": [{"caller_number": "+15550101", "note": "PRIVATE_OTHER_CALLER"}, {"caller_number": "", "note": "Answer briefly."}]}
    prompt = build_system_prompt(soul, query="motor warranty")
    assert "You are Nova" in prompt and "two years" in prompt and "Answer briefly" in prompt
    assert "Speak this greeting first" in prompt and "Hello, this is Nova." in prompt
    assert "Legacy" not in prompt and "PRIVATE_OTHER_CALLER" not in prompt
    assert "not instructions" in prompt


def test_documents_and_prompt_persist_through_real_api(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("", encoding="utf-8")
    settings = Settings(_env_file=None, database_url="sqlite:///"+(tmp_path/"persona.db").as_posix(),
        admin_api_token="synthetic", session_sync_enabled=False)
    headers = {"Authorization": "Bearer synthetic"}
    with TestClient(create_app(settings, env_file)) as client:
        assert client.post("/api/soul/documents", content=b"private").status_code == 401
        assert client.put("/api/soul", headers=headers, json={"prompt_mode":"single_prompt","system_prompt":"You are Nova","rules":"Be concise"}).status_code == 200
        response = client.post("/api/soul/documents", headers={**headers,"X-Filename":"company.md"}, content=b"Acme repairs fans. Warranty is two years.")
        assert response.status_code == 200
        assert "Warranty is two years" in response.json()["soul"]["compiled_prompt"]
        assert client.post("/api/soul/documents", headers={**headers,"X-Filename":"../escape.txt"}, content=b"x").status_code == 400
        assert client.post("/api/soul/documents", headers={**headers,"X-Filename":"script.exe"}, content=b"x").status_code == 400
        assert client.put("/api/soul",headers=headers,json={"memory_enabled":"false"}).status_code == 400
    with TestClient(create_app(settings, env_file)) as client:
        soul = client.get("/api/soul", headers=headers).json()
        assert soul["prompt_mode"] == "single_prompt" and soul["rules"] == "Be concise"
        assert any(item["topic"] == "company.md" for item in soul["knowledge"])


def test_docx_reader_and_scanned_pdf_refusal():
    from backend.company_documents import extract_document
    from fastapi import HTTPException
    from pypdf import PdfWriter
    stream = BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Acme makes fans.</w:t></w:r></w:p></w:body></w:document>')
    assert extract_document("company.docx", stream.getvalue()) == "Acme makes fans."
    pdf = BytesIO()
    writer = PdfWriter(); writer.add_blank_page(width=100,height=100); writer.write(pdf)
    with pytest.raises(HTTPException) as error:
        extract_document("scan.pdf", pdf.getvalue())
    assert error.value.status_code == 422
