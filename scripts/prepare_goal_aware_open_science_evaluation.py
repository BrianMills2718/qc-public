#!/usr/bin/env python3
"""Prepare the frozen 25-interview Plan #339 evaluation without model calls."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.goal_aware_evaluation import (
    BlindControlPlan,
    EvaluationRubric,
    GoalAwareEvaluationProtocol,
    ModelExecutionContract,
    RubricDimension,
    StudyObjectiveSource,
    canonical_sha256,
    validate_source_only_preflight,
)
from qc_clean.core.open_science_interview_comparator import (
    ARTICLE_DOI,
    CSV_FILENAME,
    CSV_MD5,
    TRANSCRIPT_IDS,
    TRANSCRIPT_MD5S,
    ZENODO_VERSION_DOI,
    build_open_science_interview_comparator,
    write_open_science_interview_comparator_bundle,
)
from qc_clean.core.partitioned_qca_discovery import partition_documents_by_chars
from qc_clean.core.thematic_coverage import DEFAULT_THEMATIC_COVERAGE_BATCH_SIZE
from qc_clean.schemas.domain import AnalyticGoal, ProjectState


RECORD_URL = "https://zenodo.org/api/records/17630137"
ARTICLE_URL = "https://journals.publishing.umich.edu/jep/article/7974/galley/6344/download/"
ARTICLE_SHA256 = "6e0bd849e806a7758d48ae4d9952edd8407223c221f6aa09c13725433847b9ef"
OBJECTIVE_AND_RQS_EXCERPT = (
    "The present study is an initial attempt at addressing this need. Its aims are "
    "two-fold. It seeks to gain insights first into linguists’ diverse understanding "
    "of what constitutes Open Science/Research/Scholarship (see section 2.1 on "
    "terminology) and second into the specificities of linguistics that (can) affect "
    "its applicability to (subdisciplines of) linguistics. The present study does not "
    "formulate any hypotheses. Instead, it addresses the following broad sets of "
    "research questions: RQ1. What do linguists understand and encompass under the "
    "terms Open Science, Open Research, Open Scholarship, and Open Education? RQ2. "
    "To what extent are linguists aware of OS practices? How did they reach this "
    "awareness? Where do linguists obtain knowledge about OS practices? RQ3. What "
    "specificities of their (sub)discipline(s) do linguists feel need to be considered "
    "when applying and promoting OS practices in linguistics?"
)
PROTOCOL_ID = "plan339-open-science-goal-aware-v8"
SAMPLE_SEED = "plan339-open-science-packet-sampling-v1"
DISCOVERY_MAX_CHARS = 50_000


def analytic_goal() -> AnalyticGoal:
    return AnalyticGoal(
        analytic_profile="qualitative_content_analysis",
        category_development="hybrid",
        research_questions=[
            (
                "How do linguists define and delimit Open Science, Open Research, "
                "Open Scholarship, and Open Education?"
            ),
            (
                "How aware are linguists of Open Science practices, how did that "
                "awareness develop, and where do they obtain information?"
            ),
            (
                "What subdisciplinary features do linguists say must be considered "
                "when applying and promoting Open Science practices?"
            ),
        ],
        intended_use="descriptive_mapping",
        requested_outputs=[
            "codebook",
            "themes",
            "claims",
            "negative_cases",
            "case_comparison",
            "sourced_writeup",
        ],
        interpretive_focus=(
            "Preserve variation by awareness and subdiscipline; distinguish practices, "
            "values, barriers, applicability conditions, and information pathways."
        ),
        non_claims=[
            "The English interview sample is not population-representative.",
            "The analysis does not establish causal effects of Open Science practices.",
            "The analysis does not include or make claims about the article's survey responses.",
        ],
    )


def prepare(output: Path) -> dict[str, object]:
    if output.exists():
        raise FileExistsError(f"Evaluation directory already exists: {output}")
    output.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix="qc-plan339-open-science-") as temporary:
        staging = Path(temporary)
        live_metadata = staging / "zenodo-live.json"
        canonical_metadata = staging / "zenodo.json"
        source_dir = staging / "source"
        source_dir.mkdir()

        _download(RECORD_URL, live_metadata)
        metadata = _read_json(live_metadata)
        if metadata.get("doi") != ZENODO_VERSION_DOI:
            raise ValueError("Zenodo version DOI drift")
        files = {item["key"]: item for item in metadata["files"]}
        selected = [f"{value}.txt" for value in TRANSCRIPT_IDS] + [CSV_FILENAME]
        canonical_files = []
        for filename in selected:
            record = files.get(filename)
            if record is None:
                raise ValueError(f"Zenodo record is missing {filename}")
            expected_md5 = CSV_MD5 if filename == CSV_FILENAME else TRANSCRIPT_MD5S[filename]
            if record.get("checksum") != f"md5:{expected_md5}":
                raise ValueError(f"Zenodo checksum metadata drift for {filename}")
            canonical_files.append(
                {"key": filename, "checksum": record["checksum"], "size": record["size"]}
            )
            target = source_dir / filename
            _download(record["links"]["self"], target)
            _require_hash(target, "md5", expected_md5)

        _write_json(
            canonical_metadata,
            {"doi": ZENODO_VERSION_DOI, "files": canonical_files},
        )
        metadata_sha = _sha256_file(canonical_metadata)
        bundle = build_open_science_interview_comparator(
            source_dir,
            canonical_metadata,
            expected_metadata_sha256=metadata_sha,
        )
        bundle_dir = output / "sealed_comparator"
        write_open_science_interview_comparator_bundle(bundle, bundle_dir)

        article_path = output / "article.pdf"
        _download(ARTICLE_URL, article_path)
        _require_hash(article_path, "sha256", ARTICLE_SHA256)

    source_state = ProjectState.model_validate(bundle.project_state)
    goal = analytic_goal()
    source_state.config.analytic_goal = goal
    source_state.config.model_name = "openrouter/openai/gpt-5.6-terra"
    source_state.config.model_justification = (
        "Plan #339 uses the certified OpenRouter Terra structured-output route for "
        "the frozen goal-aware system condition."
    )
    source_state.config.extra.update(
        {
            "plan339_protocol_id": PROTOCOL_ID,
            "human_analysis_present_in_state": False,
            "pipeline_has_run": False,
        }
    )
    configured_state_sha = canonical_sha256(source_state)
    validate_source_only_preflight(
        source_state, analytic_goal_sha256=goal.canonical_sha256()
    )
    configured_state_path = output / "source_state_goal_configured.json"
    _write_json(configured_state_path, source_state.model_dump(mode="json"))

    source_manifest = bundle.source_manifest
    protocol = GoalAwareEvaluationProtocol(
        protocol_id=PROTOCOL_ID,
        comparison_target="coding_representation_with_common_renderer",
        objective_source=StudyObjectiveSource(
            article_doi=ARTICLE_DOI,
            article_sha256=ARTICLE_SHA256,
            page=3,
            exact_excerpt=OBJECTIVE_AND_RQS_EXCERPT,
            excerpt_sha256=_sha256_text(OBJECTIVE_AND_RQS_EXCERPT),
        ),
        analytic_goal=goal,
        analytic_goal_sha256=goal.canonical_sha256(),
        source_project_state_sha256=configured_state_sha,
        corpus_sha256=source_manifest["outputs"]["corpus_sha256"],
        transcript_ids=list(TRANSCRIPT_IDS),
        selection_rule=source_manifest["selection"]["rule"],
        human_package_sha256=source_manifest["outputs"]["human_analysis_sha256"],
        system_discovery_max_source_chars=DISCOVERY_MAX_CHARS,
        system_application_batch_size=DEFAULT_THEMATIC_COVERAGE_BATCH_SIZE,
        system_run=_model_contract(
            model="openrouter/openai/gpt-5.6-terra",
            family="openai-gpt",
            provider="openrouter",
            justification=(
                "Protocol v4's default DeepSeek route returned invalid JSON, Luna lacks "
                "a native-schema route, and OpenRouter Terra passed the v7 strict canary."
            ),
            reasoning="low",
            trace="qualitative_coding/plan339/system-v8",
            budget=8,
        ),
        common_renderer=_model_contract(
            model="openrouter/openai/gpt-5.6-terra",
            family="openai-gpt",
            provider="openrouter",
            justification=(
                "The common renderer must use its certified frozen route, separate "
                "from the different-family blind judge."
            ),
            reasoning="low",
            trace="qualitative_coding/plan339/common-renderer-v8",
            budget=2,
        ),
        blind_judge=_model_contract(
            model="openrouter/deepseek/deepseek-v4-flash",
            family="deepseek",
            provider="openrouter",
            justification=(
                "A different model family is required for the frozen blind-judge "
                "condition."
            ),
            reasoning="none",
            trace="qualitative_coding/plan339/blind-judge-v8",
            budget=3,
        ),
        rubric=EvaluationRubric(
            rubric_id="goal-aware-qualitative-quality-v1",
            dimensions=list(RubricDimension),
        ),
        controls=BlindControlPlan(),
        population_limitation=(
            "The comparator covers released English interviews A02-A26 only; the "
            "article's survey and German interview A01 are outside this comparison."
        ),
        non_claims=[
            "The author coding is a comparator, not semantic gold.",
            "A favorable blind-judge result is not expert validation or empirical superiority.",
            "Public release means model-training contamination cannot be ruled out.",
        ],
    )
    protocol_path = output / "protocol.json"
    _write_json(protocol_path, protocol.model_dump(mode="json"))
    discovery_groups = partition_documents_by_chars(
        source_state.corpus.documents, max_chars=DISCOVERY_MAX_CHARS
    )
    application_batches = (
        len(source_state.segments) + DEFAULT_THEMATIC_COVERAGE_BATCH_SIZE - 1
    ) // DEFAULT_THEMATIC_COVERAGE_BATCH_SIZE
    preflight = {
        "schema_version": 1,
        "protocol_sha256": canonical_sha256(protocol),
        "configured_source_state_sha256": configured_state_sha,
        "document_count": len(source_state.corpus.documents),
        "segment_count": len(source_state.segments),
        "human_analysis_present_in_state": False,
        "sample_seed": SAMPLE_SEED,
        "call_topology": {
            "system_partitioned_discovery_groups": len(discovery_groups),
            "system_semantic_consolidation": 1,
            "maximum_explicit_structural_repairs": len(discovery_groups) + 1,
            "system_exhaustive_application_batches": application_batches,
            "system_downstream_semantic_calls": "data-dependent",
            "common_renderer": 2,
            "blind_judge_orientations": 2,
            "judge_controls": 3,
        },
        "maximum_trace_budgets_usd": {
            "system_pipeline": 8,
            "common_renderer_total": 2,
            "blind_judge_and_controls_total": 3,
        },
        "cost_statement": "Maximum caps are not estimates; read actual cost from observability.",
    }
    _write_json(output / "preflight.json", preflight)
    return preflight


def _model_contract(
    *,
    model: str,
    family: str,
    provider: str,
    justification: str,
    reasoning: str,
    trace: str,
    budget: float,
) -> ModelExecutionContract:
    return ModelExecutionContract(
        model_request=model,
        model_family=family,
        provider=provider,
        model_justification=justification,
        reasoning_effort=reasoning,
        prompt_revision="plan339-v1",
        trace_id=trace,
        max_budget_usd=budget,
        max_retries=0,
        timeout_seconds=180,
        max_output_tokens=16_000 if "/system-" in trace else 6_000,
        max_structural_repairs=1,
    )


def _download(url: str, destination: Path) -> None:
    request = urllib.request.Request(
        url, headers={"User-Agent": "qualitative-coding-plan339/1"}
    )
    with urllib.request.urlopen(request, timeout=90) as response:
        with destination.open("wb") as handle:
            shutil.copyfileobj(response, handle)


def _read_json(path: Path) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return payload


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _require_hash(path: Path, algorithm: str, expected: str) -> None:
    actual = hashlib.new(algorithm, path.read_bytes()).hexdigest()
    if actual != expected:
        raise ValueError(f"{path.name} {algorithm} drift: expected {expected}, got {actual}")


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("test_output/plan339/open_science_goal_aware_v8"),
    )
    args = parser.parse_args()
    result = prepare(args.output.resolve())
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
