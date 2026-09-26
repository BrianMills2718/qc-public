from __future__ import annotations

import hashlib

import pytest

from scripts.run_public_relationship_discovery import (
    build_focal_screen_prompt,
    focal_screen_output_schema,
    resolve_focal_screen_aliases,
)
from qc_clean.core.relationship_discovery import (
    FocalRelationshipScreen,
    ProposedFocalRelationship,
    RelationshipDiscoveryCheckpoint,
    project_focal_relationship_candidate_set,
    project_relationship_discovery_read,
    validate_focal_relationship_screen,
)
from qc_clean.schemas.domain import (
    Code,
    CodeApplication,
    Codebook,
    Corpus,
    Document,
    ProjectState,
)


def _application(
    application_id: str,
    code_id: str,
    document: Document,
    quote: str,
) -> CodeApplication:
    start = document.content.index(quote)
    return CodeApplication(
        id=application_id,
        code_id=code_id,
        doc_id=document.id,
        quote_text=quote,
        start_char=start,
        end_char=start + len(quote),
        quote_hash=hashlib.sha256(quote.encode()).hexdigest(),
    )


def _state() -> ProjectState:
    document = Document(
        id="doc-1",
        name="Interview 1",
        content="Training enabled awareness. Privacy constrained sharing.",
    )
    return ProjectState(
        id="project",
        name="Relationship discovery fixture",
        corpus=Corpus(documents=[document]),
        codebook=Codebook(
            codes=[
                Code(id="AWARENESS", name="Awareness", description="Knowledge"),
                Code(id="PRIVACY", name="Privacy", description="Disclosure limits"),
                Code(id="TRAINING", name="Training", description="Formal learning"),
            ]
        ),
        code_applications=[
            _application(
                "training-app", "TRAINING", document, "Training enabled awareness."
            ),
            _application(
                "awareness-app", "AWARENESS", document, "Training enabled awareness."
            ),
            _application(
                "privacy-app", "PRIVACY", document, "Privacy constrained sharing."
            ),
        ],
    )


def _complete_screen(state: ProjectState, focal_code_id: str) -> FocalRelationshipScreen:
    candidate = project_focal_relationship_candidate_set(state, focal_code_id)
    other_ids = [item.code_id for item in candidate.other_codes]
    passage_id = candidate.passages[0].passage_id
    return FocalRelationshipScreen(
        focal_code_id=focal_code_id,
        candidate_set_sha256=candidate.candidate_set_sha256,
        logical_call_id=f"llmcall-test-{focal_code_id.lower()}",
        review_complete=True,
        proposed_relationships=[
            ProposedFocalRelationship(
                other_code_id=other_ids[0],
                direction="focal_to_other",
                relationship_type="enables",
                rationale="The source states the relationship.",
                supporting_passage_ids=[passage_id],
            )
        ],
        not_supported_code_ids=other_ids[1:],
    )


def test_focal_candidate_set_has_complete_other_code_denominator_and_passages() -> None:
    candidate = project_focal_relationship_candidate_set(_state(), "TRAINING")

    assert candidate.focal_code.code_id == "TRAINING"
    assert [item.code_id for item in candidate.other_codes] == ["AWARENESS", "PRIVACY"]
    assert len(candidate.passages) == 1
    assert candidate.passages[0].application_ids == ["training-app"]
    assert candidate.passages[0].quote_text == "Training enabled awareness."


def test_screen_requires_one_terminal_semantic_decision_per_other_code() -> None:
    state = _state()
    candidate = project_focal_relationship_candidate_set(state, "TRAINING")
    valid = _complete_screen(state, "TRAINING")

    assert validate_focal_relationship_screen(candidate, valid) is valid

    incomplete = valid.model_copy(
        update={"not_supported_code_ids": []}
    )
    with pytest.raises(ValueError, match="exact other-code universe"):
        validate_focal_relationship_screen(candidate, incomplete)

    contradictory = valid.model_copy(
        update={"not_supported_code_ids": ["AWARENESS", "PRIVACY"]}
    )
    with pytest.raises(ValueError, match="contradictory terminal decisions"):
        validate_focal_relationship_screen(candidate, contradictory)

    drifted = valid.model_copy(update={"candidate_set_sha256": "0" * 64})
    with pytest.raises(ValueError, match="candidate-set digest"):
        validate_focal_relationship_screen(candidate, drifted)


def test_discovery_read_accounts_for_every_directed_code_check() -> None:
    state = _state()
    screens = [_complete_screen(state, code.id) for code in state.codebook.codes]
    checkpoint = RelationshipDiscoveryCheckpoint(
        source_state_sha256="a" * 64,
        model_name="test/model",
        reasoning_effort="medium",
        trace_id="qualitative_coding/test/relationship-discovery",
        prompt_revision="test-v1",
        focal_screens=screens,
    )

    read = project_relationship_discovery_read(state, checkpoint)

    assert read.active_code_count == 3
    assert read.unordered_pair_count == 3
    assert read.directed_check_count == 6
    assert read.completed_directed_check_count == 6
    assert read.proposed_directed_relationship_count == 3
    assert read.terminal_not_supported_count == 3
    assert read.complete is True
    assert read.codes_without_completed_screen == []


def test_candidate_projection_fails_on_unanchored_source_application() -> None:
    state = _state()
    state.code_applications[0].quote_hash = "0" * 64

    with pytest.raises(ValueError, match="quote hash drifted"):
        project_focal_relationship_candidate_set(state, "TRAINING")


def test_model_boundary_uses_only_supplied_aliases_and_resolves_them() -> None:
    candidate = project_focal_relationship_candidate_set(_state(), "TRAINING")
    response_model = focal_screen_output_schema(candidate)
    schema = response_model.model_json_schema()
    ref_siblings: list[set[str]] = []

    def collect_ref_siblings(value: object) -> None:
        if isinstance(value, dict):
            if "$ref" in value and len(value) > 1:
                ref_siblings.append(set(value))
            for child in value.values():
                collect_ref_siblings(child)
        elif isinstance(value, list):
            for child in value:
                collect_ref_siblings(child)

    collect_ref_siblings(schema)
    assert ref_siblings == []
    parsed = response_model.model_validate(
        {
            "candidate_set_sha256": candidate.candidate_set_sha256,
            "review_complete": True,
            "decisions": {
                "C001": {
                    "status": "proposed",
                    "direction": "focal_to_other",
                    "relationship_type": "enables",
                    "rationale": "The passage explicitly says training enabled awareness.",
                    "supporting_passage_refs": ["P001"],
                },
                "C002": {"status": "not_supported"},
            },
        }
    )

    screen = resolve_focal_screen_aliases(
        candidate, parsed, logical_call_id="llmcall-test-boundary"
    )

    assert screen.proposed_relationships[0].other_code_id == "AWARENESS"
    assert screen.logical_call_id == "llmcall-test-boundary"
    assert screen.not_supported_code_ids == ["PRIVACY"]
    assert "requires every code_ref as a field" in build_focal_screen_prompt(candidate)
    with pytest.raises(ValueError):
        response_model.model_validate(
            {
                "candidate_set_sha256": candidate.candidate_set_sha256,
                "review_complete": True,
                "decisions": {"C001": {"status": "not_supported"}},
            }
        )
