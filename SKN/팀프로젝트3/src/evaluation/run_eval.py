from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any, Callable

from src.rag.schemas import EvalRecord, ModelMode, QAResponse, UserQuery
from src.utils.logger import get_logger

logger = get_logger(__name__)

AnswerRunnerFn = Callable[[UserQuery], QAResponse]


@dataclass
class ModeComparisonSummary:
    """단일 모델 모드(`base` 또는 `fine_tuned`)의 평가 집계 결과."""

    model_mode: ModelMode
    total_records: int
    refusal_accuracy: float
    predicted_refusal_rate: float
    citation_presence_rate: float
    format_valid_rate: float
    fallback_rate: float
    avg_latency_ms: float
    records: list[EvalRecord] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_mode": self.model_mode,
            "total_records": self.total_records,
            "refusal_accuracy": round(self.refusal_accuracy, 4),
            "predicted_refusal_rate": round(self.predicted_refusal_rate, 4),
            "citation_presence_rate": round(self.citation_presence_rate, 4),
            "format_valid_rate": round(self.format_valid_rate, 4),
            "fallback_rate": round(self.fallback_rate, 4),
            "avg_latency_ms": round(self.avg_latency_ms, 2),
        }


def load_eval_questions(path: Path) -> list[dict[str, Any]]:
    """평가용 JSONL 질문 세트를 로드합니다."""
    if not path.exists():
        raise FileNotFoundError(f"평가 질문 파일을 찾을 수 없습니다: {path}")

    items: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as fp:
        for line_no, raw_line in enumerate(fp, start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path} {line_no}번째 줄 JSON 파싱 오류: {exc}") from exc
            if not isinstance(parsed, dict) or not str(parsed.get("question") or "").strip():
                raise ValueError(f"{path} {line_no}번째 줄에 유효한 'question' 필드가 없습니다.")
            items.append(parsed)
    return items


def _check_response_format(response: QAResponse) -> bool:
    """응답 스키마 및 출처·거절 일관성 기본 검사."""
    if not response.answer or not response.answer.strip():
        return False
    # 거절 응답이 아닌데 출처가 전혀 없는 경우는 형식/근거 기준 미달로 판정
    if not response.is_refused and len(response.citations) == 0:
        return False
    return True


def _default_stub_runner(query: UserQuery) -> QAResponse:
    """실제 파이프라인 연결 전 테스트·드라이런용 기본 응답 생성기."""
    mode = query.model_mode or "base"
    model_name = "ft-stub-model" if mode == "fine_tuned" else "base-stub-model"
    return QAResponse(
        question=query.question,
        answer=f"[{mode}] '{query.question}'에 대한 드라이런 응답입니다.",
        citations=[],
        is_refused=True,
        refusal_reason="NO_INDEX_LOADED",
        model_mode=mode,
        model_name=model_name,
        used_mcp=False,
        fallback_used=True,
        latency_ms=1.0,
        warnings=["실제 RAG/MCP/FT 파이프라인 연결 전 스텁 실행 결과입니다."],
    )


def summarize_records(mode: ModelMode, records: list[EvalRecord]) -> ModeComparisonSummary:
    """수집된 EvalRecord 목록으로부터 모드별 요약 지표를 계산합니다."""
    total = len(records)
    if total == 0:
        return ModeComparisonSummary(
            model_mode=mode,
            total_records=0,
            refusal_accuracy=0.0,
            predicted_refusal_rate=0.0,
            citation_presence_rate=0.0,
            format_valid_rate=0.0,
            fallback_rate=0.0,
            avg_latency_ms=0.0,
            records=[],
        )

    refusal_correct = sum(1 for r in records if r.actual_refused == r.expected_refused)
    predicted_refused = sum(1 for r in records if r.actual_refused)
    has_citation = sum(1 for r in records if r.citation_count > 0)
    valid_format = sum(1 for r in records if r.format_valid)
    fallbacks = sum(1 for r in records if r.fallback_used)
    avg_latency = sum(r.latency_ms for r in records) / total

    return ModeComparisonSummary(
        model_mode=mode,
        total_records=total,
        refusal_accuracy=refusal_correct / total,
        predicted_refusal_rate=predicted_refused / total,
        citation_presence_rate=has_citation / total,
        format_valid_rate=valid_format / total,
        fallback_rate=fallbacks / total,
        avg_latency_ms=avg_latency,
        records=records,
    )


def run_evaluation(
    questions_path: Path,
    *,
    runner: AnswerRunnerFn | None = None,
    modes: list[ModelMode] | None = None,
    max_questions: int | None = None,
) -> dict[str, ModeComparisonSummary]:
    """질문 세트를 지정된 모델 모드(`base`, `fine_tuned`)별로 실행하고 집계합니다."""
    raw_questions = load_eval_questions(questions_path)
    if max_questions is not None:
        raw_questions = raw_questions[:max_questions]

    target_modes: list[ModelMode] = modes or ["base", "fine_tuned"]
    active_runner = runner or _default_stub_runner
    summaries: dict[str, ModeComparisonSummary] = {}

    for mode in target_modes:
        mode_records: list[EvalRecord] = []
        for idx, item in enumerate(raw_questions):
            sample_id = str(item.get("id") or item.get("sample_id") or f"q_{idx:04d}")
            question_text = str(item["question"]).strip()
            expected_refused = bool(
                item.get("expected_refused", item.get("is_refusal", False))
            )

            user_query = UserQuery(question=question_text, model_mode=mode)
            response = active_runner(user_query)

            record = EvalRecord(
                sample_id=sample_id,
                question=question_text,
                expected_refused=expected_refused,
                actual_refused=response.is_refused,
                model_mode=mode,
                model_name=response.model_name,
                answer=response.answer,
                citation_count=len(response.citations),
                used_mcp=response.used_mcp,
                fallback_used=response.fallback_used,
                latency_ms=response.latency_ms or 0.0,
                format_valid=_check_response_format(response),
                notes=response.refusal_reason or "",
            )
            mode_records.append(record)

        summaries[mode] = summarize_records(mode, mode_records)
        logger.info(
            "평가 완료 [%s]: n=%d, refusal_acc=%.2f%%, citation_rate=%.2f%%, avg_latency=%.1fms",
            mode,
            summaries[mode].total_records,
            summaries[mode].refusal_accuracy * 100,
            summaries[mode].citation_presence_rate * 100,
            summaries[mode].avg_latency_ms,
        )

    return summaries


def save_evaluation_artifacts(
    summaries: dict[str, ModeComparisonSummary],
    output_dir: Path,
) -> dict[str, Path]:
    """평가 요약 JSON, 상세 CSV, 비교 Markdown 리포트를 저장합니다."""
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "eval_summary.json"
    csv_path = output_dir / "eval_records.csv"
    md_path = output_dir / "eval_comparison.md"

    json_payload = {mode: s.to_dict() for mode, s in summaries.items()}
    json_path.write_text(
        json.dumps(json_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    all_records: list[EvalRecord] = []
    for summary in summaries.values():
        all_records.extend(summary.records)

    fieldnames = [
        "sample_id",
        "model_mode",
        "model_name",
        "question",
        "expected_refused",
        "actual_refused",
        "citation_count",
        "used_mcp",
        "fallback_used",
        "format_valid",
        "latency_ms",
        "notes",
        "answer",
    ]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=fieldnames)
        writer.writeheader()
        for rec in all_records:
            writer.writerow(rec.model_dump())

    lines = [
        "# Base vs Fine-Tuned 평가 비교 요약",
        "",
        "| Mode | Samples | Refusal Acc | Pred Refusal | Citation Rate | Format Valid | Fallback Rate | Avg Latency (ms) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for mode, s in summaries.items():
        lines.append(
            f"| {mode} | {s.total_records} | {s.refusal_accuracy:.2%} | "
            f"{s.predicted_refusal_rate:.2%} | {s.citation_presence_rate:.2%} | "
            f"{s.format_valid_rate:.2%} | {s.fallback_rate:.2%} | {s.avg_latency_ms:.1f} |"
        )
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return {"json": json_path, "csv": csv_path, "markdown": md_path}


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Base vs Fine-Tuned RAG QA 평가 러너")
    parser.add_argument(
        "--questions",
        type=Path,
        default=Path("data/eval/eval_questions.jsonl"),
        help="평가 질문 JSONL 경로",
    )
    parser.add_argument(
        "--modes",
        nargs="+",
        choices=["base", "fine_tuned"],
        default=["base", "fine_tuned"],
        help="평가할 모델 모드 목록",
    )
    parser.add_argument(
        "--max-questions",
        type=int,
        default=None,
        help="최대 평가 문항 수",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("docs/eval_results"),
        help="평가 산출물 저장 디렉토리",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    summaries = run_evaluation(
        questions_path=args.questions,
        modes=args.modes,  # type: ignore[arg-type]
        max_questions=args.max_questions,
    )
    paths = save_evaluation_artifacts(summaries, args.output_dir)
    print(
        json.dumps(
            {
                "summary": {k: v.to_dict() for k, v in summaries.items()},
                "artifacts": {k: str(v) for k, v in paths.items()},
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()