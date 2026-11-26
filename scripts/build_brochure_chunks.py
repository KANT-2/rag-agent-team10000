"""Build Day-5 brochure chunks in a file separate from the Day-4 corpus."""
from __future__ import annotations

import argparse
import sys
import yaml

from build_chunks import ROOT, save
from fetch_sources import download, sha256

from brag.brochure_ingest import build_brochure_chunks


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", help="Download missing PDFs from the official URLs")
    args = parser.parse_args()
    cfg = yaml.safe_load((ROOT / "configs" / "brochures.yaml").read_text(encoding="utf-8"))
    rows, stats = [], {}
    try:
        for doc in cfg["documents"]:
            path = ROOT / doc["local_path"]
            if not path.is_file() and args.download:
                pending = path.with_suffix(".download")
                download(doc["source_url"], pending)
                if sha256(pending) != doc["expected_sha256"]:
                    raise ValueError(f"{path.name}: downloaded PDF SHA-256 differs from the official notice")
                pending.replace(path)
            if not path.is_file() or sha256(path) != doc["expected_sha256"]:
                raise ValueError(f"{path.name}: expected a local PDF with the official SHA-256")
            chunks = build_brochure_chunks(path, doc, cfg["chunker_version"])
            rows.extend(chunks)
            stats[doc["document_id"]] = {
                "pages": doc["expected_pages"], "chunks": len(chunks),
                "table_rows": sum(chunk["chunk_type"] == "table_row" for chunk in chunks),
                "footnotes": sum("footnote_key" in chunk for chunk in chunks),
            }
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")

    save(rows, {"dataset": cfg["dataset"], "documents": stats},
         cfg["output"], cfg["stats_output"], newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
