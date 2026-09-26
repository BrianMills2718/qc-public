"""
Pydantic schemas for structured qualitative coding analysis output.
These schemas define the exact structure expected from LLM-based analysis phases.
"""

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, model_validator
from typing import List, Literal, Optional

from qc_clean.schemas.validators import Confidence01

_GENERATED_PARAPHRASE = (
    "Generated analytic paraphrase; do not use single, double, curly, "
    "guillemet, or Markdown block quotation presentation"
)


class ThematicCode(BaseModel):
    """Individual thematic code in hierarchical structure"""
    id: str = Field(..., description="Unique ID in CAPS_WITH_UNDERSCORES format")
    name: str = Field(..., description="Human-readable code name")
    description: str = Field(..., description="2-3 sentence detailed description")
    semantic_definition: str = Field(..., description="Clear definition of what qualifies")
    parent_id: Optional[str] = Field(None, description="ID of parent code, null for top-level")
    level: int = Field(..., description="Hierarchy level (0=top, 1=sub, 2=detailed)")
    example_quotes: List[str] = Field(
        default_factory=list,
        description=(
            "Source spans must be contiguous and copied exactly from one interviewee response, "
            "normally 2 per code; no ellipses, stitched phrases, paraphrase, or "
            "editorial text"
        ),
    )
    mention_count: int = Field(..., description="Approximate number of times this theme is mentioned or referenced in the interviews")
    discovery_confidence: Confidence01 = Field(..., description="Confidence score from 0.0 to 1.0 using the FULL range: 0.0-0.3 weak, 0.3-0.6 moderate, 0.6-0.8 strong, 0.8-1.0 very strong")
    reasoning: str = Field(
        default="",
        description="Brief explanation of why this code was created and what analytical decision led to it",
    )


class CodeHierarchy(BaseModel):
    """Complete hierarchical code structure from Phase 1 analysis"""
    codes: List[ThematicCode] = Field(default_factory=list, description="Complete hierarchical code structure")
    total_codes: int = Field(..., description="Total number of codes identified")
    analysis_confidence: float = Field(..., description="Overall analysis confidence")
    analytical_memo: str = Field(
        default="",
        description="Analytical memo: record your reasoning, uncertainties, and emerging patterns",
    )


class SegmentDecision(BaseModel):
    """Exhaustive coding: the code decision for one segment of the corpus."""
    segment_index: int = Field(..., description="0-based index of the segment (as numbered in the prompt)")
    code_ids: List[str] = Field(default_factory=list, description="IDs of codes that apply to this segment; EMPTY means no code applies (examined, not relevant)")


class ExhaustiveCodingResponse(BaseModel):
    """Legacy combined discovery/application response.

    Kept only for persisted/test compatibility. The live exhaustive path uses
    ``CodeHierarchy`` discovery followed by strict
    ``ThematicCoverageBatchResponse`` application batches.
    """
    codes: List[ThematicCode] = Field(default_factory=list, description="The hierarchical codebook discovered across the corpus")
    decisions: List[SegmentDecision] = Field(default_factory=list, description="One decision per segment — EVERY segment index must appear exactly once")
    total_codes: int = Field(default=0, description="Total number of codes")
    analysis_confidence: float = Field(default=0.0, description="Overall analysis confidence")
    analytical_memo: str = Field(default="", description="Analytical memo: reasoning, uncertainties, emerging patterns")


class ThematicCoverageDecision(BaseModel):
    """One locally bound decision stored against a stable primary unit ID."""

    model_config = ConfigDict(extra="forbid")

    unit_id: str = Field(description="Exact unit_id supplied in the application prompt")
    code_ids: List[str] = Field(
        default_factory=list,
        description="Exact frozen code IDs applying to the primary unit; empty means no_code",
    )

    @model_validator(mode="after")
    def require_exact_ids(self) -> "ThematicCoverageDecision":
        self.unit_id = self.unit_id.strip()
        self.code_ids = [code_id.strip() for code_id in self.code_ids]
        if not self.unit_id:
            raise ValueError("Thematic coverage decisions require a non-empty unit_id")
        if any(not code_id for code_id in self.code_ids):
            raise ValueError("Thematic coverage decision code_ids must be non-empty")
        if len(set(self.code_ids)) != len(self.code_ids):
            raise ValueError("Thematic coverage decision code_ids must be unique")
        return self


class ThematicCoverageIndexDecision(BaseModel):
    """One model-facing decision for a batch-local primary target index."""

    model_config = ConfigDict(extra="forbid")

    target_index: int = Field(
        description="Exact 0-based target_index supplied in the current batch"
    )
    code_ids: List[str] = Field(
        default_factory=list,
        description="Exact frozen code IDs applying to the target; empty means no_code",
    )
    @model_validator(mode="after")
    def require_exact_code_ids(self) -> "ThematicCoverageIndexDecision":
        self.code_ids = [code_id.strip() for code_id in self.code_ids]
        if any(not code_id for code_id in self.code_ids):
            raise ValueError("Thematic coverage decision code_ids must be non-empty")
        if len(set(self.code_ids)) != len(self.code_ids):
            raise ValueError("Thematic coverage decision code_ids must be unique")
        return self


class ThematicEvidenceSpan(BaseModel):
    """One model-facing local evidence interval for one selected code."""

    model_config = ConfigDict(extra="forbid")

    code_id: str
    start_char: int = Field(ge=0)
    end_char: int = Field(gt=0)

    @model_validator(mode="after")
    def require_nonempty_code(self) -> "ThematicEvidenceSpan":
        self.code_id = self.code_id.strip()
        if not self.code_id:
            raise ValueError("Thematic evidence spans require a non-empty code_id")
        if self.end_char <= self.start_char:
            raise ValueError("Thematic evidence span must be non-empty")
        return self


class ThematicQuotedEvidenceSpan(BaseModel):
    """Narrow evidence copied exactly; model offsets are optional binding hints."""

    model_config = ConfigDict(extra="forbid")

    code_id: str
    start_char: int = Field(ge=0)
    end_char: int = Field(
        ge=0,
        description="End-exclusive local offset hint; zero means no usable model hint",
    )

    quote_text: str = Field(
        min_length=1,
        description="Exact contiguous text copied from PRIMARY_TEXT",
    )
    key_phrases: List[str] = Field(
        min_length=1,
        description=(
            "One or more smallest analytically decisive phrases copied exactly from quote_text; "
            "these phrases, not string heuristics, determine visual emphasis"
        ),
    )

    @model_validator(mode="after")
    def require_exact_key_phrases(self) -> "ThematicQuotedEvidenceSpan":
        self.code_id = self.code_id.strip()
        if not self.code_id:
            raise ValueError("Thematic evidence spans require a non-empty code_id")
        if self.end_char and self.end_char <= self.start_char:
            raise ValueError("Thematic evidence span offset hint must be non-empty")
        if len(set(self.key_phrases)) != len(self.key_phrases):
            raise ValueError("Thematic evidence key_phrases must be unique")
        for phrase in self.key_phrases:
            if not phrase.strip():
                raise ValueError("Thematic evidence key phrases must be non-empty")
        return self


class ThematicNarrowEvidenceIndexDecision(ThematicCoverageIndexDecision):
    """Opt-in coverage decision with exact evidence offsets."""

    support_status: Literal["supported", "unsupported"] = Field(
        default="supported",
        description=(
            "Whether exact evidence supports the frozen code in PRIMARY_TEXT; "
            "unsupported requests focused semantic re-adjudication"
        ),
    )
    unsupported_reason: Optional[str] = Field(
        default=None,
        description="Concise semantic reason no exact supporting evidence was found",
    )
    evidence_spans: List[ThematicQuotedEvidenceSpan] = Field(
        default_factory=list,
        description="Per-code exact quotes and offset hints within PRIMARY_TEXT",
    )

    @model_validator(mode="after")
    def require_status_consistent_evidence(self) -> "ThematicNarrowEvidenceIndexDecision":
        if self.support_status == "supported":
            if self.unsupported_reason is not None:
                self.unsupported_reason = self.unsupported_reason.strip() or None
        else:
            if self.evidence_spans:
                raise ValueError("Unsupported narrow-evidence decisions cannot include evidence")
            if not self.unsupported_reason or not self.unsupported_reason.strip():
                raise ValueError("Unsupported narrow-evidence decisions require a reason")
            self.unsupported_reason = self.unsupported_reason.strip()
        return self


class ThematicEvidenceReadjudicationDecision(BaseModel):
    """Final semantic decision for one evidence-disputed unit/code pair."""

    model_config = ConfigDict(extra="forbid")

    target_index: int = Field(ge=0)
    code_id: str = Field(min_length=1)
    action: Literal["retain", "remove"]
    reasoning: str = Field(min_length=1)
    evidence_spans: List[ThematicQuotedEvidenceSpan] = Field(default_factory=list)

    @model_validator(mode="after")
    def require_action_consistent_evidence(self) -> "ThematicEvidenceReadjudicationDecision":
        self.code_id = self.code_id.strip()
        self.reasoning = self.reasoning.strip()
        if not self.code_id or not self.reasoning:
            raise ValueError("Re-adjudication requires a code ID and reasoning")
        if self.action == "retain" and not self.evidence_spans:
            raise ValueError("Retained codes require exact evidence")
        if self.action == "remove" and self.evidence_spans:
            raise ValueError("Removed codes cannot include evidence")
        return self


class ThematicEvidenceReadjudicationBatchResponse(BaseModel):
    """Strict final decisions for an evidence-disputed target batch."""

    model_config = ConfigDict(extra="forbid")

    decisions: List[ThematicEvidenceReadjudicationDecision]


class ThematicCoverageBatchResponse(BaseModel):
    """Strict response for one immutable-codebook application batch."""

    model_config = ConfigDict(extra="forbid")

    decisions: List[ThematicCoverageIndexDecision] = Field(
        description="Exactly one decision for every supplied batch-local target_index"
    )


class ThematicNarrowEvidenceBatchResponse(ThematicCoverageBatchResponse):
    """Opt-in response; the existing coverage schema remains unchanged."""

    decisions: List[ThematicNarrowEvidenceIndexDecision] = Field(
        description="One narrow-evidence decision per batch-local target_index"
    )


class ParticipantProfile(BaseModel):
    """Individual participant analysis"""
    name: str = Field(..., description="Participant name or identifier")
    role: str = Field(..., description="Professional role or position")
    characteristics: List[str] = Field(default_factory=list, description="Key characteristics noted")
    perspective_summary: str = Field(..., description="Summary of their viewpoint")
    position_statements: List[str] = Field(
        default_factory=list,
        description="2-5 bounded position statements that capture what this participant is asserting, valuing, contesting, or evaluating",
    )
    codes_emphasized: List[str] = Field(default_factory=list, description="Top 5-7 code IDs this participant emphasized MOST (not all codes, only the strongest)")


class PerspectiveMapEntry(BaseModel):
    """Maps a participant to their most emphasized codes."""
    participant_name: str = Field(..., description="Name of the participant")
    code_ids: List[str] = Field(default_factory=list, description="Top 5-7 most emphasized code IDs")


class SpeakerAnalysis(BaseModel):
    """Speaker and participant analysis from Phase 2"""
    participants: List[ParticipantProfile] = Field(default_factory=list, description="Identified participants")
    consensus_themes: List[str] = Field(default_factory=list, description="For multiple speakers: areas of agreement. For single speaker: the speaker's strongest/most consistent positions")
    divergent_viewpoints: List[str] = Field(default_factory=list, description="For multiple speakers: areas of disagreement. For single speaker: internal tensions, ambivalences, or contradictions in the speaker's views")
    perspective_mapping: List[PerspectiveMapEntry] = Field(default_factory=list, description="Each participant mapped to their top 5-7 most emphasized code IDs")
    analytical_memo: str = Field(
        default="",
        description="Analytical memo: record your reasoning, uncertainties, and emerging patterns",
    )


class EntityRelationship(BaseModel):
    """Relationship between entities"""
    entity_1: str = Field(..., description="First entity in relationship")
    entity_2: str = Field(..., description="Second entity in relationship")
    relationship_type: str = Field(..., description="Type of relationship")
    strength: Confidence01 = Field(..., description="Relationship strength")
    supporting_evidence: List[str] = Field(default_factory=list, description="Supporting quotes/evidence")


class CodeRelationshipCandidate(BaseModel):
    """Relationship between two thematic codes."""
    source_code: str = Field(
        ...,
        description="Exact code ID or code name for the source code",
    )
    target_code: str = Field(
        ...,
        description="Exact code ID or code name for the target code",
    )
    relationship_type: str = Field(..., description="Type of analytic relationship")
    strength: Confidence01 = Field(..., description="Relationship strength")
    supporting_evidence: List[str] = Field(default_factory=list, description="Supporting quotes/evidence")
    conditions: List[str] = Field(default_factory=list, description="Conditions shaping the relationship")
    consequences: List[str] = Field(default_factory=list, description="Consequences or implications of the relationship")


class EntityMapping(BaseModel):
    """Entity and relationship mapping from Phase 3"""
    entities: List[str] = Field(default_factory=list, description="Key entities identified")
    relationships: List[EntityRelationship] = Field(default_factory=list, description="Entity relationships")
    code_relationships: List[CodeRelationshipCandidate] = Field(
        default_factory=list,
        description="Analytic relationships between thematic codes",
    )
    cause_effect_chains: List[str] = Field(default_factory=list, description="Identified causal relationships")
    conceptual_connections: List[str] = Field(default_factory=list, description="Cross-cutting connections")
    analytical_memo: str = Field(
        default="",
        description="Analytical memo: record your reasoning, uncertainties, and emerging patterns",
    )


class AnalysisRecommendation(BaseModel):
    """Individual recommendation from analysis"""
    title: str = Field(
        ...,
        description=f"Recommendation title. {_GENERATED_PARAPHRASE}",
    )
    description: str = Field(
        ...,
        description=f"Detailed recommendation. {_GENERATED_PARAPHRASE}",
    )
    priority: str = Field(..., description="Priority level: high, medium, low")
    supporting_themes: List[str] = Field(default_factory=list, description="Themes supporting this recommendation")


class ConfidenceEntry(BaseModel):
    """Confidence assessment for a theme"""
    level: str = Field(..., description="Confidence level: high, medium, low")
    score: Confidence01 = Field(..., description="Numeric confidence score")
    evidence: str = Field("", description="Supporting evidence for this confidence level")


class ThemeConfidence(BaseModel):
    """Confidence assessment for a specific theme."""
    theme: str = Field(..., description="Exact Phase 1 code ID for this assessment")
    level: str = Field(..., description="Confidence level: high, medium, low")
    score: Confidence01 = Field(..., description="Numeric confidence score")
    evidence: str = Field(
        default="",
        description=(
            f"Analytic account of support for this confidence level. "
            f"{_GENERATED_PARAPHRASE}"
        ),
    )


class SynthesisStatementSupport(BaseModel):
    """Exact source-application support for one indexed synthesis statement."""

    model_config = ConfigDict(extra="forbid")

    statement_index: int = Field(
        ...,
        description=(
            "Zero-based index in the owning key-finding or cross-cutting-pattern "
            "collection"
        ),
        ge=0,
    )
    supporting_application_ids: List[str] = Field(
        default_factory=list,
        description=(
            "Exact compact application references from the supplied source map; "
            "the runtime resolves them to stored code-application IDs before "
            "promotion"
        ),
    )
    _derived_supporting_code_ids: List[str] = PrivateAttr(default_factory=list)

    @property
    def supporting_code_ids(self) -> List[str]:
        """Return publication-derived code IDs; never accept model-supplied IDs."""
        return self._derived_supporting_code_ids


class SynthesisClauseEvidence(BaseModel):
    """One exact, source-verified application supplied to the entailment gate."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    application_id: str = Field(
        min_length=1,
        description="Exact runtime-resolved code-application ID",
    )
    code_id: str = Field(
        min_length=1,
        description="Code ID derived from the selected application",
    )
    document_id: str = Field(
        min_length=1,
        description="Document containing the exact application span",
    )
    start_char: int = Field(
        ge=0,
        description="Inclusive source-document character offset",
    )
    end_char: int = Field(
        gt=0,
        description="Exclusive source-document character offset",
    )
    quote_hash: str = Field(
        pattern=r"^[0-9a-f]{64}$",
        description="SHA-256 hash of the exact source span",
    )
    exact_text: str = Field(
        min_length=1,
        description="Exact source text selected as evidence",
    )

    @model_validator(mode="after")
    def validate_span(self):
        if self.end_char <= self.start_char:
            raise ValueError("Synthesis clause evidence requires a positive span")
        return self


class SynthesisEntailmentClause(BaseModel):
    """One material synthesis clause and only its selected exact evidence."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    clause_id: str = Field(
        pattern=r"^(finding|pattern):[0-9]+:clause:[0-9]+$",
        description="Runtime-assigned material-clause identity",
    )
    text: str = Field(
        min_length=1,
        description="Generated analytic clause to verify",
    )
    evidence: tuple[SynthesisClauseEvidence, ...] = Field(
        min_length=1,
        description="Only the exact selected applications for this clause",
    )

    @model_validator(mode="after")
    def validate_evidence_identity(self):
        application_ids = [item.application_id for item in self.evidence]
        if len(application_ids) != len(set(application_ids)):
            raise ValueError(
                "Synthesis entailment clause application IDs must be unique"
            )
        return self


class SynthesisEntailmentRequest(BaseModel):
    """Immutable semantic-verification packet bound to one candidate digest."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_version: Literal[1] = Field(
        default=1,
        description="Synthesis entailment boundary contract version",
    )
    candidate_digest: str = Field(
        pattern=r"^[0-9a-f]{64}$",
        description="Runtime SHA-256 over canonical clause/evidence content",
    )
    clauses: tuple[SynthesisEntailmentClause, ...] = Field(
        min_length=1,
        description="Complete ordered material-clause verification packet",
    )

    @model_validator(mode="after")
    def validate_clause_identity(self):
        clause_ids = [item.clause_id for item in self.clauses]
        if len(clause_ids) != len(set(clause_ids)):
            raise ValueError("Synthesis entailment clause IDs must be unique")
        return self


class SynthesisEvidenceVerdict(BaseModel):
    """Verifier disposition for one selected evidence application."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    application_id: str = Field(
        min_length=1,
        description="Exact supplied application ID being classified",
    )
    disposition: Literal[
        "contributes",
        "does_not_support",
        "contradicts",
        "ambiguous",
    ] = Field(
        description="Whether this selected passage contributes semantic support"
    )


class SynthesisClauseEntailmentVerdict(BaseModel):
    """Semantic verdict for one material synthesis clause."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    clause_id: str = Field(
        pattern=r"^(finding|pattern):[0-9]+:clause:[0-9]+$",
        description="Exact runtime-assigned clause ID from the request",
    )
    disposition: Literal[
        "supported",
        "partial",
        "unsupported",
        "ambiguous",
        "non_atomic",
    ] = Field(description="Semantic disposition for the whole material clause")
    evidence_verdicts: tuple[SynthesisEvidenceVerdict, ...] = Field(
        min_length=1,
        description="One verdict for every selected application and no others",
    )
    rationale: str = Field(
        min_length=1,
        description="Concise analytic reason for the semantic disposition",
    )

    @model_validator(mode="after")
    def validate_evidence_identity(self):
        application_ids = [
            item.application_id for item in self.evidence_verdicts
        ]
        if len(application_ids) != len(set(application_ids)):
            raise ValueError(
                "Synthesis entailment evidence verdict IDs must be unique"
            )
        return self


class SynthesisEntailmentResponse(BaseModel):
    """Strict verifier output; the runtime rechecks identity and eligibility."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_version: Literal[1] = Field(
        default=1,
        description="Synthesis entailment boundary contract version",
    )
    candidate_digest: str = Field(
        pattern=r"^[0-9a-f]{64}$",
        description="Exact runtime-supplied candidate digest",
    )
    verdicts: tuple[SynthesisClauseEntailmentVerdict, ...] = Field(
        min_length=1,
        description="Exactly one semantic verdict for every supplied clause",
    )

    @model_validator(mode="after")
    def validate_clause_identity(self):
        clause_ids = [item.clause_id for item in self.verdicts]
        if len(clause_ids) != len(set(clause_ids)):
            raise ValueError(
                "Synthesis entailment response clause IDs must be unique"
            )
        return self


class AnalysisSynthesis(BaseModel):
    """Final synthesis and recommendations from Phase 4"""
    model_config = ConfigDict(extra="forbid")

    executive_summary: str = Field(
        ...,
        description=f"Comprehensive summary. {_GENERATED_PARAPHRASE}",
    )
    key_findings: List[str] = Field(
        default_factory=list,
        description=f"Major findings with evidence. {_GENERATED_PARAPHRASE}",
    )
    cross_cutting_patterns: List[str] = Field(
        default_factory=list,
        description=f"Patterns across themes. {_GENERATED_PARAPHRASE}",
    )
    key_finding_support: List[SynthesisStatementSupport] = Field(
        default_factory=list,
        description="Explicit Phase 1 code support for each key finding",
    )
    cross_cutting_pattern_support: List[SynthesisStatementSupport] = Field(
        default_factory=list,
        description="Explicit Phase 1 code support for each cross-cutting pattern",
    )
    actionable_recommendations: List[AnalysisRecommendation] = Field(default_factory=list, description="Specific recommendations")
    confidence_assessment: List[ThemeConfidence] = Field(default_factory=list, description="Confidence level for each theme")
    analytical_memo: str = Field(
        default="",
        description=(
            "Analytical memo: record your reasoning, uncertainties, and "
            f"emerging patterns. {_GENERATED_PARAPHRASE}"
        ),
    )


class AbductiveCandidateExplanationItem(BaseModel):
    """One provisional explanation candidate for observed descriptive patterns."""
    source_pattern_ids: List[str] = Field(
        ...,
        description="ObservedPattern IDs this candidate explains; every ID must come from the prompt",
    )
    explanation_text: str = Field(
        ...,
        description="Plain-language provisional explanation of the observed pattern",
    )
    mechanism_summary: str = Field(
        ...,
        description="Concise mechanism/process that would make the explanation plausible",
    )
    rival_explanations: List[str] = Field(
        default_factory=list,
        description="Alternative explanations that could account for the same observed pattern",
    )
    observable_implications: List[str] = Field(
        default_factory=list,
        description="Observable traces or data patterns expected if this explanation is right",
    )
    evidence_gaps: List[str] = Field(
        default_factory=list,
        description="Missing evidence needed before upgrading this candidate",
    )
    confidence: Confidence01 = Field(
        default=0.5,
        description="Provisional confidence only; not calibrated probability or validation evidence",
    )


class AbductiveCandidateExplanationResponse(BaseModel):
    """Structured abductive candidate explanation response."""
    candidates: List[AbductiveCandidateExplanationItem] = Field(
        default_factory=list,
        description="Provisional candidate explanations for observed patterns",
    )
    analytical_memo: str = Field(
        default="",
        description="Methodological memo noting uncertainty, rivalry, and evidence gaps",
    )
