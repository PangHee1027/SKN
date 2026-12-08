from __future__ import annotations

import re
from typing import Any

from src.rag.vector_store import embed_query_text, get_chroma_collection
from src.schemas.retrieval import RetrievedChunk


def _tokenize_keywords(text: str) -> list[str]:
    """조사·구두점을 제거하고 의미 있는 한글/영문/숫자 토큰(2글자 이상)을 추출합니다."""
    cleaned = re.sub(r"[^0-9가-힣a-zA-Z\s]", " ", text)
    stop_words = {
        "어떻게",
        "어디에",
        "버려",
        "버려도",
        "버리면",
        "버리나요",
        "되나요",
        "돼",
        "안",
        "있나요",
        "방법",
        "규정",
        "안내",
        "분리수거",
        "일반쓰레기",
        "재활용",
    }
    tokens: list[str] = []
    for tok in cleaned.split():
        if len(tok) >= 2 and tok not in stop_words:
            tokens.append(tok.lower())
    return tokens


def _matches_region(meta: dict[str, Any], target_region: str) -> bool:
    if not target_region or target_region == "전국":
        return False
    norm_target = target_region.replace(" ", "").lower()
    sigungu = str(meta.get("sigungu") or "").replace(" ", "").lower()
    region = str(meta.get("region") or "").replace(" ", "").lower()
    return (norm_target in sigungu) or (norm_target in region)


def _is_national_guide(meta: dict[str, Any]) -> bool:
    source_type = str(meta.get("source_type") or "").lower()
    region = str(meta.get("region") or "").strip()
    return source_type == "external_guide" or (
        source_type == "external" and (not region or region == "전국")
    )


def _fetch_region_candidates(
    collection: Any, region: str, limit: int = 3
) -> list[tuple[str, dict[str, Any], float]]:
    if not region or region == "전국":
        return []

    candidates: list[tuple[str, dict[str, Any], float]] = []
    seen_ids: set[str] = set()

    parts = region.strip().split()
    search_targets = [region.strip()]
    if parts and parts[-1] not in search_targets:
        search_targets.append(parts[-1])

    for target in search_targets:
        try:
            res = collection.get(
                where={"sigungu": target},
                include=["documents", "metadatas"],
                limit=limit,
            )
            docs = res.get("documents") or []
            metas = res.get("metadatas") or []
            for doc, meta in zip(docs, metas):
                if not doc or not meta:
                    continue
                doc_id = str(meta.get("doc_id", ""))
                if doc_id and doc_id in seen_ids:
                    continue
                if doc_id:
                    seen_ids.add(doc_id)
                candidates.append((doc, meta, 0.45))
        except Exception:
            continue

    return candidates


def _fetch_national_guide_candidates(
    collection: Any, query_text: str, limit: int = 3
) -> list[tuple[str, dict[str, Any], float]]:
    """품목 분류·처리 기준 확인을 위해 환경부 공통 가이드 문서를 함께 조회합니다."""
    guide_query = f"환경부 분리배출 가이드라인 품목 분류 음식물쓰레기 일반쓰레기 {query_text}".strip()
    guide_embedding = embed_query_text(guide_query)

    for where_filter in (
        {"source_type": "external_guide"},
        {"region": "전국"},
    ):
        try:
            res = collection.query(
                query_embeddings=[guide_embedding],
                n_results=limit,
                where=where_filter,
                include=["documents", "metadatas", "distances"],
            )
            docs = (res.get("documents") or [[]])[0]
            metas = (res.get("metadatas") or [[]])[0]
            dists = (res.get("distances") or [[]])[0]
            out: list[tuple[str, dict[str, Any], float]] = []
            for doc, meta, dist in zip(docs, metas, dists):
                if not doc or not meta:
                    continue
                sim = max(0.0, 1.0 - float(dist))
                out.append((doc, meta, sim))
            if out:
                return out
        except Exception:
            continue

    return []


def retrieve_guidelines(
    query_text: str,
    region: str = "전국",
    facility: str = "공통",
    top_k: int = 4,
    is_retry: bool = False,
) -> list[RetrievedChunk]:
    collection = get_chroma_collection()
    if collection.count() == 0:
        return []

    query_embedding = embed_query_text(query_text)
    n_candidates = min(max(top_k * 3, 10), collection.count())
    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=n_candidates,
        include=["documents", "metadatas", "distances"],
    )

    docs = results.get("documents", [[]])[0]
    metas = results.get("metadatas", [[]])[0]
    dists = results.get("distances", [[]])[0]

    candidate_pool: list[tuple[str, dict[str, Any], float]] = []
    seen_doc_ids: set[str] = set()

    for doc, meta, dist in zip(docs, metas, dists):
        doc_id = str((meta or {}).get("doc_id", ""))
        if doc_id and doc_id in seen_doc_ids:
            continue
        if doc_id:
            seen_doc_ids.add(doc_id)
        similarity = max(0.0, 1.0 - float(dist))
        candidate_pool.append((doc, meta or {}, similarity))

    # 지정된 region이 있으면 해당 지역 문서를 별도로 확보해 후보에 합류
    for doc, meta, base_sim in _fetch_region_candidates(collection, region, limit=3):
        doc_id = str(meta.get("doc_id", ""))
        if doc_id and doc_id in seen_doc_ids:
            continue
        if doc_id:
            seen_doc_ids.add(doc_id)
        candidate_pool.append((doc, meta, base_sim))

    # 품목 분류/공통 처리 기준 보강을 위해 환경부 공통 가이드 후보 확보
    for doc, meta, guide_sim in _fetch_national_guide_candidates(
        collection, query_text, limit=3
    ):
        doc_id = str(meta.get("doc_id", ""))
        if doc_id and doc_id in seen_doc_ids:
            continue
        if doc_id:
            seen_doc_ids.add(doc_id)
        candidate_pool.append((doc, meta, guide_sim))

    query_tokens = _tokenize_keywords(query_text)
    chunks: list[RetrievedChunk] = []

    for doc, meta, similarity in candidate_pool:
        context_bonus = 0.0
        region_matched = _matches_region(meta, region)
        facility_matched = bool(
            facility and facility != "공통" and meta.get("facility") == facility
        )
        national_guide = _is_national_guide(meta)

        if not is_retry:
            if facility_matched:
                context_bonus += 0.10
            if region_matched:
                context_bonus += 0.14
            if national_guide:
                context_bonus += 0.08
        else:
            if facility_matched:
                context_bonus += 0.03
            if region_matched:
                context_bonus += 0.06
            if national_guide:
                context_bonus += 0.12

        haystack = (
            f"{meta.get('title', '')} {meta.get('item_name', '')} "
            f"{meta.get('category', '')} {doc}"
        ).lower()
        matched_tokens = [tok for tok in query_tokens if tok in haystack]
        keyword_bonus = min(0.18, 0.06 * len(matched_tokens))

        total_score = round(min(1.0, similarity + context_bonus + keyword_bonus), 4)

        chunks.append(
            RetrievedChunk(
                doc_id=meta.get("doc_id", "UNKNOWN"),
                title=meta.get("title", ""),
                content=doc,
                source_type=meta.get("source_type", "external"),
                region=meta.get("region", "전국"),
                facility=meta.get("facility", "공통"),
                score=total_score,
            )
        )

    chunks.sort(key=lambda c: c.score, reverse=True)

    selected: list[RetrievedChunk] = []
    seen_ids: set[str] = set()

    for c in chunks[:top_k]:
        if c.doc_id not in seen_ids:
            selected.append(c)
            seen_ids.add(c.doc_id)

    # 환경부 공통 가이드(external_guide / 전국) 슬롯 최소 1개 확보
    has_national_guide = any(
        _is_national_guide({"source_type": c.source_type, "region": c.region})
        for c in selected
    )
    if not has_national_guide:
        best_guide = next(
            (
                c
                for c in chunks
                if _is_national_guide({"source_type": c.source_type, "region": c.region})
                and c.doc_id not in seen_ids
            ),
            None,
        )
        if best_guide:
            if len(selected) >= top_k:
                selected.pop()
            selected.append(best_guide)
            seen_ids.add(best_guide.doc_id)

    # 지정된 region이 있으면 해당 지역 문서 슬롯 최소 1개 확보
    if region and region != "전국":
        has_target_region = any(
            _matches_region({"region": c.region, "sigungu": c.region}, region)
            for c in selected
        )
        if not has_target_region:
            best_region_chunk = next(
                (
                    c
                    for c in chunks
                    if _matches_region({"region": c.region, "sigungu": c.region}, region)
                    and c.doc_id not in seen_ids
                ),
                None,
            )
            if best_region_chunk:
                if len(selected) >= top_k:
                    selected.pop()
                selected.append(best_region_chunk)
                seen_ids.add(best_region_chunk.doc_id)

    selected.sort(key=lambda c: c.score, reverse=True)
    return selected[:top_k]