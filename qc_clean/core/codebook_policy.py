"""Typed codebook-policy operations for normal project workflows.

This module is deliberately independent of the comparator-only fixed-codebook
runner.  It validates a native starting codebook, attaches per-code provenance,
and exposes a frozen active codebook for the normal thematic pipeline.
"""

from __future__ import annotations

import csv
import hashlib
import json
import uuid
from datetime import datetime
from io import StringIO

from qc_clean.schemas.domain import (
    Code,
    CodeOrigin,
    Codebook,
    CodebookPolicy,
    CodebookPreset,
    CodebookApplicationMode,
    CodebookPolicyRead,
    CodebookProposal,
    CodebookProposalDecisionRequest,
    CodebookProposalStatus,
    CodebookSeedKind,
    CodebookSeedRecord,
    CodebookCsvImportRequest,
    CodebookSeedCompositionRead,
    CodebookSeedCompositionRequest,
    CodebookSeedConflictAction,
    CodebookSeedConflictItem,
    CodebookSeedConflictReason,
    CodebookSeedMergeResolution,
    CodebookSeedMergeResolutionRequest,
    CodebookSeedMergeReview,
    CodebookSeedMergeReviewCreateRequest,
    CodebookSeedMergeReviewRead,
    CodebookSeedMergeReviewStatus,
    CodebookSeedRead,
    CodebookSeedRequest,
    CodebookSemanticConflictCandidate,
    NewCodePolicy,
    ProjectState,
    Provenance,
)


def codebook_sha256(codebook: Codebook) -> str:
    """Return a stable hash of the complete active native codebook."""
    payload = _codebook_payload(codebook)
    return hashlib.sha256(
        (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    ).hexdigest()


def codebook_policy_sha256(policy: CodebookPolicy | None) -> str:
    """Return a stable identity for the effective policy attached to a run."""
    payload = policy.model_dump(mode="json") if policy is not None else None
    return hashlib.sha256(
        (json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
    ).hexdigest()


def _codebook_payload(codebook: Codebook) -> dict:
    """Exclude volatile codebook creation timestamps from frozen-run identity."""
    return {
        "version": codebook.version,
        "methodology": codebook.methodology,
        "created_by": codebook.created_by.value,
        "codes": [
            {
                "id": code.id,
                "name": code.name,
                "description": code.description,
                "definition": code.definition,
                "parent_id": code.parent_id,
                "level": code.level,
                "properties": code.properties,
                "dimensions": code.dimensions,
                "provenance": code.provenance.value,
                "version": code.version,
                "example_quotes": code.example_quotes,
                "mention_count": code.mention_count,
                "confidence": code.confidence,
                "reasoning": code.reasoning,
                "origin": code.origin.model_dump(mode="json") if code.origin else None,
            }
            for code in codebook.codes
        ],
        "mutually_exclusive_groups": [
            group.model_dump(mode="json") for group in codebook.mutually_exclusive_groups
        ],
    }


def policy_read(state: ProjectState) -> CodebookPolicyRead:
    """Build the shared CLI/API/browser policy read payload."""
    return CodebookPolicyRead(
        project_id=state.id,
        policy=state.config.codebook_policy,
        active_codebook_sha256=codebook_sha256(state.codebook),
        stale_recode_required=state.stale_recode_required,
    )


def set_codebook_policy(state: ProjectState, policy: CodebookPolicy) -> CodebookPolicyRead:
    """Set an explicit policy without silently changing the active codebook."""
    candidate = state.model_copy(deep=True)
    if policy.new_code_policy in {NewCodePolicy.FORBID, NewCodePolicy.HUMAN_ONLY}:
        if not candidate.codebook.codes:
            raise ValueError("Closed and human-only policies require an active codebook")
    candidate.config.codebook_policy = policy
    _replace_state(state, candidate)
    return policy_read(state)


def apply_codebook_preset(
    state: ProjectState, preset: CodebookPreset
) -> CodebookPolicyRead:
    """Apply an explicit named policy without introducing a second run path."""
    if preset != CodebookPreset.AUTONOMOUS:
        raise ValueError(f"Unsupported codebook preset: {preset.value}")
    if state.codebook.codes or state.code_applications:
        raise ValueError(
            "Autonomous mode only starts a new/empty project; it cannot silently "
            "replace an approved codebook or prior applications"
        )
    return set_codebook_policy(
        state,
        CodebookPolicy(
            preset=CodebookPreset.AUTONOMOUS,
            new_code_policy=NewCodePolicy.ALLOW,
            application_mode=CodebookApplicationMode.EXHAUSTIVE,
        ),
    )


def import_native_seed(state: ProjectState, request: CodebookSeedRequest) -> CodebookSeedRead:
    """Validate and activate one native QC seed without partial state mutation."""
    _validate_native_seed_request(request)

    candidate = state.model_copy(deep=True)
    if candidate.code_applications:
        raise ValueError("Cannot replace an active seed after code applications exist")
    if candidate.codebook.codes:
        raise ValueError("Native seed import requires an empty active codebook")
    if candidate.config.codebook_policy is not None and candidate.config.codebook_policy.seeds:
        raise ValueError("Native seed import requires an empty policy seed list")

    imported = request.codebook.model_copy(deep=True)
    _validate_codebook(imported)
    for code in imported.codes:
        code.origin = CodeOrigin(
            seed_id=request.seed.id,
            kind=request.seed.kind,
            actor=request.seed.actor,
            created_at=request.seed.imported_at,
            upstream_code_id=code.id,
        )
    candidate.codebook = imported
    if candidate.config.codebook_policy is None:
        candidate.config.codebook_policy = CodebookPolicy(
            seeds=[request.seed],
            new_code_policy=NewCodePolicy.FORBID,
            application_mode=CodebookApplicationMode.EXHAUSTIVE,
        )
    else:
        candidate.config.codebook_policy.seeds.append(request.seed)
    candidate.stale_recode_required = False
    _replace_state(state, candidate)
    return CodebookSeedRead(
        seed=request.seed,
        imported_code_ids=[code.id for code in state.codebook.codes],
        active_codebook_sha256=codebook_sha256(state.codebook),
    )


def csv_seed_request(request: CodebookCsvImportRequest) -> CodebookSeedRequest:
    """Parse one strict CSV codebook into the native validated seed contract."""
    reader = csv.DictReader(StringIO(request.csv_text))
    required = {"id", "name"}
    allowed = {"id", "name", "description", "definition", "parent_id"}
    fieldnames = set(reader.fieldnames or [])
    if not required <= fieldnames or not fieldnames <= allowed:
        raise ValueError(
            "CSV codebook columns must be id,name and optional "
            "description,definition,parent_id"
        )
    rows = list(reader)
    if not rows:
        raise ValueError("CSV codebook requires at least one data row")
    codes = [
        Code(
            id=(row.get("id") or "").strip(),
            name=(row.get("name") or "").strip(),
            description=(row.get("description") or "").strip(),
            definition=(row.get("definition") or "").strip(),
            parent_id=(row.get("parent_id") or "").strip() or None,
        )
        for row in rows
    ]
    by_id = {code.id: code for code in codes}
    if len(by_id) != len(codes) or any(not code.id or not code.name for code in codes):
        raise ValueError("CSV codebook requires unique non-empty code IDs and names")

    def assign_level(code: Code, visiting: set[str]) -> int:
        if code.parent_id is None:
            return 0
        if code.id in visiting:
            raise ValueError("CSV codebook hierarchy contains a cycle")
        parent = by_id.get(code.parent_id)
        if parent is None:
            raise ValueError(f"CSV codebook code {code.id!r} has an unknown parent")
        visiting.add(code.id)
        code.level = assign_level(parent, visiting) + 1
        visiting.remove(code.id)
        return code.level

    for code in codes:
        code.level = assign_level(code, set())
    codebook = Codebook(created_by=Provenance.HUMAN, codes=codes)
    _validate_codebook(codebook)
    return CodebookSeedRequest(
        seed=CodebookSeedRecord(
            id=request.seed_id or str(uuid.uuid4()),
            kind=CodebookSeedKind.IMPORTED_NATIVE,
            actor=Provenance.HUMAN,
            source_label=request.source_label.strip(),
            codebook_sha256=codebook_sha256(codebook),
        ),
        codebook=codebook,
    )


def compose_native_seeds(
    state: ProjectState, request: CodebookSeedCompositionRequest
) -> CodebookSeedCompositionRead:
    """Activate a non-conflicting composition without silently choosing winners."""
    for seed_request in request.seeds:
        _validate_native_seed_request(seed_request)
    if len({item.seed.id for item in request.seeds}) != len(request.seeds):
        raise ValueError("Composed native seeds must have unique seed IDs")

    candidate = state.model_copy(deep=True)
    if candidate.code_applications:
        raise ValueError("Cannot compose seeds after code applications exist")
    if candidate.codebook.codes:
        raise ValueError("Native seed composition requires an empty active codebook")
    if candidate.config.codebook_policy is not None and candidate.config.codebook_policy.seeds:
        raise ValueError("Native seed composition requires an empty policy seed list")

    codes: list[Code] = []
    for seed_request in request.seeds:
        for source_code in seed_request.codebook.codes:
            code = source_code.model_copy(deep=True)
            code.origin = CodeOrigin(
                seed_id=seed_request.seed.id,
                kind=seed_request.seed.kind,
                actor=seed_request.seed.actor,
                created_at=seed_request.seed.imported_at,
                upstream_code_id=source_code.id,
            )
            codes.append(code)
    composed = Codebook(
        methodology=request.seeds[0].codebook.methodology,
        created_by=Provenance.SYSTEM,
        codes=codes,
    )
    _validate_codebook(composed)
    candidate.codebook = composed
    candidate.config.codebook_policy = CodebookPolicy(
        seeds=[item.seed for item in request.seeds],
        new_code_policy=NewCodePolicy.FORBID,
        application_mode=CodebookApplicationMode.EXHAUSTIVE,
    )
    candidate.stale_recode_required = False
    _replace_state(state, candidate)
    return CodebookSeedCompositionRead(
        seeds=[item.seed for item in request.seeds],
        imported_code_ids=[code.id for code in state.codebook.codes],
        active_codebook_sha256=codebook_sha256(state.codebook),
    )


def prepare_codebook_seed_merge_review(
    state: ProjectState, request: CodebookSeedMergeReviewCreateRequest
) -> CodebookSeedMergeReviewRead:
    """Persist an explicit conflict review without activating a codebook."""
    composition = request.composition
    _validate_composition_preconditions(state, composition)
    candidate = state.model_copy(deep=True)
    source_codes = _source_code_index(composition)
    items = _deterministic_conflicts(composition)
    known_pairs = {
        _conflict_pair_key(item.left_seed_id, item.left_code_id, item.right_seed_id, item.right_code_id)
        for item in items
    }
    for semantic_candidate in request.semantic_candidates:
        _validate_semantic_candidate(semantic_candidate, source_codes)
        pair_key = _conflict_pair_key(
            semantic_candidate.left_seed_id,
            semantic_candidate.left_code_id,
            semantic_candidate.right_seed_id,
            semantic_candidate.right_code_id,
        )
        if pair_key in known_pairs:
            continue
        known_pairs.add(pair_key)
        items.append(
            CodebookSeedConflictItem(
                left_seed_id=semantic_candidate.left_seed_id,
                left_code_id=semantic_candidate.left_code_id,
                right_seed_id=semantic_candidate.right_seed_id,
                right_code_id=semantic_candidate.right_code_id,
                reason=CodebookSeedConflictReason.SEMANTIC_OVERLAP,
                detector_id=semantic_candidate.detector_id,
                rationale=semantic_candidate.rationale,
            )
        )
    if not items:
        raise ValueError("No seed conflicts found; use compose-native for non-conflicting seeds")
    review = CodebookSeedMergeReview(
        seed_snapshots=[seed.model_copy(deep=True) for seed in composition.seeds],
        base_codebook_sha256=codebook_sha256(candidate.codebook),
        base_policy_sha256=codebook_policy_sha256(candidate.config.codebook_policy),
        items=items,
    )
    candidate.codebook_seed_merge_reviews.append(review)
    _replace_state(state, candidate)
    return _merge_review_read(state, review.id)


def resolve_codebook_seed_merge_item(
    state: ProjectState,
    review_id: str,
    item_id: str,
    request: CodebookSeedMergeResolutionRequest,
) -> CodebookSeedMergeReviewRead:
    """Record one human resolution without activating the candidate codebook."""
    candidate = state.model_copy(deep=True)
    review = _find_merge_review(candidate, review_id)
    if review.status != CodebookSeedMergeReviewStatus.DRAFT:
        raise ValueError("Seed merge review is no longer open for decisions")
    item = next((row for row in review.items if row.id == item_id), None)
    if item is None:
        raise ValueError("Seed merge conflict item was not found")
    if item.resolution is not None:
        raise ValueError("Seed merge conflict item already has a resolution")
    _validate_merge_resolution(item, request)
    item.resolution = CodebookSeedMergeResolution(**request.model_dump(mode="python"))
    if all(row.resolution is not None for row in review.items):
        review.status = CodebookSeedMergeReviewStatus.RESOLVED
        review.resolved_at = datetime.now().isoformat()
    _replace_state(state, candidate)
    return _merge_review_read(state, review_id)


def apply_codebook_seed_merge_review(
    state: ProjectState, review_id: str
) -> CodebookSeedMergeReviewRead:
    """Atomically activate the complete, validated result of a resolved review."""
    candidate = state.model_copy(deep=True)
    review = _find_merge_review(candidate, review_id)
    if review.status != CodebookSeedMergeReviewStatus.RESOLVED:
        raise ValueError("Seed merge review must be resolved before it can be applied")
    if codebook_sha256(candidate.codebook) != review.base_codebook_sha256:
        raise ValueError("Seed merge review is stale for the active codebook")
    if codebook_policy_sha256(candidate.config.codebook_policy) != review.base_policy_sha256:
        raise ValueError("Seed merge review is stale for the active codebook policy")
    _validate_composition_preconditions(
        candidate,
        CodebookSeedCompositionRequest(seeds=review.seed_snapshots),
    )
    for seed_request in review.seed_snapshots:
        _validate_native_seed_request(seed_request)

    final_codes = _resolved_seed_codes(review)
    composed = Codebook(
        methodology=review.seed_snapshots[0].codebook.methodology,
        created_by=Provenance.SYSTEM,
        codes=final_codes,
    )
    _validate_codebook(composed)
    candidate.codebook = composed
    candidate.config.codebook_policy = CodebookPolicy(
        seeds=[seed.seed for seed in review.seed_snapshots],
        new_code_policy=NewCodePolicy.FORBID,
        application_mode=CodebookApplicationMode.EXHAUSTIVE,
    )
    candidate.stale_recode_required = False
    review.status = CodebookSeedMergeReviewStatus.APPLIED
    review.applied_at = datetime.now().isoformat()
    _replace_state(state, candidate)
    return _merge_review_read(state, review_id)


def read_codebook_seed_merge_reviews(state: ProjectState) -> list[CodebookSeedMergeReviewRead]:
    """Return persisted merge reviews without changing project state."""
    return [_merge_review_read(state, review.id) for review in state.codebook_seed_merge_reviews]


def _validate_composition_preconditions(
    state: ProjectState, composition: CodebookSeedCompositionRequest
) -> None:
    for seed_request in composition.seeds:
        _validate_native_seed_request(seed_request)
    if len({item.seed.id for item in composition.seeds}) != len(composition.seeds):
        raise ValueError("Composed native seeds must have unique seed IDs")
    if state.code_applications:
        raise ValueError("Cannot compose seeds after code applications exist")
    if state.codebook.codes:
        raise ValueError("Native seed composition requires an empty active codebook")
    if state.config.codebook_policy is not None and state.config.codebook_policy.seeds:
        raise ValueError("Native seed composition requires an empty policy seed list")


def _source_code_index(
    composition: CodebookSeedCompositionRequest,
) -> dict[tuple[str, str], Code]:
    source_codes: dict[tuple[str, str], Code] = {}
    for seed_request in composition.seeds:
        for code in seed_request.codebook.codes:
            key = (seed_request.seed.id, code.id)
            if key in source_codes:
                raise ValueError("One seed cannot contain duplicate code IDs")
            source_codes[key] = code
    return source_codes


def _deterministic_conflicts(
    composition: CodebookSeedCompositionRequest,
) -> list[CodebookSeedConflictItem]:
    rows = [
        (seed_request.seed.id, code)
        for seed_request in composition.seeds
        for code in seed_request.codebook.codes
    ]
    conflicts: list[CodebookSeedConflictItem] = []
    for index, (left_seed_id, left_code) in enumerate(rows):
        for right_seed_id, right_code in rows[index + 1 :]:
            if left_seed_id == right_seed_id:
                continue
            if left_code.id == right_code.id:
                reason = CodebookSeedConflictReason.DUPLICATE_ID
                rationale = f"Both source seeds use code ID {left_code.id!r}."
            elif left_code.name.casefold() == right_code.name.casefold():
                reason = CodebookSeedConflictReason.DUPLICATE_NAME
                rationale = f"Both source seeds use normalized code name {left_code.name!r}."
            else:
                continue
            conflicts.append(
                CodebookSeedConflictItem(
                    left_seed_id=left_seed_id,
                    left_code_id=left_code.id,
                    right_seed_id=right_seed_id,
                    right_code_id=right_code.id,
                    reason=reason,
                    detector_id="deterministic-native-conflict-v1",
                    rationale=rationale,
                )
            )
    return conflicts


def _validate_semantic_candidate(
    candidate: CodebookSemanticConflictCandidate,
    source_codes: dict[tuple[str, str], Code],
) -> None:
    left_key = (candidate.left_seed_id, candidate.left_code_id)
    right_key = (candidate.right_seed_id, candidate.right_code_id)
    if candidate.left_seed_id == candidate.right_seed_id:
        raise ValueError("Semantic conflict candidates must compare two different seeds")
    if left_key not in source_codes or right_key not in source_codes:
        raise ValueError("Semantic conflict candidate references an unknown source code")
    if left_key == right_key:
        raise ValueError("Semantic conflict candidate cannot compare one source code to itself")


def _conflict_pair_key(
    left_seed_id: str, left_code_id: str, right_seed_id: str, right_code_id: str
) -> tuple[tuple[str, str], tuple[str, str]]:
    return tuple(sorted(((left_seed_id, left_code_id), (right_seed_id, right_code_id))))


def _validate_merge_resolution(
    item: CodebookSeedConflictItem, request: CodebookSeedMergeResolutionRequest
) -> None:
    if request.action == CodebookSeedConflictAction.KEEP_BOTH and item.reason in {
        CodebookSeedConflictReason.DUPLICATE_ID,
        CodebookSeedConflictReason.DUPLICATE_NAME,
    }:
        raise ValueError("keep_both is invalid for duplicate code IDs or names")
    if request.action != CodebookSeedConflictAction.MERGE_INTO_NEW:
        return
    assert request.replacement_code is not None
    expected_keys = {
        f"{item.left_seed_id}:{item.left_code_id}",
        f"{item.right_seed_id}:{item.right_code_id}",
    }
    if set(request.source_to_result_code_ids) != expected_keys:
        raise ValueError("merge_into_new must map both conflict source codes exactly once")
    if set(request.source_to_result_code_ids.values()) != {request.replacement_code.id}:
        raise ValueError("merge_into_new mappings must point to the replacement code ID")


def _resolved_seed_codes(review: CodebookSeedMergeReview) -> list[Code]:
    sources = _source_code_index(CodebookSeedCompositionRequest(seeds=review.seed_snapshots))
    excluded: set[tuple[str, str]] = set()
    replacements: list[Code] = []
    for item in review.items:
        resolution = item.resolution
        if resolution is None:
            raise ValueError("Seed merge review contains an unresolved conflict")
        left_key = (item.left_seed_id, item.left_code_id)
        right_key = (item.right_seed_id, item.right_code_id)
        if resolution.action == CodebookSeedConflictAction.KEEP_LEFT:
            excluded.add(right_key)
        elif resolution.action == CodebookSeedConflictAction.KEEP_RIGHT:
            excluded.add(left_key)
        elif resolution.action == CodebookSeedConflictAction.MERGE_INTO_NEW:
            excluded.update({left_key, right_key})
            replacement = resolution.replacement_code.model_copy(deep=True)
            replacement.provenance = Provenance.HUMAN
            replacement.origin = CodeOrigin(
                seed_id=f"merge-review:{review.id}",
                kind=CodebookSeedKind.MERGE_REVIEW,
                actor=Provenance.HUMAN,
                created_at=resolution.decided_at,
                upstream_code_id=replacement.id,
            )
            replacements.append(replacement)
    retained: list[Code] = []
    for seed_request in review.seed_snapshots:
        for source_code in seed_request.codebook.codes:
            key = (seed_request.seed.id, source_code.id)
            if key in excluded:
                continue
            code = source_code.model_copy(deep=True)
            code.origin = CodeOrigin(
                seed_id=seed_request.seed.id,
                kind=seed_request.seed.kind,
                actor=seed_request.seed.actor,
                created_at=seed_request.seed.imported_at,
                upstream_code_id=source_code.id,
            )
            retained.append(code)
    return [*retained, *replacements]


def _find_merge_review(state: ProjectState, review_id: str) -> CodebookSeedMergeReview:
    review = next((row for row in state.codebook_seed_merge_reviews if row.id == review_id), None)
    if review is None:
        raise ValueError("Seed merge review was not found")
    return review


def _merge_review_read(state: ProjectState, review_id: str) -> CodebookSeedMergeReviewRead:
    return CodebookSeedMergeReviewRead(
        review=_find_merge_review(state, review_id),
        active_codebook_sha256=codebook_sha256(state.codebook),
        stale_recode_required=state.stale_recode_required,
    )


def _validate_native_seed_request(request: CodebookSeedRequest) -> None:
    if request.seed.kind not in {
        CodebookSeedKind.HUMAN,
        CodebookSeedKind.IMPORTED_NATIVE,
        CodebookSeedKind.TEMPLATE,
    }:
        raise ValueError("Native seed import requires human, imported_native, or template kind")
    supplied_hash = codebook_sha256(request.codebook)
    if request.seed.codebook_sha256 != supplied_hash:
        raise ValueError("Native seed hash does not match the supplied codebook")


def active_frozen_codebook(state: ProjectState) -> Codebook | None:
    """Return the active codebook only for the new exhaustive closed route."""
    policy = state.config.codebook_policy
    if policy is None or policy.application_mode.value != "exhaustive":
        return None
    if policy.new_code_policy not in {
        NewCodePolicy.FORBID,
        NewCodePolicy.HUMAN_ONLY,
        NewCodePolicy.PROPOSE_FOR_REVIEW,
    }:
        return None
    if not state.codebook.codes:
        raise ValueError("Frozen codebook policy has no active codes")
    _validate_codebook(state.codebook)
    return state.codebook.model_copy(deep=True)


def record_codebook_proposals(
    state: ProjectState, candidates: list[Code], *, trace_id: str, model_name: str
) -> list[CodebookProposal]:
    """Store validated LLM suggestions without changing the active codebook."""
    policy = state.config.codebook_policy
    if policy is None or policy.new_code_policy != NewCodePolicy.PROPOSE_FOR_REVIEW:
        raise ValueError("Codebook proposals require propose_for_review policy")
    if not trace_id.strip() or not model_name.strip():
        raise ValueError("Codebook proposals require trace and model identity")
    candidate_state = state.model_copy(deep=True)
    known_by_id = {code.id: code for code in candidate_state.codebook.codes}
    known_names = {code.name.casefold(): code.id for code in candidate_state.codebook.codes}
    for pending in candidate_state.pending_codebook_proposals:
        for known in [pending.code, *pending.dependent_codes]:
            known_by_id[known.id] = known
            known_names[known.name.casefold()] = known.id

    novel_candidates: list[Code] = []
    for code in candidates:
        known = known_by_id.get(code.id)
        if known is not None:
            if _proposal_code_payload(known) == _proposal_code_payload(code):
                continue
            raise ValueError("Codebook proposal conflicts with an existing code ID")
        known_id = known_names.get(code.name.casefold())
        if known_id is not None:
            raise ValueError("Codebook proposal conflicts with an existing code name")
        novel_candidates.append(code)

    if not novel_candidates:
        return []
    candidate_by_id = {code.id: code for code in novel_candidates}
    if len(candidate_by_id) != len(novel_candidates):
        raise ValueError("Codebook proposals must have unique code IDs")
    proposals: list[CodebookProposal] = []
    active_ids = {code.id for code in candidate_state.codebook.codes}
    for code in novel_candidates:
        if not code.id or not code.name:
            raise ValueError("Codebook proposals require non-empty code IDs and names")
        if code.parent_id is not None and code.parent_id not in {
            *active_ids,
            *candidate_by_id,
        }:
            raise ValueError("Codebook proposal parent must be active or proposed")

    _validate_codebook(
        Codebook(codes=[*candidate_state.codebook.codes, *novel_candidates])
    )
    children_by_parent: dict[str, list[Code]] = {}
    roots = [
        code for code in novel_candidates
        if code.parent_id is None or code.parent_id in active_ids
    ]
    if not roots:
        raise ValueError("Codebook proposals require at least one active-parent root")
    for code in novel_candidates:
        if code.parent_id in candidate_by_id:
            children_by_parent.setdefault(code.parent_id, []).append(code)

    def proposal_code(code: Code) -> Code:
        proposed = code.model_copy(deep=True)
        proposed.origin = CodeOrigin(
            seed_id=f"proposal:{trace_id}", kind=CodebookSeedKind.LLM_DISCOVERY,
            actor=Provenance.LLM, model_name=model_name, upstream_code_id=proposed.id,
        )
        return proposed

    def descendants(root: Code) -> list[Code]:
        rows: list[Code] = []
        for child in children_by_parent.get(root.id, []):
            rows.append(proposal_code(child))
            rows.extend(descendants(child))
        return rows

    for root in roots:
        proposals.append(CodebookProposal(
            code=proposal_code(root),
            dependent_codes=descendants(root),
            seed_codebook_version=candidate_state.codebook.version,
            source_trace_id=trace_id,
            model_name=model_name,
        ))
    candidate_state.pending_codebook_proposals.extend(proposals)
    _replace_state(state, candidate_state)
    return proposals


def _proposal_code_payload(code: Code) -> dict:
    """Compare proposed and active codes without volatile proposal provenance."""
    return code.model_dump(mode="json", exclude={"origin"})


def decide_codebook_proposal(
    state: ProjectState, proposal_id: str, request: CodebookProposalDecisionRequest
) -> CodebookProposal:
    """Approve or reject an inactive proposal with stale-recode protection."""
    candidate = state.model_copy(deep=True)
    proposal = next((item for item in candidate.pending_codebook_proposals if item.id == proposal_id), None)
    if proposal is None:
        raise ValueError("Codebook proposal was not found")
    if proposal.status != CodebookProposalStatus.PROPOSED:
        raise ValueError("Codebook proposal already has a decision")
    if request.action == "reject":
        proposal.status = CodebookProposalStatus.REJECTED
    else:
        if proposal.seed_codebook_version != candidate.codebook.version:
            raise ValueError("Codebook proposal is stale for the active codebook version")
        additions = [proposal.code, *proposal.dependent_codes]
        _validate_codebook(Codebook(codes=[*candidate.codebook.codes, *additions]))
        candidate.codebook_history.append(candidate.codebook.model_copy(deep=True))
        candidate.codebook.codes.extend(additions)
        candidate.codebook.version += 1
        proposal.status = CodebookProposalStatus.APPROVED
        candidate.stale_recode_required = bool(candidate.code_applications)
    proposal.decision_rationale = request.rationale.strip()
    proposal.decided_at = datetime.now().isoformat()
    _replace_state(state, candidate)
    return next(item for item in state.pending_codebook_proposals if item.id == proposal_id)


def _validate_codebook(codebook: Codebook) -> None:
    code_ids = [code.id.strip() for code in codebook.codes]
    names = [code.name.strip().casefold() for code in codebook.codes]
    if not code_ids or any(not value for value in code_ids):
        raise ValueError("Native codebook requires non-empty code IDs")
    if len(set(code_ids)) != len(code_ids):
        raise ValueError("Native codebook code IDs must be unique")
    if any(not value for value in names) or len(set(names)) != len(names):
        raise ValueError("Native codebook code names must be unique and non-empty")
    by_id = {code.id: code for code in codebook.codes}
    for code in codebook.codes:
        if code.parent_id is not None and code.parent_id not in by_id:
            raise ValueError(f"Native codebook code {code.id!r} has an unknown parent")

    visiting: set[str] = set()
    visited: set[str] = set()

    def level_for(code: Code) -> int:
        if code.id in visiting:
            raise ValueError("Native codebook hierarchy contains a cycle")
        if code.id in visited:
            return code.level
        visiting.add(code.id)
        expected = 0 if code.parent_id is None else level_for(by_id[code.parent_id]) + 1
        if code.level != expected:
            raise ValueError(
                f"Native codebook code {code.id!r} level does not match its parent"
            )
        visiting.remove(code.id)
        visited.add(code.id)
        return code.level

    for code in codebook.codes:
        level_for(code)


def _replace_state(target: ProjectState, source: ProjectState) -> None:
    """Apply a fully validated candidate state without partial field mutation."""
    for field_name in ProjectState.model_fields:
        setattr(target, field_name, getattr(source, field_name))
    target.touch()
