from __future__ import annotations

import json
from typing import Any

from mcp.server.fastmcp import FastMCP

from config.settings import get_settings
from src.utils.logger import get_logger

logger = get_logger(__name__)
settings = get_settings()

mcp = FastMCP(name="rag-mcp-server")


@mcp.tool()
def search_documents(
    query: str,
    top_k: int | None = None,
    source_type: str | None = None,
) -> dict[str, Any]:
    """내외부 문서를 검색하고 근거 청크 목록을 반환합니다."""
    effective_top_k = top_k or settings.retrieval.retrieval_top_k
    logger.info(
        "MCP search_documents 호출: query_len=%d, top_k=%d, source_type=%s",
        len(query),
        effective_top_k,
        source_type or "all",
    )

    # TODO: 12월 7일 주제 확정 후 실제 Retriever / VectorDB 검색 결과로 교체하세요.
    # 반환 형식 예시:
    # {
    #   "query": query,
    #   "source_type": source_type,
    #   "chunks": [
    #     {
    #       "chunk_id": "doc1_001",
    #       "doc_name": "sample_doc.md",
    #       "source_type": "internal",
    #       "score": 0.85,
    #       "text": "실제 검색된 문서 본문 청크..."
    #     }
    #   ]
    # }
    return {
        "query": query,
        "source_type": source_type,
        "top_k": effective_top_k,
        "chunks": [],
        "status": "stub_not_indexed",
    }


@mcp.resource("status://mcp-server")
def get_server_status() -> str:
    """MCP 서버 상태 및 설정 요약을 JSON 문자열로 반환합니다."""
    # TODO: 인덱스 적재 건수, 임베딩/벡터 DB 연결 상태 등 실시간 헬스 정보를 추가하세요.
    payload = {
        "service": "rag-mcp-server",
        "env": settings.runtime.app_env,
        "vector_db_type": settings.retrieval.vector_db_type,
        "default_top_k": settings.retrieval.retrieval_top_k,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()