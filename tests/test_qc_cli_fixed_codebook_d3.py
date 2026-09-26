from __future__ import annotations

import sys

import qc_cli
from scripts import run_fixed_codebook_d3


def test_qc_cli_forwards_fixed_codebook_d3_options(monkeypatch) -> None:
    captured = {}

    def fake_main(argv):
        captured["argv"] = argv
        return 0

    monkeypatch.setattr(run_fixed_codebook_d3, "main", fake_main)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "qc_cli.py",
            "run-fixed-codebook-d3",
            "comparator",
            "--output-dir",
            "output",
            "--model",
            "provider/model",
            "--batch-size",
            "12",
            "--max-segments",
            "30",
            "--trace-id",
            "trace/one",
            "--max-budget",
            "0.5",
            "--prompt-profile",
            "annomi_other_reflection_boundary_v2",
            "--max-concurrency",
            "2",
            "--require-provider-parameters",
            "--checkpoint-file",
            "checkpoint.json",
            "--provider-only",
            "deepinfra/fp4",
        ],
    )

    result = qc_cli.main()

    assert result == 0
    assert captured["argv"] == [
        "comparator",
        "--output-dir",
        "output",
        "--model",
        "provider/model",
        "--batch-size",
        "12",
        "--max-segments",
        "30",
        "--trace-id",
        "trace/one",
        "--max-budget",
        "0.5",
        "--prompt-profile",
        "annomi_other_reflection_boundary_v2",
        "--max-concurrency",
        "2",
        "--checkpoint-file",
        "checkpoint.json",
        "--provider-only",
        "deepinfra/fp4",
        "--require-provider-parameters",
    ]
