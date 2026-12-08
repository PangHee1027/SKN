from __future__ import annotations

import time
from typing import Callable

import streamlit as st

from config.settings import get_settings
from src.rag.mcp_client import MCPClientWrapper
from src.rag.schemas import Citation, ModelMode, QAResponse, UserQuery
from src.utils.exceptions import (
    InputValidationError,
    ProjectError,
    resolve_fallback_message,
)
from src.utils.logger import get_logger

logger = get_logger(__name__)

QAPipelineRunner = Callable[[UserQuery], QAResponse]


def _validate_user_question(raw_question: str, max_length: int) -> str:
    """질의 문자열의 공백 및 최대 길이를 검증합니다."""
    cleaned = (raw_question or "").strip()
    if not cleaned:
        raise InputValidationError(
            message="질문이 비어 있습니다.",
            user_message="질문 내용을 입력해 주세요.",
        )
    if len(cleaned) > max_length:
        raise InputValidationError(
            message=f"질문 길이 초과({len(cleaned)} > {max_length}).",
            user_message=f"질문은 최대 {max_length}자 이내로 입력해 주세요.",
            details={"length": len(cleaned), "max_length": max_length},
        )
    return cleaned


def _default_qa_runner(query: UserQuery) -> QAResponse:
    """LangGraph 파이프라인 연결 전 UI 동작 검증을 위한 기본 스텁 러너."""
    settings = get_settings()
    mode: ModelMode = query.model_mode or ("fine_tuned" if settings.llm.use_fine_tuned else "base")
    model_name = settings.llm.active_llm_model if mode == "fine_tuned" else settings.llm.base_llm_model

    mcp_client = MCPClientWrapper(config=settings.mcp)
    mcp_result = mcp_client.call_tool("search_documents", {"query": query.question})

    return QAResponse(
        question=query.question,
        answer=(
            "현재 아직 문서 인덱스 및 LangGraph 실행기가 연결되지 않아 "
            "내외부 문서 기반 답변을 생성할 수 없습니다. "
            "문서 적재와 그래프 파이프라인 연결 후 다시 시도해 주세요."
        ),
        citations=[],
        is_refused=True,
        refusal_reason="PIPELINE_NOT_CONNECTED",
        model_mode=mode,
        model_name=model_name,
        used_mcp=mcp_result.source == "mcp" and mcp_result.success,
        fallback_used=True,
        latency_ms=1.0,
        warnings=[
            "초기 뼈대 UI 실행 중입니다(LangGraph/VectorDB 파이프라인 미연결).",
            mcp_result.message,
        ],
    )


def execute_qa_with_guard(
    raw_question: str,
    *,
    model_mode: ModelMode,
    runner: QAPipelineRunner | None = None,
    max_query_length: int | None = None,
) -> QAResponse:
    """입력 검증 및 예외 처리를 포함한 안전한 질의응답 실행 함수."""
    settings = get_settings()
    limit = max_query_length or settings.runtime.max_query_length
    model_name = (
        settings.llm.active_llm_model if model_mode == "fine_tuned" else settings.llm.base_llm_model
    )
    started = time.perf_counter()

    try:
        validated_q = _validate_user_question(raw_question, max_length=limit)
        user_query = UserQuery(question=validated_q, model_mode=model_mode)
        active_runner = runner or _default_qa_runner
        response = active_runner(user_query)
        if response.latency_ms is None:
            response.latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        return response

    except InputValidationError as exc:
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        logger.warning("입력 검증 실패: %s", exc.message)
        return QAResponse(
            question=(raw_question or "").strip(),
            answer=resolve_fallback_message(exc),
            citations=[],
            is_refused=True,
            refusal_reason=exc.code,
            model_mode=model_mode,
            model_name=model_name,
            used_mcp=False,
            fallback_used=True,
            latency_ms=elapsed_ms,
            warnings=[exc.user_message],
        )

    except ProjectError as exc:
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        logger.error("프로젝트 예외 발생 [%s]: %s", exc.code, exc.message)
        return QAResponse(
            question=(raw_question or "").strip(),
            answer=resolve_fallback_message(exc),
            citations=[],
            is_refused=True,
            refusal_reason=exc.code,
            model_mode=model_mode,
            model_name=model_name,
            used_mcp=False,
            fallback_used=True,
            latency_ms=elapsed_ms,
            warnings=[exc.user_message],
        )

    except Exception as exc:  # noqa: BLE001
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        logger.exception("예상치 못한 UI 실행 오류: %s", exc)
        return QAResponse(
            question=(raw_question or "").strip(),
            answer=resolve_fallback_message(exc),
            citations=[],
            is_refused=True,
            refusal_reason="UNEXPECTED_ERROR",
            model_mode=model_mode,
            model_name=model_name,
            used_mcp=False,
            fallback_used=True,
            latency_ms=elapsed_ms,
            warnings=["일시적인 시스템 오류가 발생했습니다."],
        )


def _render_citations(citations: list[Citation]) -> None:
    """근거 출처 목록을 화면에 렌더링합니다."""
    st.subheader("근거 출처")
    if not citations:
        st.caption("표시할 근거 문서 출처가 없습니다.")
        return

    for idx, cite in enumerate(citations, start=1):
        score_str = f" | 점수: {cite.score:.2f}" if cite.score is not None else ""
        page_str = f" | 위치: {cite.page}" if cite.page is not None else ""
        with st.expander(f"[{idx}] {cite.doc_name} ({cite.source_type}{page_str}{score_str})"):
            if cite.snippet:
                st.write(cite.snippet)
            if cite.chunk_id:
                st.caption(f"chunk_id: {cite.chunk_id}")


def render_app(runner: QAPipelineRunner | None = None) -> None:
    """Streamlit 앱 레이아웃을 구성합니다."""
    settings = get_settings()
    st.set_page_config(
        page_title="RAG + MCP + Fine-Tuning Q&A",
        page_icon="📄",
        layout="wide",
    )

    st.title("내외부 문서 기반 RAG + MCP + 파인튜닝 질의응답")
    st.caption("근거 기반 답변·출처 확인·거절 분기 및 Base/Fine-Tuned 모델 비교를 지원합니다.")

    if "history" not in st.session_state:
        st.session_state["history"] = []

    with st.sidebar:
        st.header("실행 설정")
        default_mode_idx = 1 if settings.llm.use_fine_tuned else 0
        selected_mode: ModelMode = st.radio(
            "모델 모드 선택",
            options=["base", "fine_tuned"],
            index=default_mode_idx,
            format_func=lambda m: "Base 모델" if m == "base" else "Fine-Tuned 모델",
        )
        st.info(
            f"환경: `{settings.runtime.app_env}`\n"
            f"벡터 DB: `{settings.retrieval.vector_db_type}`\n"
            f"MCP 사용: `{'ON' if settings.mcp.enabled else 'OFF'}`"
        )
        if st.button("대화 이력 초기화", use_container_width=True):
            st.session_state["history"] = []
            st.rerun()

    question_input = st.text_area(
        "질문을 입력하세요",
        placeholder="내외부 문서에 근거해 확인할 질문을 입력해 주세요.",
        height=110,
    )
    submit_clicked = st.button("질문하기", type="primary")

    if submit_clicked:
        result = execute_qa_with_guard(
            question_input,
            model_mode=selected_mode,
            runner=runner,
            max_query_length=settings.runtime.max_query_length,
        )
        st.session_state["history"].append(result)

    history: list[QAResponse] = st.session_state["history"]
    if history:
        latest = history[-1]
        st.divider()
        st.subheader("답변 결과")

        if latest.is_refused:
            st.warning(f"**근거 부족/거절 안내:** {latest.answer}")
        else:
            st.markdown(latest.answer)

        for warn in latest.warnings:
            st.info(warn)

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("모델 모드", latest.model_mode)
        col2.metric("거절 여부", "예" if latest.is_refused else "아니오")
        col3.metric("MCP / 폴백", f"{latest.used_mcp} / {latest.fallback_used}")
        col4.metric("지연 시간", f"{latest.latency_ms or 0.0:.1f} ms")

        _render_citations(latest.citations)


if __name__ == "__main__":
    render_app()