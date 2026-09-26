"""Two-pass exhaustive per-segment thematic coding (INV-8 / Plan #283)."""

import asyncio
from unittest.mock import AsyncMock, patch

from qc_clean.core.codebook_policy import codebook_sha256
from qc_clean.core.grounding import verify_anchor
from qc_clean.core.pipeline.pipeline_engine import PipelineContext
from qc_clean.core.pipeline.stages.thematic_coding import ThematicCodingStage
from qc_clean.core.segmentation import segment_corpus
from qc_clean.schemas.analysis_schemas import (
    CodeHierarchy,
    ThematicCoverageBatchResponse,
    ThematicCoverageIndexDecision,
    ThematicCode,
    ThematicEvidenceReadjudicationBatchResponse,
    ThematicEvidenceReadjudicationDecision,
    ThematicNarrowEvidenceBatchResponse,
    ThematicNarrowEvidenceIndexDecision,
    ThematicQuotedEvidenceSpan,
)
from qc_clean.schemas.domain import (
    Code,
    CodeApplication,
    Codebook,
    CodebookPolicy,
    CodebookSeedKind,
    CodebookSeedRecord,
    Corpus,
    Document,
    Methodology,
    ProjectConfig,
    ProjectState,
    NewCodePolicy,
    Provenance,
)


def _state():
    content = ("Interviewer: How do you feel about the monitoring tool?\n"
               "Dana: It makes me anxious; I feel watched.\n"
               "Dana: My boss says it's support, but it feels like distrust.")
    doc = Document(id="d1", name="dana.txt", content=content,
                   detected_speakers=["Interviewer", "Dana"])
    state = ProjectState(name="t", config=ProjectConfig(methodology=Methodology.THEMATIC_ANALYSIS),
                         corpus=Corpus(documents=[doc]))
    state.segments = segment_corpus([doc])
    return state, doc


def _hierarchy(*codes: ThematicCode) -> CodeHierarchy:
    return CodeHierarchy(
        codes=list(codes),
        total_codes=len(codes),
        analysis_confidence=0.8,
        analytical_memo="Fixture memo.",
    )


def _batch(state, code_ids_by_index) -> ThematicCoverageBatchResponse:
    return ThematicCoverageBatchResponse(
        decisions=[
            ThematicCoverageIndexDecision(
                target_index=index,
                code_ids=code_ids_by_index[index],
            )
            for index, segment in enumerate(state.segments)
        ]
    )


def test_exhaustive_codes_every_segment_and_anchors_to_spans():
    state, doc = _state()
    assert len(state.segments) == 3  # 1 interviewer prompt + 2 Dana turns

    hierarchy = _hierarchy(
        ThematicCode(id="ANXIETY", name="Surveillance anxiety", description="d",
                     semantic_definition="s", level=0, mention_count=1,
                     discovery_confidence=0.8),
        ThematicCode(id="DISTRUST", name="Perceived distrust", description="d",
                     semantic_definition="s", level=0, mention_count=1,
                     discovery_confidence=0.8),
    )
    batch = _batch(state, [[], ["ANXIETY"], ["DISTRUST"]])
    ctx = PipelineContext(exhaustive_coding=True, thematic_application_batch_size=3)
    with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
        MockLLM.return_value.extract_structured = AsyncMock(
            side_effect=[hierarchy, batch]
        )
        result = asyncio.run(ThematicCodingStage().execute(state, ctx))

    # EVERY segment examined: decisions recorded (no None).
    decisions = [s.decision for s in result.segments]
    assert decisions == ["no_code", "coded", "coded"]

    # Two applications, each anchored exactly to its segment span + verifiable.
    assert len(result.code_applications) == 2
    by_code = {a.code_id: a for a in result.code_applications}
    for code_id, seg_idx in [("ANXIETY", 1), ("DISTRUST", 2)]:
        a = by_code[code_id]
        seg = result.segments[seg_idx]
        assert a.start_char == seg.start_char and a.end_char == seg.end_char
        assert a.quote_text == seg.text
        assert verify_anchor(doc.content, a.start_char, a.end_char, a.quote_hash)
    assert result.config.extra["thematic_coverage_run"]["discovery_executed"] is True
    assert result.config.extra["thematic_coverage_run"]["unit_count"] == 3
    assert result.config.extra["thematic_coverage_run"]["batch_size"] == 3
    assert result.config.extra["thematic_coverage_run"]["application_max_concurrency"] == 3


def test_review_gated_policy_discovers_inactive_proposals_then_applies_only_active_codes():
    state, _ = _state()
    active_codebook = Codebook(codes=[Code(id="TRUST", name="Trust", level=0)])
    state.codebook = active_codebook
    state.config.codebook_policy = CodebookPolicy(
        seeds=[
            CodebookSeedRecord(
                id="human-seed",
                kind=CodebookSeedKind.HUMAN,
                actor=Provenance.HUMAN,
                source_label="researcher-authored fixture",
                codebook_sha256=codebook_sha256(active_codebook),
            )
        ],
        new_code_policy=NewCodePolicy.PROPOSE_FOR_REVIEW,
        application_mode="exhaustive",
    )
    proposal_hierarchy = _hierarchy(
        ThematicCode(
            id="CONCERN",
            name="Concern",
            description="d",
            semantic_definition="s",
            level=0,
            mention_count=1,
            discovery_confidence=0.8,
        )
    )
    application = _batch(state, [[], ["TRUST"], []])
    ctx = PipelineContext(exhaustive_coding=True, trace_id="test/review-gated")
    with patch("qc_clean.core.llm.llm_handler.LLMHandler") as mock_llm:
        mock_llm.return_value.extract_structured = AsyncMock(
            side_effect=[proposal_hierarchy, application]
        )
        result = asyncio.run(ThematicCodingStage().execute(state, ctx))

    assert [code.id for code in result.codebook.codes] == ["TRUST"]
    assert [proposal.code.id for proposal in result.pending_codebook_proposals] == ["CONCERN"]
    assert [item.code_id for item in result.code_applications] == ["TRUST"]
    report = result.config.extra["thematic_coverage_run"]
    assert report["discovery_executed"] is False
    assert report["proposal_discovery_executed"] is True
    assert report["proposal_count"] == 1

    with patch("qc_clean.core.llm.llm_handler.LLMHandler") as mock_llm:
        mock_llm.return_value.extract_structured = AsyncMock(
            side_effect=[proposal_hierarchy, application]
        )
        replayed = asyncio.run(ThematicCodingStage().execute(result, ctx))
    assert len(replayed.pending_codebook_proposals) == 1


def test_exhaustive_narrow_evidence_emphasizes_inside_full_context(tmp_path):
    state, doc = _state()
    hierarchy = _hierarchy(
        ThematicCode(
            id="FEELING",
            name="Feeling",
            description="d",
            semantic_definition="s",
            level=0,
            mention_count=2,
            discovery_confidence=0.8,
        ),
    )
    coverage = _batch(state, [[], ["FEELING"], ["FEELING"]])
    evidence_decisions = []
    for target_index, segment in enumerate(state.segments[1:]):
        local_start = segment.text.index("feel")
        local_end = local_start + len("feel")
        evidence_decisions.append(
            ThematicNarrowEvidenceIndexDecision(
                target_index=target_index,
                code_ids=["FEELING"],
                evidence_spans=[
                    ThematicQuotedEvidenceSpan(
                        code_id="FEELING",
                        start_char=local_start,
                        end_char=local_end,
                        quote_text="feel",
                        key_phrases=["feel"],
                    )
                ],
            )
        )
    narrow = ThematicNarrowEvidenceBatchResponse(decisions=evidence_decisions)
    ctx = PipelineContext(
        exhaustive_coding=True,
        narrow_evidence_coding=True,
        narrow_evidence_checkpoint_file=str(tmp_path / "narrow.json"),
    )
    with patch("qc_clean.core.llm.llm_handler.LLMHandler") as mock_llm:
        mock_llm.return_value.extract_structured = AsyncMock(
            side_effect=[hierarchy, coverage, narrow]
        )
        result = asyncio.run(ThematicCodingStage().execute(state, ctx))

    assert len(result.code_applications) == 2
    for application in result.code_applications:
        source_segment = next(
            segment
            for segment in result.segments
            if segment.doc_id == application.doc_id
            and segment.start_char == application.start_char
        )
        assert application.quote_text == source_segment.text
        assert len(application.emphasis) == 1
        assert application.emphasis[0].exact_text == "feel"
        assert application.emphasis[0].start_char > application.start_char
        assert application.emphasis[0].end_char < application.end_char
        assert verify_anchor(
            doc.content,
            application.start_char,
            application.end_char,
            application.quote_hash,
        )
    assert result.config.extra["narrow_evidence_run"]["span_count"] == 2


def test_exhaustive_narrow_evidence_removes_semantically_rejected_code(tmp_path):
    state, _doc = _state()
    hierarchy = _hierarchy(
        ThematicCode(
            id="FEELING",
            name="Feeling",
            description="d",
            semantic_definition="s",
            level=0,
            mention_count=2,
            discovery_confidence=0.8,
        ),
    )
    coverage = _batch(state, [[], ["FEELING"], ["FEELING"]])
    supported_segment = state.segments[1]
    local_start = supported_segment.text.index("feel")
    narrow = ThematicNarrowEvidenceBatchResponse(
        decisions=[
            ThematicNarrowEvidenceIndexDecision(
                target_index=0,
                code_ids=["FEELING"],
                evidence_spans=[
                    ThematicQuotedEvidenceSpan(
                        code_id="FEELING",
                        start_char=local_start,
                        end_char=local_start + len("feel"),
                        quote_text="feel",
                        key_phrases=["feel"],
                    )
                ],
            ),
            ThematicNarrowEvidenceIndexDecision(
                target_index=1,
                code_ids=["FEELING"],
                support_status="unsupported",
                unsupported_reason="This passage does not substantiate the code.",
            ),
        ]
    )
    readjudication = ThematicEvidenceReadjudicationBatchResponse(
        decisions=[
            ThematicEvidenceReadjudicationDecision(
                target_index=0,
                code_id="FEELING",
                action="remove",
                reasoning="The passage contrasts labels but does not support this code.",
            )
        ]
    )
    ctx = PipelineContext(
        exhaustive_coding=True,
        narrow_evidence_coding=True,
        narrow_evidence_checkpoint_file=str(tmp_path / "narrow-remove.json"),
    )
    with patch("qc_clean.core.llm.llm_handler.LLMHandler") as mock_llm:
        mock_llm.return_value.extract_structured = AsyncMock(
            side_effect=[hierarchy, coverage, narrow, readjudication]
        )
        result = asyncio.run(ThematicCodingStage().execute(state, ctx))

    assert len(result.code_applications) == 1
    assert result.code_applications[0].start_char == supported_segment.start_char
    assert result.segments[1].decision == "coded"
    assert result.segments[2].decision == "no_code"
    assert result.config.extra["narrow_evidence_run"]["removed_target_count"] == 1


def test_exhaustive_sets_phase1_json_for_downstream_stages():
    """Regression: exhaustive coding must stash the codebook as ctx.phase1_json,
    exactly like the example-quote path. Downstream stages (perspective,
    relationship, synthesis) `ctx.require("phase1_json")`, so without this
    `project run --exhaustive` crashes at perspective on a default-methodology
    project. Caught by the full-pipeline live E2E; locked here deterministically."""
    state, _ = _state()
    hierarchy = _hierarchy(
        ThematicCode(id="ANXIETY", name="Surveillance anxiety", description="d",
                     semantic_definition="s", level=0, mention_count=1,
                     discovery_confidence=0.8),
    )
    batch = _batch(state, [[], ["ANXIETY"], ["ANXIETY"]])
    ctx = PipelineContext(exhaustive_coding=True)
    with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
        MockLLM.return_value.extract_structured = AsyncMock(
            side_effect=[hierarchy, batch]
        )
        asyncio.run(ThematicCodingStage().execute(state, ctx))

    assert ctx.phase1_json, "exhaustive path must populate ctx.phase1_json"
    import json
    parsed = json.loads(ctx.phase1_json)
    assert any(c.get("id") == "ANXIETY" for c in parsed.get("codes", []))


def test_exhaustive_fails_closed_when_model_skips_a_segment():
    state, _ = _state()
    hierarchy = _hierarchy(
        ThematicCode(id="X", name="X", description="d", semantic_definition="s",
                     level=0, mention_count=1, discovery_confidence=0.5),
    )
    incomplete = ThematicCoverageBatchResponse(
        decisions=[
            ThematicCoverageIndexDecision(target_index=0, code_ids=[])
        ]
    )
    ctx = PipelineContext(exhaustive_coding=True)
    with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
        MockLLM.return_value.extract_structured = AsyncMock(
            side_effect=[hierarchy, incomplete]
        )
        import pytest

        with pytest.raises(ValueError, match="missing="):
            asyncio.run(ThematicCodingStage().execute(state, ctx))

    assert state.codebook.codes == []
    assert state.code_applications == []
    assert all(segment.decision is None for segment in state.segments)


def test_default_mode_unchanged_no_segment_decisions():
    """Without the flag, the cheap example-quote path runs (segments not decided)."""
    state, _ = _state()
    from qc_clean.schemas.analysis_schemas import CodeHierarchy
    mock = CodeHierarchy(
        codes=[ThematicCode(id="ANXIETY", name="A", description="d", semantic_definition="s",
                            level=0, mention_count=1, discovery_confidence=0.8,
                            example_quotes=["It makes me anxious"])],
        total_codes=1, analysis_confidence=0.8,
    )
    ctx = PipelineContext()  # exhaustive_coding defaults False
    with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
        MockLLM.return_value.extract_structured = AsyncMock(return_value=mock)
        result = asyncio.run(ThematicCodingStage().execute(state, ctx))
    assert all(s.decision is None for s in result.segments)  # decisions only in exhaustive mode
