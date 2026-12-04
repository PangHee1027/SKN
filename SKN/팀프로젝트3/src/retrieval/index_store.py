from __future__ import annotations

import json
import pickle
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from config.settings import RetrievalConfig, get_settings
from src.rag.schemas import RetrievedChunk
from src.utils.exceptions import IndexingError
from src.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class IndexBundle:
    """벡터 스토어 핸들, BM25 토큰 코퍼스/인덱스, 원본 청크 메타데이터를 묶은 컨테이너."""

    vector_store: Any | None = None
    bm25_index: Any | None = None
    tokenized_corpus: list[list[str]] | None = None
    chunks: list[RetrievedChunk] | None = None


def _default_tokenize(text: str) -> list[str]:
    """BM25용 기본 공백·소문자 토크나이저."""
    # TODO: 12월 7일 주제 확정 후 한국어 형태소 분석기 또는 도메인 용어 토크나이저로 교체하세요.
    return [tok.lower() for tok in text.split() if tok.strip()]


class IndexStore:
    """벡터 DB 및 BM25 인덱스의 생성·저장·로드를 관리합니다."""

    def __init__(self, config: RetrievalConfig | None = None) -> None:
        self.config = config or get_settings().retrieval
        self.persist_dir = Path(self.config.persist_dir)

    @property
    def bm25_artifact_path(self) -> Path:
        return self.persist_dir / "bm25_index.pkl"

    @property
    def chunks_artifact_path(self) -> Path:
        return self.persist_dir / "indexed_chunks.jsonl"

    def _save_chunks_jsonl(self, chunks: list[RetrievedChunk]) -> None:
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        lines = [chunk.model_dump_json() for chunk in chunks]
        self.chunks_artifact_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")

    def load_chunks_jsonl(self) -> list[RetrievedChunk]:
        """저장된 청크 메타데이터(`indexed_chunks.jsonl`)를 불러옵니다."""
        if not self.chunks_artifact_path.exists():
            return []
        chunks: list[RetrievedChunk] = []
        raw_lines = self.chunks_artifact_path.read_text(encoding="utf-8").splitlines()
        for line in raw_lines:
            stripped = line.strip()
            if stripped:
                chunks.append(RetrievedChunk.model_validate_json(stripped))
        return chunks

    def build_bm25_index(self, chunks: list[RetrievedChunk]) -> tuple[Any | None, list[list[str]]]:
        """청크 텍스트 목록으로부터 BM25 인덱스를 구축합니다."""
        tokenized = [_default_tokenize(chunk.text) for chunk in chunks]
        try:
            from rank_bm25 import BM25Okapi  # type: ignore[import-not-found]

            bm25 = BM25Okapi(tokenized) if tokenized else None
            return bm25, tokenized
        except ImportError:
            # TODO: rank-bm25 패키지 설치 후 BM25Okapi 반환으로 통일하세요.
            logger.warning("rank-bm25 패키지가 없어 토큰 코퍼스만 보관합니다.")
            return None, tokenized

    def build_vector_index(self, chunks: list[RetrievedChunk]) -> Any:
        """설정(`vector_db_type`, `embedding_model`)에 맞춰 벡터 인덱스를 구축합니다."""
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        logger.info(
            "벡터 인덱스 구축 시작: db_type=%s, embedding=%s, chunk_count=%d",
            self.config.vector_db_type,
            self.config.embedding_model,
            len(chunks),
        )

        # TODO: 12월 7일 주제 확정 후 Chroma / FAISS / pgvector 등 실제 벡터 DB 적재 및
        #       임베딩 모델 호출 로직을 구현하세요.
        manifest_path = self.persist_dir / "vector_manifest.json"
        manifest = {
            "vector_db_type": self.config.vector_db_type,
            "embedding_model": self.config.embedding_model,
            "collection_name": self.config.collection_name,
            "chunk_count": len(chunks),
            "status": "stub_manifest_only",
        }
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        return manifest

    def build_and_save(self, chunks: list[RetrievedChunk]) -> IndexBundle:
        """벡터 인덱스와 BM25 인덱스를 함께 구축하고 디스크에 저장합니다."""
        try:
            self._save_chunks_jsonl(chunks)
            vector_store = self.build_vector_index(chunks)
            bm25_index, tokenized = self.build_bm25_index(chunks)

            self.persist_dir.mkdir(parents=True, exist_ok=True)
            with self.bm25_artifact_path.open("wb") as fp:
                pickle.dump({"bm25_index": bm25_index, "tokenized": tokenized}, fp)

            logger.info("인덱스 저장 완료: dir=%s", self.persist_dir)
            return IndexBundle(
                vector_store=vector_store,
                bm25_index=bm25_index,
                tokenized_corpus=tokenized,
                chunks=chunks,
            )
        except Exception as exc:  # noqa: BLE001
            raise IndexingError(
                message=f"인덱스 구축/저장 실패: {exc}",
                user_message="문서 인덱스를 생성하는 중 오류가 발생했습니다.",
                details={"persist_dir": str(self.persist_dir)},
            ) from exc

    def load(self) -> IndexBundle:
        """저장된 벡터 인덱스와 BM25 인덱스, 청크 목록을 불러옵니다."""
        try:
            chunks = self.load_chunks_jsonl()
            bm25_index: Any | None = None
            tokenized: list[list[str]] | None = None

            if self.bm25_artifact_path.exists():
                with self.bm25_artifact_path.open("rb") as fp:
                    payload = pickle.load(fp)
                    if isinstance(payload, dict):
                        bm25_index = payload.get("bm25_index")
                        tokenized = payload.get("tokenized")

            # TODO: 실제 벡터 DB 클라이언트 로더(예: Chroma.from_documents / persist 로드)를 연결하세요.
            manifest_path = self.persist_dir / "vector_manifest.json"
            vector_store = (
                json.loads(manifest_path.read_text(encoding="utf-8"))
                if manifest_path.exists()
                else None
            )

            return IndexBundle(
                vector_store=vector_store,
                bm25_index=bm25_index,
                tokenized_corpus=tokenized,
                chunks=chunks,
            )
        except Exception as exc:  # noqa: BLE001
            raise IndexingError(
                message=f"인덱스 로드 실패: {exc}",
                user_message="저장된 문서 인덱스를 불러오는 중 오류가 발생했습니다.",
                details={"persist_dir": str(self.persist_dir)},
            ) from exc