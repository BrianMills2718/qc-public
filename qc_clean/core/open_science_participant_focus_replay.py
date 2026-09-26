"""Provider-free Packet 4.7 participant-focus compilation and preflight."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import tiktoken
from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.core.consumer_focus_handoff import (
    ConsumerFocusHandoffV2,
    load_consumer_focus_handoff_v2,
)
from qc_clean.core.thematic_coverage import (
    DEFAULT_THEMATIC_COVERAGE_BATCH_SIZE,
    DEFAULT_THEMATIC_COVERAGE_MAX_OUTPUT_TOKENS,
    THEMATIC_COVERAGE_PROMPT_VERSION,
    GraphPrimaryCodingUnit,
    _codebook_sha256,
    build_thematic_coverage_prompt,
    source_corpus_sha256,
)
from qc_clean.schemas.analysis_schemas import (
    ThematicCoverageBatchResponse,
    ThematicCoverageDecision,
)
from qc_clean.schemas.domain import CodeApplication, ProjectState, Provenance


PACKET47_TRACE_ID = "qualitative_coding/open-science-packet4-7-v1"
PACKET47_MODEL = "openrouter/deepseek/deepseek-v4-flash"
PACKET47_REASONING = "none"
PACKET47_TEMPERATURE = 0.0
PACKET47_MAX_BUDGET_USD = 0.10
PACKET47_BUDGET_RESERVATION_USD = 0.05
PACKET47_TOKENIZER = "o200k_base"


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Packet47FrozenContract(_StrictModel):
    transcript_ids: tuple[str, ...]
    expected_bundle_digests: dict[str, str]
    expected_state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    expected_human_package_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    expected_source_corpus_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    expected_codebook_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    expected_atom_count: int = Field(ge=1)
    expected_target_count: int = Field(ge=1)
    expected_non_target_count: int = Field(ge=0)
    model_name: str = Field(min_length=1)
    reasoning_effort: Literal["none"]
    temperature: Literal[0.0]
    batch_size: int = Field(ge=1)
    expected_call_count: int = Field(ge=1)
    max_output_tokens_per_call: int = Field(ge=1)
    max_budget_usd: float = Field(gt=0)
    budget_reservation_usd: float = Field(gt=0)
    trace_id: str = Field(min_length=1)


PACKET47_FROZEN_CONTRACT = Packet47FrozenContract(
    transcript_ids=("A14", "A16", "A22"),
    expected_bundle_digests={
        "A14": "466472424ea8489fb64eef2fad74d97e811271b65940dd0eac1a883eeeecc638",
        "A16": "4d4f560dcb714d4891474d32d432b625f161231b57f68b43316d2ad4d67df231",
        "A22": "3b62faffc81cd87640fa58a0cc357254883ce5f8dfc11e224135f6d83c8728d1",
    },
    expected_state_sha256=(
        "4f0f20daeeed6906cf6d123e9b37fd978ab86e728cfaa3a6e59c4138722bdba5"
    ),
    expected_human_package_sha256=(
        "fcfce524c0c244ef0cc93e0d16c9c716b996ad99bae9c3a203dd448fabc7aef5"
    ),
    expected_source_corpus_sha256=(
        "f59108c2d7c23312f80ea48e78a4447bf794e70240cf30d0397893972c675554"
    ),
    expected_codebook_sha256=(
        "5a0b3359dce97db72c2c03d52d08c5318f1ebce1929c42fca3b9272aa9166100"
    ),
    expected_atom_count=91,
    expected_target_count=44,
    expected_non_target_count=47,
    model_name=PACKET47_MODEL,
    reasoning_effort=PACKET47_REASONING,
    temperature=PACKET47_TEMPERATURE,
    batch_size=DEFAULT_THEMATIC_COVERAGE_BATCH_SIZE,
    expected_call_count=2,
    max_output_tokens_per_call=DEFAULT_THEMATIC_COVERAGE_MAX_OUTPUT_TOKENS,
    max_budget_usd=PACKET47_MAX_BUDGET_USD,
    budget_reservation_usd=PACKET47_BUDGET_RESERVATION_USD,
    trace_id=PACKET47_TRACE_ID,
)


class CanonicalAtomRange(_StrictModel):
    atom_id: str
    doc_id: str
    source_unit_kind: str
    disposition: Literal["target", "non_target_context"]
    raw_start_char: int = Field(ge=0)
    raw_end_char: int = Field(gt=0)
    start_char: int = Field(ge=0)
    end_char: int = Field(gt=0)
    text_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class CanonicalTargetRange(_StrictModel):
    unit_id: str
    doc_id: str
    source_atom_ids: tuple[str, ...]
    context_atom_ids: tuple[str, ...]
    start_char: int = Field(ge=0)
    end_char: int = Field(gt=0)
    quote_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class Packet47PromptRecord(_StrictModel):
    batch_id: str = Field(pattern=r"^batch-[0-9]{3}$")
    unit_ids: tuple[str, ...] = Field(min_length=1)
    prompt_filename: str = Field(pattern=r"^prompts/batch-[0-9]{3}\.txt$")
    prompt_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    prompt_tokens_o200k: int = Field(ge=1)


class Packet47Preflight(_StrictModel):
    schema_version: Literal[1] = 1
    packet: Literal["plan333-packet4.7a"] = "plan333-packet4.7a"
    provider_calls_made: Literal[0] = 0
    state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    human_package_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_corpus_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    codebook_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    bundle_digests: dict[str, str]
    bundle_manifest_sha256s: dict[str, str]
    atom_count: int = Field(ge=1)
    target_count: int = Field(ge=1)
    non_target_count: int = Field(ge=0)
    canonical_atoms_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    canonical_targets_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    prompt_version: str
    prompt_records: tuple[Packet47PromptRecord, ...] = Field(min_length=1)
    prompt_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    prompt_tokens_o200k: int = Field(ge=1)
    model_name: str
    reasoning_effort: Literal["none"]
    temperature: Literal[0.0]
    batch_size: int = Field(ge=1)
    expected_call_count: int = Field(ge=1)
    max_output_tokens_per_call: int = Field(ge=1)
    max_budget_usd: float = Field(gt=0)
    budget_reservation_usd: float = Field(gt=0)
    max_retries: Literal[0] = 0
    require_native_json_schema: Literal[True] = True
    trace_id: str
    route_readiness: Literal["required_before_dispatch"] = "required_before_dispatch"
    human_package_parsed: Literal[False] = False


class Packet47ArtifactRecord(_StrictModel):
    filename: str = Field(
        pattern=r"^(?:preflight\.json|prompts/batch-[0-9]{3}\.txt)$"
    )
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class Packet47ArtifactManifest(_StrictModel):
    schema_version: Literal[1] = 1
    packet: Literal["plan333-packet4.7a"] = "plan333-packet4.7a"
    artifacts: tuple[Packet47ArtifactRecord, ...] = Field(min_length=2)

    @model_validator(mode="after")
    def _artifact_set_is_complete(self) -> "Packet47ArtifactManifest":
        filenames = tuple(item.filename for item in self.artifacts)
        if len(filenames) != len(set(filenames)):
            raise ValueError("packet47_artifact_filename_duplicated")
        if filenames.count("preflight.json") != 1:
            raise ValueError("packet47_preflight_artifact_missing")
        return self


@dataclass(frozen=True)
class Packet47Compilation:
    """In-memory private compilation used to freeze prompts and later bind output."""

    state: ProjectState
    units: tuple[GraphPrimaryCodingUnit, ...]
    targets: tuple[CanonicalTargetRange, ...]
    prompts: tuple[str, ...]
    preflight: Packet47Preflight


HandoffLoader = Callable[[Path | str], ConsumerFocusHandoffV2]


def compile_packet47a(
    *,
    state_path: Path,
    human_package_path: Path,
    downloads_dir: Path,
    bundles_root: Path,
    contract: Packet47FrozenContract = PACKET47_FROZEN_CONTRACT,
    handoff_loader: HandoffLoader = load_consumer_focus_handoff_v2,
) -> Packet47Compilation:
    """Compile the frozen Packet 4.7a inputs without parsing human labels."""

    state_bytes = _read_bytes(state_path, "Packet 4.7 state")
    state_sha256 = _sha256_bytes(state_bytes)
    _require_equal("packet47_state_sha256_mismatch", state_sha256, contract.expected_state_sha256)
    state = ProjectState.model_validate_json(state_bytes)

    human_sha256 = _sha256_bytes(_read_bytes(human_package_path, "Packet 4.7 human package"))
    _require_equal(
        "packet47_human_package_sha256_mismatch",
        human_sha256,
        contract.expected_human_package_sha256,
    )
    corpus_sha256 = source_corpus_sha256(state.corpus.documents)
    _require_equal(
        "packet47_source_corpus_sha256_mismatch",
        corpus_sha256,
        contract.expected_source_corpus_sha256,
    )
    codebook_sha256 = _codebook_sha256(state.codebook)
    _require_equal(
        "packet47_codebook_sha256_mismatch",
        codebook_sha256,
        contract.expected_codebook_sha256,
    )

    documents = {document.id: document for document in state.corpus.documents}
    if len(documents) != len(state.corpus.documents):
        raise ValueError("packet47_duplicate_document_id")

    all_units: list[GraphPrimaryCodingUnit] = []
    all_atoms: list[CanonicalAtomRange] = []
    all_targets: list[CanonicalTargetRange] = []
    bundle_digests: dict[str, str] = {}
    manifest_sha256s: dict[str, str] = {}
    for transcript_id in contract.transcript_ids:
        doc_id = f"open-science-interview-{transcript_id.lower()}"
        document = documents.get(doc_id)
        if document is None:
            raise ValueError(f"packet47_missing_document:{doc_id}")
        raw_path = downloads_dir / f"{transcript_id}.txt"
        raw_bytes = _read_bytes(raw_path, f"Packet 4.7 source {transcript_id}")
        raw_text = raw_bytes.decode("utf-8-sig")
        if _normalize_newlines(raw_text) != document.content:
            raise ValueError(f"packet47_canonical_source_mismatch:{transcript_id}")

        bundle_dir = bundles_root / transcript_id
        handoff = handoff_loader(bundle_dir)
        if Path(handoff.source_document.source_ref).name != raw_path.name:
            raise ValueError(f"packet47_source_ref_mismatch:{transcript_id}")
        if handoff.source_document.source_content_sha256 != _sha256_bytes(raw_bytes):
            raise ValueError(f"packet47_raw_source_sha256_mismatch:{transcript_id}")
        manifest_path = bundle_dir / "manifest.json"
        manifest_sha256s[transcript_id] = _sha256_bytes(
            _read_bytes(manifest_path, f"Packet 4.7 manifest {transcript_id}")
        )
        bundle_digests[transcript_id] = handoff.manifest.bundle_digest
        expected_bundle_digest = contract.expected_bundle_digests.get(transcript_id)
        if expected_bundle_digest is None:
            raise ValueError(f"packet47_missing_expected_bundle_digest:{transcript_id}")
        _require_equal(
            f"packet47_bundle_digest_mismatch:{transcript_id}",
            handoff.manifest.bundle_digest,
            expected_bundle_digest,
        )

        atoms, targets, units = _compile_document_handoff(
            document_id=doc_id,
            canonical_text=document.content,
            raw_text=raw_text,
            handoff=handoff,
        )
        all_atoms.extend(atoms)
        all_targets.extend(targets)
        all_units.extend(units)

    _require_equal("packet47_atom_count_mismatch", len(all_atoms), contract.expected_atom_count)
    _require_equal(
        "packet47_target_count_mismatch", len(all_targets), contract.expected_target_count
    )
    non_target_count = sum(atom.disposition == "non_target_context" for atom in all_atoms)
    _require_equal(
        "packet47_non_target_count_mismatch",
        non_target_count,
        contract.expected_non_target_count,
    )
    if len(all_units) != len(all_targets):
        raise ValueError("packet47_unit_target_count_mismatch")

    batches = [
        all_units[start : start + contract.batch_size]
        for start in range(0, len(all_units), contract.batch_size)
    ]
    _require_equal(
        "packet47_call_topology_mismatch", len(batches), contract.expected_call_count
    )
    encoding = tiktoken.get_encoding(PACKET47_TOKENIZER)
    prompts: list[str] = []
    prompt_records: list[Packet47PromptRecord] = []
    for index, batch in enumerate(batches, start=1):
        batch_id = f"batch-{index:03d}"
        prompt = build_thematic_coverage_prompt(batch, codebook=state.codebook)
        prompts.append(prompt)
        prompt_records.append(
            Packet47PromptRecord(
                batch_id=batch_id,
                unit_ids=tuple(unit.unit_id for unit in batch),
                prompt_filename=f"prompts/{batch_id}.txt",
                prompt_sha256=_sha256_text(prompt),
                prompt_tokens_o200k=len(encoding.encode(prompt)),
            )
        )

    atoms_payload = [item.model_dump(mode="json") for item in all_atoms]
    targets_payload = [item.model_dump(mode="json") for item in all_targets]
    prompt_hashes = {
        record.batch_id: record.prompt_sha256 for record in prompt_records
    }
    preflight = Packet47Preflight(
        state_sha256=state_sha256,
        human_package_sha256=human_sha256,
        source_corpus_sha256=corpus_sha256,
        codebook_sha256=codebook_sha256,
        bundle_digests=bundle_digests,
        bundle_manifest_sha256s=manifest_sha256s,
        atom_count=len(all_atoms),
        target_count=len(all_targets),
        non_target_count=non_target_count,
        canonical_atoms_sha256=_sha256_jsonable(atoms_payload),
        canonical_targets_sha256=_sha256_jsonable(targets_payload),
        prompt_version=THEMATIC_COVERAGE_PROMPT_VERSION,
        prompt_records=tuple(prompt_records),
        prompt_set_sha256=_sha256_jsonable(prompt_hashes),
        prompt_tokens_o200k=sum(item.prompt_tokens_o200k for item in prompt_records),
        model_name=contract.model_name,
        reasoning_effort=contract.reasoning_effort,
        temperature=contract.temperature,
        batch_size=contract.batch_size,
        expected_call_count=contract.expected_call_count,
        max_output_tokens_per_call=contract.max_output_tokens_per_call,
        max_budget_usd=contract.max_budget_usd,
        budget_reservation_usd=contract.budget_reservation_usd,
        trace_id=contract.trace_id,
    )
    return Packet47Compilation(
        state=state,
        units=tuple(all_units),
        targets=tuple(all_targets),
        prompts=tuple(prompts),
        preflight=preflight,
    )


def write_packet47a_artifacts(
    compilation: Packet47Compilation,
    *,
    output_dir: Path,
) -> None:
    """Write ignored preflight and prompt artifacts for verified replay."""

    output_dir.mkdir(parents=True, exist_ok=True)
    prompts_dir = output_dir / "prompts"
    prompts_dir.mkdir(parents=True, exist_ok=True)
    expected_prompt_files = {
        Path(record.prompt_filename).name for record in compilation.preflight.prompt_records
    }
    existing_prompt_files = {path.name for path in prompts_dir.glob("batch-*.txt")}
    unexpected = existing_prompt_files - expected_prompt_files
    if unexpected:
        raise ValueError(f"packet47_unexpected_existing_prompt_files:{sorted(unexpected)}")
    for prompt, record in zip(
        compilation.prompts,
        compilation.preflight.prompt_records,
        strict=True,
    ):
        path = output_dir / record.prompt_filename
        path.write_text(prompt, encoding="utf-8")
        if _sha256_bytes(path.read_bytes()) != record.prompt_sha256:
            raise ValueError(f"packet47_prompt_write_digest_mismatch:{record.batch_id}")
    payload = compilation.preflight.model_dump(mode="json")
    (output_dir / "preflight.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    artifact_paths = [
        output_dir / "preflight.json",
        *(output_dir / record.prompt_filename for record in compilation.preflight.prompt_records),
    ]
    manifest = Packet47ArtifactManifest(
        artifacts=tuple(
            Packet47ArtifactRecord(
                filename=path.relative_to(output_dir).as_posix(),
                sha256=_sha256_bytes(path.read_bytes()),
            )
            for path in artifact_paths
        )
    )
    (output_dir / "manifest.json").write_text(
        json.dumps(
            manifest.model_dump(mode="json"),
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )


def verify_packet47a_artifacts(output_dir: Path) -> Packet47Preflight:
    """Verify the complete saved preflight package and return its typed result."""

    manifest_path = output_dir / "manifest.json"
    try:
        manifest = Packet47ArtifactManifest.model_validate_json(
            manifest_path.read_bytes()
        )
    except (OSError, ValueError) as exc:
        raise ValueError("packet47_artifact_manifest_invalid") from exc
    expected_files = {"manifest.json", *(item.filename for item in manifest.artifacts)}
    actual_files = {
        path.relative_to(output_dir).as_posix()
        for path in output_dir.rglob("*")
        if path.is_file()
    }
    if actual_files != expected_files:
        raise ValueError("packet47_artifact_file_set_mismatch")
    for item in manifest.artifacts:
        artifact_path = output_dir / item.filename
        if _sha256_bytes(_read_bytes(artifact_path, "Packet 4.7 artifact")) != item.sha256:
            raise ValueError(f"packet47_artifact_digest_mismatch:{item.filename}")
    try:
        preflight = Packet47Preflight.model_validate_json(
            (output_dir / "preflight.json").read_bytes()
        )
    except (OSError, ValueError) as exc:
        raise ValueError("packet47_preflight_artifact_invalid") from exc
    expected_prompt_files = {
        record.prompt_filename for record in preflight.prompt_records
    }
    manifest_prompt_files = {
        item.filename for item in manifest.artifacts if item.filename.startswith("prompts/")
    }
    if manifest_prompt_files != expected_prompt_files:
        raise ValueError("packet47_prompt_artifact_set_mismatch")
    for record in preflight.prompt_records:
        prompt_bytes = _read_bytes(
            output_dir / record.prompt_filename,
            f"Packet 4.7 prompt {record.batch_id}",
        )
        if _sha256_bytes(prompt_bytes) != record.prompt_sha256:
            raise ValueError(f"packet47_prompt_artifact_digest_mismatch:{record.batch_id}")
    prompt_hashes = {
        record.batch_id: record.prompt_sha256 for record in preflight.prompt_records
    }
    if _sha256_jsonable(prompt_hashes) != preflight.prompt_set_sha256:
        raise ValueError("packet47_prompt_set_digest_mismatch")
    return preflight


def build_packet47_candidate_state(
    compilation: Packet47Compilation,
    decisions: Sequence[ThematicCoverageDecision],
) -> ProjectState:
    """Bind a complete decision set to canonical participant-only applications."""

    decision_by_unit: dict[str, ThematicCoverageDecision] = {}
    for decision in decisions:
        if decision.unit_id in decision_by_unit:
            raise ValueError(f"packet47_duplicate_decision:{decision.unit_id}")
        decision_by_unit[decision.unit_id] = decision
    expected_ids = {target.unit_id for target in compilation.targets}
    if set(decision_by_unit) != expected_ids:
        raise ValueError("packet47_decision_set_mismatch")
    valid_code_ids = {code.id for code in compilation.state.codebook.codes}
    target_by_id = {target.unit_id: target for target in compilation.targets}
    documents = {
        document.id: document for document in compilation.state.corpus.documents
    }
    applications: list[CodeApplication] = []
    for unit in compilation.units:
        target = target_by_id[unit.unit_id]
        decision = decision_by_unit[unit.unit_id]
        unknown_codes = set(decision.code_ids) - valid_code_ids
        if unknown_codes:
            raise ValueError(
                f"packet47_unknown_decision_codes:{unit.unit_id}:{sorted(unknown_codes)}"
            )
        if len(decision.code_ids) != len(set(decision.code_ids)):
            raise ValueError(f"packet47_duplicate_decision_code:{unit.unit_id}")
        document = documents[target.doc_id]
        quote_text = document.content[target.start_char : target.end_char]
        if _sha256_text(quote_text) != target.quote_sha256:
            raise ValueError(f"packet47_target_quote_drift:{unit.unit_id}")
        for code_id in decision.code_ids:
            identity = _sha256_jsonable(
                {
                    "unit_id": unit.unit_id,
                    "code_id": code_id,
                    "doc_id": target.doc_id,
                    "start_char": target.start_char,
                    "end_char": target.end_char,
                    "quote_sha256": target.quote_sha256,
                }
            )
            applications.append(
                CodeApplication(
                    id=f"packet47-app-{identity[:24]}",
                    code_id=code_id,
                    doc_id=target.doc_id,
                    quote_text=quote_text,
                    speaker=unit.speaker,
                    start_char=target.start_char,
                    end_char=target.end_char,
                    quote_hash=target.quote_sha256,
                    applied_by=Provenance.LLM,
                    codebook_version=compilation.state.codebook.version,
                )
            )

    return ProjectState(
        id=compilation.state.id,
        name=compilation.state.name,
        created_at=compilation.state.created_at,
        updated_at=compilation.state.updated_at,
        config=compilation.state.config.model_copy(deep=True),
        corpus=compilation.state.corpus.model_copy(deep=True),
        corpus_scope=(
            compilation.state.corpus_scope.model_copy(deep=True)
            if compilation.state.corpus_scope
            else None
        ),
        codebook=compilation.state.codebook.model_copy(deep=True),
        code_applications=applications,
    )


async def zero_retry_packet47_application_selector(**kwargs: Any) -> ThematicCoverageBatchResponse:
    """Call the frozen application route with explicit zero-retry enforcement."""

    from qc_clean.core.llm.llm_handler import LLMHandler

    llm = LLMHandler(
        model_name=kwargs["model_name"],
        model_justification=kwargs.get("model_justification"),
        reasoning_effort=kwargs.get("reasoning_effort", PACKET47_REASONING),
        temperature=PACKET47_TEMPERATURE,
        max_retries=0,
    )
    response = await llm.extract_structured(
        kwargs["prompt"],
        ThematicCoverageBatchResponse,
        max_tokens=DEFAULT_THEMATIC_COVERAGE_MAX_OUTPUT_TOKENS,
        task="qualitative_coding.thematic_coding.coverage_application",
        trace_id=kwargs["trace_id"],
        max_budget=kwargs["max_budget"],
        budget_reservation=kwargs.get("budget_reservation", 0.0),
        num_retries=0,
        require_native_json_schema=True,
    )
    return ThematicCoverageBatchResponse.model_validate(response)


def _compile_document_handoff(
    *,
    document_id: str,
    canonical_text: str,
    raw_text: str,
    handoff: ConsumerFocusHandoffV2,
) -> tuple[
    list[CanonicalAtomRange],
    list[CanonicalTargetRange],
    list[GraphPrimaryCodingUnit],
]:
    focus_disposition: dict[str, Literal["target", "non_target_context"]] = {}
    for focus_unit in handoff.focus_view.focus_units:
        for atom_id in focus_unit.atom_ids:
            if atom_id in focus_disposition:
                raise ValueError(f"packet47_duplicate_focus_atom:{atom_id}")
            focus_disposition[atom_id] = focus_unit.disposition

    atom_ranges: dict[str, CanonicalAtomRange] = {}
    ordered_ranges: list[CanonicalAtomRange] = []
    prior_raw_end = -1
    prior_canonical_end = -1
    for atom in handoff.source_document.atoms:
        locator = atom.locator
        raw_start = locator.get("start_char")
        raw_end = locator.get("end_char")
        source_kind = locator.get("source_unit_kind")
        if (
            not isinstance(raw_start, int)
            or not isinstance(raw_end, int)
            or raw_start < 0
            or raw_end <= raw_start
            or not isinstance(source_kind, str)
            or not source_kind
        ):
            raise ValueError(f"packet47_invalid_atom_locator:{atom.atom_id}")
        if raw_start < prior_raw_end:
            raise ValueError(f"packet47_overlapping_raw_atoms:{atom.atom_id}")
        if raw_text[raw_start:raw_end] != atom.exact_text:
            raise ValueError(f"packet47_raw_atom_text_mismatch:{atom.atom_id}")
        start = len(_normalize_newlines(raw_text[:raw_start]))
        end = len(_normalize_newlines(raw_text[:raw_end]))
        if start < prior_canonical_end:
            raise ValueError(f"packet47_overlapping_canonical_atoms:{atom.atom_id}")
        if canonical_text[start:end] != atom.exact_text:
            raise ValueError(f"packet47_canonical_atom_text_mismatch:{atom.atom_id}")
        disposition = focus_disposition.get(atom.atom_id)
        if disposition is None:
            raise ValueError(f"packet47_atom_missing_focus_disposition:{atom.atom_id}")
        if disposition == "target" and source_kind != "participant_turn":
            raise ValueError(f"packet47_nonparticipant_target:{atom.atom_id}")
        if disposition == "non_target_context" and source_kind != "interviewer_turn":
            raise ValueError(f"packet47_participant_non_target:{atom.atom_id}")
        row = CanonicalAtomRange(
            atom_id=atom.atom_id,
            doc_id=document_id,
            source_unit_kind=source_kind,
            disposition=disposition,
            raw_start_char=raw_start,
            raw_end_char=raw_end,
            start_char=start,
            end_char=end,
            text_sha256=atom.text_sha256,
        )
        atom_ranges[atom.atom_id] = row
        ordered_ranges.append(row)
        prior_raw_end = raw_end
        prior_canonical_end = end

    targets: list[CanonicalTargetRange] = []
    units: list[GraphPrimaryCodingUnit] = []
    loaded_units = {unit.unit_id: unit for unit in handoff.units}
    for focus_unit_id in handoff.focus_view.target_focus_unit_ids:
        loaded = loaded_units.get(focus_unit_id)
        if loaded is None:
            raise ValueError(f"packet47_missing_loaded_target:{focus_unit_id}")
        ranges = [atom_ranges[atom_id] for atom_id in loaded.source_atom_ids]
        start = ranges[0].start_char
        end = ranges[-1].end_char
        if canonical_text[start:end] != loaded.primary_text:
            raise ValueError(f"packet47_noncontiguous_target:{focus_unit_id}")
        context_ids = tuple(item.source_unit_id for item in loaded.context)
        if any(atom_ranges[item].disposition != "non_target_context" for item in context_ids):
            raise ValueError(f"packet47_target_context_disposition_mismatch:{focus_unit_id}")
        target = CanonicalTargetRange(
            unit_id=loaded.unit_id,
            doc_id=document_id,
            source_atom_ids=loaded.source_atom_ids,
            context_atom_ids=context_ids,
            start_char=start,
            end_char=end,
            quote_sha256=_sha256_text(loaded.primary_text),
        )
        targets.append(target)
        units.append(
            GraphPrimaryCodingUnit(
                unit_id=loaded.unit_id,
                doc_id=document_id,
                primary_text=loaded.primary_text,
                source_atom_ids=loaded.source_atom_ids,
                context_packet_id=loaded.context_packet_id,
                source_document_atom_ids=loaded.source_document_atom_ids,
                speaker=loaded.speaker,
                context=loaded.context,
            )
        )
    if set(loaded_units) != {target.unit_id for target in targets}:
        raise ValueError("packet47_loaded_target_set_mismatch")
    return ordered_ranges, targets, units


def _normalize_newlines(value: str) -> str:
    return value.replace("\r\n", "\n").replace("\r", "\n")


def _read_bytes(path: Path, label: str) -> bytes:
    try:
        return path.read_bytes()
    except OSError as exc:
        raise ValueError(f"{label} unavailable: {path}") from exc


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256_text(value: str) -> str:
    return _sha256_bytes(value.encode("utf-8"))


def _sha256_jsonable(value: Any) -> str:
    return _sha256_bytes(
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    )


def _require_equal(error: str, actual: Any, expected: Any) -> None:
    if actual != expected:
        raise ValueError(f"{error}: expected {expected!r}, got {actual!r}")
