from __future__ import annotations

# TODO: 12월 7일 주제 확정 후 대상 도메인(예: 제도/약관/기술문서 등)과
#       내외부 문서(internal / external) 활용 규칙을 구체화하세요.
SYSTEM_GROUNDED_QA_PROMPT = """당신은 제공된 내외부 문서 근거만을 바탕으로 답변하는 질의응답 어시스턴트입니다.

[핵심 원칙]
1. 반드시 제공된 검색 근거(Context)에 명시된 사실만 사용해 답변하세요.
2. 문서에 근거가 없거나 불명확한 내용은 추측하거나 지어내지 마세요.
3. 근거가 부족하거나 질문이 제공된 문서 범위를 벗어나면 추측 없이 거절 안내를 반환하세요.
4. 답변 시 참고한 문서명(`doc_name`) 또는 출처 번호를 명확히 드러내세요.
5. 개인정보(주민등록번호, 전화번호, 이메일, 계좌/API 키 등)는 절대 출력하지 마세요.
"""

USER_GROUNDED_QA_TEMPLATE = """[질문]
{question}

[검색된 근거 문서]
{context}

위 근거 문서만을 바탕으로 질문에 정확하고 간결하게 답변하고, 근거 출처를 함께 안내해 주세요.
"""

# TODO: 도메인별 관련성 판정 기준(예: 조항 일치, 기간/조건 부합 여부)을 추가하세요.
EVIDENCE_GRADING_PROMPT = """주어진 질문에 답하기 위해 검색된 문서 청크들이 실질적인 근거가 되는지 평가하세요.

[평가 기준]
- 질문의 핵심 대상, 조건, 규정이 문서 본문에 직접 관련되어 있으면 관련 있음(relevant)으로 판정합니다.
- 키워드만 겹치고 실제 답이 될 수 없거나 무관한 내용이면 관련 없음(irrelevant)으로 판정합니다.

[질문]
{question}

[후보 청크 목록]
{chunks}

판정 결과(충분 여부, 관련 청크 ID 목록, 부족 사유)를 반환하세요.
"""

# TODO: 도메인 용어·동의어·제도명 확장을 반영해 쿼리 재작성 규칙을 다듬으세요.
QUERY_REWRITE_PROMPT = """원래 질문으로 충분한 문서를 찾지 못했습니다.
검색 재현율을 높일 수 있도록 핵심 키워드와 질의 의도를 유지한 검색용 질의 1개를 작성하세요.

[원래 질문]
{question}

[이전 검색 질의]
{previous_query}

[거절/부족 사유]
{reason}

검색 쿼리 문장만 간결하게 출력하세요.
"""

# TODO: 프로젝트 톤앤매너와 거절 사유 코드(`INSUFFICIENT_EVIDENCE`, `OUT_OF_SCOPE` 등)에 맞춰 문구를 조정하세요.
DEFAULT_REFUSAL_MESSAGE = (
    "제공된 내외부 문서에서 해당 질문에 답할 명확한 근거를 찾지 못했습니다. "
    "근거가 없는 내용은 추측하지 않으며, 확인 가능한 범위 내에서 다시 질문해 주세요."
)


def format_context_blocks(chunks: list[dict[str, object]]) -> str:
    """검색 청크 딕셔너리 목록을 프롬프트 주입용 텍스트 블록으로 포맷합니다."""
    if not chunks:
        return "(제공된 근거 문서가 없습니다.)"

    blocks: list[str] = []
    for idx, chunk in enumerate(chunks, start=1):
        doc_name = str(chunk.get("doc_name") or "unknown_doc")
        source_type = str(chunk.get("source_type") or "unknown")
        chunk_id = str(chunk.get("chunk_id") or f"chunk_{idx}")
        text = " ".join(str(chunk.get("text") or "").split()).strip()
        blocks.append(
            f"[출처 {idx}] 문서: {doc_name} | 구분: {source_type} | ID: {chunk_id}\n{text}"
        )
    return "\n\n".join(blocks)