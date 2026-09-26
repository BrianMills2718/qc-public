#!/usr/bin/env python3
"""Download transient NYC hearing PDFs and write their exact corpus receipt."""

from __future__ import annotations

import argparse
import os
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from qc_clean.core.nyc_crz_corpus import (  # noqa: E402
    HEARINGS,
    NycCrzCorpusError,
    close_frozen_corpus,
    file_sha256,
    verify_workbench_authorities,
    write_corpus_receipt,
)

DEFAULT_OUTPUT = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "benchmarks"
    / "nyc_crz_describe_v1_2026_08_14"
    / "corpus_receipt.json"
)


def _download_missing(cache_dir: Path) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    for spec in HEARINGS:
        target = cache_dir / spec.filename
        if target.is_file():
            if target.stat().st_size != spec.bytes or file_sha256(target) != spec.sha256:
                raise NycCrzCorpusError(
                    f"existing_cache_entry_drifted:{spec.artifact_id}"
                )
            continue
        partial = target.with_suffix(".pdf.partial")
        request = urllib.request.Request(
            spec.official_url,
            headers={"User-Agent": "qualitative-coding-corpus-closure/1.0"},
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310
                partial.write_bytes(response.read())
            if partial.stat().st_size != spec.bytes or file_sha256(partial) != spec.sha256:
                raise NycCrzCorpusError(f"downloaded_source_drifted:{spec.artifact_id}")
            os.replace(partial, target)
        finally:
            if partial.exists():
                partial.unlink()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--workbench-repo", type=Path, required=True)
    parser.add_argument("--workbench-revision", required=True)
    parser.add_argument("--source-manifest-ref", required=True)
    parser.add_argument("--source-manifest-sha256", required=True)
    parser.add_argument("--human-disposition-ref", required=True)
    parser.add_argument("--human-disposition-sha256", required=True)
    parser.add_argument("--accepted-anchor-ref", required=True)
    parser.add_argument("--accepted-anchor-sha256", required=True)
    parser.add_argument(
        "--no-download",
        action="store_true",
        help="Require all six exact PDFs to already exist in the transient cache.",
    )
    args = parser.parse_args()
    if not args.no_download:
        _download_missing(args.cache_dir)
    authority_sources = verify_workbench_authorities(
        args.workbench_repo,
        args.workbench_revision,
        source_manifest_ref=args.source_manifest_ref,
        source_manifest_sha256=args.source_manifest_sha256,
        human_disposition_ref=args.human_disposition_ref,
        human_disposition_sha256=args.human_disposition_sha256,
        accepted_anchor_ref=args.accepted_anchor_ref,
        accepted_anchor_sha256=args.accepted_anchor_sha256,
    )
    receipt = close_frozen_corpus(
        args.cache_dir, authority_sources=authority_sources
    )
    write_corpus_receipt(receipt, args.output)
    print(
        f"closed {receipt.document_count} hearings: "
        f"{receipt.total_pages} pages, {receipt.total_bytes} bytes -> {args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
