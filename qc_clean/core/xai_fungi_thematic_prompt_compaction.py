"""Zero-call measurement of compact prompts over frozen Plan #289 inputs."""

from __future__ import annotations

import hashlib
import json
import math
import shutil
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

import tiktoken

from qc_clean.core.thematic_coverage import (
    _codebook_sha256,
    build_thematic_coverage_prompt,
)
from qc_clean.core.thematic_prompt_compaction import (
    CODEBOOK_COLUMNS,
    CONTEXT_COLUMNS,
    PRIMARY_COLUMNS,
    _compact_prompt_fragments,
    build_compact_thematic_coverage_prompt,
    decode_compact_thematic_coverage_prompt,
)
from qc_clean.core.xai_fungi_application_route_comparison import (
    EXPECTED_CODEBOOK_SHA256,
    EXPECTED_SYSTEM_ANALYSIS_SHA256,
)
from qc_clean.core.xai_fungi_transfer_execution import (
    SystemAnalysisPackage,
    load_xai_fungi_execution_inputs,
)
from qc_clean.core.xai_fungi_token_cost_attribution import (
    _application_prompt_fragments,
    _boundary_token_counts,
)
from qc_clean.schemas.domain import Codebook


TOKENIZER = "o200k_base"
EXPECTED_UNIT_COUNT = 2_273
EXPECTED_BATCH_COUNT = 95
BATCH_SIZE = 24
PACKAGE_FILE = "prompt_compaction.json"
MANIFEST_FILE = "bundle_manifest.json"


def build_xai_fungi_thematic_prompt_compaction(
    source_bundle_dir: Path | str,
    preflight_dir: Path | str,
    system_bundle_dir: Path | str,
) -> dict[str, Any]:
    """Build an aggregate-only exact comparison without an API call."""
    source_root = Path(source_bundle_dir)
    preflight_root = Path(preflight_dir)
    system_root = Path(system_bundle_dir)
    system_path = system_root / "system_analysis.json"
    if _sha256_file(system_path) != EXPECTED_SYSTEM_ANALYSIS_SHA256:
        raise ValueError("Plan #295 baseline system-analysis hash drift")
    system = SystemAnalysisPackage.model_validate(_read_json_object(system_path))
    codebook = Codebook.model_validate(system.codebook)
    if _codebook_sha256(codebook) != EXPECTED_CODEBOOK_SHA256:
        raise ValueError("Plan #295 frozen codebook hash drift")
    inputs = load_xai_fungi_execution_inputs(source_root, preflight_root)
    units = list(inputs.units)
    if len(units) != EXPECTED_UNIT_COUNT:
        raise ValueError("Plan #295 frozen unit cardinality drift")
    expected_prompt_hashes = {
        str(key): str(value)
        for key, value in system.runner_report["batch_prompt_hashes"].items()
    }
    if len(expected_prompt_hashes) != EXPECTED_BATCH_COUNT:
        raise ValueError("Plan #295 frozen batch-prompt cardinality drift")

    encoding = tiktoken.get_encoding(TOKENIZER)
    rows: list[dict[str, Any]] = []
    current_sections: Counter[str] = Counter()
    compact_sections: Counter[str] = Counter()
    for offset in range(0, len(units), BATCH_SIZE):
        batch_number = offset // BATCH_SIZE + 1
        batch_id = f"batch-{batch_number:03d}"
        batch = units[offset : offset + BATCH_SIZE]
        current = build_thematic_coverage_prompt(batch, codebook=codebook)
        if _sha256_text(current) != expected_prompt_hashes[batch_id]:
            raise ValueError(f"Plan #295 default prompt hash drift: {batch_id}")
        compact = build_compact_thematic_coverage_prompt(batch, codebook=codebook)
        decoded = decode_compact_thematic_coverage_prompt(compact)
        _verify_round_trip(decoded, batch, codebook)
        current_fragments = _application_prompt_fragments(batch, system)
        if "".join(text for _, text in current_fragments) != current:
            raise ValueError(f"Plan #295 current section attribution drift: {batch_id}")
        compact_fragments = _compact_prompt_fragments(
            codebook_rows=decoded.codebook_rows,
            primary_rows=decoded.primary_rows,
            context_rows=decoded.context_rows,
        )
        if "".join(text for _, text in compact_fragments) != compact:
            raise ValueError(f"Plan #295 compact section attribution drift: {batch_id}")
        current_sections.update(_boundary_token_counts(current_fragments))
        compact_sections.update(_boundary_token_counts(compact_fragments))
        rows.append(
            {
                "batch_id": batch_id,
                "unit_count": len(batch),
                "current_prompt_sha256": _sha256_text(current),
                "compact_prompt_sha256": _sha256_text(compact),
                "current_characters": len(current),
                "compact_characters": len(compact),
                "current_tokens": len(encoding.encode(current)),
                "compact_tokens": len(encoding.encode(compact)),
            }
        )

    current_characters = sum(row["current_characters"] for row in rows)
    compact_characters = sum(row["compact_characters"] for row in rows)
    current_tokens = sum(row["current_tokens"] for row in rows)
    compact_tokens = sum(row["compact_tokens"] for row in rows)
    token_reduction_fraction = _reduction(current_tokens, compact_tokens)
    section_names = (
        "application_instructions",
        "codebook_boundary",
        "codebook_payload",
        "unit_structure",
        "primary_text",
        "context_text",
    )
    section_attribution = [
        {
            "section": section,
            "current_tokens": current_sections[section],
            "compact_tokens": compact_sections[section],
            "token_reduction": current_sections[section] - compact_sections[section],
            "token_reduction_fraction": _reduction(
                current_sections[section],
                compact_sections[section],
            ),
        }
        for section in section_names
    ]
    package = {
        "schema_version": 1,
        "package_type": "qualitative_coding.xai_fungi_thematic_prompt_compaction",
        "status": "complete",
        "contract": {
            "tokenizer": TOKENIZER,
            "batch_size": BATCH_SIZE,
            "unit_count": len(units),
            "batch_count": len(rows),
            "codebook_sha256": EXPECTED_CODEBOOK_SHA256,
            "system_analysis_sha256": EXPECTED_SYSTEM_ANALYSIS_SHA256,
            "source_bundle_manifest_sha256": _sha256_file(
                source_root / "bundle_manifest.json"
            ),
            "preflight_bundle_manifest_sha256": _sha256_file(
                preflight_root / "bundle_manifest.json"
            ),
            "codebook_columns": list(CODEBOOK_COLUMNS),
            "primary_columns": list(PRIMARY_COLUMNS),
            "context_columns": list(CONTEXT_COLUMNS),
        },
        "totals": {
            "current_characters": current_characters,
            "compact_characters": compact_characters,
            "character_reduction": current_characters - compact_characters,
            "character_reduction_fraction": _reduction(
                current_characters, compact_characters
            ),
            "current_tokens": current_tokens,
            "compact_tokens": compact_tokens,
            "token_reduction": current_tokens - compact_tokens,
            "token_reduction_fraction": token_reduction_fraction,
        },
        "section_attribution": section_attribution,
        "batch_extrema": {
            "minimum_token_reduction_fraction": min(
                _reduction(row["current_tokens"], row["compact_tokens"])
                for row in rows
            ),
            "maximum_token_reduction_fraction": max(
                _reduction(row["current_tokens"], row["compact_tokens"])
                for row in rows
            ),
        },
        "batches": rows,
        "gates": {
            "default_prompt_hashes_match": True,
            "exact_prompt_visible_round_trip": True,
            "all_batches_covered": len(rows) == EXPECTED_BATCH_COUNT,
            "all_units_covered": sum(row["unit_count"] for row in rows)
            == EXPECTED_UNIT_COUNT,
            "paid_confirmation_nominated": token_reduction_fraction >= 0.10,
        },
        "claim_boundary": {
            "model_calls_made": 0,
            "default_changed": False,
            "model_quality_equivalence": False,
            "provider_token_equivalence": False,
            "cost_savings_proven": False,
        },
    }
    verify_xai_fungi_thematic_prompt_compaction(package)
    return package


def verify_xai_fungi_thematic_prompt_compaction(
    package_or_dir: dict[str, Any] | Path | str,
) -> dict[str, Any]:
    """Verify aggregate arithmetic, hashes, and the zero-call claim boundary."""
    if isinstance(package_or_dir, dict):
        package = package_or_dir
    else:
        root = Path(package_or_dir)
        manifest = _read_json_object(root / MANIFEST_FILE)
        if manifest != {
            "schema_version": 1,
            "package_type": (
                "qualitative_coding.xai_fungi_thematic_prompt_compaction_bundle"
            ),
            "files": {PACKAGE_FILE: _sha256_file(root / PACKAGE_FILE)},
        }:
            raise ValueError("Plan #295 bundle manifest drift")
        package = _read_json_object(root / PACKAGE_FILE)
    if (
        package.get("schema_version") != 1
        or package.get("package_type")
        != "qualitative_coding.xai_fungi_thematic_prompt_compaction"
        or package.get("status") != "complete"
    ):
        raise ValueError("Plan #295 package contract drift")
    contract = package.get("contract", {})
    rows = package.get("batches")
    if (
        contract.get("unit_count") != EXPECTED_UNIT_COUNT
        or contract.get("batch_count") != EXPECTED_BATCH_COUNT
        or contract.get("batch_size") != BATCH_SIZE
        or contract.get("tokenizer") != TOKENIZER
        or contract.get("codebook_columns") != list(CODEBOOK_COLUMNS)
        or contract.get("primary_columns") != list(PRIMARY_COLUMNS)
        or contract.get("context_columns") != list(CONTEXT_COLUMNS)
        or not isinstance(rows, list)
        or len(rows) != EXPECTED_BATCH_COUNT
    ):
        raise ValueError("Plan #295 frozen topology drift")
    expected_ids = [f"batch-{index:03d}" for index in range(1, 96)]
    if [row.get("batch_id") for row in rows] != expected_ids:
        raise ValueError("Plan #295 batch order drift")
    if sum(int(row["unit_count"]) for row in rows) != EXPECTED_UNIT_COUNT:
        raise ValueError("Plan #295 unit arithmetic drift")
    expected_row_keys = {
        "batch_id",
        "unit_count",
        "current_prompt_sha256",
        "compact_prompt_sha256",
        "current_characters",
        "compact_characters",
        "current_tokens",
        "compact_tokens",
    }
    for row in rows:
        if set(row) != expected_row_keys:
            raise ValueError("Plan #295 batch aggregate schema drift")
        hashes = (row["current_prompt_sha256"], row["compact_prompt_sha256"])
        if any(
            not isinstance(value, str)
            or len(value) != 64
            or any(character not in "0123456789abcdef" for character in value)
            for value in hashes
        ):
            raise ValueError("Plan #295 batch prompt hash drift")
        if any(
            not isinstance(row[name], int) or isinstance(row[name], bool)
            or row[name] <= 0
            for name in (
                "unit_count",
                "current_characters",
                "compact_characters",
                "current_tokens",
                "compact_tokens",
            )
        ):
            raise ValueError("Plan #295 batch aggregate value drift")
    totals = package.get("totals", {})
    for plural, singular in (("characters", "character"), ("tokens", "token")):
        current = sum(int(row[f"current_{plural}"]) for row in rows)
        compact = sum(int(row[f"compact_{plural}"]) for row in rows)
        if (
            totals.get(f"current_{plural}") != current
            or totals.get(f"compact_{plural}") != compact
            or totals.get(f"{singular}_reduction") != current - compact
            or not math.isclose(
                float(totals[f"{singular}_reduction_fraction"]),
                _reduction(current, compact),
                abs_tol=1e-12,
            )
        ):
            raise ValueError(f"Plan #295 {plural} arithmetic drift")
    sections = package.get("section_attribution")
    expected_sections = [
        "application_instructions",
        "codebook_boundary",
        "codebook_payload",
        "unit_structure",
        "primary_text",
        "context_text",
    ]
    if (
        not isinstance(sections, list)
        or [row.get("section") for row in sections] != expected_sections
    ):
        raise ValueError("Plan #295 section-attribution schema drift")
    for row in sections:
        current = row.get("current_tokens")
        compact = row.get("compact_tokens")
        if (
            not isinstance(current, int)
            or isinstance(current, bool)
            or current <= 0
            or not isinstance(compact, int)
            or isinstance(compact, bool)
            or compact <= 0
            or row.get("token_reduction") != current - compact
            or not math.isclose(
                float(row.get("token_reduction_fraction")),
                _reduction(current, compact),
                abs_tol=1e-12,
            )
        ):
            raise ValueError("Plan #295 section-attribution arithmetic drift")
    if (
        sum(row["current_tokens"] for row in sections)
        != totals["current_tokens"]
        or sum(row["compact_tokens"] for row in sections)
        != totals["compact_tokens"]
    ):
        raise ValueError("Plan #295 section-attribution total drift")
    gates = package.get("gates", {})
    required = (
        "default_prompt_hashes_match",
        "exact_prompt_visible_round_trip",
        "all_batches_covered",
        "all_units_covered",
    )
    if not all(gates.get(name) is True for name in required):
        raise ValueError("Plan #295 safety gate failed")
    token_fraction = _reduction(
        int(totals["current_tokens"]),
        int(totals["compact_tokens"]),
    )
    if gates.get("paid_confirmation_nominated") is not (token_fraction >= 0.10):
        raise ValueError("Plan #295 paid-confirmation gate drift")
    extrema = package.get("batch_extrema", {})
    reductions = [
        _reduction(int(row["current_tokens"]), int(row["compact_tokens"]))
        for row in rows
    ]
    if (
        not math.isclose(
            float(extrema.get("minimum_token_reduction_fraction")),
            min(reductions),
            abs_tol=1e-12,
        )
        or not math.isclose(
            float(extrema.get("maximum_token_reduction_fraction")),
            max(reductions),
            abs_tol=1e-12,
        )
    ):
        raise ValueError("Plan #295 batch extrema drift")
    if package.get("claim_boundary") != {
        "model_calls_made": 0,
        "default_changed": False,
        "model_quality_equivalence": False,
        "provider_token_equivalence": False,
        "cost_savings_proven": False,
    }:
        raise ValueError("Plan #295 claim boundary drift")
    return package


def write_xai_fungi_thematic_prompt_compaction_bundle(
    package: dict[str, Any],
    output_dir: Path | str,
) -> Path:
    """Atomically write an ignored aggregate-only local bundle."""
    verify_xai_fungi_thematic_prompt_compaction(package)
    output = Path(output_dir)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=f".{output.name}-", dir=output.parent))
    try:
        package_path = temporary / PACKAGE_FILE
        package_path.write_text(
            json.dumps(package, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        manifest = {
            "schema_version": 1,
            "package_type": (
                "qualitative_coding.xai_fungi_thematic_prompt_compaction_bundle"
            ),
            "files": {PACKAGE_FILE: _sha256_file(package_path)},
        }
        (temporary / MANIFEST_FILE).write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        if output.exists():
            shutil.rmtree(output)
        temporary.replace(output)
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    verify_xai_fungi_thematic_prompt_compaction(output)
    return output


def _verify_round_trip(decoded: Any, units: list[Any], codebook: Codebook) -> None:
    expected_codes = tuple(
        (
            code.id,
            code.name,
            code.description,
            code.definition,
            code.parent_id,
            code.level,
        )
        for code in codebook.codes
    )
    expected_primary = tuple(
        (index, unit.speaker, unit.primary_text)
        for index, unit in enumerate(units)
    )
    expected_context = tuple(
        (
            index,
            item.source_unit_id,
            item.relationship,
            item.speaker,
            item.text,
        )
        for index, unit in enumerate(units)
        for item in unit.context
    )
    if (
        decoded.codebook_rows != expected_codes
        or decoded.primary_rows != expected_primary
        or decoded.context_rows != expected_context
    ):
        raise ValueError("Plan #295 compact prompt exact round-trip drift")


def _reduction(current: int, compact: int) -> float:
    if current <= 0 or compact < 0:
        raise ValueError("Plan #295 invalid reduction operands")
    return (current - compact) / current


def _read_json_object(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read JSON object: {path}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return value


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()
