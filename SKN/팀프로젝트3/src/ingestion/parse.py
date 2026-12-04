from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.rag.schemas import SourceType
from src.utils.exceptions import DocumentParsingError
from src.utils.logger import get_logger

logger = get_logger(__name__)

SUPPORTED_EXTENSIONS: set[str] = {".md", ".markdown", ".txt", ".html", ".htm", ".pdf", ".docx"}


@dataclass
class ParsedSection:
    """문서 내 페이지·섹션·조항 단위의 파싱 결과."""

    text: str
    page: int | None = None
    section: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ParsedDocument:
    """원본 파일 1건에 대한 구조 보존 파싱 결과."""

    doc_name: str
    source_type: SourceType
    file_path: str
    sections: list[ParsedSection]
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def full_text(self) -> str:
        return "\n\n".join(sec.text.strip() for sec in self.sections if sec.text and sec.text.strip())


def infer_source_type_from_path(file_path: Path) -> SourceType | None:
    """경로(`external` / `internal`)에서 문서 구분(`source_type`)을 추론합니다."""
    parts = {p.lower() for p in file_path.parts}
    if "external" in parts:
        return "external"
    if "internal" in parts:
        return "internal"
    return None


def _strip_html_tags(raw_html: str) -> str:
    """HTML 태그를 제거하고 블록 단위로 줄바꿈을 보존합니다."""
    # TODO: BeautifulSoup 등 HTML 파서 연동 및 표(<table>) 구조 보존 규칙을 추가하세요.
    without_scripts = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", raw_html, flags=re.S | re.I)
    with_breaks = re.sub(r"</?(p|div|br|li|tr|h[1-6]|section|article)[^>]*>", "\n", without_scripts, flags=re.I)
    cleaned = re.sub(r"<[^>]+>", " ", with_breaks)
    lines = [" ".join(line.split()) for line in cleaned.splitlines()]
    return "\n".join(line for line in lines if line)


def _parse_text_or_markdown(file_path: Path) -> list[ParsedSection]:
    """TXT 및 Markdown 파일을 섹션 헤더 기준으로 분리해 파싱합니다."""
    raw = file_path.read_text(encoding="utf-8", errors="replace")
    # TODO: 도메인 문서의 조항(제1조, 1.1 등)이나 마크다운 표 구조를 유지하는 분할 규칙을 보완하세요.
    heading_pattern = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)
    matches = list(heading_pattern.finditer(raw))
    if not matches:
        return [ParsedSection(text=raw.strip(), section="body")] if raw.strip() else []

    sections: list[ParsedSection] = []
    preamble = raw[: matches[0].start()].strip()
    if preamble:
        sections.append(ParsedSection(text=preamble, section="preamble"))

    for idx, match in enumerate(matches):
        start = match.start()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(raw)
        section_title = match.group(2).strip()
        chunk_text = raw[start:end].strip()
        if chunk_text:
            sections.append(ParsedSection(text=chunk_text, section=section_title))

    return sections


def _parse_pdf(file_path: Path) -> list[ParsedSection]:
    """PDF 파일을 페이지 단위(`page`)로 파싱합니다."""
    # TODO: pypdf / pdfplumber 등을 연결해 실제 PDF 텍스트 및 표 추출을 구현하세요.
    try:
        import pypdf  # type: ignore[import-not-found]

        reader = pypdf.PdfReader(str(file_path))
        sections: list[ParsedSection] = []
        for page_idx, page in enumerate(reader.pages, start=1):
            extracted = (page.extract_text() or "").strip()
            if extracted:
                sections.append(ParsedSection(text=extracted, page=page_idx, section=f"page_{page_idx}"))
        return sections
    except ImportError as exc:
        raise DocumentParsingError(
            message=f"PDF 파싱 라이브러리가 설치되지 않았습니다: {file_path.name}",
            user_message="PDF 문서를 읽기 위한 파서 패키지가 필요합니다.",
            details={"file_path": str(file_path)},
        ) from exc


def _parse_docx(file_path: Path) -> list[ParsedSection]:
    """DOCX 파일을 문단/표 단위로 파싱합니다."""
    # TODO: python-docx를 연결해 단락 및 표(table) 내용을 순서대로 추출하도록 구현하세요.
    try:
        import docx  # type: ignore[import-not-found]

        doc = docx.Document(str(file_path))
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]
        joined = "\n".join(paragraphs)
        return [ParsedSection(text=joined, section="body")] if joined else []
    except ImportError as exc:
        raise DocumentParsingError(
            message=f"DOCX 파싱 라이브러리가 설치되지 않았습니다: {file_path.name}",
            user_message="DOCX 문서를 읽기 위한 파서 패키지가 필요합니다.",
            details={"file_path": str(file_path)},
        ) from exc


def parse_document(
    file_path: str | Path,
    *,
    source_type: SourceType | None = None,
    doc_name: str | None = None,
) -> ParsedDocument:
    """단일 문서를 파싱해 `ParsedDocument`로 반환합니다."""
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        raise DocumentParsingError(
            message=f"문서 파일을 찾을 수 없습니다: {path}",
            user_message="대상 문서 파일을 찾을 수 없습니다.",
            details={"file_path": str(path)},
        )

    ext = path.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DocumentParsingError(
            message=f"지원하지 않는 문서 확장자입니다({ext}): {path.name}",
            user_message=f"지원하지 않는 문서 형식({ext})입니다.",
            details={"file_path": str(path), "extension": ext},
        )

    resolved_source = source_type or infer_source_type_from_path(path)
    if resolved_source not in ("external", "internal"):
        raise DocumentParsingError(
            message=f"문서의 source_type(external/internal)을 확인할 수 없습니다: {path}",
            user_message="문서의 내/외부 구분(`external`/`internal`)을 지정해 주세요.",
            details={"file_path": str(path)},
        )

    try:
        if ext in {".md", ".markdown", ".txt"}:
            sections = _parse_text_or_markdown(path)
        elif ext in {".html", ".htm"}:
            html_text = _strip_html_tags(path.read_text(encoding="utf-8", errors="replace"))
            sections = [ParsedSection(text=html_text, section="html_body")] if html_text else []
        elif ext == ".pdf":
            sections = _parse_pdf(path)
        elif ext == ".docx":
            sections = _parse_docx(path)
        else:
            sections = []
    except DocumentParsingError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise DocumentParsingError(
            message=f"문서 파싱 중 오류 발생({path.name}): {exc}",
            user_message="문서를 읽고 구조를 추출하는 중 오류가 발생했습니다.",
            details={"file_path": str(path), "error": str(exc)},
        ) from exc

    resolved_name = doc_name or path.name
    logger.info(
        "문서 파싱 완료: doc_name=%s, source_type=%s, sections=%d",
        resolved_name,
        resolved_source,
        len(sections),
    )
    return ParsedDocument(
        doc_name=resolved_name,
        source_type=resolved_source,
        file_path=str(path),
        sections=sections,
        metadata={"extension": ext, "section_count": len(sections)},
    )


def parse_directory(
    root_dir: str | Path,
    *,
    source_type: SourceType | None = None,
) -> list[ParsedDocument]:
    """디렉토리 내 지원 확장자 문서를 재귀 순회하며 파싱합니다."""
    root = Path(root_dir)
    if not root.exists() or not root.is_dir():
        raise DocumentParsingError(
            message=f"파싱 대상 디렉토리가 없습니다: {root}",
            user_message="문서 디렉토리를 찾을 수 없습니다.",
            details={"root_dir": str(root)},
        )

    documents: list[ParsedDocument] = []
    for file_path in sorted(root.rglob("*")):
        if not file_path.is_file() or file_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        documents.append(parse_document(file_path, source_type=source_type))
    return documents