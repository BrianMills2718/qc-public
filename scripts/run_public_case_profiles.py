#!/usr/bin/env python3
"""Generate strict evidence-grounded profiles for the public example."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from qc_clean.core.case_profiles import (
    CaseProfile,
    CaseProfilePackage,
    build_case_profile_prompt,
    case_profile_output_schema,
    validate_case_profile_package,
)
from qc_clean.core.llm.llm_handler import DEFAULT_EXECUTION_MODEL, LLMHandler
from qc_clean.core.public_demo import load_public_example


async def generate(args: argparse.Namespace) -> CaseProfilePackage:
    _, state = load_public_example(args.package_root)
    if state.last_run_analytic_goal is None:
        raise ValueError("Public case profiles require a frozen run analytic goal")
    checkpoint = args.package_root / ".case_profiles.checkpoint.json"
    completed: dict[str, CaseProfile] = {}
    if checkpoint.is_file():
        checkpoint_payload = json.loads(checkpoint.read_text(encoding="utf-8"))
        # One temporary pre-contract checkpoint used redundant assertion code IDs.
        # Application identity is canonical, so discard only that duplicate field.
        for profile in checkpoint_payload.get("profiles", []):
            for assertion in [
                *profile.get("positions", []), *profile.get("tensions", [])
            ]:
                assertion.pop("code_ids", None)
        partial = CaseProfilePackage.model_validate(checkpoint_payload)
        if partial.analytic_goal_sha256 != state.last_run_analytic_goal.goal_sha256:
            raise ValueError("Case-profile checkpoint analytic goal drifted")
        if partial.model_name != args.model:
            raise ValueError("Case-profile checkpoint model drifted")
        validate_case_profile_package(partial, state, require_complete=False)
        completed = {profile.document_id: profile for profile in partial.profiles}
    handler = LLMHandler(
        model_name=args.model,
        model_justification=(
            None
            if args.model == DEFAULT_EXECUTION_MODEL
            else "Explicit bounded case-profile generation requested for Plan #343"
        ),
        reasoning_effort=args.reasoning_effort,
        max_retries=1,
    )
    for document in state.corpus.documents:
        if document.id in completed:
            continue
        bounded_schema = case_profile_output_schema(state, document.id)
        bounded_profile = await handler.extract_structured(
            build_case_profile_prompt(state, document.id),
            bounded_schema,
            max_tokens=args.max_tokens,
            task="qualitative_coding.case_profiles",
            trace_id=args.trace_id,
            max_budget=args.max_budget,
            require_native_json_schema=True,
        )
        profile = CaseProfile.model_validate(bounded_profile.model_dump())
        partial = CaseProfilePackage(
            analytic_goal_sha256=state.last_run_analytic_goal.goal_sha256,
            model_name=args.model,
            profiles=[*completed.values(), profile],
        )
        validate_case_profile_package(partial, state, require_complete=False)
        completed[profile.document_id] = profile
        checkpoint.write_text(
            json.dumps(partial.model_dump(mode="json"), indent=2, sort_keys=True)
            + "\n",
            encoding="utf-8",
        )
    package = CaseProfilePackage(
        analytic_goal_sha256=state.last_run_analytic_goal.goal_sha256,
        model_name=args.model,
        profiles=[completed[document.id] for document in state.corpus.documents],
    )
    validate_case_profile_package(package, state)
    checkpoint.unlink()
    return package


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("package_root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--model", default=DEFAULT_EXECUTION_MODEL)
    parser.add_argument("--reasoning-effort", default="none")
    parser.add_argument("--max-budget", type=float, default=5.0)
    parser.add_argument("--max-tokens", type=int, default=3500)
    parser.add_argument(
        "--trace-id", default="qualitative_coding/plan343/open-science-case-profiles"
    )
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError(f"Refusing to overwrite case-profile artifact: {args.output}")
    package = asyncio.run(generate(args))
    payload = json.dumps(
        package.model_dump(mode="json"), indent=2, sort_keys=True
    ) + "\n"
    args.output.write_text(payload, encoding="utf-8")
    print(
        json.dumps(
            {
                "output": str(args.output),
                "profiles": len(package.profiles),
                "model": package.model_name,
                "trace_id": args.trace_id,
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
