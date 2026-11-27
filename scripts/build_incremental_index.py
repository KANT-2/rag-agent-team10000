"""기존 설명서 색인을 보존하며 추가 파일만 생성. --check-only는 API를 호출하지 않는다."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from brag.incremental_index import atomic_json, build_shard, file_hash  # noqa: E402
from brag.openai_models import OpenAIEmbedder  # noqa: E402
from brag.tracing import Trace  # noqa: E402


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="configs/incremental_index.yaml")
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument("--with-retrieval-check", action="store_true")
    args = parser.parse_args()
    config_path = ROOT / args.config
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    load_dotenv(ROOT / ".env", override=False, encoding="utf-8")
    embedding = config["embedding"]
    trace = Trace()
    provider = None

    def encode(texts):
        nonlocal provider
        if provider is None:
            provider = OpenAIEmbedder(embedding["model"], batch_size=embedding["batch_size"],
                                      timeout_s=embedding["timeout_s"])
        return provider(texts, trace=trace, timeout=embedding["timeout_s"])

    report = {"format": "incremental-build-v1", "started_at": datetime.now(timezone.utc).isoformat(),
              "config_sha256": file_hash(config_path), "embedding": embedding,
              "mode": "check_only" if args.check_only else "build", "shards": []}
    git = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=False)
    report["git_commit"] = git.stdout.strip() if git.returncode == 0 else None
    report["catalog_hashes"] = {name: file_hash(ROOT / name) for name in (
        "configs/sources.yaml", "configs/brochures.yaml", "data/manifest/sources_manifest.json")}
    inventory = ROOT / "reports/2026-11-27_retrieval_environment.inventory.json"
    report["environment_inventory_sha256"] = file_hash(inventory) if inventory.is_file() else None
    report["source_tree_sha256"] = hashlib.sha256(json.dumps(
        {str(p.relative_to(ROOT)): file_hash(p) for p in sorted((ROOT / "src").rglob("*.py"))},
        sort_keys=True).encode("utf-8")).hexdigest()
    failed = False
    for shard in config["shards"]:
        if failed:
            report["shards"].append({"name": shard["name"], "status": "not_attempted_after_error"})
            continue
        try:
            result = build_shard(ROOT / shard["chunks"], ROOT / config["cache_dir"], embedding,
                                 provider=encode, allow_create=shard["allow_create"], check_only=args.check_only)
            result["name"] = shard["name"]
            report["shards"].append(result)
            print(f"{shard['name']}: {result['status']} ({result['count']})", flush=True)
        except Exception as exc:
            failed = True
            result = {"name": shard["name"], "status": "error", "error_type": type(exc).__name__,
                      "cause_type": type(exc.__cause__).__name__ if exc.__cause__ else None}
            report["shards"].append(result)
            print(f"{shard['name']}: error ({type(exc).__name__})", flush=True)
    report["embedding_calls"] = trace.embedding_calls
    report["status"] = "failed" if failed else "missing" if any(
        s["status"] == "missing" for s in report["shards"]) else "complete"
    report["completed_at"] = datetime.now(timezone.utc).isoformat()
    # 시도별 기록은 보존하고 고정 경로에는 최신 결과를 쓴다.
    report_path = ROOT / config["build_report"]
    attempt = report_path.with_name(report_path.stem + "_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f") + ".json")
    atomic_json(attempt, report)
    atomic_json(report_path, report)
    print(f"결과: {report['status']} / {attempt.relative_to(ROOT)}", flush=True)
    if report["status"] != "complete":
        return 1 if failed else 2
    if args.with_retrieval_check and not args.check_only:
        return subprocess.run([sys.executable, "-B", str(ROOT / "scripts/check_vector_incremental.py"),
                               "--config", str(config_path)], cwd=ROOT, check=False).returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
