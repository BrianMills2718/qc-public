"""INV-2 regression tests for retrieval-first disconfirmation."""

import asyncio
from collections import Counter
from unittest.mock import AsyncMock, patch

import pytest

from qc_clean.core.claims import claims_for_negative_cases
from qc_clean.core.disconfirmation import (
    DisconfirmationCandidate,
    anchor_for_candidate,
    format_disconfirmation_candidates,
    retrieve_disconfirmation_candidates,
)
from qc_clean.core.grounding import verify_anchor
from qc_clean.core.pipeline.pipeline_engine import PipelineContext
from qc_clean.core.pipeline.stages.negative_case import (
    NegativeCase,
    NegativeCaseResponse,
    NegativeCaseStage,
)
from qc_clean.core.segmentation import segment_corpus
from qc_clean.schemas.domain import (
    AnalyticClaim,
    ClaimKind,
    ClaimScope,
    Code,
    Codebook,
    Corpus,
    Document,
    ProjectState,
)


def test_retrieves_claim_relevant_segments_with_source_anchors():
    state = _state_with_segments(
        "AI improved workflow for the team.\n\n"
        "After errors, the team abandoned AI and returned to spreadsheets."
    )
    target = _claim("claim-ai", "AI improves workflow across the corpus.")

    candidates = retrieve_disconfirmation_candidates(state, [target], candidates_per_claim=3)

    assert candidates
    candidate = candidates[0]
    assert candidate.target_claim_id == "claim-ai"
    assert candidate.doc_id == "d1"
    assert candidate.start_char is not None
    assert candidate.end_char is not None
    assert candidate.quote_text == state.corpus.documents[0].content[
        candidate.start_char:candidate.end_char
    ]
    assert candidate.quote_hash is not None
    assert verify_anchor(
        state.corpus.documents[0].content,
        candidate.start_char,
        candidate.end_char,
        candidate.quote_hash,
    )


def test_retrieval_scores_contrary_cues_above_plain_mentions():
    state = _state_with_segments(
        "AI improves workflow every day.\n\n"
        "AI caused workflow errors, failed repeatedly, and made delivery worse."
    )
    target = _claim("claim-ai", "AI improves workflow across the corpus.")

    candidates = retrieve_disconfirmation_candidates(state, [target], candidates_per_claim=2)

    assert candidates[0].quote_text.startswith("AI caused workflow errors")
    assert {"errors", "failed", "worse"}.issubset(set(candidates[0].contrary_cues))
    assert candidates[0].score > candidates[1].score


def test_bm25_ranks_rare_specific_terms_above_repeated_generic_terms():
    state = _state_with_segments(
        "AI workflow updates improved speed.\n\n"
        "AI workflow updates stayed stable.\n\n"
        "AI workflow updates continued.\n\n"
        "Trust collapsed after the rollout."
    )
    target = _claim("claim-trust", "AI workflow trust across the corpus.")

    candidates = retrieve_disconfirmation_candidates(state, [target], candidates_per_claim=4)

    assert candidates[0].quote_text == "Trust collapsed after the rollout."
    assert candidates[0].matched_terms == ["trust"]
    assert candidates[0].score > candidates[1].score


def test_query_expansion_retrieves_contrary_segment_without_exact_claim_terms():
    state = _state_with_segments("The rollout created delays and slower handoffs.")
    target = _claim("claim-service", "Automation improves service.")

    candidates = retrieve_disconfirmation_candidates(state, [target], candidates_per_claim=1)

    assert candidates
    assert candidates[0].matched_terms == []
    assert {"delays", "slower"}.issubset(set(candidates[0].expanded_terms))
    assert candidates[0].quote_text == "The rollout created delays and slower handoffs."
    assert verify_anchor(
        state.corpus.documents[0].content,
        candidates[0].start_char,
        candidates[0].end_char,
        candidates[0].quote_hash,
    )


def test_query_expansion_can_be_disabled_with_zero_weight():
    state = _state_with_segments("The rollout created delays and slower handoffs.")
    target = _claim("claim-service", "Automation improves service.")

    candidates = retrieve_disconfirmation_candidates(
        state,
        [target],
        candidates_per_claim=1,
        expanded_term_weight=0.0,
    )

    assert candidates == []


def test_embedding_hybrid_retrieves_semantic_candidate_without_lexical_overlap():
    state = _state_with_segments("The participant preferred phone calls after long wait times.")
    target = _claim("claim-service", "Automation improves service.")
    captured: dict[str, object] = {}

    def fake_embeddings(
        texts,
        *,
        model,
        task,
        trace_id,
        max_budget,
        dimensions=None,
    ):
        captured.update({
            "texts": texts,
            "model": model,
            "task": task,
            "trace_id": trace_id,
            "max_budget": max_budget,
            "dimensions": dimensions,
        })
        return [
            [1.0, 0.0],
            [1.0, 0.0],
        ]

    candidates = retrieve_disconfirmation_candidates(
        state,
        [target],
        candidates_per_claim=1,
        retrieval_mode="embedding_hybrid",
        embedding_model="fake-embedding-model",
        embedding_dimensions=2,
        expanded_term_weight=0.0,
        semantic_weight=1.5,
        embedding_provider=fake_embeddings,
        task="qualitative_coding.test.embedding",
        trace_id="qualitative_coding/test-trace",
        max_budget=0.25,
    )

    assert len(candidates) == 1
    candidate = candidates[0]
    assert candidate.quote_text == "The participant preferred phone calls after long wait times."
    assert candidate.matched_terms == []
    assert candidate.expanded_terms == []
    assert candidate.retrieval_mode == "embedding_hybrid"
    assert candidate.semantic_score == pytest.approx(1.0)
    assert candidate.score == pytest.approx(1.5)
    assert verify_anchor(
        state.corpus.documents[0].content,
        candidate.start_char,
        candidate.end_char,
        candidate.quote_hash,
    )
    assert captured["model"] == "fake-embedding-model"
    assert captured["task"] == "qualitative_coding.test.embedding"
    assert captured["trace_id"] == "qualitative_coding/test-trace"
    assert captured["max_budget"] == 0.25
    assert captured["dimensions"] == 2
    assert captured["texts"][0].startswith("Automation improves service.")
    assert captured["texts"][1] == "The participant preferred phone calls after long wait times."


def test_embedding_hybrid_requires_embedding_model():
    state = _state_with_segments("The participant preferred phone calls after long wait times.")
    target = _claim("claim-service", "Automation improves service.")

    with pytest.raises(ValueError, match="embedding_model"):
        retrieve_disconfirmation_candidates(
            state,
            [target],
            retrieval_mode="embedding_hybrid",
            embedding_provider=lambda *_args, **_kwargs: [[1.0], [1.0]],
        )


def test_unknown_disconfirmation_retrieval_mode_fails_loud():
    state = _state_with_segments("AI failed for this team.")
    target = _claim("claim-ai", "AI improves workflow across the corpus.")

    with pytest.raises(ValueError, match="retrieval_mode"):
        retrieve_disconfirmation_candidates(
            state,
            [target],
            retrieval_mode="silent_fallback",
        )


def test_document_max_mode_keeps_only_highest_ranked_segment_per_document():
    documents = [
        Document(
            id="d1",
            name="one.txt",
            content=(
                "AI workflow failed badly and became worse.\n\n"
                "AI workflow errors continued however."
            ),
        ),
        Document(id="d2", name="two.txt", content="AI workflow had one problem."),
        Document(id="d3", name="three.txt", content="AI workflow remained."),
    ]
    state = ProjectState(corpus=Corpus(documents=documents))
    state.segments = segment_corpus(documents)
    target = _claim("claim-ai", "AI improves workflow across the corpus.")

    default = retrieve_disconfirmation_candidates(
        state,
        [target],
        candidates_per_claim=3,
    )
    document_max = retrieve_disconfirmation_candidates(
        state,
        [target],
        candidates_per_claim=3,
        retrieval_mode="lexical_bm25_document_max",
    )

    assert default[0].segment_id == document_max[0].segment_id
    assert len({candidate.doc_id for candidate in default}) < 3
    assert [candidate.doc_id for candidate in document_max] == ["d1", "d2", "d3"]
    assert all(
        candidate.retrieval_mode == "lexical_bm25_document_max"
        for candidate in document_max
    )


def test_document_max_mode_returns_fewer_candidates_when_documents_are_exhausted():
    state = _state_with_segments(
        "AI workflow failed badly.\n\nAI workflow errors continued."
    )
    target = _claim("claim-ai", "AI improves workflow across the corpus.")

    candidates = retrieve_disconfirmation_candidates(
        state,
        [target],
        candidates_per_claim=5,
        retrieval_mode="lexical_bm25_document_max",
    )

    assert len(candidates) == 1
    assert candidates[0].doc_id == "d1"


@pytest.mark.parametrize(
    ("retrieval_mode", "cap"),
    [
        ("lexical_bm25_document_cap_2", 2),
        ("lexical_bm25_document_cap_3", 3),
    ],
)
def test_document_cap_modes_preserve_rank_order_and_enforce_maximum(
    retrieval_mode: str,
    cap: int,
):
    documents = [
        Document(
            id="d1",
            name="one.txt",
            content=(
                "AI workflow failed badly and became worse.\n\n"
                "AI workflow errors continued however.\n\n"
                "AI workflow had another problem.\n\n"
                "AI workflow remained difficult."
            ),
        ),
        Document(
            id="d2",
            name="two.txt",
            content="AI workflow failed.\n\nAI workflow had a problem.",
        ),
        Document(id="d3", name="three.txt", content="AI workflow remained."),
    ]
    state = ProjectState(corpus=Corpus(documents=documents))
    state.segments = segment_corpus(documents)
    target = _claim("claim-ai", "AI improves workflow across the corpus.")
    unchanged = retrieve_disconfirmation_candidates(
        state,
        [target],
        candidates_per_claim=7,
    )

    capped = retrieve_disconfirmation_candidates(
        state,
        [target],
        candidates_per_claim=5,
        retrieval_mode=retrieval_mode,
    )

    expected = []
    expected_document_counts: Counter[str] = Counter()
    for candidate in unchanged:
        if expected_document_counts[candidate.doc_id] >= cap:
            continue
        expected_document_counts[candidate.doc_id] += 1
        expected.append(candidate.segment_id)
        if len(expected) == 5:
            break
    assert [candidate.segment_id for candidate in capped] == expected
    assert max(Counter(candidate.doc_id for candidate in capped).values()) <= cap
    assert all(candidate.retrieval_mode == retrieval_mode for candidate in capped)


def test_document_cap_mode_returns_fewer_candidates_when_cap_exhausts_corpus():
    state = _state_with_segments(
        "AI workflow failed badly.\n\nAI workflow errors continued.\n\n"
        "AI workflow remained difficult."
    )
    target = _claim("claim-ai", "AI improves workflow across the corpus.")

    candidates = retrieve_disconfirmation_candidates(
        state,
        [target],
        candidates_per_claim=5,
        retrieval_mode="lexical_bm25_document_cap_2",
    )

    assert len(candidates) == 2
    assert all(candidate.doc_id == "d1" for candidate in candidates)


def test_document_first_mode_selects_by_content_then_preserves_sentence_opportunities():
    documents = [
        Document(
            id="d1",
            name="ignored-title",
            content="Alpha evidence.\n\nBeta evidence.\n\nGamma evidence.",
        ),
        Document(id="d2", name="two", content="Alpha filler two."),
        Document(id="d3", name="three", content="Alpha filler three."),
        Document(id="d4", name="four", content="Alpha filler four."),
        Document(id="d5", name="five", content="Alpha filler five."),
        Document(
            id="d6",
            name="alpha-beta-gamma",
            content="Alpha failed however and became worse.",
        ),
    ]
    state = ProjectState(corpus=Corpus(documents=documents))
    state.segments = segment_corpus(documents)
    target = _claim("claim-alpha", "Alpha beta gamma")

    unchanged = retrieve_disconfirmation_candidates(
        state,
        [target],
        candidates_per_claim=5,
    )
    document_first = retrieve_disconfirmation_candidates(
        state,
        [target],
        candidates_per_claim=5,
        retrieval_mode="lexical_bm25_document_first",
    )

    assert unchanged[0].doc_id == "d6"
    assert "d6" not in {candidate.doc_id for candidate in document_first}
    assert Counter(candidate.doc_id for candidate in document_first)["d1"] == 3
    assert len(document_first) == 5
    assert all(
        candidate.retrieval_mode == "lexical_bm25_document_first"
        for candidate in document_first
    )


def test_document_first_mode_ignores_names_and_metadata():
    documents = [
        Document(id=f"d{index}", name=f"name-{index}", content="Alpha content.")
        for index in range(1, 7)
    ]
    state = ProjectState(corpus=Corpus(documents=documents))
    state.segments = segment_corpus(documents)
    changed = state.model_copy(deep=True)
    for index, document in enumerate(changed.corpus.documents, start=1):
        document.name = f"alpha-beta-gamma-{7 - index}"
        document.metadata = {"rank_hint": 7 - index}
    target = _claim("claim-alpha", "Alpha")

    original = retrieve_disconfirmation_candidates(
        state,
        [target],
        candidates_per_claim=5,
        retrieval_mode="lexical_bm25_document_first",
    )
    mutated = retrieve_disconfirmation_candidates(
        changed,
        [target],
        candidates_per_claim=5,
        retrieval_mode="lexical_bm25_document_first",
    )

    assert [candidate.segment_id for candidate in original] == [
        candidate.segment_id for candidate in mutated
    ]
    assert [candidate.doc_id for candidate in original] == [
        "d1",
        "d2",
        "d3",
        "d4",
        "d5",
    ]


def test_document_first_mode_returns_sparse_content_matches_without_fallback():
    documents = [
        Document(
            id="d1",
            name="one",
            content="Alpha failed.\n\nAlpha remained difficult.",
        ),
        Document(id="d2", name="two", content="Unrelated material."),
    ]
    state = ProjectState(corpus=Corpus(documents=documents))
    state.segments = segment_corpus(documents)

    candidates = retrieve_disconfirmation_candidates(
        state,
        [_claim("claim-alpha", "Alpha")],
        candidates_per_claim=5,
        retrieval_mode="lexical_bm25_document_first",
    )

    assert len(candidates) == 2
    assert all(candidate.doc_id == "d1" for candidate in candidates)


def test_candidate_format_includes_ids_and_untrusted_data_boundaries():
    state = _state_with_segments("AI failed for this team.")
    target = _claim("claim-ai", "AI improves workflow across the corpus.")
    candidate = retrieve_disconfirmation_candidates(state, [target], candidates_per_claim=1)[0]

    formatted = format_disconfirmation_candidates([candidate])

    assert f"candidate_id={candidate.id}" in formatted
    assert "claim_id=claim-ai" in formatted
    assert f"span={candidate.start_char}:{candidate.end_char}" in formatted
    assert "BEGIN UNTRUSTED DATA BLOCK" in formatted
    assert "DATA> AI failed for this team." in formatted


def test_candidate_format_truncates_long_prompt_quote_text_only():
    candidate = DisconfirmationCandidate(
        id="dc-0-1",
        target_claim_id="claim-ai",
        claim_text="AI improves workflow across the corpus.",
        doc_id="doc-1",
        segment_id="seg-1",
        start_char=0,
        end_char=1200,
        quote_text="A" * 1200,
        quote_hash="h" * 64,
        matched_terms=["ai"],
        expanded_terms=[],
        contrary_cues=["failed"],
        retrieval_mode="lexical_bm25",
        semantic_score=None,
        score=4.2,
    )

    formatted = format_disconfirmation_candidates([candidate])

    assert "truncated 600 chars for prompt budgeting" in formatted
    assert "A" * 700 not in formatted
    assert candidate.quote_text == "A" * 1200


def test_candidate_format_serializes_repeated_source_passage_once():
    first = DisconfirmationCandidate(
        id="dc-0-1",
        target_claim_id="claim-a",
        claim_text="Claim A",
        doc_id="doc-1",
        segment_id="seg-1",
        start_char=0,
        end_char=24,
        quote_text="One exact source passage.",
        quote_hash="h" * 64,
        matched_terms=["source"],
        expanded_terms=[],
        contrary_cues=[],
        score=2.0,
    )
    second = first.model_copy(
        update={"id": "dc-1-1", "target_claim_id": "claim-b"}
    )

    formatted = format_disconfirmation_candidates([first, second])

    assert "2 claim links; 1 unique source passages" in formatted
    assert "candidate_id=dc-0-1 claim_id=claim-a" in formatted
    assert "candidate_id=dc-1-1 claim_id=claim-b" in formatted
    assert formatted.count("DATA> One exact source passage.") == 1


def test_anchor_for_candidate_preserves_exact_source_span():
    state = _state_with_segments("AI failed for this team.")
    target = _claim("claim-ai", "AI improves workflow across the corpus.")
    candidate = retrieve_disconfirmation_candidates(state, [target], candidates_per_claim=1)[0]

    anchor = anchor_for_candidate(candidate)

    assert anchor.doc_id == candidate.doc_id
    assert anchor.segment_id == candidate.segment_id
    assert anchor.start_char == candidate.start_char
    assert anchor.end_char == candidate.end_char
    assert anchor.quote_text == candidate.quote_text
    assert anchor.quote_hash == candidate.quote_hash


def test_negative_case_prompt_uses_retrieved_candidates_not_full_corpus():
    state = _state_with_segments(
        "AI failed for this team after repeated errors.\n\n"
        "This irrelevant paragraph should not be sent to the negative-case prompt."
    )
    state.claims = [_claim("claim-ai", "AI improves workflow across the corpus.")]
    captured_prompt = ""
    response = NegativeCaseResponse(
        negative_cases=[],
        overall_assessment="No retrieved candidate was sufficient.",
    )

    async def capture_prompt(prompt, *_args, **_kwargs):
        nonlocal captured_prompt
        captured_prompt = prompt
        return response

    with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
        MockLLM.return_value.extract_structured = AsyncMock(side_effect=capture_prompt)
        result = asyncio.run(
            NegativeCaseStage().execute(
                state,
                PipelineContext(disconfirmation_candidates_per_claim=1),
            )
        )

    assert "RETRIEVAL-FIRST SOURCE CANDIDATES" in captured_prompt
    assert "candidate_id=dc-0-1" in captured_prompt
    assert "DATA> AI failed for this team after repeated errors." in captured_prompt
    assert "irrelevant paragraph should not be sent" not in captured_prompt
    assert "INTERVIEW DATA:" not in captured_prompt
    assert result.memos[0].memo_type == "negative_case"
    assert "Retrieval-First Candidate Search" in result.memos[0].content
    assert (
        "Retrieved 1 claim-candidate link(s) covering 1 unique source passage(s) "
        "for 1 claim target(s)."
    ) in result.memos[0].content


def test_negative_case_candidate_id_creates_exact_contrary_anchor():
    state = _state_with_segments("AI failed for this team after repeated errors.")
    target = _claim("claim-ai", "AI improves workflow across the corpus.")
    state.claims = [target]
    candidate = retrieve_disconfirmation_candidates(state, [target], candidates_per_claim=1)[0]
    negative_case = NegativeCase(
        code_name="AI Use",
        target_claim_id="claim-ai",
        candidate_id=candidate.id,
        disconfirming_evidence="a paraphrase that does not appear literally",
        explanation="The retrieved source says AI failed.",
        implication="The improvement claim needs a failure boundary condition.",
    )

    claims = claims_for_negative_cases(
        state,
        [negative_case],
        candidate_anchors={candidate.id: anchor_for_candidate(candidate)},
    )

    anchor = claims[0].contrary_anchors[0]
    assert anchor.doc_id == candidate.doc_id
    assert anchor.segment_id == candidate.segment_id
    assert anchor.start_char == candidate.start_char
    assert anchor.end_char == candidate.end_char
    assert anchor.quote_text == candidate.quote_text
    assert claims[0].scope.claim_ids == ["claim-ai"]


def test_invalid_negative_case_candidate_id_fails_loud():
    state = _state_with_segments("AI failed for this team after repeated errors.")
    negative_case = NegativeCase(
        code_name="AI Use",
        candidate_id="missing-candidate",
        disconfirming_evidence="AI failed",
        explanation="The retrieved source says AI failed.",
        implication="The claim needs a boundary condition.",
    )

    with pytest.raises(ValueError, match="missing-candidate"):
        claims_for_negative_cases(state, [negative_case], candidate_anchors={})


def test_negative_case_stage_drops_unknown_candidate_before_promotion():
    state = _state_with_segments("AI failed for this team after repeated errors.")
    state.claims = [_claim("claim-ai", "AI improves workflow across the corpus.")]
    response = NegativeCaseResponse(
        negative_cases=[
            NegativeCase(
                code_name="AI Use",
                target_claim_id="claim-ai",
                candidate_id="invented-candidate",
                disconfirming_evidence="AI failed",
                explanation="The retrieved source says AI failed.",
                implication="The claim needs a boundary condition.",
            )
        ],
        overall_assessment="One candidate appeared challenging.",
    )

    with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
        MockLLM.return_value.extract_structured = AsyncMock(return_value=response)
        result = asyncio.run(NegativeCaseStage().execute(state, PipelineContext()))

    assert not any(
        claim.claim_kind.value == "negative_case" for claim in result.claims
    )
    assert "invented-candidate" not in result.memos[-1].content
    assert state.memos == []


def test_negative_case_uses_configured_disconfirmation_model():
    state = _state_with_segments("AI failed for this team after repeated errors.")
    state.claims = [_claim("claim-ai", "AI improves workflow across the corpus.")]
    response = NegativeCaseResponse(
        negative_cases=[],
        overall_assessment="No retrieved candidate was sufficient.",
    )

    with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
        MockLLM.return_value.extract_structured = AsyncMock(return_value=response)
        result = asyncio.run(
            NegativeCaseStage().execute(
                state,
                PipelineContext(
                    model_name="primary-model",
                    disconfirmation_model_name="adversarial-reviewer-model",
                ),
            )
        )

    MockLLM.assert_called_once_with(
        model_name="adversarial-reviewer-model",
        model_justification=None,
    )
    assert "Interpretation model: adversarial-reviewer-model." in result.memos[0].content


def test_negative_case_defaults_to_pipeline_model_without_disconfirmation_override():
    state = _state_with_segments("AI failed for this team after repeated errors.")
    state.claims = [_claim("claim-ai", "AI improves workflow across the corpus.")]
    response = NegativeCaseResponse(
        negative_cases=[],
        overall_assessment="No retrieved candidate was sufficient.",
    )

    with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
        MockLLM.return_value.extract_structured = AsyncMock(return_value=response)
        asyncio.run(
            NegativeCaseStage().execute(
                state,
                PipelineContext(model_name="primary-model"),
            )
        )

    MockLLM.assert_called_once_with(
        model_name="primary-model",
        model_justification=None,
    )


def test_negative_case_passes_bm25_retrieval_config():
    state = _state_with_segments("Trust collapsed after the rollout.")
    state.claims = [_claim("claim-trust", "AI workflow trust across the corpus.")]
    response = NegativeCaseResponse(
        negative_cases=[],
        overall_assessment="No retrieved candidate was sufficient.",
    )

    with (
        patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM,
        patch(
            "qc_clean.core.pipeline.stages.negative_case.retrieve_disconfirmation_candidates",
            return_value=[],
        ) as mock_retrieve,
    ):
        MockLLM.return_value.extract_structured = AsyncMock(return_value=response)
        asyncio.run(
            NegativeCaseStage().execute(
                state,
                PipelineContext(
                    disconfirmation_candidates_per_claim=2,
                    disconfirmation_bm25_k1=1.7,
                    disconfirmation_bm25_b=0.55,
                    disconfirmation_contrary_cue_weight=2.25,
                ),
            )
        )

    assert mock_retrieve.call_args.kwargs["candidates_per_claim"] == 2
    assert mock_retrieve.call_args.kwargs["bm25_k1"] == 1.7
    assert mock_retrieve.call_args.kwargs["bm25_b"] == 0.55
    assert mock_retrieve.call_args.kwargs["contrary_cue_weight"] == 2.25


def test_negative_case_passes_query_expansion_config():
    state = _state_with_segments("The rollout created delays and slower handoffs.")
    state.claims = [_claim("claim-service", "Automation improves service.")]
    response = NegativeCaseResponse(
        negative_cases=[],
        overall_assessment="No retrieved candidate was sufficient.",
    )

    with (
        patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM,
        patch(
            "qc_clean.core.pipeline.stages.negative_case.retrieve_disconfirmation_candidates",
            return_value=[],
        ) as mock_retrieve,
    ):
        MockLLM.return_value.extract_structured = AsyncMock(return_value=response)
        asyncio.run(
            NegativeCaseStage().execute(
                state,
                PipelineContext(
                    disconfirmation_query_expansions={
                        "improves": ["slower", "delays"],
                    },
                    disconfirmation_expanded_term_weight=0.25,
                ),
            )
        )

    assert mock_retrieve.call_args.kwargs["query_expansions"] == {
        "improves": ["slower", "delays"],
    }
    assert mock_retrieve.call_args.kwargs["expanded_term_weight"] == 0.25


def test_negative_case_passes_embedding_retrieval_config():
    state = _state_with_segments("The participant preferred phone calls after long wait times.")
    state.claims = [_claim("claim-service", "Automation improves service.")]
    response = NegativeCaseResponse(
        negative_cases=[],
        overall_assessment="No retrieved candidate was sufficient.",
    )

    with (
        patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM,
        patch(
            "qc_clean.core.pipeline.stages.negative_case.retrieve_disconfirmation_candidates",
            return_value=[],
        ) as mock_retrieve,
    ):
        MockLLM.return_value.extract_structured = AsyncMock(return_value=response)
        asyncio.run(
            NegativeCaseStage().execute(
                state,
                PipelineContext(
                    task_prefix="qc-test",
                    trace_id="qualitative_coding/test-trace",
                    max_budget=0.75,
                    disconfirmation_retrieval_mode="embedding_hybrid",
                    disconfirmation_embedding_model="fake-embedding-model",
                    disconfirmation_embedding_dimensions=128,
                    disconfirmation_semantic_weight=1.25,
                    disconfirmation_min_semantic_similarity=0.2,
                ),
            )
        )

    assert mock_retrieve.call_args.kwargs["retrieval_mode"] == "embedding_hybrid"
    assert mock_retrieve.call_args.kwargs["embedding_model"] == "fake-embedding-model"
    assert mock_retrieve.call_args.kwargs["embedding_dimensions"] == 128
    assert mock_retrieve.call_args.kwargs["semantic_weight"] == 1.25
    assert mock_retrieve.call_args.kwargs["min_semantic_similarity"] == 0.2
    assert mock_retrieve.call_args.kwargs["task"] == "qc-test.negative_case_analysis.embedding_retrieval"
    assert mock_retrieve.call_args.kwargs["trace_id"] == "qualitative_coding/test-trace"
    assert mock_retrieve.call_args.kwargs["max_budget"] == 0.75


def test_negative_case_prompt_uses_adversarial_reviewer_stance():
    state = _state_with_segments("AI failed for this team after repeated errors.")
    state.claims = [_claim("claim-ai", "AI improves workflow across the corpus.")]
    captured_prompt = ""
    response = NegativeCaseResponse(
        negative_cases=[],
        overall_assessment="No retrieved candidate was sufficient.",
    )

    async def capture_prompt(prompt, *_args, **_kwargs):
        nonlocal captured_prompt
        captured_prompt = prompt
        return response

    with patch("qc_clean.core.llm.llm_handler.LLMHandler") as MockLLM:
        MockLLM.return_value.extract_structured = AsyncMock(side_effect=capture_prompt)
        asyncio.run(NegativeCaseStage().execute(state, PipelineContext()))

    assert "adversarial qualitative methods reviewer" in captured_prompt
    assert "skeptical and evidence-bound" in captured_prompt
    assert "do not fabricate evidence" in captured_prompt
    assert "do not overstate weak candidates" in captured_prompt


def _state_with_segments(content: str) -> ProjectState:
    doc = Document(id="d1", name="interview.txt", content=content)
    state = ProjectState(
        corpus=Corpus(documents=[doc]),
        codebook=Codebook(codes=[
            Code(
                id="AI_USE",
                name="AI Use",
                description="Use of AI in workflow",
            ),
        ]),
    )
    state.segments = segment_corpus(state.corpus.documents)
    return state


def _claim(claim_id: str, text: str) -> AnalyticClaim:
    return AnalyticClaim(
        id=claim_id,
        claim_kind=ClaimKind.SYNTHESIS_FINDING,
        source_stage="synthesis",
        claim_text=text,
        scope=ClaimScope(corpus_level=True, code_ids=["AI_USE"]),
        origin_object_type="synthesis",
        origin_object_id="finding:0",
    )


def test_cross_code_retrieval_skips_passages_coded_only_with_the_claims_own_codes():
    """Observed 2026-09-14: lexical retrieval over the NYC hearings returned 176
    passages that restated the claims being tested and found no negative cases,
    while supportive testimony sat under a different code. Cross-code retrieval
    looks for challenges among passages coded under other codes."""
    from qc_clean.schemas.domain import CodeApplication

    content = (
        "The toll is a money grab and the toll hurts drivers.\n\n"
        "I support the toll because the toll will fund the subway."
    )
    state = _state_with_segments(content)
    state.codebook.codes.append(Code(id="SUPPORT", name="Support", description="Support"))
    own, other = state.segments[0], state.segments[1]
    state.code_applications = [
        CodeApplication(code_id="AI_USE", doc_id="d1", quote_text=own.text,
                        start_char=own.start_char, end_char=own.end_char),
        CodeApplication(code_id="SUPPORT", doc_id="d1", quote_text=other.text,
                        start_char=other.start_char, end_char=other.end_char),
    ]
    target = _claim("claim-toll", "The toll is opposed as a money grab.")

    lexical = retrieve_disconfirmation_candidates(state, [target], candidates_per_claim=1)
    cross = retrieve_disconfirmation_candidates(
        state, [target], candidates_per_claim=5, retrieval_mode="lexical_bm25_cross_code"
    )

    assert lexical[0].segment_id == own.id
    assert [c.segment_id for c in cross] == [other.id]


def test_candidates_carry_same_speaker_context_for_line_level_segments():
    """Observed 2026-09-14: NYC hearing segments are single printed lines, so the
    reviewer saw fragments like '3 funds to improve our transit. Which' and could
    not judge them. Candidates keep the exact line as the anchor and add the
    surrounding lines of the same speaker turn as prompt context."""
    content = (
        "MS. ROE: I support the toll.\n\n"
        "It will fund the subway.\n\n"
        "Transit needs money.\n\n"
        "MR. POE: The toll is a money grab."
    )
    state = _state_with_segments(content)
    speakers = ["MS. ROE", "MS. ROE", "MS. ROE", "MR. POE"]
    for segment, speaker in zip(state.segments, speakers):
        segment.speaker = speaker
    target = AnalyticClaim(
        id="claim-subway", claim_kind=ClaimKind.SYNTHESIS_FINDING, source_stage="synthesis",
        claim_text="Speakers say the subway is well funded.", scope=ClaimScope(corpus_level=True),
        origin_object_type="synthesis", origin_object_id="finding:2",
    )

    candidates = retrieve_disconfirmation_candidates(state, [target], candidates_per_claim=1)

    candidate = candidates[0]
    assert candidate.quote_text == "It will fund the subway."
    assert candidate.context_speaker == "MS. ROE"
    assert "I support the toll." in candidate.context_text
    assert "Transit needs money." in candidate.context_text
    assert "money grab" not in candidate.context_text
    formatted = format_disconfirmation_candidates(candidates)
    assert "Transit needs money." in formatted


def test_cross_code_retrieval_without_code_scope_keeps_all_passages():
    """Negative control: a claim with no code ids is not restricted."""
    state = _state_with_segments("The toll hurts drivers.\n\nThe toll funds transit.")
    target = AnalyticClaim(
        id="claim-corpus", claim_kind=ClaimKind.SYNTHESIS_FINDING, source_stage="synthesis",
        claim_text="The toll affects drivers and transit.", scope=ClaimScope(corpus_level=True),
        origin_object_type="synthesis", origin_object_id="finding:1",
    )
    cross = retrieve_disconfirmation_candidates(
        state, [target], candidates_per_claim=5, retrieval_mode="lexical_bm25_cross_code"
    )
    assert len({c.segment_id for c in cross}) == 2
