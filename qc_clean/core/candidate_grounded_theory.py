"""Evidence-steppable candidate grounded theory projected from accepted analysis."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.schemas.domain import ProjectState


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CandidateTheoryRun(_StrictModel):
    generation_mode: Literal["model_generated", "deterministic_recovery"] = (
        "model_generated"
    )
    model_name: str = Field(min_length=1)
    reasoning_effort: str = Field(min_length=1)
    trace_id: str = Field(min_length=1)
    logical_call_id: str = Field(min_length=1)
    prompt_revision: str = Field(min_length=1)
    repair_note: str | None = None


class TheoryCategory(_StrictModel):
    name: str = Field(min_length=1, max_length=120)
    is_core: bool = Field(
        description="True for exactly one category: the category integrating the theory."
    )
    definition: str = Field(min_length=1, max_length=700)
    explanatory_role: str = Field(min_length=1, max_length=700)
    properties: list[str] = Field(min_length=1, max_length=8)
    dimensions: list[str] = Field(min_length=1, max_length=8)
    evidence_application_ids: list[str] = Field(min_length=2, max_length=20)


class TheoryRelationship(_StrictModel):
    source_category_index: int = Field(
        ge=1,
        description="One-based position of the source in the proposal's categories list.",
    )
    relation_type: Literal[
        "condition",
        "enables",
        "constrains",
        "response",
        "consequence",
        "feedback",
        "variation",
    ]
    target_category_index: int = Field(
        ge=1,
        description="One-based position of the target in the proposal's categories list.",
    )
    explanation: str = Field(min_length=1, max_length=700)
    scope_conditions: list[str] = Field(default_factory=list, max_length=6)
    supporting_application_ids: list[str] = Field(min_length=2, max_length=20)
    qualifying_application_ids: list[str] = Field(default_factory=list, max_length=12)
    contradictory_application_ids: list[str] = Field(
        default_factory=list, max_length=12
    )


class TheoryProposition(_StrictModel):
    statement: str = Field(min_length=1, max_length=900)
    category_indices: list[int] = Field(min_length=1, max_length=6)
    supporting_application_ids: list[str] = Field(min_length=2, max_length=20)
    qualifying_application_ids: list[str] = Field(default_factory=list, max_length=12)
    contradictory_application_ids: list[str] = Field(
        default_factory=list, max_length=12
    )


class TheoryMemo(_StrictModel):
    title: str = Field(min_length=1, max_length=140)
    category_indices: list[int] = Field(min_length=1, max_length=6)
    comparison: str = Field(min_length=1, max_length=800)
    analytic_decision: str = Field(min_length=1, max_length=800)
    uncertainty: str = Field(min_length=1, max_length=500)
    evidence_application_ids: list[str] = Field(min_length=2, max_length=16)


class TheoryGap(_StrictModel):
    category_indices: list[int] = Field(min_length=1, max_length=4)
    unresolved_question: str = Field(min_length=1, max_length=500)
    why_it_matters: str = Field(min_length=1, max_length=500)
    suggested_next_case_or_data: str = Field(min_length=1, max_length=600)


class CandidateGroundedTheoryProposal(_StrictModel):
    title: str = Field(min_length=1, max_length=180)
    central_process: str = Field(min_length=1, max_length=500)
    theory_in_one_sentence: str = Field(min_length=1, max_length=700)
    categories: list[TheoryCategory] = Field(min_length=4, max_length=8)
    relationships: list[TheoryRelationship] = Field(min_length=4, max_length=12)
    propositions: list[TheoryProposition] = Field(min_length=3, max_length=8)
    analytic_memos: list[TheoryMemo] = Field(min_length=2, max_length=6)
    adequacy_gaps: list[TheoryGap] = Field(min_length=1, max_length=6)
    integrative_narrative: str = Field(min_length=1, max_length=2400)

    @model_validator(mode="before")
    @classmethod
    def migrate_legacy_named_references(cls, value):
        """Accept the installed v1 package while new producers use indices.

        Category names are prose and may be paraphrased by an LLM. The new
        producer contract therefore uses category positions. This narrow
        migration exists only so the already-installed public example remains
        readable without pretending its historical producer used that contract.
        """
        if not isinstance(value, dict):
            return value
        categories = value.get("categories")
        if not isinstance(categories, list):
            return value
        names = {
            item.get("name"): index
            for index, item in enumerate(categories, start=1)
            if isinstance(item, dict) and isinstance(item.get("name"), str)
        }
        migrated = dict(value)

        def reference_index(name: object) -> int:
            if not isinstance(name, str) or name not in names:
                raise ValueError(f"Candidate theory cites unknown category: {name!r}")
            return names[name]

        relationships = []
        for item in value.get("relationships", []):
            if not isinstance(item, dict):
                relationships.append(item)
                continue
            updated = dict(item)
            if "source_category" in updated and "source_category_index" not in updated:
                updated["source_category_index"] = reference_index(
                    updated.pop("source_category")
                )
            if "target_category" in updated and "target_category_index" not in updated:
                updated["target_category_index"] = reference_index(
                    updated.pop("target_category")
                )
            relationships.append(updated)
        migrated["relationships"] = relationships

        for field_name in ("propositions", "analytic_memos", "adequacy_gaps"):
            items = []
            for item in value.get(field_name, []):
                if not isinstance(item, dict):
                    items.append(item)
                    continue
                updated = dict(item)
                if "category_names" in updated and "category_indices" not in updated:
                    updated["category_indices"] = [
                        reference_index(name) for name in updated.pop("category_names")
                    ]
                items.append(updated)
            migrated[field_name] = items
        return migrated

    @model_validator(mode="after")
    def references_declared_categories(self) -> "CandidateGroundedTheoryProposal":
        names = [item.name for item in self.categories]
        if len(names) != len(set(names)):
            raise ValueError("Candidate-theory category names must be unique")
        core_categories = [item.name for item in self.categories if item.is_core]
        if len(core_categories) != 1:
            raise ValueError("Candidate theory must declare exactly one core category")
        references = [
            *(item.source_category_index for item in self.relationships),
            *(item.target_category_index for item in self.relationships),
            *(index for item in self.propositions for index in item.category_indices),
            *(index for item in self.analytic_memos for index in item.category_indices),
            *(index for item in self.adequacy_gaps for index in item.category_indices),
        ]
        invalid = sorted({index for index in references if index > len(names)})
        if invalid:
            raise ValueError(
                f"Candidate theory cites out-of-range category positions: {invalid}"
            )
        return self

    @property
    def core_category(self) -> str:
        return next(item.name for item in self.categories if item.is_core)


class CandidateGroundedTheoryPackage(_StrictModel):
    schema_version: Literal[1] = 1
    source_state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    analytic_goal_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_analytic_depth_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_participant_typology_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_relationship_audit_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    run: CandidateTheoryRun
    proposal: CandidateGroundedTheoryProposal


class TheoryEvidenceRead(_StrictModel):
    application_id: str
    document_id: str
    document_name: str
    code_id: str
    code_name: str
    quote_text: str
    speaker: str | None


class TheoryCategoryRead(_StrictModel):
    category_id: str
    name: str
    is_core: bool
    definition: str
    explanatory_role: str
    properties: list[str]
    dimensions: list[str]
    evidence: list[TheoryEvidenceRead]


class TheoryRelationshipRead(_StrictModel):
    relationship_id: str
    source_category: str
    relation_type: str
    target_category: str
    explanation: str
    scope_conditions: list[str]
    supporting_evidence: list[TheoryEvidenceRead]
    qualifying_evidence: list[TheoryEvidenceRead]
    contradictory_evidence: list[TheoryEvidenceRead]


class TheoryPropositionRead(_StrictModel):
    proposition_id: str
    statement: str
    category_names: list[str]
    supporting_evidence: list[TheoryEvidenceRead]
    qualifying_evidence: list[TheoryEvidenceRead]
    contradictory_evidence: list[TheoryEvidenceRead]


class TheoryMemoRead(_StrictModel):
    memo_id: str
    title: str
    category_names: list[str]
    comparison: str
    analytic_decision: str
    uncertainty: str
    evidence: list[TheoryEvidenceRead]


class TheoryGapRead(_StrictModel):
    category_names: list[str]
    unresolved_question: str
    why_it_matters: str
    suggested_next_case_or_data: str


class CandidateGroundedTheoryRead(_StrictModel):
    schema_version: Literal[1] = 1
    method_status: Literal["candidate_grounded_theory_from_fixed_corpus"] = (
        "candidate_grounded_theory_from_fixed_corpus"
    )
    run: CandidateTheoryRun
    title: str
    central_process: str
    theory_in_one_sentence: str
    core_category: str
    categories: list[TheoryCategoryRead]
    relationships: list[TheoryRelationshipRead]
    propositions: list[TheoryPropositionRead]
    analytic_memos: list[TheoryMemoRead]
    adequacy_gaps: list[TheoryGapRead]
    integrative_narrative: str


def project_candidate_grounded_theory(
    state: ProjectState,
    package: CandidateGroundedTheoryPackage,
    *,
    source_state_sha256: str,
    analytic_depth_sha256: str,
    participant_typology_sha256: str,
    relationship_audit_sha256: str,
) -> CandidateGroundedTheoryRead:
    """Resolve every theory claim to exact source applications in one corpus."""
    expected_hashes = (
        (package.source_state_sha256, source_state_sha256, "state"),
        (package.source_analytic_depth_sha256, analytic_depth_sha256, "analytic depth"),
        (
            package.source_participant_typology_sha256,
            participant_typology_sha256,
            "participant typology",
        ),
        (
            package.source_relationship_audit_sha256,
            relationship_audit_sha256,
            "relationship audit",
        ),
    )
    for actual, expected, label in expected_hashes:
        if actual != expected:
            raise ValueError(f"Candidate-theory {label} custody drifted")
    goal = state.last_run_analytic_goal
    if goal is None or package.analytic_goal_sha256 != goal.goal_sha256:
        raise ValueError("Candidate-theory analytic goal drifted")

    documents = {item.id: item for item in state.corpus.documents}
    codes = {item.id: item for item in state.codebook.codes if not item.deprecated}
    applications = {item.id: item for item in state.code_applications}

    def resolve(application_ids: list[str]) -> list[TheoryEvidenceRead]:
        resolved: list[TheoryEvidenceRead] = []
        for application_id in application_ids:
            application = applications.get(application_id)
            if application is None:
                raise ValueError(
                    f"Candidate theory cites unknown evidence {application_id}"
                )
            document = documents.get(application.doc_id)
            code = codes.get(application.code_id)
            if document is None or code is None:
                raise ValueError(
                    "Candidate-theory evidence has stale source identities"
                )
            resolved.append(
                TheoryEvidenceRead(
                    application_id=application.id,
                    document_id=document.id,
                    document_name=document.name,
                    code_id=code.id,
                    code_name=code.name,
                    quote_text=application.quote_text,
                    speaker=application.speaker,
                )
            )
        return resolved

    proposal = package.proposal
    category_names = [item.name for item in proposal.categories]

    def names_for(indices: list[int]) -> list[str]:
        return [category_names[index - 1] for index in indices]

    return CandidateGroundedTheoryRead(
        run=package.run,
        title=proposal.title,
        central_process=proposal.central_process,
        theory_in_one_sentence=proposal.theory_in_one_sentence,
        core_category=proposal.core_category,
        categories=[
            TheoryCategoryRead(
                category_id=f"category-{index:02d}",
                name=item.name,
                is_core=item.is_core,
                definition=item.definition,
                explanatory_role=item.explanatory_role,
                properties=item.properties,
                dimensions=item.dimensions,
                evidence=resolve(item.evidence_application_ids),
            )
            for index, item in enumerate(proposal.categories, start=1)
        ],
        relationships=[
            TheoryRelationshipRead(
                relationship_id=f"relationship-{index:02d}",
                source_category=category_names[item.source_category_index - 1],
                relation_type=item.relation_type,
                target_category=category_names[item.target_category_index - 1],
                explanation=item.explanation,
                scope_conditions=item.scope_conditions,
                supporting_evidence=resolve(item.supporting_application_ids),
                qualifying_evidence=resolve(item.qualifying_application_ids),
                contradictory_evidence=resolve(item.contradictory_application_ids),
            )
            for index, item in enumerate(proposal.relationships, start=1)
        ],
        propositions=[
            TheoryPropositionRead(
                proposition_id=f"proposition-{index:02d}",
                statement=item.statement,
                category_names=names_for(item.category_indices),
                supporting_evidence=resolve(item.supporting_application_ids),
                qualifying_evidence=resolve(item.qualifying_application_ids),
                contradictory_evidence=resolve(item.contradictory_application_ids),
            )
            for index, item in enumerate(proposal.propositions, start=1)
        ],
        analytic_memos=[
            TheoryMemoRead(
                memo_id=f"memo-{index:02d}",
                title=item.title,
                category_names=names_for(item.category_indices),
                comparison=item.comparison,
                analytic_decision=item.analytic_decision,
                uncertainty=item.uncertainty,
                evidence=resolve(item.evidence_application_ids),
            )
            for index, item in enumerate(proposal.analytic_memos, start=1)
        ],
        adequacy_gaps=[
            TheoryGapRead(
                category_names=names_for(gap.category_indices),
                unresolved_question=gap.unresolved_question,
                why_it_matters=gap.why_it_matters,
                suggested_next_case_or_data=gap.suggested_next_case_or_data,
            )
            for gap in proposal.adequacy_gaps
        ],
        integrative_narrative=proposal.integrative_narrative,
    )
