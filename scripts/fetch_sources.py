"""공식 Brother PDF를 내려받고 출처 기록(manifest)을 남긴다.

사용법 (저장소 루트에서):
    python scripts/fetch_sources.py --check-only   # 서버 정보만 확인, 다운로드 안 함
    python scripts/fetch_sources.py                # data/raw/ 에 저장 + manifest 기록
    python scripts/fetch_sources.py --verify       # 이미 받은 파일의 해시·쪽수만 다시 계산

기록 위치: data/manifest/sources_manifest.json  (원문 내용 없음 → 커밋 가능)
PDF 원문(data/raw/)은 .gitignore 로 제외되어 커밋되지 않는다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "configs" / "sources.yaml"
MANIFEST = ROOT / "data" / "manifest" / "sources_manifest.json"
USER_AGENT = "brother-rag-course-project/0.1"
KST = timezone(timedelta(hours=9))
TIMEOUT_S = 60


def now_kst() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def head(url: str) -> dict:
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
        return {
            "http_status": resp.status,
            "content_type": resp.headers.get("Content-Type"),
            "content_length": int(resp.headers.get("Content-Length") or 0) or None,
            "last_modified": resp.headers.get("Last-Modified"),
            "etag": resp.headers.get("ETag"),
        }


def download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp, open(tmp, "wb") as f:
        while chunk := resp.read(1 << 20):
            f.write(chunk)
    tmp.replace(dest)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def page_count(path: Path) -> int | None:
    try:
        import pymupdf
    except ImportError:
        return None
    with pymupdf.open(path) as doc:
        return doc.page_count


def load_manifest() -> dict:
    if MANIFEST.exists():
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    return {"documents": {}}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--check-only", action="store_true", help="HEAD 요청만 보내고 결과를 출력 (파일·manifest 변경 없음)")
    mode.add_argument("--verify", action="store_true", help="다운로드 없이 로컬 파일의 해시·쪽수만 재계산")
    ap.add_argument("--force", action="store_true", help="이미 있는 파일도 다시 다운로드")
    args = ap.parse_args()

    docs = yaml.safe_load(SOURCES.read_text(encoding="utf-8"))["documents"]
    manifest = load_manifest()
    failures = 0

    for d in docs:
        doc_id, url = d["document_id"], d["source_url"]
        dest = ROOT / d["local_path"]
        print(f"[{doc_id}] {url}")
        try:
            if args.verify:
                server = manifest["documents"].get(doc_id, {}).get("server", {})
            else:
                server = head(url)
                print(f"  server: {server}")
            if args.check_only:
                continue

            if not args.verify and (args.force or not dest.exists()):
                print(f"  downloading -> {dest.relative_to(ROOT)}")
                download(url, dest)
                collected_at = now_kst()
            else:
                collected_at = manifest["documents"].get(doc_id, {}).get("collected_at")
                if not dest.exists():
                    raise FileNotFoundError(f"{dest} 없음. --verify 전에 먼저 다운로드하세요.")
                print("  existing file kept")

            size = dest.stat().st_size
            pages = page_count(dest)
            entry = {
                "document_id": doc_id,
                "source_url": url,
                "sha256": sha256(dest),
                "size_bytes": size,
                "pages": pages,
                "expected_pages": d.get("expected_pages"),
                "collected_at": collected_at,
                "server": server,
                "target_models": d.get("target_models", []),
            }
            warnings = []
            if server.get("content_length") and server["content_length"] != size:
                warnings.append(f"size mismatch: server {server['content_length']} != local {size}")
            if pages and d.get("expected_pages") and pages != d["expected_pages"]:
                warnings.append(f"page count {pages} != expected {d['expected_pages']}")
            entry["warnings"] = warnings
            manifest["documents"][doc_id] = entry
            print(f"  sha256={entry['sha256']} size={size} pages={pages}")
            for w in warnings:
                print(f"  WARNING: {w}")
        except (urllib.error.URLError, OSError, ValueError) as e:
            failures += 1
            print(f"  FAILED: {type(e).__name__}: {e}", file=sys.stderr)

    if not args.check_only:
        manifest["updated_at"] = now_kst()
        MANIFEST.parent.mkdir(parents=True, exist_ok=True)
        MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"manifest -> {MANIFEST.relative_to(ROOT)}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
