"""
Unified domain model for the qualitative coding system.

All analysis state lives inside a ProjectState -- a single Pydantic model
that can be saved/loaded as JSON. No database required.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator
from qc_clean.schemas.attribute_analysis import AnalysisSubjectConfiguration
from qc_clean.schemas.saved_queries import SavedEvidenceQuery
from qc_clean.schemas.grounded_theory import GroundedTheoryDevelopmentPackage

DEFAULT_EXECUTION_MODEL = "openrouter/deepseek/deepseek-v4-flash"

# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class Provenance(str, Enum):
    """Who created this artifact."""
    LLM = "llm"
    HUMAN = "human"
    SYSTEM = "system"


class CodebookSeedKind(str, Enum):
    """Declared source of an active or proposed codebook seed."""

    HUMAN = "human"
    IMPORTED_NATIVE = "imported_native"
    TEMPLATE = "template"
    LLM_DISCOVERY = "llm_discovery"
    MERGE_REVIEW = "merge_review"
    LEGACY = "legacy"


class NewCodePolicy(str, Enum):
    """Whether a run may introduce codes beyond the active codebook."""

    ALLOW = "allow"
    PROPOSE_FOR_REVIEW = "propose_for_review"
    HUMAN_ONLY = "human_only"
    FORBID = "forbid"


class CodebookApplicationMode(str, Enum):
    """How completely the active codebook is applied during a run."""

    SELECTIVE = "selective"
    EXHAUSTIVE = "exhaustive"


class CodebookPreset(str, Enum):
    """Named policy defaults presented to researchers without new pipeline logic."""

    AUTONOMOUS = "autonomous"


class CodebookSeedRecord(BaseModel):
    """Auditable identity of one codebook seed supplied to a project."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=lambda: str(uuid.uuid4()), description="Stable seed ID")
    kind: CodebookSeedKind = Field(description="How this seed entered the project")
    actor: Provenance = Field(description="Actor that supplied the seed")
    source_label: str = Field(min_length=1, description="Human-readable seed source")
    imported_at: str = Field(
        default_factory=lambda: datetime.now().isoformat(),
        description="Timestamp when this seed entered the project",
    )
    codebook_sha256: str = Field(
        min_length=1,
        description="SHA-256 of the validated native codebook payload",
    )


class CodebookPolicy(BaseModel):
    """Explicit project policy for codebook origin and code evolution."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = Field(default=1, description="Policy schema version")
    preset: Optional[CodebookPreset] = Field(
        default=None,
        description="Named preset that produced this explicit policy, when applicable",
    )
    seeds: List[CodebookSeedRecord] = Field(
        default_factory=list,
        description="Ordered records for active codebook seeds",
    )
    new_code_policy: NewCodePolicy = Field(
        default=NewCodePolicy.ALLOW,
        description="Whether a run can introduce codes beyond the active codebook",
    )
    application_mode: CodebookApplicationMode = Field(
        default=CodebookApplicationMode.SELECTIVE,
        description="Selective or exhaustive application behavior",
    )

    @model_validator(mode="after")
    def validate_seed_contract(self):
        if len({seed.id for seed in self.seeds}) != len(self.seeds):
            raise ValueError("Codebook policy seed IDs must be unique")
        if self.new_code_policy in {NewCodePolicy.FORBID, NewCodePolicy.HUMAN_ONLY}:
            if not self.seeds or all(
                seed.kind == CodebookSeedKind.LLM_DISCOVERY for seed in self.seeds
            ):
                raise ValueError(
                    "Closed and human-only code policies require a non-LLM seed"
                )
        if self.new_code_policy == NewCodePolicy.ALLOW and not self.seeds:
            return self
        if not self.seeds:
            raise ValueError("Codebook policy requires a seed unless new codes are allowed")
        return self


class CodeOrigin(BaseModel):
    """Per-code provenance that supplements the legacy compact provenance field."""

    model_config = ConfigDict(extra="forbid")

    seed_id: str = Field(min_length=1, description="Seed record that supplied this code")
    kind: CodebookSeedKind = Field(description="Source kind for this code")
    actor: Provenance = Field(description="Actor that created or imported this code")
    created_at: str = Field(
        default_factory=lambda: datetime.now().isoformat(),
        description="Timestamp when the code entered this project",
    )
    model_name: Optional[str] = Field(
        default=None,
        description="Model that supplied this code when kind is llm_discovery",
    )
    upstream_code_id: Optional[str] = Field(
        default=None,
        description="Stable code identifier in the upstream seed when applicable",
    )


class ReviewAction(str, Enum):
    """Actions a human reviewer can take."""
    APPROVE = "approve"
    REJECT = "reject"
    MODIFY = "modify"
    MERGE = "merge"
    SPLIT = "split"
    CREATE = "create"
    DEPRECATE = "deprecate"
    RESTORE = "restore"


class ClaimKind(str, Enum):
    """Types of substantive analytic claims recorded in the INV-9 ledger."""
    CODE = "code"
    CODE_APPLICATION = "code_application"
    PERSPECTIVE = "perspective"
    RELATIONSHIP = "relationship"
    SYNTHESIS_FINDING = "synthesis_finding"
    CROSS_CASE = "cross_case"
    NEGATIVE_CASE = "negative_case"
    GT_CATEGORY = "gt_category"
    GT_PROPOSITION = "gt_proposition"
    NO_CLAIMS_EVENT = "no_claims_event"


class ClaimSupportStatus(str, Enum):
    """Whether a claim currently has adequate source support."""
    SUPPORTED = "supported"
    NEEDS_ANCHOR = "needs_anchor"
    UNSUPPORTED = "unsupported"
    MIXED = "mixed"
    CONTRADICTED = "contradicted"


class ClaimAdjudicationStatus(str, Enum):
    """Human/agent adjudication state for an analytic claim."""
    PENDING = "pending"
    RETAINED = "retained"
    REVISED = "revised"
    WITHDRAWN = "withdrawn"
    NEEDS_REVIEW = "needs_review"


class GroundingIssueStatus(str, Enum):
    """Why an evidence quote candidate could not become a verified anchor."""
    NO_SOURCE_MATCH = "no_source_match"
    AMBIGUOUS_MATCH = "ambiguous_match"


class ObservedPatternKind(str, Enum):
    """Descriptive pattern types derived from observed coding artifacts."""
    CONSENSUS_CODE = "consensus_code"
    DIVERGENT_CODE = "divergent_code"
    CODE_CO_OCCURRENCE = "code_co_occurrence"
    PERSPECTIVE_CONSENSUS = "perspective_consensus"
    PERSPECTIVE_DIVERGENCE = "perspective_divergence"


class CausalInterpretationStatus(str, Enum):
    """How far a descriptive pattern has moved toward causal interpretation."""
    DESCRIPTIVE_ONLY = "descriptive_only"
    CANDIDATE_EXPLANATION_GENERATED = "candidate_explanation_generated"
    TESTED_BY_PROCESS_TRACING = "tested_by_process_tracing"
    ELIGIBLE_FOR_CROSS_CASE_MODEL = "eligible_for_cross_case_model"


class AbductiveExplanationStatus(str, Enum):
    """Review and promotion status for an abductive candidate explanation."""
    CANDIDATE = "candidate"
    NEEDS_EVIDENCE_REVIEW = "needs_evidence_review"
    REJECTED = "rejected"
    PROMOTED_TO_PROCESS_TRACING = "promoted_to_process_tracing"


class PipelineStatus(str, Enum):
    """Status of a pipeline stage."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    PAUSED_FOR_REVIEW = "paused_for_review"
    FAILED = "failed"
    SKIPPED = "skipped"


class Methodology(str, Enum):
    """Supported analysis methodologies."""
    THEMATIC_ANALYSIS = "thematic_analysis"
    GROUNDED_THEORY = "grounded_theory"
    DEFAULT = "default"


# ---------------------------------------------------------------------------
# Document layer
# ---------------------------------------------------------------------------

class Document(BaseModel):
    """A source document (interview transcript, etc.)."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    content: str = ""
    metadata: Dict[str, Any] = Field(default_factory=dict)
    detected_speakers: List[str] = Field(default_factory=list)
    is_truncated: bool = False


class Corpus(BaseModel):
    """Collection of documents being analyzed."""
    documents: List[Document] = Field(default_factory=list)

    def add_document(self, doc: Document) -> None:
        self.documents.append(doc)

    def get_document(self, doc_id: str) -> Optional[Document]:
        for doc in self.documents:
            if doc.id == doc_id:
                return doc
        return None

    @property
    def num_documents(self) -> int:
        return len(self.documents)


class CorpusScope(BaseModel):
    """Analytic boundary for interpreting corpus-level claims."""
    phenomenon: str = Field(
        default="",
        description="Phenomenon, topic, or research question the analysis is scoped to.",
    )
    population: str = Field(
        default="",
        description="Population, community, or case universe that claims may apply to.",
    )
    sampling_frame: str = Field(
        default="",
        description="How the source documents or participants were selected for the corpus.",
    )
    inclusion_criteria: List[str] = Field(
        default_factory=list,
        description="Criteria that qualified documents or participants for inclusion.",
    )
    exclusion_criteria: List[str] = Field(
        default_factory=list,
        description="Criteria that ruled documents or participants out of scope.",
    )
    notes: str = Field(
        default="",
        description="Additional caveats, scope conditions, or boundary notes.",
    )


class AnalyticGoal(BaseModel):
    """Research purpose that governs semantic analysis, separate from corpus scope."""

    model_config = ConfigDict(extra="forbid")

    analytic_profile: Literal[
        "thematic_framework",
        "qualitative_content_analysis",
        "grounded_theory_inspired",
    ] = Field(description="Declared qualitative analytic tradition/profile.")
    category_development: Literal["inductive", "deductive", "hybrid"] = Field(
        default="inductive",
        description="Whether categories are developed from data, a declared frame, or both.",
    )
    research_questions: List[str] = Field(
        min_length=1,
        description="Ordered research questions the analysis must address.",
    )
    intended_use: Literal[
        "descriptive_mapping",
        "explanatory_interpretation",
        "comparative_framework",
        "decision_support",
        "theory_generation",
    ] = Field(description="Primary use the analysis is intended to support.")
    requested_outputs: List[
        Literal[
            "codebook",
            "themes",
            "claims",
            "negative_cases",
            "case_comparison",
            "sourced_writeup",
        ]
    ] = Field(
        min_length=1,
        description="Analysis artifacts requested for this goal.",
    )
    interpretive_focus: str = Field(
        default="",
        description="Optional emphasis that narrows interpretation without changing scope.",
    )
    non_claims: List[str] = Field(
        default_factory=list,
        description="Claims the analysis is explicitly not intended to support.",
    )

    @model_validator(mode="after")
    def normalize_and_validate_goal(self):
        self.research_questions = _normalized_unique_strings(
            self.research_questions, "research_questions"
        )
        self.requested_outputs = _unique_values(
            self.requested_outputs, "requested_outputs"
        )
        self.interpretive_focus = self.interpretive_focus.strip()
        self.non_claims = _normalized_unique_strings(self.non_claims, "non_claims")
        return self

    def canonical_sha256(self) -> str:
        """Return the stable identity of the validated semantic goal payload."""
        canonical = json.dumps(
            self.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
        return hashlib.sha256(canonical).hexdigest()


class FrozenAnalyticGoal(BaseModel):
    """Immutable goal snapshot and identity used for one pipeline run."""

    model_config = ConfigDict(extra="forbid")

    goal: AnalyticGoal
    goal_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    trace_id: str = Field(min_length=1)
    frozen_at: str = Field(min_length=1)

    @model_validator(mode="after")
    def verify_goal_identity(self):
        if self.goal.canonical_sha256() != self.goal_sha256:
            raise ValueError("Frozen analytic-goal payload does not match goal_sha256")
        return self


def _normalized_unique_strings(values: List[str], field_name: str) -> List[str]:
    normalized = [value.strip() for value in values]
    if any(not value for value in normalized):
        raise ValueError(f"{field_name} values must be non-empty")
    if len(set(normalized)) != len(normalized):
        raise ValueError(f"{field_name} values must be unique")
    return normalized


def _unique_values(values: List[Any], field_name: str) -> List[Any]:
    if len(set(values)) != len(values):
        raise ValueError(f"{field_name} values must be unique")
    return values


# ---------------------------------------------------------------------------
# Codebook layer
# ---------------------------------------------------------------------------

class Code(BaseModel):
    """A qualitative code."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    description: str = ""
    definition: str = ""
    parent_id: Optional[str] = None
    level: int = 0
    properties: List[str] = Field(default_factory=list)
    dimensions: List[str] = Field(default_factory=list)
    provenance: Provenance = Provenance.LLM
    version: int = 1
    example_quotes: List[str] = Field(default_factory=list)
    mention_count: int = 0
    confidence: float = 0.0
    reasoning: str = ""
    deprecated: bool = False
    origin: Optional[CodeOrigin] = Field(
        default=None,
        description="Detailed source record for new/imported codes; absent for legacy state",
    )


class MutuallyExclusiveCodeGroup(BaseModel):
    """Named codes that cannot co-occur on one coded span."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    code_ids: List[str] = Field(min_length=2)

    @model_validator(mode="after")
    def require_unique_members(self):
        if len(set(self.code_ids)) != len(self.code_ids):
            raise ValueError("Mutually exclusive code group members must be unique")
        return self


class MutuallyExclusiveGroupsRequest(BaseModel):
    """Replace the explicit exclusive-group configuration for an active codebook."""

    model_config = ConfigDict(extra="forbid")
    groups: List[MutuallyExclusiveCodeGroup] = Field(default_factory=list)


class Codebook(BaseModel):
    """Versioned set of codes."""
    version: int = 1
    methodology: str = "default"
    created_by: Provenance = Provenance.LLM
    codes: List[Code] = Field(default_factory=list)
    mutually_exclusive_groups: List[MutuallyExclusiveCodeGroup] = Field(default_factory=list)
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())

    def get_code(self, code_id: str) -> Optional[Code]:
        for code in self.codes:
            if code.id == code_id:
                return code
        return None

    def get_code_by_name(self, name: str) -> Optional[Code]:
        for code in self.codes:
            if code.name == name:
                return code
        return None

    def top_level_codes(self) -> List[Code]:
        return [c for c in self.codes if c.parent_id is None]

    def children_of(self, code_id: str) -> List[Code]:
        return [c for c in self.codes if c.parent_id == code_id]


class CodebookSeedRequest(BaseModel):
    """Validated native-codebook import request shared by CLI, API, and browser."""

    model_config = ConfigDict(extra="forbid")

    seed: CodebookSeedRecord = Field(description="Declared identity of the imported seed")
    codebook: Codebook = Field(description="Native QC codebook to activate")


class CodebookSeedCompositionRequest(BaseModel):
    """Explicit request to compose multiple validated native/template seeds."""

    model_config = ConfigDict(extra="forbid")

    seeds: List[CodebookSeedRequest] = Field(
        min_length=2,
        description="Two or more complete native/template seed payloads to compose",
    )


class CodebookCsvImportRequest(BaseModel):
    """Strict tabular external-codebook input for the CSV adapter."""

    model_config = ConfigDict(extra="forbid")

    csv_text: str = Field(min_length=1, description="UTF-8 CSV codebook table")
    source_label: str = Field(min_length=1, description="Human-readable source identity")
    seed_id: Optional[str] = Field(default=None, description="Optional stable seed ID")


class CodebookPolicyRead(BaseModel):
    """Stable policy read payload for project surfaces."""

    model_config = ConfigDict(extra="forbid")

    project_id: str = Field(description="Project identifier")
    policy: Optional[CodebookPolicy] = Field(description="Explicit policy or null for legacy")
    active_codebook_sha256: str = Field(description="Hash of the active codebook")
    stale_recode_required: bool = Field(description="Whether existing applications require recoding")


class CodebookPresetRequest(BaseModel):
    """Request to apply a named policy preset to a project."""

    model_config = ConfigDict(extra="forbid")

    preset: CodebookPreset = Field(description="Named policy preset to apply")


class CodebookSeedRead(BaseModel):
    """Result of one validated native seed activation."""

    model_config = ConfigDict(extra="forbid")

    seed: CodebookSeedRecord = Field(description="Activated seed record")
    imported_code_ids: List[str] = Field(description="Active code IDs from the seed")
    active_codebook_sha256: str = Field(description="Hash of the active codebook")


class CodebookSeedCompositionRead(BaseModel):
    """Result of activating a non-conflicting composed codebook."""

    model_config = ConfigDict(extra="forbid")

    seeds: List[CodebookSeedRecord] = Field(description="Activated source seed records")
    imported_code_ids: List[str] = Field(description="Ordered active code IDs")
    active_codebook_sha256: str = Field(description="Hash of the composed active codebook")


class CodebookSeedConflictReason(str, Enum):
    """Why two source-seed codes require an explicit decision."""

    DUPLICATE_ID = "duplicate_id"
    DUPLICATE_NAME = "duplicate_name"
    SEMANTIC_OVERLAP = "semantic_overlap"


class CodebookSeedConflictAction(str, Enum):
    """Permitted researcher dispositions for one seed-code conflict."""

    KEEP_LEFT = "keep_left"
    KEEP_RIGHT = "keep_right"
    KEEP_BOTH = "keep_both"
    MERGE_INTO_NEW = "merge_into_new"


class CodebookSemanticConflictCandidate(BaseModel):
    """A non-mutating semantic-overlap candidate supplied by a detector."""

    model_config = ConfigDict(extra="forbid")

    left_seed_id: str = Field(min_length=1)
    left_code_id: str = Field(min_length=1)
    right_seed_id: str = Field(min_length=1)
    right_code_id: str = Field(min_length=1)
    detector_id: str = Field(min_length=1)
    rationale: str = Field(min_length=1)


class CodebookSeedMergeReviewCreateRequest(BaseModel):
    """Request to prepare a draft seed-conflict review without activation."""

    model_config = ConfigDict(extra="forbid")

    composition: CodebookSeedCompositionRequest
    semantic_candidates: List[CodebookSemanticConflictCandidate] = Field(default_factory=list)


class CodebookSeedMergeResolutionRequest(BaseModel):
    """One explicit human resolution for a frozen seed-conflict item."""

    model_config = ConfigDict(extra="forbid")

    action: CodebookSeedConflictAction
    actor: str = Field(min_length=1)
    rationale: str = Field(min_length=1)
    replacement_code: Optional[Code] = None
    source_to_result_code_ids: Dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def require_complete_merge_payload(self):
        if self.action == CodebookSeedConflictAction.MERGE_INTO_NEW:
            if self.replacement_code is None:
                raise ValueError("merge_into_new requires a replacement_code")
            if not self.source_to_result_code_ids:
                raise ValueError("merge_into_new requires source_to_result_code_ids")
        elif self.replacement_code is not None or self.source_to_result_code_ids:
            raise ValueError("Only merge_into_new may include replacement code mappings")
        return self


class CodebookSeedMergeResolution(CodebookSeedMergeResolutionRequest):
    """Persisted explicit resolution with its decision timestamp."""

    decided_at: str = Field(default_factory=lambda: datetime.now().isoformat())


class CodebookSeedConflictItem(BaseModel):
    """Frozen comparison of two source codes and an optional human resolution."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    left_seed_id: str = Field(min_length=1)
    left_code_id: str = Field(min_length=1)
    right_seed_id: str = Field(min_length=1)
    right_code_id: str = Field(min_length=1)
    reason: CodebookSeedConflictReason
    detector_id: str = Field(min_length=1)
    rationale: str = Field(min_length=1)
    resolution: Optional[CodebookSeedMergeResolution] = None


class CodebookSeedMergeReviewStatus(str, Enum):
    """Lifecycle for a persisted, source-bound seed-conflict review."""

    DRAFT = "draft"
    RESOLVED = "resolved"
    APPLIED = "applied"


class CodebookSeedMergeReview(BaseModel):
    """Persistent source snapshots and explicit decisions before codebook activation."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    status: CodebookSeedMergeReviewStatus = CodebookSeedMergeReviewStatus.DRAFT
    seed_snapshots: List[CodebookSeedRequest] = Field(min_length=2)
    base_codebook_sha256: str = Field(min_length=1)
    base_policy_sha256: str = Field(min_length=1)
    items: List[CodebookSeedConflictItem] = Field(min_length=1)
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())
    resolved_at: Optional[str] = None
    applied_at: Optional[str] = None


class CodebookSeedMergeReviewRead(BaseModel):
    """Shared read payload for merge-review CLI, API, and browser surfaces."""

    model_config = ConfigDict(extra="forbid")

    review: CodebookSeedMergeReview
    active_codebook_sha256: str
    stale_recode_required: bool


class CodebookProposalStatus(str, Enum):
    """Lifecycle state for an LLM-proposed code."""

    PROPOSED = "proposed"
    APPROVED = "approved"
    REJECTED = "rejected"


class CodebookProposal(BaseModel):
    """Inactive suggested code; it is never an active codebook member by default."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=lambda: str(uuid.uuid4()), description="Proposal ID")
    code: Code = Field(description="Candidate code, not active until approved")
    dependent_codes: List[Code] = Field(
        default_factory=list,
        description="Inactive descendants that are promoted atomically with the candidate root",
    )
    seed_codebook_version: int = Field(ge=1, description="Active codebook version seen by discovery")
    source_trace_id: str = Field(min_length=1, description="Trace that produced the proposal")
    model_name: Optional[str] = Field(default=None, description="Model that proposed the code")
    status: CodebookProposalStatus = Field(
        default=CodebookProposalStatus.PROPOSED,
        description="Proposal lifecycle state",
    )
    created_at: str = Field(
        default_factory=lambda: datetime.now().isoformat(),
        description="Proposal timestamp",
    )
    decision_rationale: str = Field(
        default="",
        description="Optional researcher rationale for an approval or rejection",
    )
    decided_at: Optional[str] = Field(
        default=None,
        description="Timestamp of the researcher decision, if decided",
    )


class CodebookProposalDecisionRequest(BaseModel):
    """Human decision on one inactive codebook proposal."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["approve", "reject"] = Field(description="Proposal decision")
    rationale: str = Field(default="", description="Optional decision rationale")


# ---------------------------------------------------------------------------
# Code applications (quote-to-code assignments)
# ---------------------------------------------------------------------------

class EvidenceEmphasis(BaseModel):
    """Model-selected key point bound to an exact span inside quoted evidence."""

    model_config = ConfigDict(extra="forbid")

    start_char: int = Field(ge=0, description="Inclusive absolute source offset")
    end_char: int = Field(gt=0, description="Exclusive absolute source offset")
    exact_text: str = Field(min_length=1, description="Exact copied source text")
    exact_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    binding_mode: Literal[
        "exact", "casefold_alignment", "whitespace_alignment"
    ] = "exact"

    @model_validator(mode="after")
    def validate_emphasis(self) -> "EvidenceEmphasis":
        if self.end_char <= self.start_char:
            raise ValueError("Evidence emphasis must be non-empty")
        if hashlib.sha256(self.exact_text.encode()).hexdigest() != self.exact_hash:
            raise ValueError("Evidence emphasis text does not match exact_hash")
        return self


class CodeApplication(BaseModel):
    """A code applied to a specific passage."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    code_id: str
    doc_id: str
    quote_text: str
    speaker: Optional[str] = None
    start_char: Optional[int] = None
    end_char: Optional[int] = None
    quote_hash: Optional[str] = None  # sha256 of doc.content[start_char:end_char] (INV-1)
    emphasis: List[EvidenceEmphasis] = Field(
        default_factory=list,
        description="Semantic key points selected by the model and bound to exact source spans",
    )
    confidence: float = 0.0
    applied_by: Provenance = Provenance.LLM
    codebook_version: int = 1

    @model_validator(mode="after")
    def validate_emphasis_within_quote(self) -> "CodeApplication":
        if not self.emphasis:
            return self
        if self.start_char is None or self.end_char is None:
            raise ValueError("Evidence emphasis requires exact application offsets")
        ordered = sorted(self.emphasis, key=lambda item: (item.start_char, item.end_char))
        previous_end = self.start_char
        for item in ordered:
            if item.start_char < self.start_char or item.end_char > self.end_char:
                raise ValueError("Evidence emphasis must stay inside the application quote")
            relative_start = item.start_char - self.start_char
            relative_end = item.end_char - self.start_char
            if self.quote_text[relative_start:relative_end] != item.exact_text:
                raise ValueError("Evidence emphasis does not match the application quote")
            if item.start_char < previous_end:
                raise ValueError("Evidence emphasis spans must not overlap")
            previous_end = item.end_char
        self.emphasis = ordered
        return self


class ManualCodingDisposition(str, Enum):
    """Human coding outcome kept separate from model applications."""

    APPLIED = "applied"
    NO_CODE = "no_code"
    UNCERTAIN = "uncertain"
    NEEDS_DISCUSSION = "needs_discussion"


class HumanCodingDecision(BaseModel):
    """One human-authored exact-span or whole-segment coding decision."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=lambda: str(uuid.uuid4()), description="System-assigned decision ID")
    doc_id: str = Field(min_length=1, description="Exact source document ID")
    start_char: int = Field(ge=0, description="Inclusive source offset")
    end_char: int = Field(gt=0, description="Exclusive source offset")
    quote_text: str = Field(min_length=1, description="Server-verified source text")
    quote_hash: str = Field(min_length=1, description="Hash of the exact source span")
    code_ids: List[str] = Field(default_factory=list, description="Active codes applied to the span")
    disposition: ManualCodingDisposition = Field(description="Human coding outcome")
    actor: str = Field(min_length=1, description="Human coder identity")
    rationale: str = Field(default="", description="Optional coder rationale")
    codebook_version: int = Field(ge=1, description="Active codebook version at decision time")
    segment_id: Optional[str] = Field(default=None, description="Required whole-unit segment for non-applied dispositions")
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat(), description="Decision timestamp")

    @model_validator(mode="after")
    def validate_decision_shape(self):
        if self.start_char >= self.end_char:
            raise ValueError("Manual coding span must have a positive length")
        if self.disposition == ManualCodingDisposition.APPLIED:
            if not self.code_ids or self.segment_id is not None:
                raise ValueError("Applied manual coding requires code IDs and no segment ID")
        elif self.code_ids or not self.segment_id:
            raise ValueError(
                "Non-applied manual coding requires a segment ID and cannot carry code IDs"
            )
        return self


class HumanCodingDecisionRequest(BaseModel):
    """Strict create request for a manual coding decision."""

    model_config = ConfigDict(extra="forbid")

    doc_id: str = Field(min_length=1, description="Exact source document ID")
    start_char: int = Field(ge=0, description="Inclusive source offset")
    end_char: int = Field(gt=0, description="Exclusive source offset")
    code_ids: List[str] = Field(default_factory=list, description="Active codes to apply")
    disposition: ManualCodingDisposition = Field(description="Human coding outcome")
    actor: str = Field(min_length=1, description="Human coder identity")
    rationale: str = Field(default="", description="Optional coder rationale")
    codebook_version: int = Field(ge=1, description="Expected active codebook version")
    segment_id: Optional[str] = Field(default=None, description="Whole-unit segment ID for non-applied dispositions")

    @model_validator(mode="after")
    def validate_disposition_shape(self):
        if self.start_char >= self.end_char:
            raise ValueError("Manual coding span must have a positive length")
        if self.disposition == ManualCodingDisposition.APPLIED:
            if not self.code_ids:
                raise ValueError("Applied manual coding requires at least one code ID")
            if self.segment_id is not None:
                raise ValueError("Applied manual coding must not carry a whole-unit segment ID")
        elif self.code_ids:
            raise ValueError("Non-applied manual dispositions cannot carry code IDs")
        elif not self.segment_id:
            raise ValueError("Non-applied manual dispositions require a whole-unit segment ID")
        return self


class CalibrationReviewAction(str, Enum):
    """Researcher disposition of one frozen model application in assisted mode."""

    ACCEPT = "accept"
    REJECT = "reject"
    EDIT = "edit"


class AssistedCalibrationReview(BaseModel):
    """One assisted-review action; this is correction burden, not blind agreement."""

    model_config = ConfigDict(extra="forbid")

    model_application_id: str = Field(min_length=1)
    action: CalibrationReviewAction
    actor: str = Field(min_length=1)
    rationale: str = ""
    replacement_decision_id: Optional[str] = None
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())

    @model_validator(mode="after")
    def validate_edit_link(self):
        if self.action == CalibrationReviewAction.EDIT and not self.replacement_decision_id:
            raise ValueError("Assisted edit requires a replacement human decision ID")
        if self.action != CalibrationReviewAction.EDIT and self.replacement_decision_id:
            raise ValueError("Only assisted edits may carry a replacement decision ID")
        return self


class CalibrationRun(BaseModel):
    """Frozen project-local blind/assisted comparison packet."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str = Field(min_length=1)
    segment_ids: List[str] = Field(min_length=1)
    corpus_sha256: str = Field(min_length=64, max_length=64)
    codebook_sha256: str = Field(min_length=64, max_length=64)
    codebook_version: int = Field(ge=1)
    model_name: str = Field(min_length=1)
    model_applications: List[CodeApplication] = Field(default_factory=list)
    blind_decision_ids: List[str] = Field(default_factory=list)
    assisted_reviews: List[AssistedCalibrationReview] = Field(default_factory=list)
    assisted_opened_at: Optional[str] = None
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())

    @model_validator(mode="after")
    def validate_identity(self):
        if len(set(self.segment_ids)) != len(self.segment_ids):
            raise ValueError("Calibration segment IDs must be unique")
        if len({app.id for app in self.model_applications}) != len(self.model_applications):
            raise ValueError("Frozen calibration model application IDs must be unique")
        return self


class CalibrationRunRequest(BaseModel):
    """Strict request to freeze a project-local calibration run."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    segment_ids: List[str] = Field(min_length=1)
    model_name: str = Field(min_length=1)
    model_applications: List[CodeApplication] = Field(default_factory=list)


class AssistedCalibrationReviewRequest(BaseModel):
    """Strict create request for one assisted correction-burden action."""

    model_config = ConfigDict(extra="forbid")

    model_application_id: str = Field(min_length=1)
    action: CalibrationReviewAction
    actor: str = Field(min_length=1)
    rationale: str = ""
    replacement_decision_id: Optional[str] = None


class GroundingIssue(BaseModel):
    """A dropped quote candidate that needs audit/remediation instead of use."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    stage_name: str
    code_id: str = ""
    quote_text: str
    status: GroundingIssueStatus
    occurrence_count: int = 0
    remediation_hint: str = ""
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())


# ---------------------------------------------------------------------------
# Code relationships
# ---------------------------------------------------------------------------

class Segment(BaseModel):
    """One examined textual unit of a document (the INV-8 denominator).

    Char offsets index the original ``Document.content`` so coverage and
    agreement can be computed against a stable, examinable set of units.
    """
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    doc_id: str
    index: int = 0
    start_char: int = 0
    end_char: int = 0
    speaker: str = ""
    text: str = ""
    # Exhaustive-coding decision (INV-8): None = not examined, "coded" = >=1 code
    # applied, "no_code" = examined but no code applies. Distinguishes
    # "not relevant" from "never examined".
    decision: Optional[str] = None


class CodeRelationship(BaseModel):
    """Relationship between two codes."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    source_code_id: str
    target_code_id: str
    relationship_type: str = "related_to"
    strength: float = 0.0
    evidence: List[str] = Field(default_factory=list)
    evidence_application_ids: List[str] = Field(
        default_factory=list,
        description=(
            "Explicit source-anchored code application IDs supporting this relationship. "
            "Legacy free-text evidence is not treated as verified source evidence."
        ),
    )
    conditions: List[str] = Field(default_factory=list)
    consequences: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Entities
# ---------------------------------------------------------------------------

class Entity(BaseModel):
    """A named entity extracted from the corpus."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    entity_type: str = "concept"  # person, organization, concept, tool, etc.
    description: str = ""
    doc_ids: List[str] = Field(default_factory=list)


class DomainEntityRelationship(BaseModel):
    """Relationship between two entities."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    entity_1_id: str
    entity_2_id: str
    relationship_type: str
    strength: float = 0.0
    supporting_evidence: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Analysis artifacts
# ---------------------------------------------------------------------------

class AnalysisMemo(BaseModel):
    """Analytical memo."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    memo_type: str = "theoretical"  # theoretical, methodological, pattern, cross_case
    title: str = ""
    content: str = ""
    code_refs: List[str] = Field(default_factory=list)
    doc_refs: List[str] = Field(default_factory=list)
    created_by: Provenance = Provenance.LLM
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())


class EvidenceCollectionMember(BaseModel):
    """Immutable source snapshot retained in a researcher evidence collection."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    source_record_id: str
    code_id: str
    doc_id: str
    start_char: int
    end_char: int
    quote_text: str
    quote_hash: str
    claim_ids: List[str] = Field(default_factory=list)


class EvidenceCollection(BaseModel):
    """A researcher-owned, source-verifiable set of retained evidence."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    description: str = ""
    members: List[EvidenceCollectionMember] = Field(default_factory=list)
    archived: bool = False
    created_by: Provenance = Provenance.HUMAN
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())
    archived_at: Optional[str] = None


class CollectionMemo(BaseModel):
    """Plain-text researcher memo explicitly attached to one evidence collection."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    collection_id: str
    title: str
    content: str
    created_by: Provenance = Provenance.HUMAN
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())


class ObservedPattern(BaseModel):
    """A first-class descriptive pattern observed in the analyzed corpus.

    Patterns are accounting objects, not causal claims. They may become inputs to
    later abductive or process-tracing stages, but they default to descriptive
    status and must not be reported as causal proof.
    """
    id: str = Field(default_factory=lambda: f"pattern_{uuid.uuid4()}")
    source_stage: str = Field(description="Pipeline stage or component that produced this pattern")
    pattern_kind: ObservedPatternKind = Field(description="Kind of descriptive pattern observed")
    summary: str = Field(description="Human-readable description of the observed pattern")
    code_ids: List[str] = Field(default_factory=list, description="Code IDs involved in the pattern")
    doc_ids: List[str] = Field(default_factory=list, description="Document IDs in the pattern scope")
    application_ids: List[str] = Field(default_factory=list, description="CodeApplication IDs supporting the pattern")
    support_anchors: List[ClaimAnchor] = Field(default_factory=list, description="Source spans supporting the pattern when available")
    strength: Optional[float] = Field(default=None, description="Descriptive strength within the observed denominator, when applicable")
    count: int = Field(default=0, description="Observed count for this pattern within the producing stage's denominator")
    total: int = Field(default=0, description="Denominator count used by the producing stage, when applicable")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional stage-specific descriptive metadata")
    causal_interpretation_status: CausalInterpretationStatus = Field(
        default=CausalInterpretationStatus.DESCRIPTIVE_ONLY,
        description="Interpretive status; defaults to descriptive-only and is not causal proof.",
    )
    created_by: Provenance = Field(default=Provenance.SYSTEM, description="Who produced this pattern")
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())


class AbductiveCandidateExplanation(BaseModel):
    """A provisional explanation candidate generated from observed patterns.

    Candidate explanations are hypotheses for review and future process tracing.
    They are not causal proof and are not promoted into analytic claims by
    default.
    """
    id: str = Field(default_factory=lambda: f"abductive_{uuid.uuid4()}")
    source_stage: str = Field(description="Pipeline stage or component that produced this candidate")
    source_pattern_ids: List[str] = Field(description="ObservedPattern IDs this candidate attempts to explain")
    explanation_text: str = Field(description="Plain-language provisional explanation")
    mechanism_summary: str = Field(description="Concise mechanism or process implied by the explanation")
    rival_explanations: List[str] = Field(
        default_factory=list,
        description="Plausible alternative explanations that could account for the same pattern",
    )
    observable_implications: List[str] = Field(
        default_factory=list,
        description="What should be observable in the data or future process trace if this explanation is right",
    )
    evidence_gaps: List[str] = Field(
        default_factory=list,
        description="Missing evidence needed before this candidate could be treated as more than provisional",
    )
    confidence: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Optional provisional confidence; not calibration evidence",
    )
    status: AbductiveExplanationStatus = Field(
        default=AbductiveExplanationStatus.CANDIDATE,
        description="Candidate review/promotion status; defaults to provisional candidate",
    )
    created_by: Provenance = Field(default=Provenance.LLM, description="Who produced this candidate")
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())


class ClaimAnchor(BaseModel):
    """A source-span reference supporting or contradicting an analytic claim."""
    doc_id: str = Field(description="Document containing the anchored evidence span")
    start_char: Optional[int] = Field(default=None, description="Start offset in the source document")
    end_char: Optional[int] = Field(default=None, description="End offset in the source document")
    quote_text: str = Field(default="", description="Evidence text for human inspection")
    quote_hash: Optional[str] = Field(default=None, description="Hash of the anchored source span")
    segment_id: Optional[str] = Field(default=None, description="Segment ID when the anchor maps to INV-8 segment universe")
    code_application_id: Optional[str] = Field(default=None, description="CodeApplication ID when the anchor originates from a code application")


class ClaimScope(BaseModel):
    """The bounded analytic scope a claim applies to."""
    corpus_level: bool = Field(default=False, description="True when the claim is scoped to the analyzed corpus as a whole")
    claim_ids: List[str] = Field(default_factory=list, description="AnalyticClaim IDs this claim refers to or challenges")
    doc_ids: List[str] = Field(default_factory=list, description="Document IDs the claim is scoped to")
    code_ids: List[str] = Field(default_factory=list, description="Code IDs the claim refers to")
    segment_ids: List[str] = Field(default_factory=list, description="Segment IDs the claim refers to")
    application_ids: List[str] = Field(default_factory=list, description="CodeApplication IDs the claim refers to")
    entity_ids: List[str] = Field(default_factory=list, description="Entity IDs the claim refers to")
    relationship_ids: List[str] = Field(default_factory=list, description="Relationship IDs the claim refers to")
    participant_names: List[str] = Field(default_factory=list, description="Participant names or labels the claim refers to")


class ClaimRevision(BaseModel):
    """One retained revision/adjudication event for an analytic claim."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), description="System-assigned revision identifier")
    actor: Provenance = Field(description="Who performed the revision or adjudication action")
    action: str = Field(description="Action performed, such as approve, revise, withdraw, or challenge")
    rationale: str = Field(default="", description="Reason the action was taken")
    previous_claim_text: Optional[str] = Field(default=None, description="Claim text before the revision, if changed")
    new_claim_text: Optional[str] = Field(default=None, description="Claim text after the revision, if changed")
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat(), description="Revision timestamp")


class AnalyticClaim(BaseModel):
    """A first-class substantive analytic assertion (INV-9)."""
    id: str = Field(default_factory=lambda: f"claim_{uuid.uuid4()}", description="System-assigned claim identifier")
    claim_kind: ClaimKind = Field(description="Type of claim being represented")
    source_stage: str = Field(description="Pipeline stage or component that produced the claim")
    claim_text: str = Field(description="Human-readable analytic assertion")
    scope: ClaimScope = Field(default_factory=ClaimScope, description="Bounded scope of the claim")
    origin_object_type: str = Field(description="Domain object type the claim was derived from")
    origin_object_id: str = Field(description="Domain object ID or stable synthetic key the claim was derived from")
    supporting_anchors: List[ClaimAnchor] = Field(default_factory=list, description="Source spans that support the claim")
    contrary_anchors: List[ClaimAnchor] = Field(default_factory=list, description="Source spans that challenge or contradict the claim")
    support_status: ClaimSupportStatus = Field(default=ClaimSupportStatus.NEEDS_ANCHOR, description="Current support state for the claim")
    adjudication_status: ClaimAdjudicationStatus = Field(default=ClaimAdjudicationStatus.PENDING, description="Current adjudication state")
    revision_history: List[ClaimRevision] = Field(default_factory=list, description="Chronological review/revision history")
    created_by: Provenance = Field(default=Provenance.LLM, description="Who produced the initial claim")
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat(), description="Claim creation timestamp")


class ClaimRelationship(BaseModel):
    """A first-class directed relationship between two analytic claims."""
    id: str = Field(default_factory=lambda: f"claim_rel_{uuid.uuid4()}", description="System-assigned relationship identifier")
    source_stage: str = Field(description="Pipeline stage or component that produced the relationship")
    source_claim_id: str = Field(description="Upstream or summarizing claim ID")
    target_claim_id: str = Field(description="Related claim ID")
    relationship_type: str = Field(description="Directed relation type such as elaborates, synthesizes, or contrasts")
    rationale: str = Field(default="", description="Deterministic explanation for why the relationship exists")
    created_by: Provenance = Field(default=Provenance.SYSTEM, description="Who produced the relationship")
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat(), description="Relationship creation timestamp")


class HumanReviewDecision(BaseModel):
    """Record of a human review action."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    target_type: str  # "code", "code_application", "codebook", "claim"
    target_id: str
    action: ReviewAction
    rationale: str = ""
    new_value: Optional[Dict[str, Any]] = None
    is_active: bool = Field(
        default=True,
        description="True when this decision applies to the current target object.",
    )
    inactive_reason: str = Field(
        default="",
        description="Reason this decision is historical-only when is_active is false.",
    )
    inactive_at: Optional[str] = Field(
        default=None,
        description="Timestamp when this decision became historical-only.",
    )
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())


# ---------------------------------------------------------------------------
# Pipeline tracking
# ---------------------------------------------------------------------------

class AnalysisPhaseResult(BaseModel):
    """Audit trail entry for a single pipeline phase."""
    phase_name: str
    status: PipelineStatus = PipelineStatus.PENDING
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    input_summary: Dict[str, Any] = Field(default_factory=dict)
    output_summary: Dict[str, Any] = Field(default_factory=dict)
    error_message: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Speaker / Perspective analysis
# ---------------------------------------------------------------------------

class ParticipantPerspective(BaseModel):
    """A participant's perspective derived from analysis."""
    name: str
    role: str = ""
    characteristics: List[str] = Field(default_factory=list)
    perspective_summary: str = ""
    position_statements: List[str] = Field(default_factory=list)
    codes_emphasized: List[str] = Field(default_factory=list)
    doc_id: Optional[str] = None


class PerspectiveAnalysis(BaseModel):
    """Speaker/perspective analysis results."""
    participants: List[ParticipantPerspective] = Field(default_factory=list)
    consensus_themes: List[str] = Field(default_factory=list)
    divergent_viewpoints: List[str] = Field(default_factory=list)
    perspective_mapping: Dict[str, List[str]] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Synthesis
# ---------------------------------------------------------------------------

class Recommendation(BaseModel):
    """An actionable recommendation."""
    title: str
    description: str = ""
    priority: str = "medium"
    supporting_themes: List[str] = Field(default_factory=list)


class SynthesisProposition(BaseModel):
    """One persisted analytic proposition with its exact evidence authority."""

    model_config = ConfigDict(extra="forbid")

    id: str
    kind: Literal["key_finding", "cross_cutting_pattern"]
    text: str = Field(min_length=1)
    supporting_application_ids: List[str] = Field(default_factory=list)
    supporting_code_ids: List[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_unique_evidence(self):
        if len(self.supporting_application_ids) != len(
            set(self.supporting_application_ids)
        ):
            raise ValueError("Synthesis proposition application IDs must be unique")
        if len(self.supporting_code_ids) != len(set(self.supporting_code_ids)):
            raise ValueError("Synthesis proposition code IDs must be unique")
        return self


class SynthesisRelationshipCoverageRecord(BaseModel):
    """Persisted synthesis disposition joined to one upstream relationship."""

    contract_version: Literal[1, 2] = 2
    disposition: Literal["represented", "omitted"]
    statement_kind: Literal[
        "key_finding",
        "cross_cutting_pattern",
        "none",
    ] = "none"
    statement_index: int = Field(default=-1, ge=-1)
    omission_reason: Literal[
        "none",
        "insufficient_exact_relationship_evidence",
        "legacy_unclassified",
    ] = "none"
    legacy_omission_reason: str = Field(
        default="",
        exclude_if=lambda value: not value,
    )

    @model_validator(mode="after")
    def validate_disposition_fields(self):
        """Keep represented and omitted persisted shapes mutually exclusive."""
        if self.contract_version == 1:
            if (
                self.disposition != "omitted"
                or self.statement_kind != "none"
                or self.statement_index != -1
                or self.omission_reason != "legacy_unclassified"
                or not self.legacy_omission_reason
            ):
                raise ValueError(
                    "Legacy relationship coverage requires its preserved "
                    "omission reason"
                )
            return self
        if self.legacy_omission_reason:
            raise ValueError(
                "Typed relationship coverage cannot carry a legacy omission"
            )
        if self.disposition == "represented":
            if (
                self.statement_kind == "none"
                or self.statement_index < 0
                or self.omission_reason != "none"
            ):
                raise ValueError(
                    "Represented relationship coverage requires a typed statement "
                    "reference and no omission"
                )
        elif (
            self.statement_kind != "none"
            or self.statement_index != -1
            or self.omission_reason
            != "insufficient_exact_relationship_evidence"
        ):
            raise ValueError(
                "Omitted relationship coverage requires only exact-evidence "
                "insufficiency"
            )
        return self


class Synthesis(BaseModel):
    """Final synthesis from the analysis."""
    model_config = ConfigDict(extra="forbid")

    executive_summary: str = ""
    propositions: List[SynthesisProposition] = Field(default_factory=list)
    relationship_coverage: Dict[str, SynthesisRelationshipCoverageRecord] = Field(
        default_factory=dict,
        exclude=True,
    )
    recommendations: List[Recommendation] = Field(default_factory=list)
    confidence_assessment: Dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def migrate_legacy_synthesis(cls, value):
        """Migrate parallel proposition storage and short-lived coverage text."""
        if not isinstance(value, dict):
            return value
        value = dict(value)
        legacy_fields = (
            "key_findings",
            "cross_cutting_patterns",
            "key_finding_support",
            "cross_cutting_pattern_support",
            "key_finding_application_support",
            "cross_cutting_pattern_application_support",
        )
        supplied_legacy = any(field in value for field in legacy_fields)
        if "propositions" in value and supplied_legacy:
            raise ValueError(
                "Synthesis cannot contain canonical propositions and legacy "
                "parallel proposition fields"
            )
        if "propositions" not in value:
            propositions = []
            specs = (
                (
                    "key_finding",
                    "key_findings",
                    "key_finding_support",
                    "key_finding_application_support",
                    "finding",
                ),
                (
                    "cross_cutting_pattern",
                    "cross_cutting_patterns",
                    "cross_cutting_pattern_support",
                    "cross_cutting_pattern_application_support",
                    "pattern",
                ),
            )
            for kind, texts_field, codes_field, apps_field, prefix in specs:
                texts = value.get(texts_field, [])
                code_support = value.get(codes_field, {})
                application_support = value.get(apps_field, {})
                for index, text in enumerate(texts):
                    propositions.append(
                        {
                            "id": f"{prefix}:{index}",
                            "kind": kind,
                            "text": text,
                            "supporting_application_ids": application_support.get(
                                text, []
                            ),
                            "supporting_code_ids": code_support.get(text, []),
                        }
                    )
            value["propositions"] = propositions
        for field in legacy_fields:
            value.pop(field, None)
        coverage = value.get("relationship_coverage")
        if not isinstance(coverage, dict):
            return value
        def proposition_value(item, field):
            if isinstance(item, dict):
                return item.get(field)
            return getattr(item, field)

        key_findings = [
            proposition_value(item, "text")
            for item in value["propositions"]
            if proposition_value(item, "kind") == "key_finding"
        ]
        patterns = [
            proposition_value(item, "text")
            for item in value["propositions"]
            if proposition_value(item, "kind") == "cross_cutting_pattern"
        ]
        migrated = {}
        changed = False
        for relationship_id, raw in coverage.items():
            if not isinstance(raw, dict) or "statement" not in raw:
                migrated[relationship_id] = raw
                continue
            changed = True
            statement = raw.get("statement", "")
            if raw.get("disposition") == "represented":
                if statement in key_findings:
                    statement_kind = "key_finding"
                    statement_index = key_findings.index(statement)
                elif statement in patterns:
                    statement_kind = "cross_cutting_pattern"
                    statement_index = patterns.index(statement)
                else:
                    raise ValueError(
                        "Legacy represented relationship statement is not emitted"
                    )
                migrated[relationship_id] = {
                    "contract_version": 2,
                    "disposition": "represented",
                    "statement_kind": statement_kind,
                    "statement_index": statement_index,
                    "omission_reason": "none",
                }
            else:
                migrated[relationship_id] = {
                    "contract_version": 1,
                    "disposition": "omitted",
                    "statement_kind": "none",
                    "statement_index": -1,
                    "omission_reason": "legacy_unclassified",
                    "legacy_omission_reason": raw.get(
                        "omission_reason",
                        "Legacy omission reason unavailable",
                    ),
                }
        if not changed:
            return value
        updated = dict(value)
        updated["relationship_coverage"] = migrated
        return updated

    @model_validator(mode="after")
    def validate_proposition_identity(self):
        ids = [item.id for item in self.propositions]
        if len(ids) != len(set(ids)):
            raise ValueError("Synthesis proposition IDs must be unique")
        for kind in ("key_finding", "cross_cutting_pattern"):
            texts = [item.text for item in self.propositions if item.kind == kind]
            if len(texts) != len(set(texts)):
                raise ValueError(f"Synthesis {kind} text must be unique")
        return self

    @property
    def key_findings(self) -> List[str]:
        return [
            item.text for item in self.propositions if item.kind == "key_finding"
        ]

    @property
    def cross_cutting_patterns(self) -> List[str]:
        return [
            item.text
            for item in self.propositions
            if item.kind == "cross_cutting_pattern"
        ]

    def _support_projection(self, kind: str, field: str) -> Dict[str, List[str]]:
        return {
            item.text: list(getattr(item, field))
            for item in self.propositions
            if item.kind == kind
        }

    @property
    def key_finding_support(self) -> Dict[str, List[str]]:
        return self._support_projection("key_finding", "supporting_code_ids")

    @property
    def cross_cutting_pattern_support(self) -> Dict[str, List[str]]:
        return self._support_projection(
            "cross_cutting_pattern", "supporting_code_ids"
        )

    @property
    def key_finding_application_support(self) -> Dict[str, List[str]]:
        return self._support_projection(
            "key_finding", "supporting_application_ids"
        )

    @property
    def cross_cutting_pattern_application_support(self) -> Dict[str, List[str]]:
        return self._support_projection(
            "cross_cutting_pattern", "supporting_application_ids"
        )


# ---------------------------------------------------------------------------
# Grounded Theory specific
# ---------------------------------------------------------------------------

class IRRCodingPass(BaseModel):
    """Record of a single coding pass for inter-rater reliability."""
    pass_index: int
    prompt_suffix: str
    model_name: str
    codes_discovered: List[str] = Field(default_factory=list)
    code_details: List[Dict[str, Any]] = Field(default_factory=list)
    timestamp: str = ""


class IRRResult(BaseModel):
    """Inter-rater reliability analysis results."""
    num_passes: int
    passes: List[IRRCodingPass] = Field(default_factory=list)
    aligned_codes: List[str] = Field(default_factory=list)
    unmatched_codes: List[str] = Field(default_factory=list)
    coding_matrix: Dict[str, List[int]] = Field(default_factory=dict)
    percent_agreement: float = 0.0
    cohens_kappa: Optional[float] = None
    fleiss_kappa: Optional[float] = None
    gwet_ac1: Optional[float] = None
    interpretation: str = ""
    # Application-level agreement (requires exhaustive coding). Positive
    # application metrics compare segment x code cells; segment-decision metrics
    # compare coded/no_code/not_examined decisions over the segment universe.
    application_level: bool = False
    application_units: int = 0  # number of (segment, code) cells compared
    application_percent_agreement: Optional[float] = None
    application_cohens_kappa: Optional[float] = None
    application_fleiss_kappa: Optional[float] = None
    application_gwet_ac1: Optional[float] = None
    application_interpretation: str = ""
    application_matrix: Dict[str, List[int]] = Field(default_factory=dict)
    segment_decision_units: int = 0  # number of segment decision rows compared
    segment_decision_percent_agreement: Optional[float] = None
    segment_decision_cohens_kappa: Optional[float] = None
    segment_decision_fleiss_kappa: Optional[float] = None
    segment_decision_gwet_ac1: Optional[float] = None
    segment_decision_interpretation: str = ""
    segment_decision_matrix: Dict[str, List[str]] = Field(default_factory=dict)
    timestamp: str = ""


class StabilityResult(BaseModel):
    """Multi-run stability analysis results.

    Shows how consistently the LLM produces codes across identical runs,
    addressing non-determinism concerns for academic reviewers.
    """
    num_runs: int
    code_stability: Dict[str, float] = Field(
        default_factory=dict,
        description="Per-code stability score: fraction of runs the code appeared in",
    )
    stable_codes: List[str] = Field(
        default_factory=list,
        description="Codes appearing in >= 80% of runs",
    )
    moderate_codes: List[str] = Field(
        default_factory=list,
        description="Codes appearing in 50-79% of runs",
    )
    unstable_codes: List[str] = Field(
        default_factory=list,
        description="Codes appearing in < 50% of runs",
    )
    overall_stability: float = 0.0
    coding_matrix: Dict[str, List[int]] = Field(default_factory=dict)
    run_details: List[Dict[str, Any]] = Field(default_factory=list)
    model_name: str = ""
    timestamp: str = ""


# ---------------------------------------------------------------------------
# Typed return models for pure functions
# ---------------------------------------------------------------------------

class CodebookChangeResult(BaseModel):
    """Result of comparing two codebooks."""
    pct_change: float = 0.0
    added_codes: List[str] = Field(default_factory=list)
    removed_codes: List[str] = Field(default_factory=list)
    modified_codes: List[str] = Field(default_factory=list)
    stable_codes: List[str] = Field(default_factory=list)
    old_code_count: int = 0
    new_code_count: int = 0


class SaturationCheckResult(BaseModel):
    """Result of a saturation check."""
    saturated: bool = False
    change_metrics: Optional[CodebookChangeResult] = None
    iteration: int = 1
    message: str = ""


class CategorySaturationDiagnostic(BaseModel):
    """Per-category diagnostic for grounded-theory category adequacy."""
    code_id: str = Field(description="Code/category identifier being assessed")
    code_name: str = Field(description="Human-readable code/category name")
    property_count: int = Field(description="Number of named properties recorded for the category")
    dimension_count: int = Field(description="Number of dimensional variations recorded for the category")
    supporting_application_count: int = Field(description="Number of code applications supporting the category")
    supporting_document_count: int = Field(description="Number of distinct documents supporting the category")
    status: str = Field(description="Diagnostic status: adequate, developing, or underdeveloped")
    gaps: List[str] = Field(default_factory=list, description="Named adequacy gaps for this category")


class CategorySaturationSummary(BaseModel):
    """Diagnostic summary for GT category adequacy, separate from codebook stability."""
    status: str = Field(description="Diagnostic availability/status label")
    categories: List[CategorySaturationDiagnostic] = Field(
        default_factory=list,
        description="Per-category adequacy diagnostics",
    )
    all_categories_adequate: bool = Field(description="True when every observed category meets thresholds")
    adequate_count: int = Field(description="Number of categories meeting deterministic adequacy thresholds")
    developing_count: int = Field(description="Number of partially developed categories")
    underdeveloped_count: int = Field(description="Number of categories with no observed development")
    min_properties: int = Field(description="Minimum properties threshold used by the diagnostic")
    min_dimensions: int = Field(description="Minimum dimensions threshold used by the diagnostic")
    min_supporting_applications: int = Field(description="Minimum supporting applications threshold used")
    min_supporting_documents: int = Field(description="Minimum supporting documents threshold used")
    note: str = Field(description="Honest framing for interpreting the diagnostic")


class CrossInterviewResult(BaseModel):
    """Result of cross-interview pattern analysis."""
    shared_codes: Dict[str, List[str]] = Field(default_factory=dict)
    unique_codes: Dict[str, List[str]] = Field(default_factory=dict)
    consensus_themes: List[Dict[str, Any]] = Field(default_factory=list)
    divergent_themes: List[Dict[str, Any]] = Field(default_factory=list)
    co_occurrences: List[Dict[str, Any]] = Field(default_factory=list)
    perspective_consensus: List[Dict[str, Any]] = Field(default_factory=list)
    perspective_divergence: List[Dict[str, Any]] = Field(default_factory=list)
    code_doc_matrix: Dict[str, List[str]] = Field(default_factory=dict)
    doc_code_matrix: Dict[str, List[str]] = Field(default_factory=dict)


class ReviewSummary(BaseModel):
    """Summary of review state."""
    codes_count: int = 0
    applications_count: int = 0
    claims_count: int = 0
    relationships_count: int = 0
    abductive_candidates_count: int = 0
    existing_decisions: int = 0
    active_decisions: int = Field(
        default=0,
        description="Number of review decisions that still apply to current targets",
    )
    inactive_decisions: int = Field(
        default=0,
        description="Number of historical-only review decisions whose targets no longer apply",
    )
    pipeline_status: str = ""
    current_phase: Optional[str] = None


class SamplingSuggestion(BaseModel):
    """A suggestion for which document to code next."""
    doc_id: str
    doc_name: str
    reason: str = ""
    gap_codes: List[str] = Field(default_factory=list)
    priority_score: float = 0.0


class CoreCategoryResult(BaseModel):
    """Core category from grounded theory selective coding."""
    category_name: str
    definition: str = ""
    central_phenomenon: str = ""
    related_categories: List[str] = Field(default_factory=list)
    theoretical_properties: List[str] = Field(default_factory=list)
    explanatory_power: str = ""
    integration_rationale: str = ""


class TheoreticalModelResult(BaseModel):
    """Theoretical model from grounded theory integration."""
    model_name: str = ""
    core_categories: List[str] = Field(default_factory=list)
    theoretical_framework: str = ""
    propositions: List[str] = Field(default_factory=list)
    conceptual_relationships: List[str] = Field(default_factory=list)
    scope_conditions: List[str] = Field(default_factory=list)
    implications: List[str] = Field(default_factory=list)
    future_research: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Top-level container
# ---------------------------------------------------------------------------

class ProjectConfig(BaseModel):
    """Configuration snapshot for the project."""
    methodology: Methodology = Methodology.DEFAULT
    model_name: str = DEFAULT_EXECUTION_MODEL
    model_justification: Optional[str] = Field(
        default=None,
        description="Required shared-client reason when model_name is not the default.",
    )
    codebook_policy: Optional[CodebookPolicy] = Field(
        default=None,
        description=(
            "Explicit codebook seed/evolution policy. Null preserves legacy "
            "discover-and-activate behavior."
        ),
    )
    analytic_goal: Optional[AnalyticGoal] = Field(
        default=None,
        description=(
            "Research purpose governing semantic analysis. Separate from the "
            "corpus population and sampling boundary."
        ),
    )
    auto_refresh_higher_order_on_recode: bool = Field(
        default=False,
        description=(
            "When true, incremental recode defaults to refreshing "
            "methodology-specific higher-order outputs after coding new documents."
        ),
    )
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())
    extra: Dict[str, Any] = Field(default_factory=dict)


class ProjectState(BaseModel):
    """
    Top-level container holding the entire analysis state.

    Can be serialized to / deserialized from JSON for persistence.
    """
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str = "Untitled Project"
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now().isoformat())

    # Configuration
    config: ProjectConfig = Field(default_factory=ProjectConfig)

    # Document layer
    corpus: Corpus = Field(default_factory=Corpus)
    corpus_scope: Optional[CorpusScope] = Field(
        default=None,
        description="Optional analytic boundary that constrains interpretation of corpus-level claims.",
    )
    last_run_analytic_goal: Optional[FrozenAnalyticGoal] = Field(
        default=None,
        description=(
            "Goal snapshot and digest for the most recent governed pipeline run; "
            "not changed by later project-configuration edits."
        ),
    )

    # Coding layer
    codebook: Codebook = Field(default_factory=Codebook)
    code_applications: List[CodeApplication] = Field(default_factory=list)
    human_coding_decisions: List[HumanCodingDecision] = Field(
        default_factory=list,
        description="Human-authored coding layer, separate from model applications",
    )
    calibration_runs: List[CalibrationRun] = Field(default_factory=list)
    grounding_issues: List[GroundingIssue] = Field(default_factory=list)
    segments: List[Segment] = Field(default_factory=list)  # the INV-8 segment universe
    code_relationships: List[CodeRelationship] = Field(default_factory=list)

    # Entity layer
    entities: List[Entity] = Field(default_factory=list)
    entity_relationships: List[DomainEntityRelationship] = Field(default_factory=list)

    # Perspectives
    perspective_analysis: Optional[PerspectiveAnalysis] = None

    # Synthesis
    synthesis: Optional[Synthesis] = None

    # Grounded theory specifics (populated only for GT methodology)
    core_categories: List[CoreCategoryResult] = Field(default_factory=list)
    theoretical_model: Optional[TheoreticalModelResult] = None
    grounded_theory_development: Optional[GroundedTheoryDevelopmentPackage] = Field(
        default=None,
        description=(
            "Grounded theory developed from this project's own corpus: incidents, "
            "constant comparisons, categories with properties and dimensions, "
            "theoretical memos, one integrating core process, typed relationships, "
            "and scoped propositions, bound to the exact source units they came from"
        ),
    )

    # Inter-rater reliability
    irr_result: Optional[IRRResult] = None
    stability_result: Optional[StabilityResult] = None

    # Analytical artifacts
    memos: List[AnalysisMemo] = Field(default_factory=list)
    evidence_collections: List[EvidenceCollection] = Field(default_factory=list)
    collection_memos: List[CollectionMemo] = Field(default_factory=list)
    saved_evidence_queries: List[SavedEvidenceQuery] = Field(default_factory=list)
    analysis_subject_configuration: Optional[AnalysisSubjectConfiguration] = None
    observed_patterns: List[ObservedPattern] = Field(default_factory=list)
    abductive_explanations: List[AbductiveCandidateExplanation] = Field(default_factory=list)
    claims: List[AnalyticClaim] = Field(default_factory=list)
    claim_relationships: List[ClaimRelationship] = Field(default_factory=list)
    review_decisions: List[HumanReviewDecision] = Field(default_factory=list)

    # Pipeline tracking
    phase_results: List[AnalysisPhaseResult] = Field(default_factory=list)
    current_phase: Optional[str] = None
    pipeline_status: PipelineStatus = PipelineStatus.PENDING

    # Iteration tracking
    iteration: int = 1
    codebook_history: List[Codebook] = Field(default_factory=list)
    pending_codebook_proposals: List[CodebookProposal] = Field(
        default_factory=list,
        description="Inactive LLM suggestions retained separately from the active codebook",
    )
    codebook_seed_merge_reviews: List[CodebookSeedMergeReview] = Field(
        default_factory=list,
        description="Persisted explicit seed-conflict reviews before codebook activation",
    )
    stale_recode_required: bool = Field(
        default=False,
        description="True when active-codebook changes leave prior applications stale",
    )

    # Data warnings
    data_warnings: List[str] = Field(default_factory=list)

    def touch(self) -> None:
        """Update the updated_at timestamp."""
        self.updated_at = datetime.now().isoformat()

    def get_phase_result(self, phase_name: str) -> Optional[AnalysisPhaseResult]:
        """Get result for a specific phase."""
        for pr in self.phase_results:
            if pr.phase_name == phase_name:
                return pr
        return None

    def add_phase_result(self, result: AnalysisPhaseResult) -> None:
        """Add or update a phase result."""
        for i, pr in enumerate(self.phase_results):
            if pr.phase_name == result.phase_name:
                self.phase_results[i] = result
                return
        self.phase_results.append(result)

    def get_coded_doc_ids(self) -> set:
        """Return set of document IDs that have at least one code application."""
        return {app.doc_id for app in self.code_applications}

    def get_uncoded_doc_ids(self) -> list:
        """Return list of document IDs with no code applications."""
        coded = self.get_coded_doc_ids()
        return [d.id for d in self.corpus.documents if d.id not in coded]
