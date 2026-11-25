"""공식 Brother PDF를 내려받고, 팀이 공유한 출처 기록(manifest)과 비교한다.

사용법 (저장소 루트에서):
    python scripts/fetch_sources.py --check-only   # 서버 정보만 확인 (다운로드·파일 변경 없음)
    python scripts/fetch_sources.py                # 없는 PDF만 data/raw/ 에 받고 manifest와 비교
    python scripts/fetch_sources.py --verify       # 인터넷 없이 로컬 PDF를 manifest와 비교
    python scripts/fetch_sources.py --update-manifest   # (데이터 담당) 로컬 값으로 manifest 갱신
    python scripts/fetch_sources.py --only inkjet_qsg_ko laser_qsg_ko   # 적은 문서만 처리 (다른 모드와 함께 쓸 수 있음)

sources.yaml 에 expected_sha256 / expected_bytes 가 있는 문서(대회 공지에 해시·크기가 적힌 빠른 설정 가이드)는
받은 파일이 그 값과 같은지도 확인한다. 다르면 불일치로 끝내고 manifest 에 기록하지 않는다.

manifest(data/manifest/sources_manifest.json)는 팀의 기준 기록이다. 원문 내용이 없어 커밋한다.
비교 모드는 manifest를 절대 수정하지 않는다. manifest에 해당 문서가 아직 없을 때(최초 수집, 인터넷 모드)와
--update-manifest를 줬을 때만 기록한다. --verify 만 준 실행은 어떤 경우에도 manifest 를 쓰지 않는다.

빠른 설정 가이드(sources.yaml 의 companion_of 문서)는 보조 문서다. --verify 에서 PDF 가 없으면 문제로 세지 않고
"없음(보조 문서)"으로만 알린다 — 설명서만 받은 PC 에서도 점검이 통과해야 하기 때문이다.

종료 코드: 0 = 모두 일치(또는 최초 기록), 1 = 불일치 또는 오류.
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


def compare(expected: dict, local: dict) -> list[str]:
    """manifest 기록과 로컬 파일 값을 비교해 다른 항목을 돌려준다."""
    diffs = []
    for key in ("sha256", "size_bytes", "pages"):
        if expected.get(key) is not None and expected.get(key) != local.get(key):
            diffs.append(f"{key}: 팀 기록 {expected.get(key)} / 내 파일 {local.get(key)}")
    return diffs


def announced_diffs(doc: dict, local: dict) -> list[str]:
    """sources.yaml 의 expected_sha256 / expected_bytes(대회 공지에 적힌 값)와 로컬 파일 값을 비교한다."""
    diffs = []
    for key, local_key in (("expected_sha256", "sha256"), ("expected_bytes", "size_bytes")):
        if doc.get(key) is not None and doc[key] != local.get(local_key):
            diffs.append(f"{local_key}: 공지 {doc[key]} / 내 파일 {local.get(local_key)}")
    return diffs


def main() -> int:
    # Windows 콘솔(cp949)에서 출력할 수 없는 문자가 있어도 멈추지 않게 한다.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
        sys.stderr.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--check-only", action="store_true", help="HEAD 요청만 보내고 결과 출력 (파일·manifest 변경 없음)")
    mode.add_argument("--verify", action="store_true", help="다운로드 없이 로컬 PDF를 manifest와 비교 (manifest 변경 없음)")
    ap.add_argument("--force", action="store_true", help="이미 있는 PDF도 다시 다운로드")
    ap.add_argument("--update-manifest", action="store_true",
                    help="로컬 파일 값으로 manifest를 덮어씀. 공식 파일이 바뀐 것을 팀이 확인했을 때만 사용")
    ap.add_argument("--only", nargs="+", metavar="DOCUMENT_ID", help="이 document_id 만 처리 (예: inkjet_qsg_ko laser_qsg_ko)")
    args = ap.parse_args()
    if args.check_only and args.update_manifest:
        ap.error("--check-only 와 --update-manifest 는 함께 쓸 수 없습니다.")

    docs = yaml.safe_load(SOURCES.read_text(encoding="utf-8"))["documents"]
    if args.only:
        unknown = sorted(set(args.only) - {d["document_id"] for d in docs})
        if unknown:
            ap.error(f"configs/sources.yaml 에 없는 document_id: {unknown}")
        docs = [d for d in docs if d["document_id"] in args.only]
    manifest = load_manifest()
    problems = 0
    manifest_changed = False

    for d in docs:
        doc_id, url = d["document_id"], d["source_url"]
        dest = ROOT / d["local_path"]
        expected = manifest["documents"].get(doc_id)
        print(f"[{doc_id}] {url}")
        try:
            server = None
            if not args.verify:
                server = head(url)
                print(f"  서버: HTTP {server['http_status']}, {server['content_length']} B, Last-Modified {server['last_modified']}")
                rec = (expected or {}).get("server", {})
                if rec and (rec.get("content_length"), rec.get("last_modified")) != (server["content_length"], server["last_modified"]):
                    print(f"  주의: 서버 파일 정보가 팀 기록과 다릅니다 (팀 기록: {rec.get('content_length')} B, {rec.get('last_modified')}). "
                          "공식 PDF가 갱신되었을 수 있으니 팀에 알리세요.")
            if args.check_only:
                continue

            downloaded = False
            if not args.verify and (args.force or not dest.exists()):
                print(f"  다운로드 -> {dest.relative_to(ROOT)}")
                download(url, dest)
                downloaded = True
            if not dest.exists():
                if args.verify and d.get("companion_of"):
                    print(f"  결과: [없음] 보조 문서(빠른 설정 가이드) PDF 가 없습니다. 가이드를 검색에 쓰려면 "
                          f"`python scripts/fetch_sources.py --only {doc_id}`로 받으세요. (문제로 세지 않음)")
                    continue
                raise FileNotFoundError(f"{dest.relative_to(ROOT)} 가 없습니다. 먼저 `python scripts/fetch_sources.py`로 받으세요.")

            local = {"sha256": sha256(dest), "size_bytes": dest.stat().st_size, "pages": page_count(dest)}
            print(f"  내 파일: sha256={local['sha256']} size={local['size_bytes']} pages={local['pages']}")

            announced = announced_diffs(d, local)
            if announced:
                problems += 1
                print("  결과: [불일치] 공지에 적힌 값과 다른 파일입니다 (manifest 에 기록하지 않았습니다)")
                for x in announced:
                    print(f"    - {x}")
                print("    해결: `python scripts/fetch_sources.py --force`로 다시 받고, 그래도 다르면 팀에 알리세요.")
                continue

            if expected and not args.update_manifest:
                diffs = compare(expected, local)
                if diffs:
                    problems += 1
                    print("  결과: [불일치] (이 문서의 manifest 기록은 바꾸지 않았습니다)")
                    for x in diffs:
                        print(f"    - {x}")
                    print("    해결: `python scripts/fetch_sources.py --force`로 다시 받고, 그래도 다르면 팀에 알리세요.")
                else:
                    print("  결과: [일치] 팀 기록과 같은 파일입니다")
                continue

            if args.verify and not args.update_manifest:      # 기록이 없는 문서: --verify 는 쓰지 않고 알리기만 한다
                problems += 1
                print("  결과: [기록 없음] 팀 manifest 에 이 문서의 기록이 없습니다 (manifest 는 바꾸지 않았습니다)")
                print("    해결: 데이터 담당이 `python scripts/fetch_sources.py`(인터넷) 또는 "
                      "`--verify --update-manifest`(오프라인)로 기록한 뒤 커밋합니다.")
                continue

            # 최초 기록이거나 --update-manifest: manifest에 기록한다.
            if server is None:  # --verify --update-manifest: 네트워크 정보는 기존 기록 유지
                server = (expected or {}).get("server", {})
            entry = {
                "document_id": doc_id,
                "source_url": url,
                **local,
                "expected_pages": d.get("expected_pages"),
                "collected_at": now_kst() if downloaded or not expected else expected.get("collected_at"),
                "server": server,
                "target_models": d.get("target_models", []),
            }
            warnings = []
            if server.get("content_length") and server["content_length"] != local["size_bytes"]:
                warnings.append(f"size mismatch: server {server['content_length']} != local {local['size_bytes']}")
            if local["pages"] and d.get("expected_pages") and local["pages"] != d["expected_pages"]:
                warnings.append(f"page count {local['pages']} != expected {d['expected_pages']}")
            entry["warnings"] = warnings
            for w in warnings:
                print(f"  WARNING: {w}")
            manifest["documents"][doc_id] = entry
            manifest_changed = True
            print("  결과: manifest에 기록했습니다" + (" (--update-manifest)" if args.update_manifest else " (최초 기록)"))
        except (urllib.error.URLError, OSError, ValueError) as e:
            problems += 1
            print(f"  실패: {type(e).__name__}: {e}")

    if manifest_changed:
        manifest["updated_at"] = now_kst()
        MANIFEST.parent.mkdir(parents=True, exist_ok=True)
        MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"manifest 저장 -> {MANIFEST.relative_to(ROOT)}  (변경 내용을 팀과 확인한 뒤 커밋하세요)")
    elif not args.check_only:
        print("manifest는 수정하지 않았습니다.")
    print("최종: " + ("문제 없음" if problems == 0 else f"문제 {problems}건 — 위 메시지를 확인하세요"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
