from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.finetuning.prepare_ft_data import (
    build_finetuning_dataset,
    format_chat_sample,
    split_train_val_by_source,
    validate_ft_records,
)
from src.utils.exceptions import DataValidationError


def test_format_chat_sample_structure() -> None:
    record = format_chat_sample(
        sample_id="s_001",
        question="신청 기한은 언제까지인가요?",
        context="[출처 1] 공고문: 신청 기한은 2026년 12월 20일까지입니다.",
        answer="공고문에 따르면 신청 기한은 2026년 12월 20일까지입니다.",
        is_refusal=False,
        source_doc="notice_01.pdf",
    )

    assert record["id"] == "s_001"
    assert record["source_doc"] == "notice_01.pdf"
    assert record["is_refusal"] is False
    assert isinstance(record["messages"], list)
    assert len(record["messages"]) == 3
    assert record["messages"][0]["role"] == "system"
    assert record["messages"][1]["role"] == "user"
    assert record["messages"][2]["role"] == "assistant"


def test_validate_ft_records_deduplicates_and_rejects_empty() -> None:
    r1 = format_chat_sample(
        sample_id="s_1",
        question="질문 A",
        context="근거 A",
        answer="답변 A",
        is_refusal=False,
        source_doc="doc_a",
    )
    r1_dup = format_chat_sample(
        sample_id="s_2",
        question="질문 A",
        context="근거 A",
        answer="답변 A",
        is_refusal=False,
        source_doc="doc_a",
    )

    deduped, _ = validate_ft_records([r1, r1_dup])
    assert len(deduped) == 1

    bad = {
        "id": "bad_1",
        "source_doc": "doc_a",
        "is_refusal": False,
        "prompt": "",
        "output": "답변만 있음",
        "messages": [],
    }
    with pytest.raises(DataValidationError):
        validate_ft_records([bad])


def test_split_by_source_avoids_doc_leakage_and_builds_artifacts(tmp_path: Path) -> None:
    raw_lines = [
        json.dumps(
            {
                "id": "q1",
                "source_doc": "doc_1",
                "question": "문서 1 질문 1",
                "context": "문서 1 내용",
                "answer": "문서 1 답변 1",
                "is_refusal": False,
            },
            ensure_ascii=False,
        ),
        json.dumps(
            {
                "id": "q2",
                "source_doc": "doc_1",
                "question": "문서 1 질문 2",
                "context": "문서 1 내용",
                "answer": "문서 1 답변 2",
                "is_refusal": False,
            },
            ensure_ascii=False,
        ),
        json.dumps(
            {
                "id": "q3",
                "source_doc": "doc_2",
                "question": "문서 2 질문 1",
                "context": "",
                "answer": "제공된 문서에 해당 근거가 없습니다.",
                "is_refusal": True,
            },
            ensure_ascii=False,
        ),
        json.dumps(
            {
                "id": "q4",
                "source_doc": "doc_3",
                "question": "문서 3 질문 1",
                "context": "문서 3 내용",
                "answer": "문서 3 답변 1",
                "is_refusal": False,
            },
            ensure_ascii=False,
        ),
    ]
    raw_path = tmp_path / "raw_qa.jsonl"
    raw_path.write_text("\n".join(raw_lines) + "\n", encoding="utf-8")

    out_dir = tmp_path / "ft_out"
    stats = build_finetuning_dataset(raw_path, output_dir=out_dir, val_ratio=0.25, seed=42)

    assert stats.total_samples == 4
    assert stats.refusal_samples == 1
    assert (out_dir / "train.jsonl").exists()
    assert (out_dir / "val.jsonl").exists()
    assert (out_dir / "ft_dataset_stats.json").exists()

    train_rows = [json.loads(line) for line in (out_dir / "train.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    val_rows = [json.loads(line) for line in (out_dir / "val.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    train_docs = {r["source_doc"] for r in train_rows}
    val_docs = {r["source_doc"] for r in val_rows}
    assert train_docs.isdisjoint(val_docs)

    # TODO: 12월 7일 주제 확정 후 거절 케이스 비율 하한선 및 도메인 포맷 검증 테스트를 추가하세요.
    _ = split_train_val_by_source