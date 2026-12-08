from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from config.settings import Settings, get_settings
from src.rag.prompts import DEFAULT_REFUSAL_MESSAGE
from src.utils.logger import get_logger

logger = get_logger(__name__)


def read_source_catalog(catalog_path: str | Path = "data/source_catalog.csv") -> list[dict[str, str]]:
    """`data/source_catalog.csv`에서 등록된 내/외부 문서 카탈로그 항목을 읽습니다."""
    path = Path(catalog_path)
    if not path.exists() or not path.is_file():
        return []

    rows: list[dict[str, str]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as fp:
        reader = csv.DictReader(fp)
        for raw_row in reader:
            cleaned = {
                str(k).strip(): str(v).strip()
                for k, v in raw_row.items()
                if k is not None and v is not None
            }
            if any(cleaned.values()):
                rows.append(cleaned)
    return rows


def get_catalog_resource_json(catalog_path: str | Path = "data/source_catalog.csv") -> str:
    """문서 카탈로그 요약 및 목록을 JSON 문자열로 반환합니다."""
    # TODO: 12월 7일 주제 확정 후 카탈로그 컬럼(doc_name, source_type, license, pii_checked 등)과
    #       실제 적재된 청크 수 통계를 결합하세요.
    entries = read_source_catalog(catalog_path)
    external_count = sum(1 for r in entries if r.get("source_type", "").lower() == "external")
    internal_count = sum(1 for r in entries if r.get("source_type", "").lower() == "internal")

    payload: dict[str, Any] = {
        "resource": "catalog://documents",
        "catalog_path": str(catalog_path),
        "total_documents": len(entries),
        "external_count": external_count,
        "internal_count": internal_count,
        "documents": entries,
    }
    logger.info("MCP Resource catalog://documents 조회: total=%d", len(entries))
    return json.dumps(payload, ensure_ascii=False, indent=2)


def get_response_policy_json(settings: Settings | None = None) -> str:
    """근거 기반 응답, 거절 기준, 모델/MCP 폴백 정책을 JSON 문자열로 반환합니다."""
    cfg = settings or get_settings()

    # TODO: 도메인 확정 후 거절 사유 코드(`INSUFFICIENT_EVIDENCE`, `OUT_OF_SCOPE` 등)와
    #       금지 항목/출처 표기 규칙을 상세화하세요.
    policy: dict[str, Any] = {
        "resource": "policy://grounded-qa",
        "grounding_required": True,
        "refuse_when_evidence_insufficient": True,
        "default_refusal_message": DEFAULT_REFUSAL_MESSAGE,
        "max_rewrite_loops": cfg.retrieval.max_rewrite_loops,
        "min_relevance_score": cfg.retrieval.min_relevance_score,
        "active_model_mode": "fine_tuned" if cfg.llm.use_fine_tuned else "base",
        "mcp_fallback_enabled": cfg.mcp.enabled,
    }
    return json.dumps(policy, ensure_ascii=False, indent=2)