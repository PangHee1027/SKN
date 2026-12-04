from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from config.settings import RetrievalConfig, get_settings
from src.rag.schemas import RetrievedChunk, SourceType
from src.utils.logger import get_logger

logger = get_logger(__name__)

SearchFn = Callable[[str, int, dict[str, Any]], list[RetrievedChunk]]
RerankFn = Callable[[str, list[RetrievedChunk], int], list[RetrievedChunk]]


@dataclass
class RetrievalResult:
    """검색 및 리랭킹 결과 컨테이너."""

    query: str
    chunks: list[RetrievedChunk]
    used_hybrid: bool = False
    used_rerank: bool = False
    applied_filters: dict[str, Any] | None = None


def filter_chunks_by_metadata(
    chunks: list[RetrievedChunk],
    *,
    source_type: SourceType | str | None = None,
    doc_name: str | None = None,
) -> list[RetrievedChunk]:
    """메타데이터 조건(`source_type`, `doc_name`)으로 검색 후보 청크를 걸러냅니다."""
    filtered: list[RetrievedChunk] = []
    target_source = str(source_type).strip().lower() if source_type else None
    target_doc = doc_name.strip() if doc_name else None

    for chunk in chunks:
        if target_source and str(chunk.source_type).lower() != target_source:
            continue
        if target_doc and chunk.doc_name != target_doc:
            continue
        filtered.append(chunk)

    return filtered


def _default_keyword_score(query: str, text: str) -> float:
    """외부 인덱스 미연결 시 기본 동작을 위한 간단한 토큰 겹침 점수 계산기."""
    q_tokens = {tok.lower() for tok in query.split() if len(tok.strip()) > 1}
    if not q_tokens:
        return 0.0
    lower_text = text.lower()
    matched = sum(1 for tok in q_tokens if tok in lower_text)
    return round(matched / len(q_tokens), 4)


def _merge_hybrid_candidates(
    dense_chunks: list[RetrievedChunk],
    sparse_chunks: list[RetrievedChunk],
    *,
    dense_weight: float = 0.65,
    sparse_weight: float = 0.35,
) -> list[RetrievedChunk]:
    """밀집(Dense) 및 희소(BM25/키워드) 검색 후보를 `chunk_id` 기준으로 병합·정규화합니다."""
    # TODO: Reciprocal Rank Fusion(RRF) 또는 점수 정규화 방식 등 도메인에 맞는
    #       하이브리드 융합 공식을 확정하세요.
    merged_map: dict[str, RetrievedChunk] = {}

    for chunk in dense_chunks:
        merged_map[chunk.chunk_id] = chunk.model_copy(
            update={"score": round(float(chunk.score) * dense_weight, 6)}
        )

    for chunk in sparse_chunks:
        weighted_sparse = float(chunk.score) * sparse_weight
        existing = merged_map.get(chunk.chunk_id)
        if existing is None:
            merged_map[chunk.chunk_id] = chunk.model_copy(
                update={"score": round(weighted_sparse, 6)}
            )
        else:
            merged_map[chunk.chunk_id] = existing.model_copy(
                update={"score": round(float(existing.score) + weighted_sparse, 6)}
            )

    return sorted(merged_map.values(), key=lambda c: c.score, reverse=True)


class HybridRetriever:
    """하이브리드 검색·메타데이터 필터링·리랭킹을 담당하는 검색기."""

    def __init__(
        self,
        config: RetrievalConfig | None = None,
        *,
        dense_search_fn: SearchFn | None = None,
        sparse_search_fn: SearchFn | None = None,
        rerank_fn: RerankFn | None = None,
        corpus: list[RetrievedChunk] | None = None,
    ) -> None:
        self.config = config or get_settings().retrieval
        self._dense_search_fn = dense_search_fn
        self._sparse_search_fn = sparse_search_fn
        self._rerank_fn = rerank_fn
        self._corpus = list(corpus or [])

    def _fallback_corpus_search(self, query: str, top_k: int) -> list[RetrievedChunk]:
        """인덱스/검색기 미연결 시 인메모리 코퍼스 기반 기본 검색을 수행합니다."""
        scored: list[RetrievedChunk] = []
        for chunk in self._corpus:
            score = _default_keyword_score(query, chunk.text)
            scored.append(chunk.model_copy(update={"score": score}))
        scored.sort(key=lambda c: c.score, reverse=True)
        return scored[:top_k]

    def retrieve(
        self,
        query: str,
        *,
        top_k: int | None = None,
        rerank_top_k: int | None = None,
        source_type: SourceType | str | None = None,
        doc_name: str | None = None,
    ) -> RetrievalResult:
        """질의에 대해 후보 검색 → 메타데이터 필터링 → 리랭킹을 수행합니다."""
        effective_top_k = top_k or self.config.retrieval_top_k
        effective_rerank_k = min(
            rerank_top_k or self.config.rerank_top_k,
            effective_top_k,
        )
        filters: dict[str, Any] = {}
        if source_type:
            filters["source_type"] = source_type
        if doc_name:
            filters["doc_name"] = doc_name

        dense_results: list[RetrievedChunk] = []
        sparse_results: list[RetrievedChunk] = []
        used_hybrid = False

        # TODO: 12월 7일 주제 확정 후 src/retrieval/index_store.py의 벡터 인덱스 및
        #       BM25 인덱스를 연결해 실제 dense/sparse 검색기를 주입하세요.
        if self._dense_search_fn is not None:
            dense_results = self._dense_search_fn(query, effective_top_k, filters)
        if self._sparse_search_fn is not None:
            sparse_results = self._sparse_search_fn(query, effective_top_k, filters)

        if dense_results and sparse_results:
            candidates = _merge_hybrid_candidates(dense_results, sparse_results)
            used_hybrid = True
        elif dense_results:
            candidates = dense_results
        elif sparse_results:
            candidates = sparse_results
        else:
            candidates = self._fallback_corpus_search(query, effective_top_k)

        filtered = filter_chunks_by_metadata(
            candidates,
            source_type=source_type,
            doc_name=doc_name,
        )

        # TODO: Cross-Encoder 또는 도메인 리랭커 모델 호출 로직을 여기에 연결하세요.
        used_rerank = False
        if self._rerank_fn is not None and filtered:
            reranked = self._rerank_fn(query, filtered, effective_rerank_k)
            used_rerank = True
        else:
            reranked = sorted(filtered, key=lambda c: c.score, reverse=True)[:effective_rerank_k]

        logger.info(
            "문서 검색 완료: candidates=%d, filtered=%d, final=%d, hybrid=%s, rerank=%s",
            len(candidates),
            len(filtered),
            len(reranked),
            used_hybrid,
            used_rerank,
        )

        return RetrievalResult(
            query=query,
            chunks=reranked,
            used_hybrid=used_hybrid,
            used_rerank=used_rerank,
            applied_filters=filters or None,
        )