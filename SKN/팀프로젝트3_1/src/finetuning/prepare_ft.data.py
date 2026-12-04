from __future__ import annotations

import argparse
import hashlib
import json
import random
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from src.ingestion.preprocess import detect_pii_types
from src.rag.prompts import SYSTEM_GROUNDED_QA_PROMPT
from src.utils.exceptions import DataValidationError
from src.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class FTDatasetStats:
    """파인튜닝 데이터셋 구축 및 품질 검수 요약."""

    total_samples: int
    train_samples: int
    val_samples: int
    refusal_samples: int
    refusal_ratio: float
    pii_flagged_samples: int
    source_doc_count: int


def format_chat_sample(
    *,
    sample_id: str,
    question: str,
    context: str,
    answer: str,
    is_refusal: bool,
    source_doc: str = "unknown",
    system_prompt: str = SYSTEM_GROUNDED_QA_PROMPT,
) -> dict[str, Any]:
    """단일 Q&A 레코드를 SFT/Chat 파인튜닝 및 체크포인트 평가 겸용 JSONL 레코드로 변환합니다."""
    # TODO: 12월 7일 주제 확정 후 대상 학습 프레임워크(OpenAI SFT / HuggingFace TRL / LoRA)에
    #       맞춰 필드 구성 또는 템플릿 포맷을 조정하세요.
    user_content = (
        f"[질문]\n{question.strip()}\n\n"
        f"[검색된 근거 문서]\n{context.strip() if context.strip() else '(제공된 근거 문서가 없습니다.)'}"
    )
    return {
        "id": sample_id,
        "source_doc": source_doc,
        "is_refusal": bool(is_refusal),
        "prompt": user_content,
        "output": answer.strip(),
        "messages": [
            {"role": "system", "content": system_prompt.strip()},
            {"role": "user", "content": user_content},
            {"role": "assistant", "content": answer.strip()},
        ],
    }


def validate_ft_records(records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """파인튜닝 레코드의 필수 필드, 중복, PII 포함 여부를 검증합니다."""
    if not records:
        raise DataValidationError(
            message="변환된 파인튜닝 레코드가 비어 있습니다.",
            user_message="파인튜닝 데이터셋에 유효한 샘플이 없습니다.",
        )

    valid_records: list[dict[str, Any]] = []
    seen_hashes: set[str] = set()
    pii_flagged = 0

    for idx, rec in enumerate(records, start=1):
        prompt = str(rec.get("prompt") or "").strip()
        output = str(rec.get("output") or "").strip()
        if not prompt or not output:
            raise DataValidationError(
                message=f"{idx}번째 샘플에 prompt 또는 output이 비어 있습니다.",
                user_message="파인튜닝 데이터셋에 빈 질문 또는 답변이 포함되어 있습니다.",
                details={"index": idx, "id": rec.get("id")},
            )

        dedup_key = hashlib.sha256(f"{prompt}\n---\n{output}".encode("utf-8")).hexdigest()
        if dedup_key in seen_hashes:
            logger.warning("중복 파인튜닝 샘플 제외: id=%s", rec.get("id"))
            continue
        seen_hashes.add(dedup_key)

        pii_hits = detect_pii_types(f"{prompt}\n{output}")
        if pii_hits:
            pii_flagged += 1
            # TODO: PII 탐지 시 자동 마스킹할지 샘플을 제외할지 도메인 정책에 따라 확정하세요.
            logger.warning("파인튜닝 샘플 내 잠재 PII 감지(%s): id=%s", pii_hits, rec.get("id"))

        valid_records.append(rec)

    return valid_records, pii_flagged


def split_train_val_by_source(
    records: list[dict[str, Any]],
    *,
    val_ratio: float = 0.2,
    seed: int = 42,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """데이터 누수 방지를 위해 `source_doc` 그룹 단위로 train/val을 분할합니다."""
    if not 0.0 < val_ratio < 1.0:
        raise DataValidationError(
            message=f"유효하지 않은 val_ratio입니다: {val_ratio}",
            user_message="검증 데이터 비율은 0과 1 사이여야 합니다.",
        )

    grouped: dict[str, list[dict[str, Any]]] = {}
    for rec in records:
        doc_key = str(rec.get("source_doc") or "unknown").strip() or "unknown"
        grouped.setdefault(doc_key, []).append(rec)

    rng = random.Random(seed)
    doc_keys = list(grouped.keys())
    rng.shuffle(doc_keys)

    if len(doc_keys) <= 1:
        # 단일 문서 출처만 있을 경우 샘플 단위 분할로 폴백
        shuffled = list(records)
        rng.shuffle(shuffled)
        val_count = max(1, int(round(len(shuffled) * val_ratio))) if len(shuffled) > 1 else 0
        return shuffled[val_count:], shuffled[:val_count]

    target_val_samples = max(1, int(round(len(records) * val_ratio)))
    val_records: list[dict[str, Any]] = []
    train_records: list[dict[str, Any]] = []

    for key in doc_keys:
        bucket = grouped[key]
        if len(val_records) < target_val_samples and (len(train_records) > 0 or len(doc_keys) > 2):
            val_records.extend(bucket)
        else:
            train_records.extend(bucket)

    if not train_records and val_records:
        train_records.append(val_records.pop())

    return train_records, val_records


def load_raw_qa_jsonl(raw_path: str | Path) -> list[dict[str, Any]]:
    """원시 Q&A JSONL 파일을 읽어 표준 포맷으로 변환합니다."""
    path = Path(raw_path)
    if not path.exists():
        raise DataValidationError(
            message=f"원시 Q&A 파일을 찾을 수 없습니다: {path}",
            user_message="파인튜닝 원본 데이터 파일을 찾을 수 없습니다.",
        )

    formatted: list[dict[str, Any]] = []
    for idx, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            continue
        row = json.loads(stripped)
        formatted.append(
            format_chat_sample(
                sample_id=str(row.get("id") or f"ft_{idx:04d}"),
                question=str(row.get("question") or ""),
                context=str(row.get("context") or ""),
                answer=str(row.get("answer") or ""),
                is_refusal=bool(row.get("is_refusal", False)),
                source_doc=str(row.get("source_doc") or "unknown"),
            )
        )
    return formatted


def build_finetuning_dataset(
    raw_path: str | Path,
    *,
    output_dir: str | Path = "data/finetuning",
    val_ratio: float = 0.2,
    seed: int = 42,
) -> FTDatasetStats:
    """원시 Q&A 파일로부터 `train.jsonl`, `val.jsonl`, `ft_dataset_stats.json`을 생성합니다."""
    formatted = load_raw_qa_jsonl(raw_path)
    valid_records, pii_flagged = validate_ft_records(formatted)
    train_records, val_records = split_train_val_by_source(
        valid_records,
        val_ratio=val_ratio,
        seed=seed,
    )

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    train_path = out_dir / "train.jsonl"
    val_path = out_dir / "val.jsonl"
    stats_path = out_dir / "ft_dataset_stats.json"

    train_path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in train_records)
        + ("\n" if train_records else ""),
        encoding="utf-8",
    )
    val_path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in val_records)
        + ("\n" if val_records else ""),
        encoding="utf-8",
    )

    refusal_count = sum(1 for r in valid_records if r.get("is_refusal"))
    source_docs = {str(r.get("source_doc") or "unknown") for r in valid_records}
    stats = FTDatasetStats(
        total_samples=len(valid_records),
        train_samples=len(train_records),
        val_samples=len(val_records),
        refusal_samples=refusal_count,
        refusal_ratio=round(refusal_count / len(valid_records), 4),
        pii_flagged_samples=pii_flagged,
        source_doc_count=len(source_docs),
    )
    stats_path.write_text(
        json.dumps(asdict(stats), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    logger.info(
        "파인튜닝 데이터셋 생성 완료: total=%d, train=%d, val=%d, refusal_ratio=%.2f",
        stats.total_samples,
        stats.train_samples,
        stats.val_samples,
        stats.refusal_ratio,
    )
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="파인튜닝 train/val JSONL 및 통계 생성 스크립트")
    parser.add_argument("--raw-path", required=True, help="원시 Q&A JSONL 경로")
    parser.add_argument("--output-dir", default="data/finetuning", help="출력 디렉토리 경로")
    parser.add_argument("--val-ratio", type=float, default=0.2, help="검증 세트 비율 (기본 0.2)")
    parser.add_argument("--seed", type=int, default=42, help="랜덤 시드")
    args = parser.parse_args()

    # TODO: 12월 7일 주제 확정 후 거절(Refusal) 케이스 자동 합성/균형 조정 옵션을 추가하세요.
    stats = build_finetuning_dataset(
        args.raw_path,
        output_dir=args.output_dir,
        val_ratio=args.val_ratio,
        seed=args.seed,
    )
    print(json.dumps(asdict(stats), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()