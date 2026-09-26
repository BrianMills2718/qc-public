"""
Tests for pipeline stage execution with mocked LLM.

Validates that each stage correctly:
- Calls the LLM with the right schema
- Converts the response to domain objects via adapters
- Mutates ProjectState correctly (codebook, applications, perspectives, etc.)
- Stashes config for downstream stages
- Handles edge cases (empty data, single vs multi doc/speaker)
"""

import asyncio
import hashlib
import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from qc_clean.core.pipeline.pipeline_engine import PipelineContext
from qc_clean.schemas.analysis_schemas import (
    AnalysisRecommendation,
    AnalysisSynthesis,
    CodeHierarchy,
    ConfidenceEntry,
    EntityMapping,
    EntityRelationship,
    ParticipantProfile,
    PerspectiveMapEntry,
    SpeakerAnalysis,
    SynthesisStatementSupport,
    ThematicCode,
    ThemeConfidence,
)
from qc_clean.schemas.gt_schemas import (
    AxialRelationship,
    CoreCategory,
    OpenCode,
    TheoreticalModel,
)
from qc_clean.schemas.domain import (
    Code,
    CodeApplication,
    Codebook,
    CodeRelationship,
    Corpus,
    CoreCategoryResult,
    Document,
    Methodology,
    ProjectConfig,
    ProjectState,
    Provenance,
)


# ---------------------------------------------------------------------------
# Test data helpers
# ---------------------------------------------------------------------------

def _make_state(**kwargs) -> ProjectState:
    """Build a ProjectState with a default corpus for testing."""
    defaults = dict(
        name="test_project",
        config=ProjectConfig(methodology=Methodology.THEMATIC_ANALYSIS),
        corpus=Corpus(documents=[
            Document(
                name="interview1.txt",
                content="Interviewer: Tell me about AI.\nJane: We use AI for everything now. It changed our workflow completely.",
                detected_speakers=["Jane"],
            ),
        ]),
    )
    defaults.update(kwargs)
    return ProjectState(**defaults)


def _make_multi_doc_state() -> ProjectState:
    """Build a ProjectState with multiple documents."""
    return _make_state(
        corpus=Corpus(documents=[
            Document(
                name="interview1.txt",
                content="Jane: We use AI for everything now. It changed our workflow.",
                detected_speakers=["Jane"],
            ),
            Document(
                name="interview2.txt",
                content="Bob: AI adoption was slow at first. We had concerns about data privacy.",
                detected_speakers=["Bob"],
            ),
        ])
    )


def _sample_code_hierarchy(**overrides) -> CodeHierarchy:
    """Create a minimal CodeHierarchy response."""
    defaults = dict(
        codes=[
            ThematicCode(
                id="AI_ADOPTION",
                name="AI Adoption",
                description="How organizations adopt AI technologies",
                semantic_definition="References to AI implementation decisions",
                parent_id=None,
                level=0,
                example_quotes=["We use AI for everything now"],
                mention_count=5,
                discovery_confidence=0.8,
                reasoning="Multiple mentions of AI implementation.",
            ),
            ThematicCode(
                id="WORKFLOW_CHANGE",
                name="Workflow Change",
                description="How workflows changed after AI adoption",
                semantic_definition="References to changed work processes",
                parent_id="AI_ADOPTION",
                level=1,
                example_quotes=["It changed our workflow completely"],
                mention_count=3,
                discovery_confidence=0.7,
                reasoning="Direct consequence of AI adoption.",
            ),
        ],
        total_codes=2,
        analysis_confidence=0.85,
        analytical_memo="Key decision: separated adoption from workflow impact.",
    )
    defaults.update(overrides)
    return CodeHierarchy(**defaults)


def _sample_speaker_analysis(**overrides) -> SpeakerAnalysis:
    defaults = dict(
        participants=[
            ParticipantProfile(
                name="Jane",
                role="Manager",
                characteristics=["tech-savvy", "pragmatic"],
                perspective_summary="Views AI as transformative for workflows.",
                position_statements=["AI should be integrated into routine workflows."],
                codes_emphasized=["AI_ADOPTION", "WORKFLOW_CHANGE"],
            ),
        ],
        consensus_themes=["AI is beneficial"],
        divergent_viewpoints=["Concerns about pace of change"],
        perspective_mapping=[PerspectiveMapEntry(participant_name="Jane", code_ids=["AI_ADOPTION", "WORKFLOW_CHANGE"])],
        analytical_memo="Single speaker interview.",
    )
    defaults.update(overrides)
    return SpeakerAnalysis(**defaults)


def test_thematic_prompt_requires_contiguous_exact_source_quotes():
    from qc_clean.core.pipeline.stages.thematic_coding import _build_phase1_prompt

    prompt = _build_phase1_prompt("INTERVIEW DATA", 1)

    assert "one contiguous character span" in prompt
    assert "Do not join noncontiguous phrases" in prompt
    assert "Do not use ellipses" in prompt
    assert "copy its spelling, capitalization, and punctuation exactly" in prompt
    assert "return an empty example_quotes list" in prompt
    assert "Normally provide exactly 2 valid quotes per code" in prompt
    assert "Use one quote only when the corpus contains only one valid span" in prompt


def test_thematic_quote_schema_repeats_contiguous_source_contract():
    description = ThematicCode.model_json_schema()["properties"]["example_quotes"][
        "description"
    ]

    assert "contiguous" in description
    assert "exactly" in description
    assert "no ellipses" in description
    assert "normally 2 per code" in description


def test_synthesis_prompt_requires_application_authoritative_statement_support():
    from qc_clean.core.pipeline.stages.synthesis import _build_phase4_prompt

    prompt = _build_phase4_prompt("DOCS", "PHASE1", "PHASE2", "PHASE3")

    assert "key_finding_support" in prompt
    assert "cross_cutting_pattern_support" in prompt
    assert "zero-based statement_index" in prompt
    assert "runtime derives code IDs from the selected applications" in prompt
    assert "relationship_coverage" not in prompt
    assert "every supplied relationship ID" not in prompt
    assert "Treat ALL generated analytic prose as paraphrase" in prompt
    for field in (
        "executive_summary",
        "findings",
        "patterns",
        "recommendation titles/descriptions",
        "confidence evidence",
        "analytical_memo",
    ):
        assert field in prompt
    assert "confidence_assessment theme must be one exact code ID from Phase 1" in prompt
    assert "COMPLETE CORPUS SOURCE MAP" in prompt
    assert "A comparison across documents requires selected passages from each side" in prompt
    assert "Make each finding and pattern one atomic assertion" in prompt
    assert "specific evidence from interviews" not in prompt

    from qc_clean.schemas.analysis_schemas import ThemeConfidence

    description = ThemeConfidence.model_json_schema()["properties"]["theme"][
        "description"
    ]
    assert "Exact Phase 1 code ID" in description


def test_synthesis_schema_repeats_generated_paraphrase_boundary():
    schema = AnalysisSynthesis.model_json_schema()
    descriptions = [
        schema["properties"][field]["description"]
        for field in (
            "executive_summary",
            "key_findings",
            "cross_cutting_patterns",
            "analytical_memo",
        )
    ]
    recommendation = schema["$defs"]["AnalysisRecommendation"]["properties"]
    descriptions.extend(
        recommendation[field]["description"] for field in ("title", "description")
    )
    descriptions.append(
        schema["$defs"]["ThemeConfidence"]["properties"]["evidence"]["description"]
    )

    assert all("Generated analytic paraphrase" in value for value in descriptions)
    assert all("quotation presentation" in value for value in descriptions)


def test_synthesis_quotation_guard_allows_ordinary_apostrophes():
    from qc_clean.core.pipeline.stages.synthesis import _contains_direct_quotation

    assert not _contains_direct_quotation(
        "A participant's account doesn't establish another participant's view."
    )


def _sample_entity_mapping(**overrides) -> EntityMapping:
    defaults = dict(
        entities=["AI Technology", "Workflow"],
        relationships=[
            EntityRelationship(
                entity_1="AI Technology",
                entity_2="Workflow",
                relationship_type="transforms",
                strength=0.9,
                supporting_evidence=["It changed our workflow completely"],
            ),
        ],
        code_relationships=[],
        cause_effect_chains=["AI adoption -> workflow transformation"],
        conceptual_connections=["Technology and organizational change linked"],
        analytical_memo="Clear causal relationship in data.",
    )
    defaults.update(overrides)
    return EntityMapping(**defaults)


def _sample_synthesis(**overrides) -> AnalysisSynthesis:
    application_id = "A0001"
    defaults = dict(
        executive_summary="AI adoption transforms organizational workflows.",
        key_findings=["AI is widely adopted", "Workflows changed significantly"],
        cross_cutting_patterns=["Technology drives organizational change"],
        key_finding_support=[
            SynthesisStatementSupport(
                statement_index=index,
                supporting_application_ids=[application_id],
            )
            for index in range(2)
        ],
        cross_cutting_pattern_support=[
            SynthesisStatementSupport(
                statement_index=0,
                supporting_application_ids=[application_id],
            )
        ],
        actionable_recommendations=[
            AnalysisRecommendation(
                title="Invest in AI training",
                description="Train staff on AI tools to maximize adoption benefits.",
                priority="high",
                supporting_themes=["AI_ADOPTION"],
            ),
        ],
        confidence_assessment=[ThemeConfidence(theme="AI_ADOPTION", level="high", score=0.85)],
        analytical_memo="Synthesis reflects strong convergence across themes.",
    )
    defaults.update(overrides)
    return AnalysisSynthesis(**defaults)


# ---------------------------------------------------------------------------
# ThematicCodingStage
# ---------------------------------------------------------------------------

class TestThematicCodingStage:

    def test_produces_codebook_and_applications(self):
        from qc_clean.core.pipeline.stages.thematic_coding import ThematicCodingStage

        state = _make_state()
        ctx = PipelineContext()
        mock_response = _sample_code_hierarchy()

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            instance = MockLLM.return_value
            instance.extract_structured = AsyncMock(return_value=mock_response)
            result = asyncio.run(ThematicCodingStage().execute(state, ctx))

        # Codebook populated
        assert len(result.codebook.codes) == 2
        assert result.codebook.codes[0].id == "AI_ADOPTION"
        assert result.codebook.codes[0].name == "AI Adoption"
        assert result.codebook.codes[1].parent_id == "AI_ADOPTION"
        assert result.codebook.codes[0].reasoning == "Multiple mentions of AI implementation."

        # Applications created from quotes
        assert len(result.code_applications) >= 2
        assert all(a.applied_by == Provenance.LLM for a in result.code_applications)

        # Config stashed for downstream
        assert ctx.phase1_json is not None

    def test_quote_matching_to_correct_doc(self):
        """Quotes should be attributed to the document they appear in."""
        from qc_clean.core.pipeline.stages.thematic_coding import ThematicCodingStage

        state = _make_multi_doc_state()
        ctx = PipelineContext()
        mock_response = _sample_code_hierarchy(
            codes=[
                ThematicCode(
                    id="PRIVACY",
                    name="Privacy Concerns",
                    description="Concerns about data privacy",
                    semantic_definition="References to privacy",
                    level=0,
                    example_quotes=["concerns about data privacy"],
                    mention_count=1,
                    discovery_confidence=0.6,
                ),
            ],
            total_codes=1,
        )

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            instance = MockLLM.return_value
            instance.extract_structured = AsyncMock(return_value=mock_response)
            result = asyncio.run(ThematicCodingStage().execute(state, ctx))

        # Quote "concerns about data privacy" appears in interview2, not interview1
        assert len(result.code_applications) == 1
        app = result.code_applications[0]
        assert app.doc_id == state.corpus.documents[1].id

    def test_irr_prompt_suffix_appended(self):
        """IRR prompt suffix should be appended to the prompt."""
        from qc_clean.core.pipeline.stages.thematic_coding import ThematicCodingStage

        state = _make_state()
        ctx = PipelineContext(irr_prompt_suffix="Focus on frequency of themes.")
        mock_response = _sample_code_hierarchy()
        captured_prompt = None

        async def capture_prompt(prompt, schema, **kwargs):
            nonlocal captured_prompt
            captured_prompt = prompt
            return mock_response

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            instance = MockLLM.return_value
            instance.extract_structured = AsyncMock(side_effect=capture_prompt)
            asyncio.run(ThematicCodingStage().execute(state, ctx))

        assert "Focus on frequency of themes." in captured_prompt

    def test_human_review_flag(self):
        from qc_clean.core.pipeline.stages.thematic_coding import ThematicCodingStage

        stage = ThematicCodingStage(pause_for_review=True)
        assert stage.requires_human_review() is True
        assert ThematicCodingStage().requires_human_review() is False


# ---------------------------------------------------------------------------
# PerspectiveStage
# ---------------------------------------------------------------------------

class TestPerspectiveStage:

    def test_produces_perspective_analysis(self):
        from qc_clean.core.pipeline.stages.perspective import PerspectiveStage

        state = _make_state()
        ctx = PipelineContext(phase1_json="{}")
        mock_response = _sample_speaker_analysis()

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            instance = MockLLM.return_value
            instance.extract_structured = AsyncMock(return_value=mock_response)
            result = asyncio.run(PerspectiveStage().execute(state, ctx))

        assert len(result.perspective_analysis.participants) == 1
        assert result.perspective_analysis.participants[0].name == "Jane"
        assert result.perspective_analysis.participants[0].position_statements == [
            "AI should be integrated into routine workflows."
        ]
        assert result.perspective_analysis.consensus_themes == ["AI is beneficial"]
        assert result.perspective_analysis.perspective_mapping == {"Jane": ["AI_ADOPTION", "WORKFLOW_CHANGE"]}
        assert any(rel.relationship_type == "elaborates" for rel in result.claim_relationships)
        assert ctx.phase2_json is not None

    def test_single_speaker_detection(self):
        """Single speaker should trigger single-speaker prompt."""
        from qc_clean.core.pipeline.stages.perspective import PerspectiveStage

        state = _make_state()  # 1 speaker: Jane
        ctx = PipelineContext(phase1_json="{}")
        captured_prompt = None

        async def capture_prompt(prompt, schema, **kwargs):
            nonlocal captured_prompt
            captured_prompt = prompt
            return _sample_speaker_analysis()

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            instance = MockLLM.return_value
            instance.extract_structured = AsyncMock(side_effect=capture_prompt)
            asyncio.run(PerspectiveStage().execute(state, ctx))

        assert "SINGLE-SPEAKER" in captured_prompt

    def test_multi_speaker_detection(self):
        """Multiple speakers should trigger multi-speaker prompt."""
        from qc_clean.core.pipeline.stages.perspective import PerspectiveStage

        state = _make_state(
            corpus=Corpus(documents=[
                Document(
                    name="focus_group.txt",
                    content="Jane: I like AI.\nBob: I disagree.",
                    detected_speakers=["Jane", "Bob"],
                ),
            ])
        )
        ctx = PipelineContext(phase1_json="{}")
        captured_prompt = None

        async def capture_prompt(prompt, schema, **kwargs):
            nonlocal captured_prompt
            captured_prompt = prompt
            return _sample_speaker_analysis()

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            instance = MockLLM.return_value
            instance.extract_structured = AsyncMock(side_effect=capture_prompt)
            asyncio.run(PerspectiveStage().execute(state, ctx))

        assert "SINGLE-SPEAKER" not in captured_prompt
        assert "multi-speaker" in captured_prompt.lower() or "different participant" in captured_prompt.lower()

    def test_workspace_grounded_digest_replaces_uncoded_full_corpus_text(self):
        from qc_clean.core.pipeline.stages.perspective import PerspectiveStage

        state = _make_state()
        document = state.corpus.documents[0]
        quote = "We use AI for everything now"
        start = document.content.index(quote)
        state.codebook = Codebook(codes=[Code(id="AI_ADOPTION", name="AI Adoption")])
        state.code_applications = [
            CodeApplication(
                code_id="AI_ADOPTION",
                doc_id=document.id,
                quote_text=quote,
                speaker="Jane",
                start_char=start,
                end_char=start + len(quote),
            )
        ]
        ctx = PipelineContext(
            phase1_json="{}",
            downstream_corpus_mode="grounded_evidence_digest",
        )
        captured_prompt = None

        async def capture_prompt(prompt, schema, **kwargs):
            nonlocal captured_prompt
            captured_prompt = prompt
            return _sample_speaker_analysis()

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            MockLLM.return_value.extract_structured = AsyncMock(side_effect=capture_prompt)
            asyncio.run(PerspectiveStage().execute(state, ctx))

        assert quote in captured_prompt
        assert "Interviewer: Tell me about AI" not in captured_prompt
        assert "code_id=AI_ADOPTION" in captured_prompt

    def test_workspace_partitions_perspectives_by_document_with_concurrency(self):
        from qc_clean.core.pipeline.stages.perspective import PerspectiveStage

        documents = [
            Document(
                id="doc-a",
                name="a.txt",
                content="Jane: Evidence from document A.",
                detected_speakers=["Jane"],
            ),
            Document(
                id="doc-b",
                name="b.txt",
                content="Bob: Evidence from document B.",
                detected_speakers=["Bob"],
            ),
        ]
        state = _make_state(
            corpus=Corpus(documents=documents),
            codebook=Codebook(codes=[Code(id="C", name="Experience")]),
            code_applications=[
                CodeApplication(
                    code_id="C",
                    doc_id=document.id,
                    quote_text=document.content,
                    speaker=document.detected_speakers[0],
                    start_char=0,
                    end_char=len(document.content),
                )
                for document in documents
            ],
        )
        ctx = PipelineContext(
            phase1_json="{}",
            downstream_corpus_mode="grounded_evidence_digest",
            perspective_max_concurrency=2,
        )
        prompts = []
        active = 0
        maximum_active = 0

        async def capture_prompt(prompt, schema, **kwargs):
            nonlocal active, maximum_active
            prompts.append(prompt)
            active += 1
            maximum_active = max(maximum_active, active)
            await asyncio.sleep(0.01)
            active -= 1
            return _sample_speaker_analysis()

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            MockLLM.return_value.extract_structured = AsyncMock(side_effect=capture_prompt)
            asyncio.run(PerspectiveStage().execute(state, ctx))

        document_prompts = [prompt for prompt in prompts if "Consolidate" not in prompt]
        assert len(document_prompts) == 2
        assert len(prompts) == 3
        assert maximum_active == 2
        assert any("Evidence from document A" in prompt for prompt in document_prompts)
        assert any("Evidence from document B" in prompt for prompt in document_prompts)
        assert all(
            not (
                "Evidence from document A" in prompt
                and "Evidence from document B" in prompt
            )
            for prompt in document_prompts
        )


# ---------------------------------------------------------------------------
# RelationshipStage
# ---------------------------------------------------------------------------

class TestRelationshipStage:

    def test_produces_entities_and_relationships(self):
        from qc_clean.core.pipeline.stages.relationship import RelationshipStage

        state = _make_state()
        ctx = PipelineContext(phase1_json="{}", phase2_json="{}")
        mock_response = _sample_entity_mapping()

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            instance = MockLLM.return_value
            instance.extract_structured = AsyncMock(return_value=mock_response)
            result = asyncio.run(RelationshipStage().execute(state, ctx))

        # Entities
        assert len(result.entities) == 2
        entity_names = {e.name for e in result.entities}
        assert "AI Technology" in entity_names
        assert "Workflow" in entity_names

        # Relationships
        assert len(result.entity_relationships) == 1
        rel = result.entity_relationships[0]
        assert rel.relationship_type == "transforms"
        assert rel.strength == 0.9

        # Config stashed
        assert ctx.phase3_json is not None

    def test_causal_chains_create_memo(self):
        from qc_clean.core.pipeline.stages.relationship import RelationshipStage

        state = _make_state()
        ctx = PipelineContext(phase1_json="{}", phase2_json="{}")
        mock_response = _sample_entity_mapping()

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            instance = MockLLM.return_value
            instance.extract_structured = AsyncMock(return_value=mock_response)
            result = asyncio.run(RelationshipStage().execute(state, ctx))

        # Should have causal chains memo + analytical memo
        causal_memos = [m for m in result.memos if m.memo_type == "relationship"]
        assert len(causal_memos) == 1
        assert "workflow transformation" in causal_memos[0].content

    def test_no_causal_memo_when_empty(self):
        from qc_clean.core.pipeline.stages.relationship import RelationshipStage

        state = _make_state()
        ctx = PipelineContext(phase1_json="{}", phase2_json="{}")
        mock_response = _sample_entity_mapping(
            cause_effect_chains=[],
            conceptual_connections=[],
            analytical_memo="",
        )

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            instance = MockLLM.return_value
            instance.extract_structured = AsyncMock(return_value=mock_response)
            result = asyncio.run(RelationshipStage().execute(state, ctx))

        assert len(result.memos) == 0

    def test_populates_code_relationships(self):
        from qc_clean.core.pipeline.stages.relationship import RelationshipStage
        from qc_clean.schemas.analysis_schemas import CodeRelationshipCandidate

        state = _make_state(
            codebook=Codebook(codes=[
                Code(id="AI_ADOPTION", name="AI Adoption", description="test"),
                Code(id="WORKFLOW_CHANGE", name="Workflow Change", description="test"),
            ])
        )
        ctx = PipelineContext(phase1_json="{}", phase2_json="{}")
        mock_response = _sample_entity_mapping(
            code_relationships=[
                CodeRelationshipCandidate(
                    source_code="AI_ADOPTION",
                    target_code="Workflow Change",
                    relationship_type="drives",
                    strength=0.8,
                    supporting_evidence=["AI adoption drove workflow change"],
                    conditions=["Leadership support"],
                    consequences=["Faster task completion"],
                )
            ]
        )

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            instance = MockLLM.return_value
            instance.extract_structured = AsyncMock(return_value=mock_response)
            result = asyncio.run(RelationshipStage().execute(state, ctx))

        assert len(result.code_relationships) == 1
        rel = result.code_relationships[0]
        assert rel.source_code_id == "AI_ADOPTION"
        assert rel.target_code_id == "WORKFLOW_CHANGE"
        assert rel.relationship_type == "drives"
        assert rel.conditions == ["Leadership support"]
        assert rel.consequences == ["Faster task completion"]


# ---------------------------------------------------------------------------
# SynthesisStage
# ---------------------------------------------------------------------------

class TestSynthesisStage:

    def test_produces_synthesis(self):
        from qc_clean.core.pipeline.stages.synthesis import SynthesisStage

        state = _make_state(
            codebook=Codebook(codes=[
                Code(id="AI_ADOPTION", name="AI Adoption", description="test"),
            ]),
            code_applications=[
                CodeApplication(
                    id="app-ai",
                    code_id="AI_ADOPTION",
                    doc_id="placeholder",
                    quote_text="",
                )
            ],
        )
        document = state.corpus.documents[0]
        quote_text = "We use AI for everything now."
        start_char = document.content.index(quote_text)
        application = state.code_applications[0]
        application.doc_id = document.id
        application.quote_text = quote_text
        application.start_char = start_char
        application.end_char = start_char + len(quote_text)
        application.quote_hash = hashlib.sha256(
            quote_text.encode("utf-8")
        ).hexdigest()
        ctx = PipelineContext(
            phase1_json="{}",
            phase2_json="{}",
            phase3_json="{}",
            llm_timeout_seconds=180,
            llm_max_retries=0,
            llm_max_output_tokens=6000,
        )
        mock_response = _sample_synthesis()
        before = state.model_dump(mode="json")

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            instance = MockLLM.return_value
            instance.extract_structured = AsyncMock(return_value=mock_response)
            result = asyncio.run(SynthesisStage().execute(state, ctx))

        prompt = instance.extract_structured.call_args.args[0]
        call_options = instance.extract_structured.call_args.kwargs
        assert call_options["timeout"] == 180
        assert call_options["num_retries"] == 0
        assert call_options["max_tokens"] == 6000
        assert (
            "COMPLETE CORPUS SOURCE MAP WITH EXACT APPLICATION BINDINGS:"
            in prompt
        )
        assert "Interviewer: Tell me about AI." in prompt
        assert quote_text in prompt
        assert '["A0001","AI_ADOPTION"]' in prompt
        assert result.synthesis.executive_summary == "AI adoption transforms organizational workflows."
        assert len(result.synthesis.key_findings) == 2
        assert len(result.synthesis.recommendations) == 1
        assert result.synthesis.recommendations[0].title == "Invest in AI training"
        assert result.synthesis.recommendations[0].priority == "high"
        assert "AI_ADOPTION" in result.synthesis.confidence_assessment
        assert result.synthesis.key_finding_application_support == {
            "AI is widely adopted": ["app-ai"],
            "Workflows changed significantly": ["app-ai"],
        }
        synthesis_claims = [
            claim
            for claim in result.claims
            if claim.source_stage == "synthesis"
            and claim.origin_object_type == "synthesis_key_finding"
        ]
        assert len(synthesis_claims) == 2
        assert all(
            [anchor.code_application_id for anchor in claim.supporting_anchors]
            == ["app-ai"]
            for claim in synthesis_claims
        )
        assert state.model_dump(mode="json") == before

    def test_workspace_synthesis_uses_bounded_exact_application_map(self):
        from qc_clean.core.pipeline.stages.synthesis import SynthesisStage

        state = _make_state(
            codebook=Codebook(
                codes=[Code(id="AI_ADOPTION", name="AI Adoption", description="test")]
            )
        )
        document = state.corpus.documents[0]
        quote_text = "We use AI for everything now."
        start_char = document.content.index(quote_text)
        state.code_applications = [
            CodeApplication(
                id="app-ai",
                code_id="AI_ADOPTION",
                doc_id=document.id,
                quote_text=quote_text,
                start_char=start_char,
                end_char=start_char + len(quote_text),
                quote_hash=hashlib.sha256(quote_text.encode()).hexdigest(),
            )
        ]
        ctx = PipelineContext(
            phase1_json="{}",
            phase2_json="{}",
            phase3_json="{}",
            downstream_corpus_mode="grounded_evidence_digest",
            downstream_evidence_max_chars=2_000,
        )

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            instance = MockLLM.return_value
            instance.extract_structured = AsyncMock(return_value=_sample_synthesis())
            asyncio.run(SynthesisStage().execute(state, ctx))

        prompt = instance.extract_structured.call_args.args[0]
        assert "BOUNDED EXACT APPLICATION EVIDENCE MAP" in prompt
        assert quote_text in prompt
        assert '"k":"a"' in prompt
        assert '"r":"A0001"' in prompt
        assert "Interviewer: Tell me about AI." not in prompt

    def test_synthesis_drops_only_statements_missing_support_rows(self):
        from qc_clean.core.pipeline.stages.synthesis import (
            narrow_synthesis_to_supported_statements,
        )

        response = _sample_synthesis(
            key_findings=["Supported first", "Unsupported", "Supported last"],
            key_finding_support=[
                SynthesisStatementSupport(
                    statement_index=0,
                    supporting_application_ids=["A0001"],
                ),
                SynthesisStatementSupport(
                    statement_index=2,
                    supporting_application_ids=["A0001"],
                ),
            ],
        )

        normalized, dropped = narrow_synthesis_to_supported_statements(response)

        assert dropped == 1
        assert normalized.key_findings == ["Supported first", "Supported last"]
        assert [
            item.statement_index for item in normalized.key_finding_support
        ] == [0, 1]
        assert response.key_findings == [
            "Supported first",
            "Unsupported",
            "Supported last",
        ]

    @pytest.mark.parametrize("invalid_kind", ["statement_index", "application_reference"])
    def test_repairs_rejected_synthesis_once_before_promotion(self, invalid_kind):
        from qc_clean.core.pipeline.stages.synthesis import SynthesisStage

        state = _make_state(
            codebook=Codebook(codes=[
                Code(id="AI_ADOPTION", name="AI Adoption", description="test"),
            ]),
            code_applications=[
                CodeApplication(
                    id="app-ai", code_id="AI_ADOPTION", doc_id="placeholder", quote_text=""
                )
            ],
        )
        document = state.corpus.documents[0]
        quote_text = "We use AI for everything now."
        application = state.code_applications[0]
        application.doc_id = document.id
        application.quote_text = quote_text
        application.start_char = document.content.index(quote_text)
        application.end_char = application.start_char + len(quote_text)
        application.quote_hash = hashlib.sha256(quote_text.encode("utf-8")).hexdigest()
        invalid = _sample_synthesis().model_copy(deep=True)
        if invalid_kind == "statement_index":
            invalid.key_finding_support[-1].statement_index = 99
        else:
            invalid.key_finding_support[-1].supporting_application_ids = ["A0012"]
        repaired = _sample_synthesis()
        ctx = PipelineContext(phase1_json="{}", phase2_json="{}", phase3_json="{}")

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            instance = MockLLM.return_value
            instance.extract_structured = AsyncMock(side_effect=[invalid, repaired])
            result = asyncio.run(SynthesisStage().execute(state, ctx))

        assert result.synthesis is not None
        assert instance.extract_structured.await_count == 2
        repair_kwargs = instance.extract_structured.call_args_list[1].kwargs
        assert repair_kwargs["task"] == "qualitative_coding.synthesis_repair"
        repair_prompt = instance.extract_structured.call_args_list[1].args[0]
        assert "Validator rejection reason" in repair_prompt
        assert "Rejected synthesis candidate JSON" in repair_prompt
        assert "omit it rather than guessing a nearby reference" in repair_prompt
        assert 'ALLOWED APPLICATION REFERENCES FOR THIS PROJECT: ["A0001"]' in repair_prompt
        assert "Any other application reference in the rejected candidate is invalid" in repair_prompt

    def test_normalizes_generated_quotation_presentation_without_semantic_repair(self):
        from qc_clean.core.pipeline.stages.synthesis import SynthesisStage

        state = _make_state(
            codebook=Codebook(codes=[
                Code(id="AI_ADOPTION", name="AI Adoption", description="test"),
            ]),
            code_applications=[
                CodeApplication(
                    id="app-ai",
                    code_id="AI_ADOPTION",
                    doc_id="placeholder",
                    quote_text="",
                )
            ],
        )
        document = state.corpus.documents[0]
        quote_text = "We use AI for everything now."
        application = state.code_applications[0]
        application.doc_id = document.id
        application.quote_text = quote_text
        application.start_char = document.content.index(quote_text)
        application.end_char = application.start_char + len(quote_text)
        application.quote_hash = hashlib.sha256(quote_text.encode("utf-8")).hexdigest()
        response = _sample_synthesis(
            confidence_assessment=[
                ThemeConfidence(
                    theme="AI_ADOPTION",
                    level="moderate",
                    score=0.6,
                    evidence=(
                        "The respondent mentions 'some staff' but doesn't "
                        "generalize beyond this case."
                    ),
                )
            ],
        )
        ctx = PipelineContext(phase1_json="{}", phase2_json="{}", phase3_json="{}")

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            instance = MockLLM.return_value
            instance.extract_structured = AsyncMock(return_value=response)
            result = asyncio.run(SynthesisStage().execute(state, ctx))

        assert instance.extract_structured.await_count == 1
        assert result.synthesis is not None
        confidence = result.synthesis.confidence_assessment["AI_ADOPTION"]
        assert confidence["evidence"] == (
            "The respondent mentions some staff but doesn't generalize beyond "
            "this case."
        )

    def test_opt_in_entailment_verifier_promotes_only_after_second_call(self):
        from qc_clean.core.pipeline.pipeline_engine import (
            SynthesisEntailmentVerifierConfig,
        )
        from qc_clean.core.pipeline.stages.synthesis import (
            SynthesisStage,
            build_synthesis_entailment_request,
        )
        from qc_clean.schemas.analysis_schemas import (
            SynthesisClauseEntailmentVerdict,
            SynthesisEntailmentResponse,
            SynthesisEvidenceVerdict,
        )

        state = _make_state(
            codebook=Codebook(codes=[
                Code(id="AI_ADOPTION", name="AI Adoption", description="test"),
            ]),
        )
        document = state.corpus.documents[0]
        quote_text = "We use AI for everything now."
        start_char = document.content.index(quote_text)
        state.code_applications = [
            CodeApplication(
                id="app-ai",
                code_id="AI_ADOPTION",
                doc_id=document.id,
                quote_text=quote_text,
                start_char=start_char,
                end_char=start_char + len(quote_text),
                quote_hash=hashlib.sha256(quote_text.encode("utf-8")).hexdigest(),
            )
        ]
        candidate = _sample_synthesis()
        request = build_synthesis_entailment_request(candidate, state)
        verdict = SynthesisEntailmentResponse(
            candidate_digest=request.candidate_digest,
            verdicts=[
                SynthesisClauseEntailmentVerdict(
                    clause_id=clause.clause_id,
                    disposition="supported",
                    evidence_verdicts=[
                        SynthesisEvidenceVerdict(
                            application_id=evidence.application_id,
                            disposition="contributes",
                        )
                        for evidence in clause.evidence
                    ],
                    rationale="Every selected passage supports the clause.",
                )
                for clause in request.clauses
            ],
        )
        ctx = PipelineContext(
            phase1_json="{}",
            phase2_json="{}",
            phase3_json="{}",
            trace_id="test-entailment-trace",
            max_budget=0.05,
            synthesis_entailment_verifier=SynthesisEntailmentVerifierConfig(
                enabled=True,
                model_name="gpt-5.6-luna",
                model_justification="Independent source-bound semantic review.",
                max_budget=0.02,
                max_output_tokens=800,
                timeout_seconds=90,
            ),
        )

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            instance = MockLLM.return_value
            instance.extract_structured = AsyncMock(
                side_effect=[candidate, verdict]
            )
            result = asyncio.run(SynthesisStage().execute(state, ctx))

        assert result.synthesis is not None
        assert instance.extract_structured.await_count == 2
        assert MockLLM.call_args_list[1].kwargs == {
            "model_name": "gpt-5.6-luna",
            "model_justification": "Independent source-bound semantic review.",
        }
        verifier_call = instance.extract_structured.call_args_list[1]
        assert verifier_call.kwargs == {
            "task": "qualitative_coding.synthesis_entailment",
            "trace_id": "test-entailment-trace",
            "max_budget": 0.02,
            "timeout": 90,
            "max_tokens": 800,
            "num_retries": 0,
        }

    def test_opt_in_entailment_repairs_and_rechecks_before_promotion(self):
        from qc_clean.core.pipeline.pipeline_engine import (
            SynthesisEntailmentVerifierConfig,
        )
        from qc_clean.core.pipeline.stages.synthesis import (
            SynthesisStage,
            build_synthesis_entailment_request,
        )
        from qc_clean.schemas.analysis_schemas import (
            SynthesisClauseEntailmentVerdict,
            SynthesisEntailmentResponse,
            SynthesisEvidenceVerdict,
            SynthesisStatementSupport,
        )

        state = _make_state(codebook=Codebook(codes=[
            Code(id="AI_ADOPTION", name="AI Adoption", description="test"),
        ]))
        document = state.corpus.documents[0]
        quote = "We use AI for everything now."
        start = document.content.index(quote)
        state.code_applications = [CodeApplication(
            id="app-ai", code_id="AI_ADOPTION", doc_id=document.id,
            quote_text=quote, start_char=start, end_char=start + len(quote),
            quote_hash=hashlib.sha256(quote.encode()).hexdigest(),
        )]
        initial = _sample_synthesis()
        repaired = _sample_synthesis(
            key_findings=["The speaker says they use AI for everything now."],
            key_finding_support=[SynthesisStatementSupport(
                statement_index=0, supporting_application_ids=["A0001"],
            )],
            cross_cutting_patterns=[],
            cross_cutting_pattern_support=[],
        )
        first_request = build_synthesis_entailment_request(initial, state)
        second_request = build_synthesis_entailment_request(repaired, state)
        rejected = SynthesisEntailmentResponse(
            candidate_digest=first_request.candidate_digest,
            verdicts=[SynthesisClauseEntailmentVerdict(
                clause_id=clause.clause_id, disposition="partial",
                evidence_verdicts=[SynthesisEvidenceVerdict(
                    application_id=evidence.application_id,
                    disposition="contributes",
                ) for evidence in clause.evidence],
                rationale="Selected passage does not establish this scope.",
            ) for clause in first_request.clauses],
        )
        supported = SynthesisEntailmentResponse(
            candidate_digest=second_request.candidate_digest,
            verdicts=[SynthesisClauseEntailmentVerdict(
                clause_id=clause.clause_id, disposition="supported",
                evidence_verdicts=[SynthesisEvidenceVerdict(
                    application_id=evidence.application_id,
                    disposition="contributes",
                ) for evidence in clause.evidence],
                rationale="The passage states the limited claim.",
            ) for clause in second_request.clauses],
        )
        ctx = PipelineContext(
            phase1_json="{}", phase2_json="{}", phase3_json="{}",
            max_budget=0.05,
            synthesis_entailment_verifier=SynthesisEntailmentVerifierConfig(
                enabled=True, model_name="gpt-5.6-luna",
                model_justification="Independent source-bound semantic review.",
                max_budget=0.02, max_output_tokens=800,
            ),
        )

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            instance = MockLLM.return_value
            instance.extract_structured = AsyncMock(
                side_effect=[initial, rejected, repaired, supported]
            )
            result = asyncio.run(SynthesisStage().execute(state, ctx))

        assert result.synthesis is not None
        assert result.synthesis.key_findings == repaired.key_findings
        assert instance.extract_structured.await_count == 4
        repair_prompt = instance.extract_structured.call_args_list[2].args[0]
        assert "SOURCE-SUPPORT REPAIR TASK" in repair_prompt
        assert "Selected passage does not establish this scope." in repair_prompt
        assert '"exact_clause_evidence"' in repair_prompt
        assert instance.extract_structured.call_args_list[3].kwargs["task"] == (
            "qualitative_coding.synthesis_entailment"
        )

    def test_opt_in_non_atomic_verdict_fails_before_state_mutation(self):
        from qc_clean.core.pipeline.pipeline_engine import (
            SynthesisEntailmentVerifierConfig,
        )
        from qc_clean.core.pipeline.stages.synthesis import (
            SynthesisStage,
            build_synthesis_entailment_request,
        )
        from qc_clean.schemas.analysis_schemas import (
            SynthesisClauseEntailmentVerdict,
            SynthesisEntailmentResponse,
            SynthesisEvidenceVerdict,
        )

        state = _make_state(
            codebook=Codebook(codes=[
                Code(id="AI_ADOPTION", name="AI Adoption", description="test"),
            ]),
        )
        document = state.corpus.documents[0]
        quote_text = "We use AI for everything now."
        start_char = document.content.index(quote_text)
        state.code_applications = [
            CodeApplication(
                id="app-ai",
                code_id="AI_ADOPTION",
                doc_id=document.id,
                quote_text=quote_text,
                start_char=start_char,
                end_char=start_char + len(quote_text),
                quote_hash=hashlib.sha256(quote_text.encode("utf-8")).hexdigest(),
            )
        ]
        candidate = _sample_synthesis()
        request = build_synthesis_entailment_request(candidate, state)
        verdicts = []
        for clause in request.clauses:
            verdicts.append(
                SynthesisClauseEntailmentVerdict(
                    clause_id=clause.clause_id,
                    disposition="non_atomic",
                    evidence_verdicts=[
                        SynthesisEvidenceVerdict(
                            application_id=evidence.application_id,
                            disposition="contributes",
                        )
                        for evidence in clause.evidence
                    ],
                    rationale="The clause requires independent decisions.",
                )
            )
        verdict = SynthesisEntailmentResponse(
            candidate_digest=request.candidate_digest,
            verdicts=verdicts,
        )
        ctx = PipelineContext(
            phase1_json="{}",
            phase2_json="{}",
            phase3_json="{}",
            max_budget=0.05,
            synthesis_entailment_verifier=SynthesisEntailmentVerifierConfig(
                enabled=True,
                model_name="gpt-5.6-luna",
                model_justification="Independent source-bound semantic review.",
                max_budget=0.02,
                max_output_tokens=800,
            ),
        )
        before = state.model_dump(mode="json")

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            instance = MockLLM.return_value
            instance.extract_structured = AsyncMock(
                side_effect=[candidate, verdict, candidate, verdict]
            )
            with pytest.raises(ValueError, match="non_atomic"):
                asyncio.run(SynthesisStage().execute(state, ctx))

        assert instance.extract_structured.await_count == 4
        assert (
            instance.extract_structured.call_args_list[2].kwargs["task"]
            == "qualitative_coding.synthesis_entailment_repair"
        )
        assert state.model_dump(mode="json") == before

    def test_invalid_opt_in_budget_fails_before_any_model_call(self):
        from qc_clean.core.pipeline.pipeline_engine import (
            SynthesisEntailmentVerifierConfig,
        )
        from qc_clean.core.pipeline.stages.synthesis import SynthesisStage

        ctx = PipelineContext(
            phase1_json="{}",
            phase2_json="{}",
            phase3_json="{}",
            max_budget=0.01,
            synthesis_entailment_verifier=SynthesisEntailmentVerifierConfig(
                enabled=True,
                model_name="gpt-5.6-luna",
                model_justification="Independent source-bound semantic review.",
                max_budget=0.02,
                max_output_tokens=800,
            ),
        )

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            instance = MockLLM.return_value
            instance.extract_structured = AsyncMock()
            with pytest.raises(ValueError, match="cannot exceed"):
                asyncio.run(SynthesisStage().execute(_make_state(), ctx))

        assert instance.extract_structured.await_count == 0

    @pytest.mark.parametrize(
        ("response_update", "message"),
        [
            (
                {
                    "key_finding_support": [],
                },
                "support must cover every emitted statement index exactly",
            ),
            (
                {
                    "key_finding_support": [
                        SynthesisStatementSupport(
                            statement_index=0,
                            supporting_application_ids=["A0001"],
                        ),
                        SynthesisStatementSupport(
                            statement_index=0,
                            supporting_application_ids=["A0001"],
                        ),
                    ],
                },
                "duplicate key finding support rows",
            ),
            (
                {
                    "key_finding_support": [
                        SynthesisStatementSupport(
                            statement_index=0,
                            supporting_application_ids=["A0001"],
                        ),
                        SynthesisStatementSupport(
                            statement_index=2,
                            supporting_application_ids=["A0001"],
                        ),
                    ],
                },
                "support must cover every emitted statement index exactly",
            ),
            (
                {
                    "key_finding_support": [
                        SynthesisStatementSupport(
                            statement_index=0,
                            supporting_application_ids=["missing"],
                        ),
                        SynthesisStatementSupport(
                            statement_index=1,
                            supporting_application_ids=["app-ai"],
                        ),
                    ],
                },
                "unknown application IDs",
            ),
            (
                {
                    "key_finding_support": [
                        SynthesisStatementSupport(
                            statement_index=0,
                            supporting_application_ids=["A0001", "A0001"],
                        ),
                        SynthesisStatementSupport(
                            statement_index=1,
                            supporting_application_ids=["A0001"],
                        ),
                    ],
                },
                "unique non-empty application IDs",
            ),
            (
                {
                    "key_findings": ['Interviewee 1 said "AI is everywhere"'],
                    "key_finding_support": [
                        SynthesisStatementSupport(
                            statement_index=0,
                            supporting_application_ids=["A0001"],
                        ),
                    ],
                },
                "must not present generated text as a direct quotation",
            ),
            (
                {
                    "key_findings": ["Interviewee 1 said 'AI is everywhere'"],
                    "key_finding_support": [
                        SynthesisStatementSupport(
                            statement_index=0,
                            supporting_application_ids=["A0001"],
                        ),
                    ],
                },
                "must not present generated text as a direct quotation",
            ),
            (
                {
                    "analytical_memo": 'The memo labels this "direct evidence".',
                },
                "must not present generated text as a direct quotation",
            ),
        ],
    )
    def test_rejects_unsafe_publication_before_state_mutation(
        self,
        response_update,
        message,
    ):
        from qc_clean.core.pipeline.stages.synthesis import (
            validate_synthesis_publication,
        )

        state = _make_state(
            codebook=Codebook(codes=[
                Code(id="AI_ADOPTION", name="AI Adoption", description="test"),
                Code(id="OTHER", name="Other", description="test"),
            ]),
        )
        document = state.corpus.documents[0]
        quote_text = "We use AI for everything now."
        start_char = document.content.index(quote_text)
        state.code_applications = [
            CodeApplication(
                id="app-ai",
                code_id="AI_ADOPTION",
                doc_id=document.id,
                quote_text=quote_text,
                start_char=start_char,
                end_char=start_char + len(quote_text),
                quote_hash=hashlib.sha256(quote_text.encode("utf-8")).hexdigest(),
            )
        ]
        before = state.model_dump(mode="json")
        response = _sample_synthesis(**response_update)

        with pytest.raises(ValueError, match=message):
            validate_synthesis_publication(response, state)

        assert state.model_dump(mode="json") == before

    def test_derives_support_codes_only_from_selected_applications(self):
        from qc_clean.core.pipeline.stages.synthesis import (
            validate_synthesis_publication,
        )

        state = _make_state(
            codebook=Codebook(codes=[
                Code(id="AI_ADOPTION", name="AI Adoption", description="test"),
                Code(id="OTHER", name="Other", description="test"),
            ]),
        )
        document = state.corpus.documents[0]
        quote_text = "We use AI for everything now."
        start_char = document.content.index(quote_text)
        state.code_applications = [
            CodeApplication(
                id="app-ai",
                code_id="AI_ADOPTION",
                doc_id=document.id,
                quote_text=quote_text,
                start_char=start_char,
                end_char=start_char + len(quote_text),
                quote_hash=hashlib.sha256(quote_text.encode("utf-8")).hexdigest(),
            )
        ]
        response = _sample_synthesis(
            key_finding_support=[
                SynthesisStatementSupport(
                    statement_index=index,
                    supporting_application_ids=["A0001"],
                )
                for index in range(2)
            ],
            cross_cutting_pattern_support=[
                SynthesisStatementSupport(
                    statement_index=0,
                    supporting_application_ids=["A0001"],
                )
            ],
        )

        normalized = validate_synthesis_publication(response, state)

        for item in [
            *normalized.key_finding_support,
            *normalized.cross_cutting_pattern_support,
        ]:
            assert item.supporting_code_ids == ["AI_ADOPTION"]
            assert item.supporting_application_ids == ["app-ai"]

    def test_upstream_relationships_do_not_gate_grounded_synthesis(self):
        from qc_clean.core.claims import claims_for_relationships
        from qc_clean.core.pipeline.stages.synthesis import promote_synthesis_response

        state = _make_state(
            codebook=Codebook(codes=[
                Code(id="AI_ADOPTION", name="AI Adoption", description="test"),
                Code(id="OTHER", name="Other", description="test"),
            ]),
            code_relationships=[
                CodeRelationship(
                    id="rel-1",
                    source_code_id="AI_ADOPTION",
                    target_code_id="OTHER",
                    relationship_type="qualifies",
                    evidence=["We use AI for everything now."],
                    conditions=["Under constrained conditions"],
                    consequences=["A bounded consequence"],
                ),
            ],
        )
        document = state.corpus.documents[0]
        quote_text = "We use AI for everything now."
        start_char = document.content.index(quote_text)
        state.code_applications = [
            CodeApplication(
                id=f"app-{code_id.lower()}",
                code_id=code_id,
                doc_id=document.id,
                quote_text=quote_text,
                start_char=start_char,
                end_char=start_char + len(quote_text),
                quote_hash=hashlib.sha256(quote_text.encode("utf-8")).hexdigest(),
            )
            for code_id in ["AI_ADOPTION"]
        ]
        response = _sample_synthesis(
            key_finding_support=[
                SynthesisStatementSupport(
                    statement_index=0,
                    supporting_application_ids=["A0001"],
                ),
                SynthesisStatementSupport(
                    statement_index=1,
                    supporting_application_ids=["A0001"],
                ),
            ],
            cross_cutting_pattern_support=[
                SynthesisStatementSupport(
                    statement_index=0,
                    supporting_application_ids=["A0001"],
                )
            ],
        )

        relationship_claims_before = claims_for_relationships(state)
        promoted = promote_synthesis_response(response, state)

        assert promoted.synthesis is not None
        assert promoted.synthesis.key_finding_support["AI is widely adopted"] == [
            "AI_ADOPTION",
        ]
        assert promoted.code_relationships == state.code_relationships
        relationship_claims_after = claims_for_relationships(promoted)
        assert [claim.origin_object_id for claim in relationship_claims_after] == [
            claim.origin_object_id for claim in relationship_claims_before
        ]
        assert [claim.scope for claim in relationship_claims_after] == [
            claim.scope for claim in relationship_claims_before
        ]
        assert [
            claim.supporting_anchors for claim in relationship_claims_after
        ] == [
            claim.supporting_anchors for claim in relationship_claims_before
        ]

    def test_rejects_unanchored_application_before_call_or_state_mutation(self):
        from qc_clean.core.pipeline.stages.synthesis import SynthesisStage

        state = _make_state(
            codebook=Codebook(codes=[
                Code(id="AI_ADOPTION", name="AI Adoption", description="test"),
            ]),
        )
        state.code_applications = [
            CodeApplication(
                id="app-ai",
                code_id="AI_ADOPTION",
                doc_id=state.corpus.documents[0].id,
                quote_text="We use AI for everything now.",
            )
        ]
        before = state.model_dump(mode="json")
        ctx = PipelineContext(phase1_json="{}", phase2_json="{}", phase3_json="{}")

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            with pytest.raises(ValueError, match="not source-verified"):
                asyncio.run(SynthesisStage().execute(state, ctx))
            MockLLM.return_value.extract_structured.assert_not_called()

        assert state.model_dump(mode="json") == before

    def test_source_map_is_deterministic_complete_and_deduplicates_source_text(self):
        from qc_clean.core.pipeline.stages.synthesis import (
            _build_synthesis_source_map,
        )

        state = _make_state(
            codebook=Codebook(codes=[
                Code(id="AI_ADOPTION", name="AI Adoption", description="test"),
                Code(id="WORKFLOW", name="Workflow", description="test"),
            ]),
        )
        document = state.corpus.documents[0]
        quote_text = "We use AI for everything now."
        start_char = document.content.index(quote_text)
        quote_digest = hashlib.sha256(quote_text.encode()).hexdigest()
        state.code_applications = [
            CodeApplication(
                id="app-workflow",
                code_id="WORKFLOW",
                doc_id=document.id,
                quote_text=quote_text,
                start_char=start_char,
                end_char=start_char + len(quote_text),
                quote_hash=quote_digest,
            ),
            CodeApplication(
                id="app-ai",
                code_id="AI_ADOPTION",
                doc_id=document.id,
                quote_text=quote_text,
                start_char=start_char,
                end_char=start_char + len(quote_text),
                quote_hash=quote_digest,
            ),
        ]

        first = _build_synthesis_source_map(state)
        state.code_applications.reverse()
        second = _build_synthesis_source_map(state)

        assert first == second
        assert first.count(quote_text) == 1
        assert '["A0001","AI_ADOPTION"]' in first
        assert '["A0002","WORKFLOW"]' in first
        rows = [
            json.loads(line.removeprefix("DATA> "))
            for line in first.splitlines()
            if line.startswith("DATA> {")
        ]
        reconstructed = "".join(
            row["t"]
            for row in rows
            if row["k"] == "s" and row["d"] == 1
        )
        assert reconstructed == document.content

    def test_frozen_plan303_synthesis_is_rejected_when_local_evidence_exists(self):
        from qc_clean.core.pipeline.stages.synthesis import (
            validate_synthesis_publication,
        )

        path = Path("test_output/plan303/state_after_synthesis.json")
        if not path.exists():
            pytest.skip("ignored Plan #303 frozen synthesis is unavailable")
        state = ProjectState.model_validate_json(path.read_text(encoding="utf-8"))
        assert state.synthesis is not None
        response = AnalysisSynthesis(
            executive_summary=state.synthesis.executive_summary,
            key_findings=state.synthesis.key_findings,
            cross_cutting_patterns=state.synthesis.cross_cutting_patterns,
            actionable_recommendations=[],
            confidence_assessment=[],
        )

        with pytest.raises(ValueError, match="direct quotation"):
            validate_synthesis_publication(response, state)


# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# GTAxialCodingStage
# ---------------------------------------------------------------------------

class TestGTAxialCodingStage:

    def _sample_axial_response(self, **overrides):
        from qc_clean.core.pipeline.stages.gt_axial_coding import AxialRelationshipsResponse
        defaults = dict(
            axial_relationships=[
                AxialRelationship(
                    central_category="AI Integration",
                    related_category="Workflow Impact",
                    relationship_type="causal",
                    conditions=["Management support"],
                    consequences=["Increased efficiency"],
                    supporting_evidence=["AI changed our workflow"],
                    strength=0.85,
                ),
            ],
            analytical_memo="Clear causal link between integration and impact.",
        )
        defaults.update(overrides)
        return AxialRelationshipsResponse(**defaults)

    def test_produces_code_relationships(self):
        from qc_clean.core.pipeline.stages.gt_axial_coding import GTAxialCodingStage

        state = _make_state(
            codebook=Codebook(codes=[
                Code(id="AI_INTEGRATION", name="AI Integration", description="test"),
                Code(id="WORKFLOW_IMPACT", name="Workflow Impact", description="test"),
            ])
        )
        ctx = PipelineContext(gt_open_codes_text="- AI Integration\n- Workflow Impact")
        mock_response = self._sample_axial_response()

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            instance = MockLLM.return_value
            instance.extract_structured = AsyncMock(return_value=mock_response)
            result = asyncio.run(GTAxialCodingStage().execute(state, ctx))

        assert len(result.code_relationships) == 1
        rel = result.code_relationships[0]
        assert rel.source_code_id == "AI_INTEGRATION"
        assert rel.target_code_id == "WORKFLOW_IMPACT"
        assert rel.relationship_type == "causal"
        assert rel.strength == 0.85
        assert rel.conditions == ["Management support"]
        assert rel.consequences == ["Increased efficiency"]

        # Config stashed
        assert ctx.gt_axial_relationships is not None
        assert ctx.gt_axial_text is not None

    def test_can_execute_requires_codes(self):
        from qc_clean.core.pipeline.stages.gt_axial_coding import GTAxialCodingStage

        stage = GTAxialCodingStage()
        empty_state = _make_state()  # no codebook codes
        assert stage.can_execute(empty_state) is False

        state_with_codes = _make_state(
            codebook=Codebook(codes=[Code(id="X", name="X", description="x")])
        )
        assert stage.can_execute(state_with_codes) is True


# ---------------------------------------------------------------------------
# GTSelectiveCodingStage
# ---------------------------------------------------------------------------

class TestGTSelectiveCodingStage:

    def _sample_selective_response(self, **overrides):
        from qc_clean.core.pipeline.stages.gt_selective_coding import CoreCategoriesResponse
        defaults = dict(
            core_categories=[
                CoreCategory(
                    category_name="Digital Transformation",
                    definition="Organizational change driven by technology",
                    central_phenomenon="How AI reshapes work",
                    related_categories=["AI Integration", "Workflow Impact"],
                    theoretical_properties=["scope", "speed", "depth"],
                    explanatory_power="Explains the connection between AI and organizational change",
                    integration_rationale="Subsumes both AI adoption and workflow changes",
                ),
            ],
            analytical_memo="Single core category emerged clearly.",
        )
        defaults.update(overrides)
        return CoreCategoriesResponse(**defaults)

    def test_produces_core_categories(self):
        from qc_clean.core.pipeline.stages.gt_selective_coding import GTSelectiveCodingStage

        state = _make_state(
            codebook=Codebook(codes=[Code(id="X", name="X", description="x")])
        )
        ctx = PipelineContext(gt_open_codes_text="codes", gt_axial_text="rels")
        mock_response = self._sample_selective_response()

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            instance = MockLLM.return_value
            instance.extract_structured = AsyncMock(return_value=mock_response)
            result = asyncio.run(GTSelectiveCodingStage().execute(state, ctx))

        assert len(result.core_categories) == 1
        cc = result.core_categories[0]
        assert cc.category_name == "Digital Transformation"
        assert cc.central_phenomenon == "How AI reshapes work"
        assert "AI Integration" in cc.related_categories
        assert cc.integration_rationale == "Subsumes both AI adoption and workflow changes"

        # Config stashed
        assert ctx.gt_core_categories is not None
        assert ctx.gt_core_text is not None

    def test_can_execute_requires_codes(self):
        from qc_clean.core.pipeline.stages.gt_selective_coding import GTSelectiveCodingStage

        stage = GTSelectiveCodingStage()
        empty_state = _make_state()
        assert stage.can_execute(empty_state) is False


# ---------------------------------------------------------------------------
# GTTheoryIntegrationStage
# ---------------------------------------------------------------------------

class TestGTTheoryIntegrationStage:

    def _sample_theoretical_model(self, **overrides):
        defaults = dict(
            model_name="Digital Transformation Theory",
            core_categories=["Digital Transformation"],
            theoretical_framework="AI adoption drives organizational change through workflow transformation.",
            propositions=[
                "If AI is adopted with management support, workflow efficiency increases.",
                "If workflow change is rapid, employee resistance emerges.",
            ],
            conceptual_relationships=["AI -> Workflow -> Efficiency"],
            scope_conditions=["Applies to knowledge-work organizations"],
            implications=["Organizations should manage change carefully"],
            future_research=["Study long-term effects of AI on job satisfaction"],
            analytical_memo="Theory integrates all prior stages well.",
        )
        defaults.update(overrides)
        return TheoreticalModel(**defaults)

    def test_produces_theoretical_model(self):
        from qc_clean.core.pipeline.stages.gt_theory_integration import GTTheoryIntegrationStage

        state = _make_state(
            core_categories=[
                CoreCategoryResult(
                    category_name="Digital Transformation",
                    definition="test",
                )
            ]
        )
        ctx = PipelineContext(
            gt_open_codes_text="codes",
            gt_axial_text="rels",
            gt_core_text="- Digital Transformation: test",
        )
        mock_response = self._sample_theoretical_model()

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            instance = MockLLM.return_value
            instance.extract_structured = AsyncMock(return_value=mock_response)
            result = asyncio.run(GTTheoryIntegrationStage().execute(state, ctx))

        tm = result.theoretical_model
        assert tm.model_name == "Digital Transformation Theory"
        assert "Digital Transformation" in tm.core_categories
        assert len(tm.propositions) == 2
        assert "knowledge-work" in tm.scope_conditions[0]

    def test_can_execute_requires_core_categories(self):
        from qc_clean.core.pipeline.stages.gt_theory_integration import GTTheoryIntegrationStage

        stage = GTTheoryIntegrationStage()
        empty_state = _make_state()
        assert stage.can_execute(empty_state) is False

        state_with_cc = _make_state(
            core_categories=[
                CoreCategoryResult(category_name="X", definition="x")
            ]
        )
        assert stage.can_execute(state_with_cc) is True


# ---------------------------------------------------------------------------
# CrossInterviewStage (no LLM, pure logic)
# ---------------------------------------------------------------------------

class TestCrossInterviewStage:

    def test_skips_single_document(self):
        from qc_clean.core.pipeline.stages.cross_interview import CrossInterviewStage

        stage = CrossInterviewStage()
        state = _make_state()  # 1 document
        assert stage.can_execute(state) is False

    def test_runs_with_multiple_documents(self):
        from qc_clean.core.pipeline.stages.cross_interview import CrossInterviewStage

        stage = CrossInterviewStage()
        state = _make_multi_doc_state()
        assert stage.can_execute(state) is True

    def test_identifies_shared_and_unique_codes(self):
        from qc_clean.core.pipeline.stages.cross_interview import CrossInterviewStage
        from qc_clean.schemas.domain import CodeApplication

        state = _make_multi_doc_state()
        doc1_id = state.corpus.documents[0].id
        doc2_id = state.corpus.documents[1].id

        state.codebook = Codebook(codes=[
            Code(id="SHARED", name="Shared Theme", description="test"),
            Code(id="UNIQUE1", name="Only Doc1", description="test"),
        ])
        state.code_applications = [
            CodeApplication(code_id="SHARED", doc_id=doc1_id, quote_text="q1"),
            CodeApplication(code_id="SHARED", doc_id=doc2_id, quote_text="q2"),
            CodeApplication(code_id="UNIQUE1", doc_id=doc1_id, quote_text="q3"),
        ]

        ctx = PipelineContext()
        result = asyncio.run(CrossInterviewStage().execute(state, ctx))

        # Should produce a cross-interview memo
        cross_memos = [m for m in result.memos if m.memo_type == "cross_case"]
        assert len(cross_memos) == 1
        assert "Shared Theme" in cross_memos[0].content

    def test_consensus_and_divergent_detection(self):
        from qc_clean.core.pipeline.stages.cross_interview import (
            CrossInterviewStage,
            analyze_cross_interview_patterns,
        )
        from qc_clean.schemas.domain import CodeApplication

        state = _make_state(
            corpus=Corpus(documents=[
                Document(name=f"doc{i}.txt", content=f"content {i}")
                for i in range(3)
            ])
        )
        doc_ids = [d.id for d in state.corpus.documents]

        state.codebook = Codebook(codes=[
            Code(id="CONSENSUS", name="Consensus", description="test"),
            Code(id="DIVERGENT", name="Divergent", description="test"),
        ])
        # CONSENSUS appears in all 3 docs, DIVERGENT in only 1
        state.code_applications = [
            CodeApplication(code_id="CONSENSUS", doc_id=doc_ids[0], quote_text="q"),
            CodeApplication(code_id="CONSENSUS", doc_id=doc_ids[1], quote_text="q"),
            CodeApplication(code_id="CONSENSUS", doc_id=doc_ids[2], quote_text="q"),
            CodeApplication(code_id="DIVERGENT", doc_id=doc_ids[0], quote_text="q"),
        ]

        results = analyze_cross_interview_patterns(state)
        consensus_ids = [c["code_id"] for c in results.consensus_themes]
        divergent_ids = [d["code_id"] for d in results.divergent_themes]

        assert "CONSENSUS" in consensus_ids
        assert "DIVERGENT" in divergent_ids

    def test_cross_interview_creates_claim_relationships_for_perspective_synthesis(self):
        from qc_clean.core.pipeline.stages.cross_interview import CrossInterviewStage
        from qc_clean.schemas.domain import (
            AnalyticClaim,
            ClaimKind,
            ClaimScope,
            CodeApplication,
            ParticipantPerspective,
            PerspectiveAnalysis,
        )

        state = _make_state(
            corpus=Corpus(documents=[
                Document(id="d1", name="doc1.txt", content="Alice: AI helps when governed."),
                Document(id="d2", name="doc2.txt", content="Bob: AI needs oversight first."),
            ]),
            codebook=Codebook(codes=[Code(id="AI_USE", name="AI Use")]),
        )
        state.code_applications = [
            CodeApplication(id="a1", code_id="AI_USE", doc_id="d1", quote_text="AI helps when governed"),
            CodeApplication(id="a2", code_id="AI_USE", doc_id="d2", quote_text="AI needs oversight first"),
        ]
        state.perspective_analysis = PerspectiveAnalysis(
            participants=[
                ParticipantPerspective(name="Alice", perspective_summary="AI is useful with guardrails.", codes_emphasized=["AI_USE"]),
                ParticipantPerspective(name="Bob", perspective_summary="AI requires oversight.", codes_emphasized=["AI_USE"]),
            ],
            consensus_themes=["AI should be governed rather than used casually."],
            divergent_viewpoints=["Alice emphasizes adoption value while Bob emphasizes oversight risk."],
        )
        state.claims = [
            AnalyticClaim(
                id="claim-alice",
                claim_kind=ClaimKind.PERSPECTIVE,
                source_stage="perspective",
                claim_text="AI is useful with guardrails.",
                scope=ClaimScope(participant_names=["Alice"], code_ids=["AI_USE"]),
                origin_object_type="participant_perspective",
                origin_object_id="Alice",
            ),
            AnalyticClaim(
                id="claim-bob",
                claim_kind=ClaimKind.PERSPECTIVE,
                source_stage="perspective",
                claim_text="AI requires oversight.",
                scope=ClaimScope(participant_names=["Bob"], code_ids=["AI_USE"]),
                origin_object_type="participant_perspective",
                origin_object_id="Bob",
            ),
        ]

        result = asyncio.run(CrossInterviewStage().execute(state, PipelineContext()))

        relationship_types = {rel.relationship_type for rel in result.claim_relationships}
        assert "synthesizes" in relationship_types
        assert "contrasts" in relationship_types


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------

class TestStageEdgeCases:

    def test_thematic_coding_empty_quotes(self):
        """Stage should handle codes with no quotes gracefully."""
        from qc_clean.core.pipeline.stages.thematic_coding import ThematicCodingStage

        state = _make_state()
        ctx = PipelineContext()
        mock_response = _sample_code_hierarchy(
            codes=[
                ThematicCode(
                    id="EMPTY",
                    name="Empty Code",
                    description="Code with no quotes",
                    semantic_definition="test",
                    level=0,
                    example_quotes=[],
                    mention_count=0,
                    discovery_confidence=0.3,
                ),
            ],
            total_codes=1,
        )

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            instance = MockLLM.return_value
            instance.extract_structured = AsyncMock(return_value=mock_response)
            result = asyncio.run(ThematicCodingStage().execute(state, ctx))

        assert len(result.codebook.codes) == 1
        assert len(result.code_applications) == 0

    def test_relationship_no_causal_chains(self):
        """Relationship stage with empty causal chains should not produce extra memo."""
        from qc_clean.core.pipeline.stages.relationship import RelationshipStage

        state = _make_state()
        ctx = PipelineContext(phase1_json="{}", phase2_json="{}")
        mock_response = _sample_entity_mapping(
            cause_effect_chains=[],
            conceptual_connections=[],
            analytical_memo="",
        )

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            instance = MockLLM.return_value
            instance.extract_structured = AsyncMock(return_value=mock_response)
            result = asyncio.run(RelationshipStage().execute(state, ctx))

        # No memos when no causal chains and no analytical memo
        assert len(result.memos) == 0

    def test_axial_coding_unresolved_code_names(self):
        """Axial relationships with unrecognized code names should use raw names as IDs."""
        from qc_clean.core.pipeline.stages.gt_axial_coding import GTAxialCodingStage, AxialRelationshipsResponse

        state = _make_state(
            codebook=Codebook(codes=[
                Code(id="KNOWN", name="Known Code", description="test"),
            ])
        )
        ctx = PipelineContext(gt_open_codes_text="codes")
        mock_response = AxialRelationshipsResponse(
            axial_relationships=[
                AxialRelationship(
                    central_category="Known Code",
                    related_category="Unknown Code",
                    relationship_type="contextual",
                    conditions=[],
                    consequences=[],
                    supporting_evidence=[],
                    strength=0.5,
                ),
            ],
        )

        with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
            instance = MockLLM.return_value
            instance.extract_structured = AsyncMock(return_value=mock_response)
            result = asyncio.run(GTAxialCodingStage().execute(state, ctx))

        rel = result.code_relationships[0]
        assert rel.source_code_id == "KNOWN"
        assert rel.target_code_id == "Unknown Code"  # falls back to raw name
