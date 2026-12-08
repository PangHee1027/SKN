from __future__ import annotations

from typing import Any

from config.settings import LLMConfig, MCPConfig, RetrievalConfig, Settings
from src.rag.graph import run_qa_graph
from src.rag.mcp_client import MCPClientWrapper, MCPToolResult
from src.rag.schemas import UserQuery


class _StubMCPClient(MCPClientWrapper):
    """테스트용 MCP 클라이언트 스텁."""

    def __init__(self, payload: dict[str, Any], *, source: str = "mcp") -> None:
        super().__init__(config=MCPConfig(enabled=True))
        self._payload = payload
        self._source = source

    def call_tool(self, tool_name: str, arguments: dict[str, Any] | None = None) -> MCPToolResult:
        _ = (tool_name, arguments)
        return MCPToolResult(
            success=True,
            source=self._source,  # type: ignore[arg-type]
            data=self._payload,
            message="",
        )


def _build_test_settings(*, use_fine_tuned: bool = False, max_rewrite_loops: int = 1) -> Settings:
    return Settings(
        llm=LLMConfig(
            openai_api_key="test-key",
            base_llm_model="gpt-4o-mini",
            ft_model_id="ft:gpt-4o-mini:test",
            use_fine_tuned=use_fine_tuned,
        ),
        retrieval=RetrievalConfig(
            min_relevance_score=0.5,
            max_rewrite_loops=max_rewrite_loops,
        ),
        mcp=MCPConfig(enabled=True),
    )


def test_graph_generates_answer_with_citations_when_evidence_sufficient() -> None:
    cfg = _build_test_settings(use_fine_tuned=False)
    stub_mcp = _StubMCPClient(
        {
            "chunks": [
                {
                    "chunk_id": "doc_001",
                    "text": "신청 대상은 만 19세 이상이며 온라인으로 접수합니다.",
                    "doc_name": "guide_2026.md",
                    "source_type": "external",
                    "score": 0.91,
                }
            ]
        }
    )

    resp = run_qa_graph(
        UserQuery(question="신청 대상과 접수 방법을 알려주세요."),
        settings=cfg,
        mcp_client=stub_mcp,
    )

    assert resp.is_refused is False
    assert resp.model_mode == "base"
    assert resp.used_mcp is True
    assert len(resp.citations) == 1
    assert resp.citations[0].doc_name == "guide_2026.md"
    assert "guide_2026.md" in resp.answer


def test_graph_refuses_after_rewrite_when_evidence_insufficient() -> None:
    cfg = _build_test_settings(use_fine_tuned=True, max_rewrite_loops=1)
    stub_mcp = _StubMCPClient(
        {
            "chunks": [
                {
                    "chunk_id": "low_001",
                    "text": "관련성이 낮은 참고 텍스트입니다.",
                    "doc_name": "misc.txt",
                    "source_type": "internal",
                    "score": 0.12,
                }
            ]
        }
    )

    resp = run_qa_graph(
        UserQuery(question="문서에 없는 예외 규정 조건이 무엇인가요?"),
        settings=cfg,
        mcp_client=stub_mcp,
    )

    assert resp.is_refused is True
    assert resp.refusal_reason == "INSUFFICIENT_EVIDENCE"
    assert resp.citations == []
    assert resp.model_mode == "fine_tuned"


def test_graph_fallback_when_mcp_client_fails() -> None:
    cfg = _build_test_settings(use_fine_tuned=False)
    stub_mcp = _StubMCPClient({}, source="fallback")
    stub_mcp.call_tool = lambda tool_name, arguments=None: MCPToolResult(  # type: ignore[method-assign]
        success=False,
        source="fallback",
        data=None,
        message="MCP 연결 실패로 폴백 경로 전환",
    )

    resp = run_qa_graph(
        UserQuery(question="정책 요약 알려줘"),
        settings=cfg,
        mcp_client=stub_mcp,
    )

    assert resp.is_refused is True
    assert resp.fallback_used is True
    assert resp.used_mcp is False
    assert len(resp.warnings) >= 1

    # TODO: 12월 7일 주제 확정 후 실제 Retriever·LLM 연동 시 회귀 테스트 케이스를 추가하세요.