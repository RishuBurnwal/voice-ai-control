"""Extract bounded administrator-provided company reference documents; no file execution."""
from io import BytesIO
from pathlib import Path
import zipfile
from xml.etree import ElementTree

from fastapi import HTTPException

MAX_BYTES = 5 * 1024 * 1024


def extract_document(filename: str, data: bytes) -> str:
    if not data or len(data) > MAX_BYTES or len(filename) > 160 or "/" in filename or "\\" in filename:
        raise HTTPException(400, "Choose a nonempty document up to 5MB with a plain filename")
    suffix = Path(filename).suffix.lower()
    try:
        if suffix in (".txt", ".md", ".csv"):
            text = data.decode("utf-8-sig")
        elif suffix == ".pdf":
            from pypdf import PdfReader
            reader = PdfReader(BytesIO(data))
            if reader.is_encrypted or len(reader.pages) > 100:
                raise ValueError()
            parts = []
            for page in reader.pages:
                parts.append(page.extract_text() or "")
                if sum(map(len, parts)) > 200000:
                    raise ValueError()
            text = "\n".join(parts)
        elif suffix == ".docx":
            with zipfile.ZipFile(BytesIO(data)) as archive:
                if sum(item.file_size for item in archive.infolist()) > 10 * 1024 * 1024:
                    raise ValueError()
                xml = archive.read("word/document.xml")
            if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:
                raise ValueError()
            root = ElementTree.fromstring(xml)
            ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            text = "\n".join("".join(p.itertext()) for p in root.findall(".//w:p", ns))
        else:
            raise HTTPException(400, "Supported documents: UTF-8 TXT, MD, CSV, text PDF and DOCX")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "Could not read this document; use an unencrypted text PDF, DOCX or UTF-8 text file") from None
    text = text.strip()
    if not text or len(text) > 200000 or "\x00" in text:
        raise HTTPException(422, "Document needs readable text (up to 200000 characters); scanned PDFs need OCR first")
    return text
