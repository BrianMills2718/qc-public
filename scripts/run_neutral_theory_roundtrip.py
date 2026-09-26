#!/usr/bin/env python3
"""Run a frozen held-out round trip against the disposable neutral theory core."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Literal

from llm_client import acall_llm_structured
from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.core.prompting import format_untrusted_data_block
from qc_clean.core.theory_model_prototype import (
    Concept,
    SemanticContract,
    TheoryVersion,
    assert_semantic_contract,
)


DEFAULT_ENCODERS = ("codex/gpt-5.6-terra", "codex/gpt-5.6-luna")
DEFAULT_REVIEWERS = ("codex/gpt-5.6-luna", "codex/gpt-5.6-terra")
DEFAULT_TRACE = "qualitative_coding/neutral-theory-roundtrip-v1"
PROTOCOL_VERSION = "neutral-theory-roundtrip-v1"

CORE_SEMANTIC_PROFILE = {
    "namespace": "core",
    "predicates": {
        "constitutes": ["constituent", "constituted"],
        "defines": ["definiens", "defined"],
        "causes": ["cause", "effect"],
        "influences": ["source", "target"],
        "contributes_to": ["contributor", "outcome"],
        "enables": ["enabler", "enabled"],
        "characterizes": ["subject", "property"],
        "interacts_with": ["participant", "participant"],
        "precedes": ["earlier", "later"],
        "feeds_back_to": ["later_process", "earlier_process"],
        "promotes": ["influence", "process"],
        "inhibits": ["influence", "process"],
    },
    "relation_families": [
        "constitutive",
        "definitional",
        "causal",
        "directional",
        "functional",
        "descriptive",
        "temporal",
        "feedback",
    ],
    "collection_kinds": [
        "descriptive_bundle",
        "sequence",
        "cycle",
        "inclusive_alternative",
        "conjunction",
        "taxonomy",
    ],
    "collection_forces": [
        "descriptive_only",
        "ordered_only",
        "inclusive_one_or_more",
        "jointly_required",
        "type_structure",
    ],
    "temporal_forms": ["atemporal", "ordered", "transition", "cycle", "feedback"],
    "modalities": ["possible", "typical", "necessary", "sufficient", "obligatory", "prohibited"],
}


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SemanticQuestion(StrictModel):
    id: str = Field(pattern=r"^q[0-9]+$")
    prompt: str = Field(min_length=1, max_length=500)
    options: list[str] = Field(min_length=2, max_length=6)
    expected_intact: str
    expected_control: str

    @model_validator(mode="after")
    def validate_answers(self) -> "SemanticQuestion":
        if len(self.options) != len(set(self.options)):
            raise ValueError(f"Question {self.id} has duplicate options")
        if self.expected_intact not in self.options:
            raise ValueError(f"Question {self.id} intact answer is not an option")
        if self.expected_control not in self.options:
            raise ValueError(f"Question {self.id} control answer is not an option")
        if self.expected_intact == self.expected_control:
            raise ValueError(f"Question {self.id} does not discriminate the control")
        return self


class HeldoutCase(StrictModel):
    schema_version: Literal[1] = 1
    case_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]+$")
    source_title: str = Field(min_length=1)
    source_url: str = Field(pattern=r"^https?://")
    authoritative_excerpt: str = Field(min_length=100)
    inclusion_rationale: str = Field(min_length=1)
    concept_inventory: list[Concept] = Field(min_length=2)
    expected_contract: SemanticContract
    control_representation: TheoryVersion
    questions: list[SemanticQuestion] = Field(min_length=2, max_length=8)

    @model_validator(mode="after")
    def validate_question_ids(self) -> "HeldoutCase":
        ids = [question.id for question in self.questions]
        if len(ids) != len(set(ids)):
            raise ValueError("Held-out questions must have unique IDs")
        concept_ids = [concept.id for concept in self.concept_inventory]
        if len(concept_ids) != len(set(concept_ids)):
            raise ValueError("Held-out concept inventory must have unique IDs")
        return self


class ReconstructionAnswer(StrictModel):
    packet_id: Literal["packet-1", "packet-2"]
    question_id: str = Field(pattern=r"^q[0-9]+$")
    selected_option: str = Field(min_length=1)
    rationale: str = Field(min_length=1, max_length=500)


class ReconstructionBatch(StrictModel):
    answers: list[ReconstructionAnswer] = Field(min_length=4, max_length=16)


def _json(value: Any) -> str:
    return json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git(repo_root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo_root, check=True, capture_output=True, text=True
    ).stdout.strip()


def _write(path: Path, content: str, *, overwrite: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not overwrite:
        raise FileExistsError(f"Refusing to overwrite {path}")
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)


def _receipt(receipt: Any) -> dict[str, Any]:
    return {
        "model": receipt.model,
        "requested_model": receipt.requested_model,
        "resolved_model": receipt.resolved_model,
        "execution_model": receipt.execution_model,
        "logical_call_id": receipt.logical_call_id,
        "usage": receipt.usage,
        "cost": receipt.cost,
        "billing_mode": receipt.billing_mode,
        "marginal_cost": receipt.marginal_cost,
        "cost_source": receipt.cost_source,
        "cache_hit": receipt.cache_hit,
        "finish_reason": receipt.finish_reason,
    }


def load_case(path: Path) -> HeldoutCase:
    return HeldoutCase.model_validate_json(path.read_text(encoding="utf-8"))


def semantic_failures(version: TheoryVersion, contract: SemanticContract) -> list[str]:
    try:
        assert_semantic_contract(version, contract)
    except ValueError as exc:
        return [str(exc)]
    return []


def build_encoder_prompt(case: HeldoutCase, guide: str, *, label: str) -> str:
    task = {
        "case_id": case.case_id,
        "source_title": case.source_title,
        "source_url": case.source_url,
        "authoritative_excerpt": case.authoritative_excerpt,
        "concept_inventory": [item.model_dump(mode="json") for item in case.concept_inventory],
    }
    return f"""You are independent theory encoder {label}. Encode only the supplied authoritative source into one TheoryVersion using the neutral five-component carrier.

Apply the encoding guide literally. Preserve material meaning, not wording. Do not infer facts or causal force absent from the source. Reuse the supplied concept IDs exactly whenever those concepts appear. Do not rename, merge, or split supplied concepts. You may add a new concept only when a separate meaning-bearing concept is explicit in the source and absent from the inventory. Namespace every semantic term; deterministic code will build the vocabulary inventory. Refuse through an invalid output rather than hiding material meaning in labels.

Use the supplied canonical semantic profile in the exact `core` namespace whenever it fits. Do not substitute another namespace or synonyms for its predicates, relation families, collection kinds, forces, temporal forms, modalities, or predicate roles. Domain concept terms and genuinely missing semantic terms may use a separate declared vocabulary.

{format_untrusted_data_block('Neutral encoding guide', guide)}

{format_untrusted_data_block('Canonical semantic profile', _json(CORE_SEMANTIC_PROFILE))}

{format_untrusted_data_block('Held-out authoritative source', _json(task))}

Before submitting, perform one structural self-check: every proposition component must belong to the same weakly connected graph as its declared root. Connect a material component through an appropriate relation, collection, qualifier, or expression; otherwise move it to the proposition where it belongs or remove it if it is truly unused. Do not use a label to hide missing structure.
"""


def _question_payload(case: HeldoutCase) -> list[dict[str, Any]]:
    return [
        {"id": item.id, "prompt": item.prompt, "options": item.options}
        for item in case.questions
    ]


def build_reviewer_prompt(
    case: HeldoutCase,
    intact: TheoryVersion,
    *,
    label: str,
    intact_first: bool,
) -> str:
    packets = [intact, case.control_representation]
    if not intact_first:
        packets.reverse()
    payload = {
        "questions": _question_payload(case),
        "packets": [
            {"packet_id": f"packet-{index}", "representation": packet.model_dump(mode="json")}
            for index, packet in enumerate(packets, start=1)
        ],
    }
    return f"""You are blind theory-meaning reviewer {label}. Read each structured theory literally and answer every question for both packets. You do not have the source prose, condition labels, or answer key.

Do not repair an encoding from domain knowledge. Select exactly one supplied option per question. Return answers ordered by packet, then by question.

{format_untrusted_data_block('Blind reconstruction packets', _json(payload))}
"""


def score_reconstruction(
    case: HeldoutCase,
    review: ReconstructionBatch,
    *,
    intact_first: bool,
) -> list[str]:
    expected_order = [
        (f"packet-{packet_index}", question.id)
        for packet_index in (1, 2)
        for question in case.questions
    ]
    actual_order = [(answer.packet_id, answer.question_id) for answer in review.answers]
    if actual_order != expected_order:
        return ["answer packet/question order changed"]
    failures: list[str] = []
    for answer in review.answers:
        question = next(item for item in case.questions if item.id == answer.question_id)
        packet_is_intact = (answer.packet_id == "packet-1") == intact_first
        expected = question.expected_intact if packet_is_intact else question.expected_control
        if answer.selected_option != expected:
            failures.append(f"{answer.packet_id}:{answer.question_id}")
    return failures


def protocol(
    repo_root: Path,
    guide_path: Path,
    case_path: Path,
    *,
    encoder_models: tuple[str, str],
    reviewer_models: tuple[str, str],
    reasoning_effort: str,
    trace_prefix: str,
    max_budget: float,
) -> dict[str, Any]:
    runner_path = Path(__file__).resolve().relative_to(repo_root)
    carrier_path = Path("qc_clean/core/theory_model_prototype.py")
    relative_guide = guide_path.resolve().relative_to(repo_root)
    relative_case = case_path.resolve().relative_to(repo_root)
    return {
        "schema_version": 1,
        "protocol_version": PROTOCOL_VERSION,
        "prepared_from_revision": _git(repo_root, "rev-parse", "HEAD"),
        "runner_revision": _git(repo_root, "log", "-1", "--format=%H", "--", str(runner_path)),
        "carrier_revision": _git(
            repo_root, "log", "-1", "--format=%H", "--", str(carrier_path)
        ),
        "guide_revision": _git(repo_root, "log", "-1", "--format=%H", "--", str(relative_guide)),
        "case_revision": _git(repo_root, "log", "-1", "--format=%H", "--", str(relative_case)),
        "guide_sha256": _sha256(guide_path),
        "carrier_sha256": _sha256(repo_root / carrier_path),
        "case_sha256": _sha256(case_path),
        "encoder_models": list(encoder_models),
        "reviewer_models": list(reviewer_models),
        "reasoning_effort": reasoning_effort,
        "trace_prefix": trace_prefix,
        "maximum_calls": 4,
        "max_budget_per_call": max_budget,
        "primary_rule": "both encoders satisfy the frozen semantic contract and both crossed reviewers answer every intact/control question exactly",
        "decisions": ["consider_adoption", "revise_candidate", "invalid_run"],
        "invalid_run_rules": [
            "provider or schema failure",
            "guide, case, or protocol hash drift",
            "missing trace, packet, or answer",
            "case committed before or in the same checkpoint as runner or guide",
        ],
        "non_claims": [
            "arbitrary-theory generality",
            "researcher comprehension benefit",
            "methodological validity",
            "SEM readiness or validation",
            "automatic extraction accuracy beyond the frozen case",
        ],
    }


async def _call(
    model: str,
    prompt: str,
    response_model: type[BaseModel],
    *,
    reasoning_effort: str,
    trace_id: str,
    task: str,
    max_budget: float,
) -> tuple[BaseModel, dict[str, Any]]:
    messages = [
        {
            "role": "system",
            "content": "You are a precise, skeptical qualitative methodologist.",
        },
        {"role": "user", "content": prompt},
    ]
    kwargs = {
        "response_model": response_model,
        "model_justification": "Independent semantic encoding/reconstruction requires language judgment; deterministic code owns structure, blinding, controls, scoring, and decisions.",
        "reasoning_effort": reasoning_effort,
        "task": task,
        "trace_id": trace_id,
        "max_budget": max_budget,
        "num_retries": 1,
        "timeout": 900,
        "max_tokens": 8000,
    }
    if model == "codex" or model.startswith("codex/"):
        with TemporaryDirectory(prefix="qc_neutral_theory_") as workdir:
            parsed, receipt = await acall_llm_structured(
                model,
                messages,
                model_reasoning_effort=reasoning_effort,
                codex_transport="cli",
                working_directory=workdir,
                sandbox_mode="read-only",
                approval_policy="never",
                network_access_enabled=False,
                web_search_enabled=False,
                skip_git_repo_check=True,
                **kwargs,
            )
    else:
        parsed, receipt = await acall_llm_structured(model, messages, **kwargs)
    return parsed, _receipt(receipt)


async def run(
    repo_root: Path,
    artifact_dir: Path,
    guide_path: Path,
    case_path: Path,
) -> dict[str, Any]:
    protocol_path = artifact_dir / "protocol.json"
    frozen = json.loads(protocol_path.read_text(encoding="utf-8"))
    carrier_path = repo_root / "qc_clean/core/theory_model_prototype.py"
    if (
        _sha256(guide_path) != frozen["guide_sha256"]
        or _sha256(carrier_path) != frozen["carrier_sha256"]
        or _sha256(case_path) != frozen["case_sha256"]
    ):
        raise ValueError("Guide, carrier, or case changed after protocol freeze")
    case = load_case(case_path)
    guide = guide_path.read_text(encoding="utf-8")
    encoder_prompts = [build_encoder_prompt(case, guide, label=label) for label in ("A", "B")]
    encoder_outcomes = await asyncio.gather(
        *[
            _call(
                model,
                prompt,
                TheoryVersion,
                reasoning_effort=frozen["reasoning_effort"],
                trace_id=f"{frozen['trace_prefix']}/encoder-{label.lower()}",
                task="neutral_theory_encoding",
                max_budget=frozen["max_budget_per_call"],
            )
            for model, prompt, label in zip(
                frozen["encoder_models"], encoder_prompts, ("A", "B"), strict=True
            )
        ],
        return_exceptions=True,
    )
    if any(isinstance(outcome, Exception) for outcome in encoder_outcomes):
        result = {
            "schema_version": 1,
            "protocol_sha256": _sha256(protocol_path),
            "executed_revision": _git(repo_root, "rev-parse", "HEAD"),
            "encoder_runs": [
                {
                    "label": label,
                    "failures": [
                        f"call_error:{type(outcome).__name__}: {outcome}"
                    ],
                    "output": None,
                    "receipt": None,
                }
                if isinstance(outcome, Exception)
                else {
                    "label": label,
                    "failures": semantic_failures(outcome[0], case.expected_contract),
                    "output": outcome[0].model_dump(mode="json"),
                    "receipt": outcome[1],
                }
                for label, outcome in zip(
                    ("A", "B"), encoder_outcomes, strict=True
                )
            ],
            "reviewer_runs": [],
            "passed": False,
            "decision": "invalid_run",
            "stopped_before_reviewers": True,
        }
        _write(artifact_dir / "run_summary.json", _json(result) + "\n")
        return result
    encoder_results = [
        outcome for outcome in encoder_outcomes if not isinstance(outcome, Exception)
    ]
    encoder_failures: list[list[str]] = []
    for parsed, _receipt_data in encoder_results:
        encoder_failures.append(semantic_failures(parsed, case.expected_contract))
    result: dict[str, Any] = {
        "schema_version": 1,
        "protocol_sha256": _sha256(protocol_path),
        "executed_revision": _git(repo_root, "rev-parse", "HEAD"),
        "encoder_runs": [
            {
                "label": label,
                "failures": failures,
                "output": parsed.model_dump(mode="json"),
                "receipt": receipt_data,
            }
            for label, failures, (parsed, receipt_data) in zip(
                ("A", "B"), encoder_failures, encoder_results, strict=True
            )
        ],
        "reviewer_runs": [],
    }
    if any(encoder_failures):
        result.update(passed=False, decision="revise_candidate", stopped_before_reviewers=True)
        _write(artifact_dir / "run_summary.json", _json(result) + "\n")
        return result

    reviewer_inputs = [encoder_results[1][0], encoder_results[0][0]]
    reviewer_prompts = [
        build_reviewer_prompt(case, intact, label=label, intact_first=intact_first)
        for intact, label, intact_first in zip(
            reviewer_inputs, ("A", "B"), (True, False), strict=True
        )
    ]
    reviewer_results = await asyncio.gather(
        *[
            _call(
                model,
                prompt,
                ReconstructionBatch,
                reasoning_effort=frozen["reasoning_effort"],
                trace_id=f"{frozen['trace_prefix']}/reviewer-{label.lower()}",
                task="neutral_theory_reconstruction",
                max_budget=frozen["max_budget_per_call"],
            )
            for model, prompt, label in zip(
                frozen["reviewer_models"], reviewer_prompts, ("A", "B"), strict=True
            )
        ]
    )
    reviewer_failures = [
        score_reconstruction(case, parsed, intact_first=intact_first)
        for (parsed, _receipt_data), intact_first in zip(
            reviewer_results, (True, False), strict=True
        )
    ]
    result["reviewer_runs"] = [
        {
            "label": label,
            "failures": failures,
            "output": parsed.model_dump(mode="json"),
            "receipt": receipt_data,
        }
        for label, failures, (parsed, receipt_data) in zip(
            ("A", "B"), reviewer_failures, reviewer_results, strict=True
        )
    ]
    passed = not any(reviewer_failures)
    result.update(
        passed=passed,
        decision="consider_adoption" if passed else "revise_candidate",
        stopped_before_reviewers=False,
    )
    _write(artifact_dir / "run_summary.json", _json(result) + "\n")
    return result


def verify(artifact_dir: Path, case_path: Path, guide_path: Path) -> dict[str, Any]:
    frozen = json.loads((artifact_dir / "protocol.json").read_text(encoding="utf-8"))
    result = json.loads((artifact_dir / "run_summary.json").read_text(encoding="utf-8"))
    if _sha256(case_path) != frozen["case_sha256"]:
        raise ValueError("Case changed after protocol freeze")
    if _sha256(guide_path) != frozen["guide_sha256"]:
        raise ValueError("Guide changed after protocol freeze")
    repo_root = Path(__file__).resolve().parents[1]
    carrier_path = repo_root / "qc_clean/core/theory_model_prototype.py"
    if _sha256(carrier_path) != frozen["carrier_sha256"]:
        raise ValueError("Carrier changed after protocol freeze")
    if result["protocol_sha256"] != _sha256(artifact_dir / "protocol.json"):
        raise ValueError("Result is not bound to this protocol")
    if result["decision"] == "invalid_run":
        if result["reviewer_runs"] or not any(
            run_data["failures"] for run_data in result["encoder_runs"]
        ):
            raise ValueError("Invalid run must contain an encoder failure and no reviewers")
        return {
            "passed": False,
            "decision": "invalid_run",
            "protocol_version": frozen["protocol_version"],
        }
    case = load_case(case_path)
    encoder_failures: list[list[str]] = []
    for run_data in result["encoder_runs"]:
        version = TheoryVersion.model_validate(run_data["output"])
        try:
            assert_semantic_contract(version, case.expected_contract)
            failures: list[str] = []
        except ValueError as exc:
            failures = [str(exc)]
        if failures != run_data["failures"]:
            raise ValueError("Encoder score does not reproduce")
        encoder_failures.append(failures)
    if any(encoder_failures):
        passed = False
        if result["reviewer_runs"]:
            raise ValueError("Failed encoder gate must stop reviewers")
    else:
        reviewer_failures: list[list[str]] = []
        for run_data, intact_first in zip(
            result["reviewer_runs"], (True, False), strict=True
        ):
            review = ReconstructionBatch.model_validate(run_data["output"])
            failures = score_reconstruction(case, review, intact_first=intact_first)
            if failures != run_data["failures"]:
                raise ValueError("Reviewer score does not reproduce")
            reviewer_failures.append(failures)
        passed = not any(reviewer_failures)
    decision = "consider_adoption" if passed else "revise_candidate"
    if result["passed"] != passed or result["decision"] != decision:
        raise ValueError("Saved decision does not reproduce")
    return {"passed": passed, "decision": decision, "protocol_version": frozen["protocol_version"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "run", "verify"))
    parser.add_argument("--artifact-dir", type=Path, required=True)
    parser.add_argument("--case", type=Path, required=True)
    parser.add_argument("--guide", type=Path, default=Path("docs/THEORY_ENCODING_GUIDE.md"))
    parser.add_argument("--reasoning-effort", default="medium")
    parser.add_argument(
        "--encoder-models", nargs=2, default=DEFAULT_ENCODERS, metavar=("A", "B")
    )
    parser.add_argument(
        "--reviewer-models", nargs=2, default=DEFAULT_REVIEWERS, metavar=("A", "B")
    )
    parser.add_argument("--trace-prefix", default=DEFAULT_TRACE)
    parser.add_argument("--max-budget-per-call", type=float, default=0.5)
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    artifact_dir = args.artifact_dir.resolve()
    case_path = args.case.resolve()
    guide_path = args.guide.resolve()
    if args.action == "verify":
        print(_json(verify(artifact_dir, case_path, guide_path)))
        return
    if args.action == "prepare":
        frozen = protocol(
            repo_root,
            guide_path,
            case_path,
            encoder_models=tuple(args.encoder_models),
            reviewer_models=tuple(args.reviewer_models),
            reasoning_effort=args.reasoning_effort,
            trace_prefix=args.trace_prefix,
            max_budget=args.max_budget_per_call,
        )
        _write(artifact_dir / "protocol.json", _json(frozen) + "\n")
        print(_json(frozen))
        return
    result = asyncio.run(run(repo_root, artifact_dir, guide_path, case_path))
    print(_json({"passed": result["passed"], "decision": result["decision"]}))


if __name__ == "__main__":
    main()
