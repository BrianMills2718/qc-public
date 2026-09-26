#!/usr/bin/env python3
"""Create a Plan #339 judge-instrument repair protocol revision."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any


SOURCE_DEFAULT = Path("test_output/plan339/open_science_goal_aware_v10")


def _canonical_sha256(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()
    ).hexdigest()


def revise(
    source: Path,
    target: Path,
    *,
    protocol_id: str,
    judge_model: str,
    judge_family: str,
    judge_reasoning: str,
    judge_trace_id: str,
    prompt_revision: str,
) -> dict[str, Any]:
    if target.exists():
        raise FileExistsError(
            f"Refusing to overwrite protocol revision target: {target}"
        )
    protocol = json.loads((source / "protocol.json").read_text(encoding="utf-8"))
    if (
        protocol.get("protocol_id")
        != "plan339-open-science-goal-aware-v10-renderer-gemini"
    ):
        raise ValueError("Source must be the v10 Gemini-rendered Plan #339 protocol")
    parent_sha = _canonical_sha256(protocol)
    shutil.copytree(source, target)
    protocol["protocol_id"] = protocol_id
    protocol["blind_judge"] = {
        **protocol["blind_judge"],
        "model_request": judge_model,
        "model_family": judge_family,
        "provider": "openrouter",
        "model_justification": (
            "Plan #339 evaluation-instrument repair: genuinely blind paired controls, "
            "two balanced candidate orders, and two repeats per order."
        ),
        "reasoning_effort": judge_reasoning,
        "trace_id": judge_trace_id,
        "prompt_revision": prompt_revision,
    }
    protocol["judge_replicates"] = 2
    protocol["controls"]["insufficient_context"] = False
    protocol["judge_independence_mode"] = (
        "different_from_renderer_only"
        if judge_family == protocol["system_run"]["model_family"]
        else (
            "different_from_system_only"
            if judge_family == protocol["common_renderer"]["model_family"]
            else "different_from_system_and_renderer"
        )
    )
    (target / "protocol.json").write_text(
        json.dumps(protocol, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    revision = {
        "schema_version": 2,
        "parent_protocol_sha256": parent_sha,
        "protocol_sha256": _canonical_sha256(protocol),
        "authorized_change": "evaluation_instrument_repair",
        "preserved": [
            "source_state",
            "human_package",
            "system_state",
            "analytic_goal",
            "rubric",
            "common_renderer",
            "anonymous_packets",
            "common_renderings",
        ],
        "replaced": {
            "judge_model_request": judge_model,
            "judge_model_family": judge_family,
            "judge_reasoning_effort": judge_reasoning,
            "judge_trace_id": judge_trace_id,
            "judge_prompt_revision": prompt_revision,
            "judge_replicates": 2,
            "control_design": "blind_two_order_controls_without_expected_outcome_text",
        },
    }
    (target / "protocol_revision.json").write_text(
        json.dumps(revision, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return revision


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=SOURCE_DEFAULT)
    parser.add_argument("--target", type=Path, required=True)
    parser.add_argument("--protocol-id", required=True)
    parser.add_argument("--judge-model", required=True)
    parser.add_argument("--judge-family", required=True)
    parser.add_argument("--judge-reasoning", default="medium")
    parser.add_argument("--judge-trace-id", required=True)
    parser.add_argument("--prompt-revision", required=True)
    args = parser.parse_args()
    print(
        json.dumps(
            revise(
                args.source.resolve(),
                args.target.resolve(),
                protocol_id=args.protocol_id,
                judge_model=args.judge_model,
                judge_family=args.judge_family,
                judge_reasoning=args.judge_reasoning,
                judge_trace_id=args.judge_trace_id,
                prompt_revision=args.prompt_revision,
            ),
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
