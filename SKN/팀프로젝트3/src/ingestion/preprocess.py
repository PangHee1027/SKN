from __future__ import annotations

import hashlib
import re
from typing import Any

from config.settings import IngestionConfig, get_settings
from src.ingestion.parse import ParsedDocument
from src.rag.schemas import RetrievedChunk
from src.utils.logger import get_logger, mask_sensitive_text

logger = get_logger(__name__)

_PII_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("rrn", re.compile(r"\b\d{6}-?[1-4]\d{6}\b")),
    ("phone", re.compile(r"\b01[016789]-?\d{3,4}-?\d{4}\b")),
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
)


def detect_pii_types(text: str) -> list[str]:
    """텍스트 내 잠재적 개인정보 유형을 점검해 목록으로 반환합니다."""
    found: list[str] = []
    for pii_name, pattern in _PII_PATTERNS:
        if pattern.search(text):
            found.append(pii_name)
    return found


def clean_text(raw_text: str, *, redact_pii: bool = True) -> tuple[str, list[str]]:
    """공백·제어문자를 정규화하고 필요 시 민감정보/PII를 마스킹합니다."""
    if not raw_text:
        return "", []

    # TODO: 도메인 문서의 머리글/바닥글 제거, 특수기호 정규화 등 커스텀 정제 규칙을 추가하세요.
    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", normalized)
    normalized = re.sub(r"[ \t]+", " ", normalized)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized).strip()

    detected_pii = detect_pii_types(normalized)
    if redact_pii and detected_pii:
        normalized = mask_sensitive_text(normalized)
        for pii_type in detected_pii:
            if pii_type == "email":
                normalized = re.sub(
                    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
                    "[REDACTED_EMAIL]",
                    normalized,
                )

    return normalized, detected_pii


def _split_text_with_overlap(
    text: str,
    *,
    chunk_size: int,
    chunk_overlap: int,
) -> list[str]:
    """문단/문장 경계를 우선 고려하며 `chunk_size`와 `chunk_overlap`으로 분할합니다."""
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]

    # TODO: 문장/조항/마크다운 표 단위 분할기(예: RecursiveCharacterTextSplitter)로 교체하세요.
    step = max(1, chunk_size - chunk_overlap)
    chunks: list[str] = []
    start = 0
    text_len = len(text)

    while start < text_len:
        end = min(start + chunk_size, text_len)
        if end < text_len:
            newline_pos = text.rfind("\n", start + int(chunk_size * 0.5), end)
            if newline_pos > start:
                end = newline_pos

        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= text_len:
            break
        start += step

    return chunks


def _build_chunk_id(doc_name: str, chunk_index: int, text: str) -> str:
    """문서명·인덱스·내용 해시를 조합해 결정적 `chunk_id`를 생성합니다."""
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]
    safe_doc = re.sub(r"[^A-Za-z0-9_-]+", "_", doc_name).strip("_") or "doc"
    return f"{safe_doc}_{chunk_index:04d}_{digest}"


def preprocess_documents(
    documents: list[ParsedDocument],
    *,
    config: IngestionConfig | None = None,
    redact_pii: bool = True,
) -> list[RetrievedChunk]:
    """파싱된 문서들을 정제·PII 점검·청킹하여 표준 `RetrievedChunk` 리스트로 변환합니다."""
    cfg = config or get_settings().ingestion
    chunk_size = cfg.chunk_size
    chunk_overlap = cfg.chunk_overlap

    all_chunks: list[RetrievedChunk] = []
    global_idx = 0

    for doc in documents:
        for sec_idx, section in enumerate(doc.sections):
            cleaned_sec_text, pii_types = clean_text(section.text, redact_pii=redact_pii)
            if not cleaned_sec_text:
                continue

            text_pieces = _split_text_with_overlap(
                cleaned_sec_text,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
            )

            for piece in text_pieces:
                global_idx += 1
                chunk_id = _build_chunk_id(doc.doc_name, global_idx, piece)
                metadata: dict[str, Any] = {
                    "file_path": doc.file_path,
                    "section_index": sec_idx,
                    "section": section.section,
                    "pii_detected": pii_types,
                    "pii_redacted": bool(redact_pii and pii_types),
                    **doc.metadata,
                    **section.metadata,
                }
                all_chunks.append(
                    RetrievedChunk(
                        chunk_id=chunk_id,
                        text=piece,
                        doc_name=doc.doc_name,
                        source_type=doc.source_type,
                        page=section.page,
                        score=0.0,
                        metadata=metadata,
                    )
                )

    logger.info(
        "문서 전처리 완료: docs=%d, chunks=%d, chunk_size=%d, overlap=%d",
        len(documents),
        len(all_chunks),
        chunk_size,
        chunk_overlap,
    )
    return all_chunks