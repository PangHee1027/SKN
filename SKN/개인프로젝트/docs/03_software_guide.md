# 03. 소프트웨어 설치·실행 및 운영 가이드

## 1. 환경 준비

1. **가상환경 생성 및 패키지 설치:**
   ```bash
   python -m venv .venv
   # Windows (PowerShell / CMD)
   .venv\Scripts\activate
   # macOS / Linux
   source .venv/bin/activate

   pip install -r requirements.txt
   ```
2. **환경변수 설정:**
   * `.env.example`을 복사해 `.env` 파일을 생성하고 `OPENAI_API_KEY` 및 필요한 모델/경로/MCP 설정을 입력합니다.
   * `.env`와 비밀키 파일은 `.gitignore`로 관리하며 저장소에 커밋하지 않습니다.

---

## 2. 주요 실행 방법

### A. 스모크 테스트 실행
외부 API 키나 실제 인덱스 없이 핵심 설정·로깅·검증·MCP 폴백·평가·UI 가드 동작을 먼저 확인합니다.

```bash
pytest tests/test_smoke_pipeline.py -v
```

### B. Streamlit UI 실행
```bash
streamlit run app/ui_app.py
```

* 좌측 사이드바에서 **Base 모델**과 **Fine-Tuned 모델** 모드를 전환하며 응답·출처·거절 여부·지연 시간을 확인할 수 있습니다.

### C. 파인튜닝 체크포인트 점검 (`src/finetuning/eval_ft_checkpoint.py`)
```bash
python -m src.finetuning.eval_ft_checkpoint \
  --val-path data/finetuning/val.jsonl \
  --label ft_checkpoint_v1
```

### D. Base vs Fine-Tuned 평가 러너 (`src/evaluation/run_eval.py`)
```bash
python -m src.evaluation.run_eval \
  --questions data/eval/eval_questions.jsonl \
  --modes base fine_tuned \
  --output-dir docs/eval_results
```

* 실행 후 `docs/eval_results/` 아래에 `eval_summary.json`, `eval_records.csv`, `eval_comparison.md`가 생성됩니다.

---

## 3. 문제 해결 및 운영 팁

* **API 키 미설정 시 테스트 실행:** 단위/스모크 테스트에서는 `APP_ENV=test`를 지정하면 더미 키로 설정 로드를 검증할 수 있습니다.
* **MCP 서버 연결 실패·지연 시:** `MCP_TIMEOUT_SEC`, `MCP_MAX_RETRIES`를 조정하거나 폴백 핸들러를 연결해 검색 중단 없이 안전한 대체 응답을 반환하도록 유지합니다.
* **로그 민감정보 보호:** 로거 필터(`SensitiveMaskingFilter`)가 API 키, 토큰, 연락처, 주민등록번호 패턴을 자동 마스킹하지만, 디버그 출력 시에도 민감 데이터가 원문으로 남지 않도록 주의합니다.

---

## 4. 주제 확정 후 채워 넣을 항목 (체크리스트)

* [ ] 확정된 프로젝트 주제의 실제 실행 명령어 및 샘플 데이터 경로 반영
* [ ] Base vs Fine-Tuned 정량 비교 결과(`eval_comparison.md`) 요약 기재
* [ ] 팀원 역할 분담 및 최종 시연·제출 전 점검 사항 정리