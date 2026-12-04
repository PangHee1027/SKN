from __future__ import annotations

import time
from typing import Any, Literal

from config.settings import Settings, get_settings
from src.rag.mcp_client import MCPClientWrapper
from src.rag.schemas import (
    Citation,
    GraphState,
    ModelMode,
    QAResponse,
    RetrievedChunk,
    UserQuery,
)
from src.utils.exceptions import (
    InsufficientEvidenceError,
    ProjectError,
    resolve_fallback_message,
)
from src.utils.logger import get_logger

logger = get_logger(__name__)

# TODO: src/rag/prompts.py 구현 후 관련성 평가, 쿼리 재작성, 근거 기반 답변 프롬프트를 임포트하세요.
# from src.rag.prompts import GRADE_PROMPT, REWRITE_PROMPT, ANSWER_PROMPT, REFUSAL_MESSAGE


def _resolve_model_mode(query: UserQuery, settings: Settings) -> tuple[ModelMode, str]:
    """요청 및 환경 설정에 따라 사용할 모델 모드(`base` | `fine_tuned`)와 모델명을 결정합니다."""
    mode: ModelMode = query.model_mode or ("fine_tuned" if settings.llm.use_fine_tuned else "base")
    # TODO: Fine-Tuned 모델 사용 시 FT_MODEL_ID / FT_ADAPTER_PATH 기반 식별자 규칙을 확정하세요.
    model_name = settings.llm.active_llm_model if mode == "fine_tuned" else settings.llm.base_llm_model
    return mode, model_name


def normalize_query_node(state: GraphState) -> dict[str, Any]:
    """사용자 질의의 공백을 정규화합니다."""
    normalized = " ".join((state.question or "").split()).strip()
    return {
        "normalized_question": normalized,
        "warnings": list(state.warnings),
    }


def retrieve_documents_node(
    state: GraphState,
    *,
    settings: Settings | None = None,
    mcp_client: MCPClientWrapper | None = None,
) -> dict[str, Any]:
    """MCP Tool 또는 로컬 하이브리드 검색기로 내외부 문서를 조회합니다."""
    cfg = settings or get_settings()
    client = mcp_client or MCPClientWrapper(config=cfg.mcp)
    search_query = state.rewritten_question or state.normalized_question or state.question

    warnings = list(state.warnings)
    used_mcp = state.used_mcp
    fallback_used = state.fallback_used
    chunks: list[RetrievedChunk] = []

    mcp_res = client.call_tool("search_documents", {"query": search_query})
    if mcp_res.success and isinstance(mcp_res.data, dict):
        used_mcp = mcp_res.source == "mcp"
        if mcp_res.source == "fallback":
            fallback_used = True
        raw_chunks = mcp_res.data.get("chunks") or []
        for idx, item in enumerate(raw_chunks):
            if isinstance(item, dict) and item.get("text"):
                chunks.append(
                    RetrievedChunk(
                        chunk_id=str(item.get("chunk_id") or f"mcp_{idx}"),
                        text=str(item["text"]),
                        doc_name=str(item.get("doc_name") or "mcp_source"),
                        source_type=item.get("source_type") or "mcp",  # type: ignore[arg-type]
                        score=float(item.get("score") or 0.0),
                        metadata=item.get("metadata") if isinstance(item.get("metadata"), dict) else {},
                    )
                )
    else:
        if mcp_res.message:
            warnings.append(mcp_res.message)

    # TODO: 12월 7일 주제 확정 후 src/retrieval/retriever.py의 하이브리드 검색 및
    #       메타데이터 필터링/리랭킹 결과를 병합·보완하는 로직을 연결하세요.

    return {
        "retrieved_chunks": chunks,
        "used_mcp": used_mcp,
        "fallback_used": fallback_used,
        "warnings": warnings,
    }


def grade_evidence_node(
    state: GraphState,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """검색된 청크가 답변 근거로 충분한지 자기검증합니다."""
    cfg = settings or get_settings()
    threshold = cfg.retrieval.min_relevance_score

    # TODO: 도메인 기준에 맞춰 관련성 점수 필터링 및 LLM 기반 자기검증(자기검증 루프)으로 고도화하세요.
    relevant = [c for c in state.retrieved_chunks if c.score >= threshold]
    sufficient = len(relevant) > 0

    return {
        "relevant_chunks": relevant,
        "has_sufficient_evidence": sufficient,
    }


def rewrite_query_node(
    state: GraphState,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """근거 부족 시 `max_rewrite_loops` 한도 내에서 검색 질의를 재작성합니다."""
    cfg = settings or get_settings()
    next_count = state.rewrite_count + 1
    base_q = state.normalized_question or state.question

    # TODO: src/rag/prompts.py의 쿼리 재작성 프롬프트와 LLM 호출로 교체하세요.
    rewritten = f"{base_q} 핵심 규정 조건 절차"

    logger.info(
        "쿼리 재작성 수행: attempt=%d/%d",
        next_count,
        cfg.retrieval.max_rewrite_loops,
    )
    return {
        "rewritten_question": rewritten,
        "rewrite_count": next_count,
    }


def refuse_answer_node(state: GraphState) -> dict[str, Any]:
    """근거 부족 또는 도메인 범위 초과 시 추측 없이 거절 응답을 반환합니다."""
    exc = InsufficientEvidenceError(
        message="검색된 근거 청크가 충분하지 않아 답변을 거절합니다.",
        user_message=(
            "제공된 내외부 문서에서 해당 질문에 답할 명확한 근거를 찾지 못했습니다. "
            "추측 대신 확인 가능한 범위만 안내해 드립니다."
        ),
    )
    return {
        "is_refused": True,
        "refusal_reason": exc.code,
        "answer": exc.user_message,
        "citations": [],
    }


def generate_answer_node(
    state: GraphState,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """확보된 근거 청크와 선택된 모델(`base` | `fine_tuned`)로 답변 및 출처를 생성합니다."""
    cfg = settings or get_settings()
    evidence = state.relevant_chunks or state.retrieved_chunks

    if not evidence:
        return refuse_answer_node(state)

    citations: list[Citation] = [chunk.to_citation() for chunk in evidence]

    # TODO: 12월 7일 주제 확정 후 Base / Fine-Tuned 모델 호출기와
    #       출처 기반 답변 생성 프롬프트(`src/rag/prompts.py`)를 연결하세요.
    _ = cfg
    lines = [
        f"[{state.model_mode}] '{state.normalized_question or state.question}' 근거 기반 요약(초안):"
    ]
    for idx, cite in enumerate(citations[:3], start=1):
        lines.append(f"- [{idx}] {cite.doc_name}: {cite.snippet or ''}")

    return {
        "is_refused": False,
        "refusal_reason": None,
        "answer": "\n".join(lines),
        "citations": citations,
    }


def route_after_grading(
    state: GraphState,
    *,
    max_loops: int | None = None,
) -> Literal["generate", "rewrite", "refuse"]:
    """관련성 평가 결과와 재작성 횟수에 따라 다음 노드를 결정합니다."""
    limit = max_loops if max_loops is not None else get_settings().retrieval.max_rewrite_loops
    if state.has_sufficient_evidence:
        return "generate"
    if state.rewrite_count < limit:
        return "rewrite"
    return "refuse"


def build_qa_graph(
    *,
    settings: Settings | None = None,
    mcp_client: MCPClientWrapper | None = None,
) -> Any:
    """LangGraph `StateGraph`를 구성해 컴파일된 그래프를 반환합니다."""
    from langgraph.graph import END, START, StateGraph

    cfg = settings or get_settings()
    max_loops = cfg.retrieval.max_rewrite_loops

    graph = StateGraph(GraphState)
    graph.add_node("normalize", normalize_query_node)
    graph.add_node(
        "retrieve",
        lambda s: retrieve_documents_node(s, settings=cfg, mcp_client=mcp_client),
    )
    graph.add_node("grade", lambda s: grade_evidence_node(s, settings=cfg))
    graph.add_node("rewrite", lambda s: rewrite_query_node(s, settings=cfg))
    graph.add_node("generate", lambda s: generate_answer_node(s, settings=cfg))
    graph.add_node("refuse", refuse_answer_node)

    graph.add_edge(START, "normalize")
    graph.add_edge("normalize", "retrieve")
    graph.add_edge("retrieve", "grade")
    graph.add_conditional_edges(
        "grade",
        lambda s: route_after_grading(s, max_loops=max_loops),
        {
            "generate": "generate",
            "rewrite": "rewrite",
            "refuse": "refuse",
        },
    )
    graph.add_edge("rewrite", "retrieve")
    graph.add_edge("generate", END)
    graph.add_edge("refuse", END)

    # TODO: 필요 시 MemorySaver 체크포인터 또는 LangSmith 트레이싱 설정을 추가하세요.
    return graph.compile()


def _run_without_langgraph(
    initial_state: GraphState,
    settings: Settings,
    mcp_client: MCPClientWrapper | None = None,
) -> GraphState:
    """`langgraph` 패키지 미설치 환경에서도 동일 분기로 실행하는 폴백 루프입니다."""
    state = initial_state.model_copy(update=normalize_query_node(initial_state))

    while True:
        state = state.model_copy(
            update=retrieve_documents_node(state, settings=settings, mcp_client=mcp_client)
        )
        state = state.model_copy(update=grade_evidence_node(state, settings=settings))

        decision = route_after_grading(state, max_loops=settings.retrieval.max_rewrite_loops)
        if decision == "rewrite":
            state = state.model_copy(update=rewrite_query_node(state, settings=settings))
            continue
        if decision == "refuse":
            state = state.model_copy(update=refuse_answer_node(state))
            break
        state = state.model_copy(update=generate_answer_node(state, settings=settings))
        break

    return state


def run_qa_graph(
    query: UserQuery,
    *,
    settings: Settings | None = None,
    mcp_client: MCPClientWrapper | None = None,
) -> QAResponse:
    """질의응답 그래프를 실행하고 표준 `QAResponse`를 반환합니다."""
    cfg = settings or get_settings()
    mode, model_name = _resolve_model_mode(query, cfg)
    started = time.perf_counter()

    initial_state = GraphState(
        question=query.question,
        model_mode=mode,
        model_name=model_name,
    )

    try:
        try:
            compiled = build_qa_graph(settings=cfg, mcp_client=mcp_client)
            raw_final = compiled.invoke(initial_state)
            final_state = (
                raw_final
                if isinstance(raw_final, GraphState)
                else GraphState.model_validate(raw_final)
            )
        except ImportError:
            logger.warning("langgraph 패키지가 없어 순차 폴백 실행기로 동작합니다.")
            final_state = _run_without_langgraph(initial_state, cfg, mcp_client=mcp_client)

        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        answer_text = final_state.answer or resolve_fallback_message(
            InsufficientEvidenceError("빈 응답 생성")
        )
        return