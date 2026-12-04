from __future__ import annotations

from typing import Any

from config.settings import RetrievalConfig, get_settings
from src.rag.schemas import RetrievedChunk, SourceType
from src.retrieval.retriever import HybridRetriever
from src.utils.logger import get_logger

logger = get_logger(__name__)


def _serialize_chunk(chunk: RetrievedChunk) -> dict[str, Any]:
    """`RetrievedChunk`를 MCP Tool JSON 직렬화 가능 딕셔너리로 변환합니다."""
    return {
        "chunk_id": chunk.chunk_id,
        "text": chunk.text,
        "doc_name": chunk.doc_name,
        "source_type": chunk.source_type,
        "page": chunk.page,
        "score": round(float(chunk.score), 4),
        "metadata": dict(chunk.metadata or {}),
    }


def search_documents_tool(
    query: str,
    *,
    top_k: int | None = None,
    source_type: SourceType | str | None = None,
    doc_name: str | None = None,
    config: RetrievalConfig | None = None,
    retriever: HybridRetriever | None = None,
) -> dict[str, Any]:
    """질의와 선택적 메타데이터 필터로 관련 문서 청크를 검색합니다."""
    cfg = config or get_settings().retrieval
    effective_top_k = top_k or cfg.retrieval_top_k
    active_retriever = retriever or HybridRetriever(config=cfg)

    # TODO: 12월 7일 주제 확정 후 IndexStore.load()로 적재된 벡터/BM25 인덱스를
    #       HybridRetriever에 주입해 실제 검색 결과를 반환하도록 연결하세요.
    result = active_retriever.retrieve(
        query,
        top_k=effective_top_k,
        source_type=source_type,
        doc_name=doc_name,
    )

    serialized = [_serialize_chunk(c) for c in result.chunks]
    logger.info(
        "MCP Tool search_documents 실행: query_len=%d, returned=%d, source_type=%s",
        len(query),
        len(serialized),
        source_type or "all",
    )
    return {
        "query": query,
        "top_k": effective_top_k,
        "source_type": source_type,
        "doc_name": doc_name,
        "used_hybrid": result.used_hybrid,
        "used_rerank": result.used_rerank,
        "count": len(serialized),
        "chunks": serialized,
    }


def get_document_metadata_tool(
    doc_name: str,
    *,
    chunks: list[RetrievedChunk] | None = None,
) -> dict[str, Any]:
    """특정 문서(`doc_name`)의 출처 구분, 청크 수, 페이지/섹션 요약 메타데이터를 조회합니다."""
    target_name = doc_name.strip()
    source_chunks = list(chunks or [])

    # TODO: data/source_catalog.csv 또는 IndexStore.load_chunks_jsonl()과 연동해
    #       실제 등록 문서 카탈로그와 청크 통계를 조회하도록 구현하세요.
    matched = [c for c in source_chunks if c.doc_name == target_name]
    if not matched:
        return {
            "doc_name": target_name,
            "found": False,
            "chunk_count": 0,
            "source_type": None,
            "pages": [],
            "status": "not_loaded_in_stub",
        }

    pages = sorted({c.page for c in matched if c.page is not None})
    source_types = sorted({str(c.source_type) for c in matched if c.source_type})
    return {
        "doc_name": target_name,
        "found": True,
        "chunk_count": len(matched),
        "source_type": source_types[0] if len(source_types) == 1 else source_types,
        "pages": pages,
        "sample_metadata": dict(matched[0].metadata or {}),
    }