from __future__ import annotations

from pathlib import Path

import pytest

from config.settings import IngestionConfig
from src.ingestion.parse import infer_source_type_from_path, parse_document, parse_directory
from src.ingestion.preprocess import clean_text, detect_pii_types, preprocess_documents
from src.utils.exceptions import DocumentParsingError


def test_infer_source_type_from_path(tmp_path: Path) -> None:
    ext_file = tmp_path / "data" / "raw" / "external" / "guide.md"
    int_file = tmp_path / "data" / "raw" / "internal" / "faq.txt"
    other_file = tmp_path / "misc" / "note.md"

    assert infer_source_type_from_path(ext_file) == "external"
    assert infer_source_type_from_path(int_file) == "internal"
    assert infer_source_type_from_path(other_file) is None


def test_parse_markdown_and_directory(tmp_path: Path) -> None:
    ext_dir = tmp_path / "external"
    ext_dir.mkdir(parents=True)
    md_file = ext_dir / "policy.md"
    md_file.write_text(
        "# 제1장 총칙\n제1조 목적 내용입니다.\n\n## 제2절 신청 방법\n온라인 접수로 진행합니다.",
        encoding="utf-8",
    )

    parsed = parse_document(md_file)
    assert parsed.doc_name == "policy.md"
    assert parsed.source_type == "external"
    assert len(parsed.sections) >= 2
    assert "제1조 목적" in parsed.full_text

    docs = parse_directory(ext_dir)
    assert len(docs) == 1
    assert docs[0].doc_name == "policy.md"


def test_parse_unsupported_extension_raises(tmp_path: Path) -> None:
    bad_file = tmp_path / "external" / "archive.zip"
    bad_file.parent.mkdir(parents=True)
    bad_file.write_bytes(b"fake")

    with pytest.raises(DocumentParsingError):
        parse_document(bad_file)


def test_clean_text_pii_redaction_and_preprocess_chunks(tmp_path: Path) -> None:
    raw = "연락처: 010-1234-5678, 문의: test@example.com, 주민번호: 900101-1234567"
    pii_found = detect_pii_types(raw)
    assert set(pii_found) == {"phone", "email", "rrn"}

    cleaned, _ = clean_text(raw, redact_pii=True)
    assert "010-1234-5678" not in cleaned
    assert "test@example.com" not in cleaned
    assert "900101-1234567" not in cleaned

    md_file = tmp_path / "internal" / "long_doc.md"
    md_file.parent.mkdir(parents=True)
    md_file.write_text("# 안내\n" + ("문장 단위의 근거 텍스트입니다. " * 40), encoding="utf-8")

    parsed_doc = parse_document(md_file)
    ing_cfg = IngestionConfig(chunk_size=120, chunk_overlap=20)
    chunks = preprocess_documents([parsed_doc], config=ing_cfg, redact_pii=True)

    assert len(chunks) > 1
    assert all(c.doc_name == "long_doc.md" for c in chunks)
    assert all(c.source_type == "internal" for c in chunks)
    assert all(len(c.text) <= 140 for c in chunks)

    # TODO: 12월 7일 주제 확정 후 표/조항 구조 보존 파싱 및 도메인 청킹 테스트를 추가하세요.