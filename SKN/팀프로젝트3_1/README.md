# 내외부 문서 기반 RAG + MCP + 파인튜닝 질의응답 시스템

환각(Hallucination)을 최소화하고 내외부 문서를 근거로 답변하기 위해 **RAG(검색 증강 생성)**, **LangChain / LangGraph**, **MCP(Model Context Protocol)**, **파인튜닝(Fine-Tuning)**을 결합한 질의응답 시스템 프로젝트입니다.

---

## 1. 주요 특징 및 설계 방향

* **내외부 문서 기반 검색 및 출처 표기:** 원천 규정/공고/문서(외부)와 실무 요약/FAQ/응대 규칙(내부)을 분리 관리하고 답변 근거를 함께 제공합니다.
* **LangGraph 자기검증 및 거절 분기:** 검색 결과 관련성 평가, 쿼리 재작성, 근거 부족 시 거절 응답으로 이어지는 상태 기반 워크플로우를 적용합니다.
* **MCP(Model Context Protocol) 연동:** 검색 Tool 및 문서 카탈로그/정책 Resource를 표준 인터페이스로 제공·연동합니다.
* **파인튜닝(Base vs Fine-Tuned) 지원:** 도메인 응대 형식·거절 기준 정렬을 위해 파인튜닝 모델을 적용하고 Base 모델과 비교·전환할 수 있도록 구성합니다.
* **보안·예외 처리 및 이력 관리:** `.env` 기반 비밀정보 관리, 민감정보 마스킹 로그, 폴백 예외 처리, 테스트 및 개선 이력 관리를 반영합니다.

---

## 2. 디렉토리 구조

```text
rag-ft-mcp-qa-project/
├── .env.example
├── .gitignore
├── requirements.txt
├── README.md
├── config/
├── data/
├── src/
│   ├── utils/
│   ├── ingestion/
│   ├── retrieval/
│   ├── finetuning/
│   ├── mcp_server/
│   ├── rag/
│   └── evaluation/
├── app/
├── tests/
└── docs/
```

---

## 3. 시작하기 (로컬 환경 기준)

### 3.1 환경 설정
1. 저장소 클론 후 가상환경을 생성하고 활성화합니다.
2. 의존성 패키지를 설치합니다.
   ```bash
   pip install -r requirements.txt
   ```
3. `.env.example`을 복사해 `.env` 파일을 생성하고 필요한 키와 설정값을 입력합니다.
   ```bash
   cp .env.example .env
   ```

### 3.2 테스트 실행
```bash
pytest
```

### 3.3 서비스 실행 (예시)
```bash
streamlit run app/ui_app.py
```

---

## 4. 산출물 안내 (`docs/`)

* `docs/01_data_preprocessing.md`: 수집된 데이터 및 데이터 전처리 문서
* `docs/02_system_architecture.md`: 시스템 아키텍처
* `docs/03_software_guide.md`: 개발된 소프트웨어 안내(연동·예외 처리·`.env` 보안)
* `docs/04_test_report.md`: 테스트 계획 및 결과 보고서