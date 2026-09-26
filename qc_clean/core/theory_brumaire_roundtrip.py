"""One hash-bound theory → Process Tracing → honest no-verdict replay.

This is a bounded integration readout over an accepted historical run. It does
not make the neutral theory prototype canonical, execute Process Tracing, or
define a generic cross-method result contract.
"""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.core.theory_model_prototype import (
    ComponentLink,
    Concept,
    Proposition,
    ReferenceComponent,
    RelationComponent,
    SemanticTerm,
    TheoryVersion,
)


PINNED_THEORY_MATERIAL_SHA256 = (
    "17718b96cc12dcc0556277aeb0160a7bc22aa32905635ebac8bfa5176a330c03"
)
PINNED_PT_RESULT_SHA256 = (
    "d9bcfa25b07c38b893405c29e51bd1d0c995efa6389bb530c2f59ae16cf7b782"
)
PINNED_PT_EXPORT_SHA256 = (
    "996a8d0ffa04978551d6bedef53e12d8f09f4c6d8ad136251f67ee76c7a4ab5c"
)
PINNED_PT_REPORT_SHA256 = (
    "70467f5064ceaff76a4f9600cb6173beaa3f7f336bfaf2d1bed0576274014a2b"
)
PINNED_FIXTURE_PATH = (
    Path(__file__).with_name("fixtures") / "brumaire_theory_roundtrip_v1.json"
)
EXPECTED_RIVAL_IDS = ("h1", "h2", "h3")


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class BrumaireSourceIdentity(_StrictModel):
    case_name: Literal["18 Brumaire"]
    outcome: str = Field(min_length=1)
    focal_window: str = Field(min_length=1)
    theory_material_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    process_tracing_result_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    process_tracing_export_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    process_tracing_report_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    inference_mode: Literal["theory_first"]
    inference_status: Literal["exploratory_post_selection"]


class BrumaireRivalInput(_StrictModel):
    hypothesis_id: Literal["h1", "h2", "h3"]
    name: str = Field(min_length=1)
    authoritative_statement: str = Field(min_length=1)
    condition: str = Field(min_length=1)
    mechanism: str = Field(min_length=1)
    outcome: str = Field(min_length=1)


class BrumaireMethodResult(_StrictModel):
    source_group_count: int = Field(ge=1)
    evidence_item_count: int = Field(ge=1)
    mechanism_stage_count: int = Field(ge=1)
    observed_sequence_count: int = Field(ge=0)
    unresolved_link_count: int = Field(ge=0)
    contested_causal_link_count: int = Field(ge=0)
    reviewed_claim_count: int = Field(ge=1)
    post_selection_evidence_count: int = Field(ge=1)
    comparative_support_count: Literal[0]
    verdict_count: Literal[0]
    result_status: Literal["no_independent_comparative_verdict"]
    result_explanation: str = Field(min_length=1)
    retained_rival_ids: list[Literal["h1", "h2", "h3"]] = Field(
        min_length=3, max_length=3
    )
    researcher_action: str = Field(min_length=1)
    next_evidence: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_method_result(self) -> "BrumaireMethodResult":
        if tuple(self.retained_rival_ids) != EXPECTED_RIVAL_IDS:
            raise ValueError("The no-verdict return must retain h1, h2, and h3")
        if self.post_selection_evidence_count != self.evidence_item_count:
            raise ValueError("Every final Brumaire evidence item must remain post-selection")
        return self


class BrumaireFixture(_StrictModel):
    schema_version: Literal["brumaire-theory-roundtrip/1"]
    source_identity: BrumaireSourceIdentity
    theory_material: str = Field(min_length=1)
    rivals: list[BrumaireRivalInput] = Field(min_length=3, max_length=3)
    method_result: BrumaireMethodResult
    non_claims: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_frozen_inputs(self) -> "BrumaireFixture":
        identity = self.source_identity
        expected = {
            "theory_material_sha256": PINNED_THEORY_MATERIAL_SHA256,
            "process_tracing_result_sha256": PINNED_PT_RESULT_SHA256,
            "process_tracing_export_sha256": PINNED_PT_EXPORT_SHA256,
            "process_tracing_report_sha256": PINNED_PT_REPORT_SHA256,
        }
        for field_name, expected_value in expected.items():
            if getattr(identity, field_name) != expected_value:
                raise ValueError(f"Pinned {field_name} does not match the accepted run")
        actual_theory_hash = sha256(self.theory_material.encode("utf-8")).hexdigest()
        if actual_theory_hash != identity.theory_material_sha256:
            raise ValueError("Theory material bytes do not match the frozen pre-test hash")
        rival_ids = tuple(rival.hypothesis_id for rival in self.rivals)
        if rival_ids != EXPECTED_RIVAL_IDS:
            raise ValueError("Brumaire fixture requires three distinct frozen rivals")
        return self


class BrumaireRoundtripRead(_StrictModel):
    schema_version: Literal["brumaire-theory-roundtrip-read/1"] = (
        "brumaire-theory-roundtrip-read/1"
    )
    source_identity: BrumaireSourceIdentity
    pre_test_theory: TheoryVersion
    method_result: BrumaireMethodResult
    non_claims: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_handoff_identity(self) -> "BrumaireRoundtripRead":
        proposition_ids = tuple(
            proposition.id for proposition in self.pre_test_theory.propositions
        )
        if proposition_ids != EXPECTED_RIVAL_IDS:
            raise ValueError("Neutral theory and method result rival identities diverged")
        statements = {
            proposition.id: proposition.authoritative_statement
            for proposition in self.pre_test_theory.propositions
        }
        if len(set(statements.values())) != len(EXPECTED_RIVAL_IDS):
            raise ValueError("Each rival requires distinct authoritative wording")
        return self


def _term(namespace: str, term: str) -> SemanticTerm:
    return SemanticTerm(namespace=namespace, term=term)


def _build_neutral_theory(rivals: list[BrumaireRivalInput]) -> TheoryVersion:
    concepts = [
        Concept(
            id="case-18-brumaire",
            label="18 Brumaire case",
            definition="The coup and constitutional transition in the frozen 1799 case window.",
            kind=_term("core", "case_scope"),
        )
    ]
    propositions: list[Proposition] = []
    for rival in rivals:
        refs: list[ReferenceComponent] = []
        for role in ("condition", "mechanism", "outcome"):
            concept_id = f"{rival.hypothesis_id}-{role}"
            label = getattr(rival, role)
            concepts.append(
                Concept(
                    id=concept_id,
                    label=label,
                    definition=label,
                    kind=_term("brumaire", role),
                )
            )
            refs.append(
                ReferenceComponent(
                    id=f"{rival.hypothesis_id}-{role}-ref",
                    referent_ref=concept_id,
                    referent_kind="concept",
                    label=label,
                )
            )
        root = RelationComponent(
            id=f"{rival.hypothesis_id}-explanation",
            predicate=_term("brumaire", "explains_through"),
            relation_family=_term("core", "explanatory"),
            participants=[
                ComponentLink(
                    role=_term("core", role),
                    component_ref=f"{rival.hypothesis_id}-{role}-ref",
                )
                for role in ("condition", "mechanism", "outcome")
            ],
            temporal_form=_term("core", "process_sequence"),
            modality=_term("core", "hypothesized"),
        )
        propositions.append(
            Proposition(
                id=rival.hypothesis_id,
                authoritative_statement=rival.authoritative_statement,
                root_component_ref=root.id,
                epistemic_status=_term("core", "pre_test_hypothesis"),
                components=[root, *refs],
                scope_refs=["case-18-brumaire"],
                provenance_refs=[
                    f"sha256:{PINNED_THEORY_MATERIAL_SHA256}",
                    f"pt-hypothesis:{rival.hypothesis_id}",
                ],
            )
        )
    return TheoryVersion(
        id="brumaire-rivals-pretest-v1",
        theory_id="brumaire-rival-explanations",
        version="1",
        status="draft",
        authoritative_sources=[f"sha256:{PINNED_THEORY_MATERIAL_SHA256}"],
        concepts=concepts,
        propositions=propositions,
    )


def load_pinned_brumaire_roundtrip(
    fixture_path: Path = PINNED_FIXTURE_PATH,
) -> BrumaireRoundtripRead:
    """Load and validate the immutable before/test/after replay fixture."""

    fixture = BrumaireFixture.model_validate(
        json.loads(fixture_path.read_text(encoding="utf-8"))
    )
    return BrumaireRoundtripRead(
        source_identity=fixture.source_identity,
        pre_test_theory=_build_neutral_theory(fixture.rivals),
        method_result=fixture.method_result,
        non_claims=fixture.non_claims,
    )
