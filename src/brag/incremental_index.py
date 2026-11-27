"""검증된 기존 저장본은 보존하고, 없는 청크 파일 색인만 추가한다."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np

from .retrieval import load_chunks


def file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def cache_path(directory: Path, model: str, digest: str) -> Path:
    return directory / f"openai_{model.replace('/', '_')}_{digest[:16]}.npy"


def validate_matrix(matrix, count: int, dimensions: int) -> None:
    if matrix.shape != (count, dimensions) or matrix.dtype != np.dtype("float32"):
        raise ValueError("색인 행 수·차원·float32 형식이 다릅니다.")
    if not np.isfinite(matrix).all():
        raise ValueError("색인에 비유한 값이 있습니다.")
    if not np.allclose(np.linalg.norm(matrix, axis=1), 1.0, atol=1e-4, rtol=0):
        raise ValueError("색인이 단위 벡터가 아닙니다.")


def inspect_cache(path: Path, ids: list[str], dimensions: int) -> dict:
    sidecar = Path(str(path) + ".ids.json")
    if not path.is_file() or not sidecar.is_file():
        raise FileNotFoundError("색인 또는 ID 파일이 없습니다.")
    stored = json.loads(sidecar.read_text(encoding="utf-8"))
    if stored != ids:
        raise ValueError("색인 ID 순서가 청크와 다릅니다.")
    matrix = np.load(path, mmap_mode="r", allow_pickle=False)
    validate_matrix(matrix, len(ids), dimensions)
    shape = list(matrix.shape)
    del matrix  # Windows에서 뒤 파일 작업을 막지 않도록 매핑 해제.
    return {"index_sha256": file_hash(path), "ids_sha256": file_hash(sidecar), "shape": shape}


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=path.name + ".", suffix=".tmp", delete=False) as out:
            temporary = Path(out.name)
            json.dump(value, out, ensure_ascii=False, indent=2)
            out.write("\n")
            out.flush()
            os.fsync(out.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def build_shard(chunks_path: Path, directory: Path, embedding: dict, *, provider=None,
                allow_create: bool = True, check_only: bool = False) -> dict:
    digest = file_hash(chunks_path)
    chunks = load_chunks(chunks_path)
    ids = [c["chunk_id"] for c in chunks]
    if not chunks or len(ids) != len(set(ids)) or any(not c["text"].strip() for c in chunks):
        raise ValueError("비어 있거나 중복 ID·빈 본문이 있는 청크입니다.")
    path = cache_path(directory, embedding["model"], digest)
    sidecar, metadata = Path(str(path) + ".ids.json"), Path(str(path) + ".meta.json")
    identity = {"format": "incremental-index-v1", "model": embedding["model"],
                "dimensions": embedding["dimensions"], "normalization": embedding["normalization"],
                "chunks_sha256": digest}
    if identity["normalization"] != "l2-float32-v1":
        raise ValueError("지원하지 않는 정규화 방식입니다.")
    record = {**identity, "chunks_file": chunks_path.name, "count": len(ids), "cache_file": path.name,
              "documents": dict(Counter(c["document_id"] for c in chunks)),
              "chunker_versions": sorted({str(c.get("chunker_version")) for c in chunks}),
              "document_versions": {d: sorted({str(c.get("version")) for c in chunks if c["document_id"] == d})
                                    for d in sorted({c["document_id"] for c in chunks})}}

    def reuse() -> dict:
        checked = inspect_cache(path, ids, embedding["dimensions"])
        if metadata.exists():
            stored = json.loads(metadata.read_text(encoding="utf-8"))
            if any(stored.get(k) != v for k, v in (identity | checked).items()):
                raise ValueError("색인 메타데이터·파일 해시가 현재 설정과 다릅니다.")
        if file_hash(chunks_path) != digest:
            raise ValueError("검사 중 청크 파일이 바뀌었습니다.")
        return record | checked | {"status": "reused", "created_rows": 0,
                                   "metadata": "verified" if metadata.exists() else "legacy_filename_and_structure_only"}

    if path.exists() or sidecar.exists() or metadata.exists():
        return reuse()  # 손상·불완전 저장본은 자동 덮어쓰지 않는다.
    if check_only:
        return record | {"status": "missing", "created_rows": 0}
    if not allow_create:
        raise FileNotFoundError("보존 대상의 기존 색인이 없어 생성을 중단합니다.")
    if provider is None:
        raise ValueError("새 색인 생성에는 임베딩 공급자가 필요합니다.")
    directory.mkdir(parents=True, exist_ok=True)
    lock = Path(str(path) + ".lock")
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    temporary = None
    published_ids = published_matrix = False
    try:
        if path.exists() or sidecar.exists() or metadata.exists():
            return reuse()
        matrix = np.asarray(provider([c["text"] for c in chunks]), dtype="float32")
        validate_matrix(matrix, len(ids), embedding["dimensions"])
        if file_hash(chunks_path) != digest:
            raise ValueError("생성 중 청크 파일이 바뀌었습니다.")
        with tempfile.NamedTemporaryFile(dir=directory, prefix=path.name + ".", suffix=".tmp",
                                         delete=False) as out:
            temporary = Path(out.name)
            np.save(out, matrix, allow_pickle=False)
            out.flush()
            os.fsync(out.fileno())
        atomic_json(sidecar, ids)  # 기존 로더는 두 파일이 있어야 읽는다. 행렬을 마지막에 공개.
        published_ids = True
        os.replace(temporary, path)
        published_matrix = True
        checked = inspect_cache(path, ids, embedding["dimensions"])
        atomic_json(metadata, record | checked)
        return record | checked | {"status": "created", "created_rows": len(ids), "metadata": "verified"}
    except BaseException:
        if published_matrix:
            path.unlink(missing_ok=True)
        if published_ids:
            sidecar.unlink(missing_ok=True)
        raise
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        lock.unlink(missing_ok=True)
