# 02. 시스템 아키텍처 설계서

## 1. 아키텍처 개요

본 시스템은 사용자 질의에 대해 **내외부 문서를 검색·검증한 뒤 근거 기반으로 응답**하고, 근거가 부족하거나 도메인 범위를 벗어나면 **추측 대신 거절 응답**을 반환하도록 설계되었습니다. 또한 **MCP(Model Context Protocol)**로 검색 및 문서 리소스를 표준화하고, **Base 모델과 Fine-Tuned 모델**을 설정(`USE_FINE_TUNED`, `model_mode`)에 따라 전환·비교할 수 있습니다.

---

## 2. 계층별 구성 요소

| 계층 | 주요 모듈/경로 | 역할 |
|---|---|---|
| **프레젠테이션 계층** | `app/ui_app.py` | Streamlit 기반 질의 입력, Base/Fine-Tuned 모드 선택, 답변·출처·메타데이터·폴백 안내 표시 |
| **오케스트레이션 계층** | `src/rag/` (`schemas.py`, `mcp_client.py` 및 LangGraph 워크플로우) | 질의 정규화, 검색·관련성 평가, 쿼리 재작성, 근거 부족 시 거절 분기, 답변 생성 및 출처 조립 |
| **도구·프로토콜 계층** | `src/mcp_server/`, `src/rag/mcp_client.py` | MCP Tool/Resource 노출 및 호출, 타임아웃·재시도·폴백 처리 |
| **데이터·검색 계층** | `data/`, `src/ingestion/validate.py`, `src/retrieval/` | 내외부(`internal` / `external`) 문서 정제·청킹·검증 및 벡터 인덱스 조회 |
| **모델 계층** | `src/finetuning/` | Base 모델 및 Fine-Tuned 체크포인트/어댑터 추론·형식/거절 검증 |
| **공통·평가 계층** | `config/settings.py`, `src/utils/`, `src/evaluation/run_eval.py`, `tests/` | 환경변수 검증, 민감정보 마스킹 로깅, 예외·폴백 처리, 모델 비교 평가 및 테스트 |

---

## 3. 질의 처리 및 검증 흐름

1. **입력 검증 및 모드 결정:** 사용자 질문의 공백·길이 제한을 검증하고 `base` 또는 `fine_tuned` 모델 모드를 확정합니다.
2. **문서 검색(MCP 또는 로컬 Retriever):** MCP가 활성화된 경우 `MCPClientWrapper`를 통해 검색 Tool/Resource를 호출하며, 실패·타임아웃 시 재시도 후 대체 검색 또는 폴백 경로로 이어집니다.
3. **관련성 평가 및 쿼리 재작성:** 검색된 청크의 관련성을 평가해 근거가 충분한지 판단하고, 필요 시 쿼리 재작성 루프를 제한 횟수(`max_rewrite_loops`) 내에서 수행합니다.
4. **거절 분기 또는 근거 기반 답변 생성:**
   * **근거 부족 시:** `is_refused=True`로 설정하고 추측 없는 거절 안내(`refusal_reason`)를 반환합니다.
   * **근거 확보 시:** 선택된 모델(Base 또는 Fine-Tuned)로 답변을 생성하고 `citations` 목록을 함께 반환합니다.
5. **로깅 및 예외 안전망:** 민감정보가 마스킹된 로그를 남기고, 예외 발생 시 `resolve_fallback_message()`를 통해 안전한 대체 응답을 제공합니다.

---

## 4. 주제 확정 후 채워 넣을 항목 (체크리스트)

* [ ] 확정된 프로젝트 주제 및 도메인별 내외부 문서 소스 목록 반영
* [ ] 실제 LangGraph 노드명·조건부 엣지 구성 및 벡터 DB 설정 값 확정
* [ ] MCP 서버가 제공하는 구체적인 Tool 이름 및 Resource URI 목록 명시
* [ ] Base 모델 및 Fine-Tuned 모델 식별자(`BASE_LLM_MODEL`, `FT_MODEL_ID` / `FT_ADAPTER_PATH`) 확정