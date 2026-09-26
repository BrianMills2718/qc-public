"""Deterministic contracts for Plan #332 Slice 1 closed-codebook behavior."""

from __future__ import annotations

import pytest

from qc_clean.core.codebook_policy import (
    active_frozen_codebook,
    apply_codebook_preset,
    codebook_sha256,
    compose_native_seeds,
    csv_seed_request,
    decide_codebook_proposal,
    import_native_seed,
    record_codebook_proposals,
    policy_read,
)
from qc_clean.core.thematic_coverage import (
    PrimaryCodingUnit,
    run_frozen_codebook_application_async,
)
from qc_clean.schemas.analysis_schemas import (
    ThematicCoverageBatchResponse,
    ThematicCoverageIndexDecision,
)
from qc_clean.schemas.domain import (
    Code,
    CodeApplication,
    Codebook,
    CodebookSeedKind,
    CodebookSeedConflictAction,
    CodebookSeedMergeResolutionRequest,
    CodebookSeedMergeReviewCreateRequest,
    CodebookSeedCompositionRequest,
    CodebookCsvImportRequest,
    CodebookSeedRecord,
    CodebookSeedRequest,
    CodebookSemanticConflictCandidate,
    CodebookPolicy,
    CodebookProposalDecisionRequest,
    NewCodePolicy,
    ProjectState,
    Provenance,
)
from qc_clean.core.codebook_policy import (
    apply_codebook_seed_merge_review,
    prepare_codebook_seed_merge_review,
    resolve_codebook_seed_merge_item,
)


def _codebook() -> Codebook:
    return Codebook(
        codes=[
            Code(id="TRUST", name="Trust", level=0, definition="Trust in a system."),
            Code(
                id="TRUST_HIGH",
                name="High trust",
                parent_id="TRUST",
                level=1,
                definition="Explicit high trust.",
            ),
        ]
    )


def _request(codebook: Codebook) -> CodebookSeedRequest:
    return CodebookSeedRequest(
        seed=CodebookSeedRecord(
            id="seed-human-1",
            kind=CodebookSeedKind.HUMAN,
            actor=Provenance.HUMAN,
            source_label="researcher-authored fixture",
            codebook_sha256=codebook_sha256(codebook),
        ),
        codebook=codebook,
    )


def test_native_seed_round_trips_origin_and_defaults_to_closed_exhaustive() -> None:
    state = ProjectState(id="policy-project")
    result = import_native_seed(state, _request(_codebook()))

    assert result.imported_code_ids == ["TRUST", "TRUST_HIGH"]
    assert state.config.codebook_policy is not None
    assert state.config.codebook_policy.new_code_policy.value == "forbid"
    assert state.config.codebook_policy.application_mode.value == "exhaustive"
    assert all(code.origin is not None for code in state.codebook.codes)
    assert active_frozen_codebook(state) is not None
    assert policy_read(state).active_codebook_sha256 == codebook_sha256(state.codebook)


def test_invalid_native_seed_does_not_mutate_state() -> None:
    state = ProjectState(id="policy-project")
    invalid = _codebook()
    invalid.codes[1].parent_id = "MISSING"

    with pytest.raises(ValueError, match="hash does not match|unknown parent"):
        import_native_seed(state, _request(invalid))

    assert state.codebook.codes == []
    assert state.config.codebook_policy is None


def test_native_template_composition_preserves_origins_and_rejects_conflicts() -> None:
    state = ProjectState(id="composition-project")
    template_codebook = Codebook(codes=[Code(id="CONCERN", name="Concern", level=0)])
    template_request = CodebookSeedRequest(
        seed=CodebookSeedRecord(
            id="seed-template-1",
            kind=CodebookSeedKind.TEMPLATE,
            actor=Provenance.HUMAN,
            source_label="researcher template",
            codebook_sha256=codebook_sha256(template_codebook),
        ),
        codebook=template_codebook,
    )
    result = compose_native_seeds(
        state,
        CodebookSeedCompositionRequest(seeds=[_request(_codebook()), template_request]),
    )
    assert result.imported_code_ids == ["TRUST", "TRUST_HIGH", "CONCERN"]
    assert [seed.kind.value for seed in state.config.codebook_policy.seeds] == [
        "human",
        "template",
    ]
    assert state.codebook.get_code("CONCERN").origin.seed_id == "seed-template-1"

    conflict_state = ProjectState(id="composition-conflict-project")
    conflicting = Codebook(codes=[Code(id="TRUST", name="Trust duplicate", level=0)])
    conflict_request = CodebookSeedRequest(
        seed=CodebookSeedRecord(
            id="seed-conflict",
            kind=CodebookSeedKind.TEMPLATE,
            actor=Provenance.HUMAN,
            source_label="conflicting template",
            codebook_sha256=codebook_sha256(conflicting),
        ),
        codebook=conflicting,
    )
    with pytest.raises(ValueError, match="unique"):
        compose_native_seeds(
            conflict_state,
            CodebookSeedCompositionRequest(seeds=[_request(_codebook()), conflict_request]),
        )
    assert conflict_state.codebook.codes == []


def _merge_review_request(
    *, duplicate_id: bool = False, include_extra: bool = False,
) -> CodebookSeedMergeReviewCreateRequest:
    human = Codebook(codes=[
        Code(
            id="JOB_INSECURITY",
            name="Job insecurity",
            definition="Fear that work will disappear or become unstable.",
            level=0,
        )
    ])
    imported_codes = [Code(
        id="JOB_INSECURITY" if duplicate_id else "AUTOMATION_ANXIETY",
        name="Automation anxiety",
        definition="Concern that automation will threaten employment.",
        level=0,
    )]
    if include_extra:
        imported_codes.append(Code(id="EXTRA", name="Extra", level=0))
    imported = Codebook(codes=imported_codes)
    human_seed = CodebookSeedRequest(
        seed=CodebookSeedRecord(
            id="human-seed",
            kind=CodebookSeedKind.HUMAN,
            actor=Provenance.HUMAN,
            source_label="researcher fixture",
            codebook_sha256=codebook_sha256(human),
        ),
        codebook=human,
    )
    imported_seed = CodebookSeedRequest(
        seed=CodebookSeedRecord(
            id="imported-seed",
            kind=CodebookSeedKind.IMPORTED_NATIVE,
            actor=Provenance.HUMAN,
            source_label="imported fixture",
            codebook_sha256=codebook_sha256(imported),
        ),
        codebook=imported,
    )
    return CodebookSeedMergeReviewCreateRequest(
        composition=CodebookSeedCompositionRequest(seeds=[human_seed, imported_seed]),
        semantic_candidates=[] if duplicate_id else [
            CodebookSemanticConflictCandidate(
                left_seed_id="human-seed",
                left_code_id="JOB_INSECURITY",
                right_seed_id="imported-seed",
                right_code_id="AUTOMATION_ANXIETY",
                detector_id="deterministic-fixture-detector-v1",
                rationale="Both codes describe employment threat from automation.",
            )
        ],
    )


def test_semantic_seed_merge_review_resolves_and_activates_atomically() -> None:
    state = ProjectState(id="semantic-merge-project")
    prepared = prepare_codebook_seed_merge_review(state, _merge_review_request())

    review = prepared.review
    assert review.status.value == "draft"
    assert review.items[0].reason.value == "semantic_overlap"
    assert state.codebook.codes == []
    item = review.items[0]
    resolved = resolve_codebook_seed_merge_item(
        state,
        review.id,
        item.id,
        CodebookSeedMergeResolutionRequest(
            action=CodebookSeedConflictAction.MERGE_INTO_NEW,
            actor="researcher@example.test",
            rationale="Use one clearer umbrella code.",
            replacement_code=Code(
                id="AUTOMATION_INSECURITY",
                name="Automation insecurity",
                definition="Employment insecurity attributed to automation.",
                level=0,
            ),
            source_to_result_code_ids={
                "human-seed:JOB_INSECURITY": "AUTOMATION_INSECURITY",
                "imported-seed:AUTOMATION_ANXIETY": "AUTOMATION_INSECURITY",
            },
        ),
    )
    assert resolved.review.status.value == "resolved"
    assert state.codebook.codes == []

    applied = apply_codebook_seed_merge_review(state, review.id)
    assert applied.review.status.value == "applied"
    assert [code.id for code in state.codebook.codes] == ["AUTOMATION_INSECURITY"]
    assert state.codebook.codes[0].origin.kind.value == "merge_review"
    assert [seed.id for seed in state.config.codebook_policy.seeds] == [
        "human-seed",
        "imported-seed",
    ]
    reloaded = ProjectState.model_validate_json(state.model_dump_json())
    assert reloaded.codebook_seed_merge_reviews[0].items[0].resolution.actor == "researcher@example.test"


def test_seed_merge_review_rejects_unresolved_or_stale_apply_without_mutation() -> None:
    state = ProjectState(id="semantic-merge-negative")
    review = prepare_codebook_seed_merge_review(state, _merge_review_request()).review
    before_unresolved = state.model_dump(mode="json")
    with pytest.raises(ValueError, match="resolved"):
        apply_codebook_seed_merge_review(state, review.id)
    assert state.model_dump(mode="json") == before_unresolved

    resolve_codebook_seed_merge_item(
        state,
        review.id,
        review.items[0].id,
        CodebookSeedMergeResolutionRequest(
            action=CodebookSeedConflictAction.MERGE_INTO_NEW,
            actor="researcher@example.test",
            rationale="Resolve before stale-state check.",
            replacement_code=Code(
                id="AUTOMATION_INSECURITY",
                name="Automation insecurity",
                level=0,
            ),
            source_to_result_code_ids={
                "human-seed:JOB_INSECURITY": "AUTOMATION_INSECURITY",
                "imported-seed:AUTOMATION_ANXIETY": "AUTOMATION_INSECURITY",
            },
        ),
    )
    state.codebook = Codebook(codes=[Code(id="OTHER", name="Other", level=0)])
    before_stale = state.model_dump(mode="json")
    with pytest.raises(ValueError, match="stale"):
        apply_codebook_seed_merge_review(state, review.id)
    assert state.model_dump(mode="json") == before_stale


def test_seed_merge_review_rejects_keep_both_for_duplicate_id() -> None:
    state = ProjectState(id="duplicate-seed-merge")
    review = prepare_codebook_seed_merge_review(
        state, _merge_review_request(duplicate_id=True)
    ).review
    before = state.model_dump(mode="json")
    with pytest.raises(ValueError, match="keep_both"):
        resolve_codebook_seed_merge_item(
            state,
            review.id,
            review.items[0].id,
            CodebookSeedMergeResolutionRequest(
                action=CodebookSeedConflictAction.KEEP_BOTH,
                actor="researcher@example.test",
                rationale="Try to retain both.",
            ),
        )
    assert state.model_dump(mode="json") == before


def _resolve_semantic_review(state: ProjectState, replacement_code: Code, *, include_extra=False):
    review = prepare_codebook_seed_merge_review(
        state, _merge_review_request(include_extra=include_extra)
    ).review
    resolve_codebook_seed_merge_item(
        state,
        review.id,
        review.items[0].id,
        CodebookSeedMergeResolutionRequest(
            action=CodebookSeedConflictAction.MERGE_INTO_NEW,
            actor="researcher@example.test",
            rationale="Fixture resolution.",
            replacement_code=replacement_code,
            source_to_result_code_ids={
                "human-seed:JOB_INSECURITY": replacement_code.id,
                "imported-seed:AUTOMATION_ANXIETY": replacement_code.id,
            },
        ),
    )
    return review


@pytest.mark.parametrize(
    ("replacement", "include_extra", "message"),
    [
        (Code(id="EXTRA", name="Replacement", level=0), True, "unique"),
        (Code(id="MERGED", name="Merged", parent_id="MISSING", level=1), False, "unknown parent"),
        (Code(id="MERGED", name="Merged", parent_id="MERGED", level=1), False, "cycle"),
    ],
)
def test_invalid_merged_codebook_fails_without_partial_activation(
    replacement, include_extra, message
) -> None:
    state = ProjectState(id="invalid-merged-codebook")
    review = _resolve_semantic_review(state, replacement, include_extra=include_extra)
    before = state.model_dump(mode="json")
    with pytest.raises(ValueError, match=message):
        apply_codebook_seed_merge_review(state, review.id)
    assert state.model_dump(mode="json") == before


def test_changed_seed_hash_or_unknown_semantic_source_fails_without_mutation() -> None:
    state = ProjectState(id="changed-seed-hash")
    review = _resolve_semantic_review(
        state, Code(id="MERGED", name="Merged", level=0)
    )
    state.codebook_seed_merge_reviews[0].seed_snapshots[0].seed.codebook_sha256 = "changed"
    before_hash_failure = state.model_dump(mode="json")
    with pytest.raises(ValueError, match="hash"):
        apply_codebook_seed_merge_review(state, review.id)
    assert state.model_dump(mode="json") == before_hash_failure

    unknown_state = ProjectState(id="unknown-semantic-source")
    invalid_request = _merge_review_request()
    invalid_request.semantic_candidates[0].right_code_id = "MISSING"
    before_unknown = unknown_state.model_dump(mode="json")
    with pytest.raises(ValueError, match="unknown source code"):
        prepare_codebook_seed_merge_review(unknown_state, invalid_request)
    assert unknown_state.model_dump(mode="json") == before_unknown


def test_csv_seed_adapter_calculates_levels_and_rejects_unknown_parent() -> None:
    parsed = csv_seed_request(
        CodebookCsvImportRequest(
            csv_text=(
                "id,name,description,definition,parent_id\n"
                "TRUST,Trust,Trust in tool,Expressions of trust,\n"
                "TRUST_HIGH,High trust,Strong trust,Explicit high trust,TRUST\n"
            ),
            source_label="initial-codebook.csv",
            seed_id="csv-seed",
        )
    )
    assert [code.level for code in parsed.codebook.codes] == [0, 1]
    assert parsed.seed.kind == CodebookSeedKind.IMPORTED_NATIVE

    with pytest.raises(ValueError, match="unknown parent"):
        csv_seed_request(
            CodebookCsvImportRequest(
                csv_text="id,name,parent_id\nORPHAN,Orphan,MISSING\n",
                source_label="invalid.csv",
            )
        )


def test_autonomous_preset_is_explicit_and_does_not_replace_existing_work() -> None:
    state = ProjectState(id="autonomous-project")
    result = apply_codebook_preset(state, "autonomous")

    assert result.policy is not None
    assert result.policy.preset.value == "autonomous"
    assert result.policy.new_code_policy.value == "allow"
    assert result.policy.application_mode.value == "exhaustive"

    import_native_seed(state, _request(_codebook()))
    with pytest.raises(ValueError, match="only starts a new/empty project"):
        apply_codebook_preset(state, "autonomous")


def test_hybrid_proposals_stay_inactive_until_approved_and_mark_recode_stale() -> None:
    state = ProjectState(id="hybrid-project")
    import_native_seed(state, _request(_codebook()))
    state.config.codebook_policy = CodebookPolicy(
        seeds=list(state.config.codebook_policy.seeds),
        new_code_policy=NewCodePolicy.PROPOSE_FOR_REVIEW,
        application_mode="exhaustive",
    )
    state.code_applications.append(CodeApplication(code_id="TRUST", doc_id="doc", quote_text="x"))
    proposals = record_codebook_proposals(
        state,
        [Code(id="CONCERN", name="Concern", level=0)],
        trace_id="test/hybrid",
        model_name="deterministic-test-double",
    )
    assert [code.id for code in state.codebook.codes] == ["TRUST", "TRUST_HIGH"]
    decided = decide_codebook_proposal(
        state, proposals[0].id, CodebookProposalDecisionRequest(action="approve")
    )
    assert decided.status.value == "approved"
    assert [code.id for code in state.codebook.codes][-1] == "CONCERN"
    assert state.stale_recode_required is True


def test_recording_identical_hybrid_proposals_is_idempotent() -> None:
    state = ProjectState(id="hybrid-idempotent-project")
    import_native_seed(state, _request(_codebook()))
    state.config.codebook_policy = CodebookPolicy(
        seeds=list(state.config.codebook_policy.seeds),
        new_code_policy=NewCodePolicy.PROPOSE_FOR_REVIEW,
        application_mode="exhaustive",
    )
    candidates = [Code(id="CONCERN", name="Concern", level=0)]
    first = record_codebook_proposals(
        state,
        candidates,
        trace_id="test/hybrid-idempotent",
        model_name="deterministic-test-double",
    )
    second = record_codebook_proposals(
        state,
        candidates,
        trace_id="test/hybrid-idempotent-replay",
        model_name="deterministic-test-double",
    )
    assert len(first) == 1
    assert second == []
    assert len(state.pending_codebook_proposals) == 1


def test_hybrid_proposal_promotes_a_complete_candidate_subtree_atomically() -> None:
    state = ProjectState(id="hybrid-hierarchy-project")
    import_native_seed(state, _request(_codebook()))
    state.config.codebook_policy = CodebookPolicy(
        seeds=list(state.config.codebook_policy.seeds),
        new_code_policy=NewCodePolicy.PROPOSE_FOR_REVIEW,
        application_mode="exhaustive",
    )
    proposals = record_codebook_proposals(
        state,
        [
            Code(id="CONCERN", name="Concern", level=0),
            Code(
                id="CONCERN_PRIVACY",
                name="Privacy concern",
                parent_id="CONCERN",
                level=1,
            ),
        ],
        trace_id="test/hybrid-hierarchy",
        model_name="deterministic-test-double",
    )
    assert len(proposals) == 1
    assert [code.id for code in proposals[0].dependent_codes] == ["CONCERN_PRIVACY"]

    decide_codebook_proposal(
        state, proposals[0].id, CodebookProposalDecisionRequest(action="approve")
    )
    assert [code.id for code in state.codebook.codes][-2:] == [
        "CONCERN",
        "CONCERN_PRIVACY",
    ]


def test_stale_hybrid_proposal_can_be_rejected_but_not_approved() -> None:
    state = ProjectState(id="hybrid-stale-project")
    import_native_seed(state, _request(_codebook()))
    state.config.codebook_policy = CodebookPolicy(
        seeds=list(state.config.codebook_policy.seeds),
        new_code_policy=NewCodePolicy.PROPOSE_FOR_REVIEW,
        application_mode="exhaustive",
    )
    first, second = record_codebook_proposals(
        state,
        [
            Code(id="CONCERN", name="Concern", level=0),
            Code(id="SUPPORT", name="Support", level=0),
        ],
        trace_id="test/hybrid-stale",
        model_name="deterministic-test-double",
    )
    decide_codebook_proposal(
        state, first.id, CodebookProposalDecisionRequest(action="approve")
    )
    with pytest.raises(ValueError, match="stale"):
        decide_codebook_proposal(
            state, second.id, CodebookProposalDecisionRequest(action="approve")
        )
    rejected = decide_codebook_proposal(
        state, second.id, CodebookProposalDecisionRequest(action="reject")
    )
    assert rejected.status.value == "rejected"


@pytest.mark.asyncio
async def test_frozen_application_rejects_unknown_code_and_never_discovers() -> None:
    units = [
        PrimaryCodingUnit("unit-1", "doc-1", "Trust is high.", 0, 14),
        PrimaryCodingUnit("unit-2", "doc-1", "No judgement.", 15, 28),
    ]

    async def selector(**_kwargs):
        return ThematicCoverageBatchResponse(
            decisions=[
                ThematicCoverageIndexDecision(target_index=0, code_ids=["TRUST_HIGH"]),
                ThematicCoverageIndexDecision(target_index=1, code_ids=[]),
            ]
        )

    result = await run_frozen_codebook_application_async(
        units,
        codebook=_codebook(),
        source_sha256="source-hash",
        model_name="deterministic-test-double",
        trace_id="test/closed-codebook",
        max_budget=0,
        application_selector=selector,
    )

    assert [decision.code_ids for decision in result.decisions] == [["TRUST_HIGH"], []]
    assert result.run_report["discovery_executed"] is False

    async def unknown_selector(**_kwargs):
        return ThematicCoverageBatchResponse(
            decisions=[
                ThematicCoverageIndexDecision(target_index=0, code_ids=["UNKNOWN"]),
                ThematicCoverageIndexDecision(target_index=1, code_ids=[]),
            ]
        )

    with pytest.raises(ValueError, match="unknown code IDs"):
        await run_frozen_codebook_application_async(
            units,
            codebook=_codebook(),
            source_sha256="source-hash",
            model_name="deterministic-test-double",
            trace_id="test/closed-codebook-invalid",
            max_budget=0,
            application_selector=unknown_selector,
        )


@pytest.mark.asyncio
async def test_frozen_application_repairs_one_semantic_batch_failure() -> None:
    units = [PrimaryCodingUnit("unit-1", "doc-1", "Trust is high.", 0, 14)]
    prompts: list[str] = []

    async def selector(**kwargs):
        prompts.append(kwargs["prompt"])
        if len(prompts) == 1:
            return ThematicCoverageBatchResponse(
                decisions=[
                    ThematicCoverageIndexDecision(
                        target_index=0, code_ids=["NOT_A_CODE"]
                    )
                ]
            )
        return ThematicCoverageBatchResponse(
            decisions=[
                ThematicCoverageIndexDecision(target_index=0, code_ids=["TRUST_HIGH"])
            ]
        )

    result = await run_frozen_codebook_application_async(
        units,
        codebook=_codebook(),
        source_sha256="source-hash",
        model_name="deterministic-test-double",
        trace_id="test/semantic-repair",
        max_budget=0,
        application_selector=selector,
    )

    assert len(prompts) == 2
    assert "SEMANTIC VALIDATION FAILURE" in prompts[1]
    assert result.run_report["semantic_repair_count"] == 1
    assert result.decisions[0].code_ids == ["TRUST_HIGH"]


@pytest.mark.asyncio
async def test_frozen_checkpoint_rejects_codebook_or_policy_identity_changes(tmp_path) -> None:
    units = [PrimaryCodingUnit("unit-1", "doc-1", "Trust is high.", 0, 14)]
    checkpoint = tmp_path / "frozen.json"

    async def selector(**_kwargs):
        return ThematicCoverageBatchResponse(
            decisions=[ThematicCoverageIndexDecision(target_index=0, code_ids=["TRUST"])]
        )

    await run_frozen_codebook_application_async(
        units,
        codebook=_codebook(),
        source_sha256="source-hash",
        model_name="deterministic-test-double",
        trace_id="test/frozen-checkpoint",
        max_budget=0,
        checkpoint_file=checkpoint,
        policy_sha256="policy-a",
        application_selector=selector,
    )

    async def should_not_run(**_kwargs):
        raise AssertionError("matching frozen checkpoint should resume without a call")

    resumed = await run_frozen_codebook_application_async(
        units,
        codebook=_codebook(),
        source_sha256="source-hash",
        model_name="deterministic-test-double",
        trace_id="test/frozen-checkpoint-resume",
        max_budget=0,
        checkpoint_file=checkpoint,
        policy_sha256="policy-a",
        application_selector=should_not_run,
    )
    assert resumed.run_report["resumed_decision_count"] == 1
    assert list(resumed.run_report["batch_prompt_hashes"]) == ["batch-001"]

    with pytest.raises(ValueError, match="metadata does not match"):
        await run_frozen_codebook_application_async(
            units,
            codebook=_codebook(),
            source_sha256="source-hash",
            model_name="deterministic-test-double",
            trace_id="test/frozen-checkpoint-policy-change",
            max_budget=0,
            checkpoint_file=checkpoint,
            policy_sha256="policy-b",
            application_selector=should_not_run,
        )
