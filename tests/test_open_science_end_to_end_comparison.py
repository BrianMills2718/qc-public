from __future__ import annotations

import hashlib

import pytest

from qc_clean.core.open_science_end_to_end_comparison import (
    build_dual_orientation_prompts,
    compare_exact_regions,
    lexical_baseline,
    validate_article_reference,
    validate_semantic_judge_response,
)
from qc_clean.schemas.domain import (
    Code,
    CodeApplication,
    Codebook,
    Corpus,
    Document,
    ProjectState,
)


def _sha(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _human_package() -> dict:
    content = "abcdefghijABCDEFGHIJ"
    return {
        "schema_version": 1,
        "package_type": "qualitative_coding.open_science_human_analysis",
        "dataset_name": "fixture",
        "split": "public_comparator",
        "project_id": "adapter-state",
        "project_state_sha256": "1" * 64,
        "corpus_sha256": "2" * 64,
        "normalization": "fixture",
        "adjudication": {
            "coder_count": 1,
            "coder": "study author",
            "protocol": "fixture",
            "human_human_agreement": "not_available",
            "associated_article_doi": "10.test/fixture",
        },
        "human_codes": [
            {"id": "human-a", "name": "A"},
            {"id": "human-b", "name": "B"},
        ],
        "applications": [
            {
                "id": "h1",
                "source_row_number": 2,
                "code_id": "human-a",
                "doc_id": "d1",
                "start_char": 0,
                "end_char": 5,
                "quote_text": content[0:5],
                "quote_sha256": _sha(content[0:5]),
                "imported_start_pos": 10,
                "imported_end_pos": 15,
            },
            {
                "id": "h2",
                "source_row_number": 3,
                "code_id": "human-b",
                "doc_id": "d1",
                "start_char": 0,
                "end_char": 5,
                "quote_text": content[0:5],
                "quote_sha256": _sha(content[0:5]),
                "imported_start_pos": 10,
                "imported_end_pos": 15,
            },
            {
                "id": "h3",
                "source_row_number": 4,
                "code_id": "human-a",
                "doc_id": "d1",
                "start_char": 10,
                "end_char": 15,
                "quote_text": content[10:15],
                "quote_sha256": _sha(content[10:15]),
                "imported_start_pos": 20,
                "imported_end_pos": 25,
            },
        ],
        "exclusions": [],
        "counts": {
            "document_count": 1,
            "input_annotation_count": 3,
            "human_category_count": 2,
            "accepted_application_count": 3,
            "exclusion_count": 0,
        },
        "caveats": ["fixture"],
    }


def _system_state(*, applications: list[CodeApplication]) -> ProjectState:
    return ProjectState(
        id="system-run",
        corpus=Corpus(
            documents=[Document(id="d1", name="one", content="abcdefghijABCDEFGHIJ")]
        ),
        codebook=Codebook(codes=[Code(id="system-code", name="System")]),
        code_applications=applications,
    )


def _app(identifier: str, start: int, end: int) -> CodeApplication:
    content = "abcdefghijABCDEFGHIJ"
    quote = content[start:end]
    return CodeApplication(
        id=identifier,
        code_id="system-code",
        doc_id="d1",
        start_char=start,
        end_char=end,
        quote_text=quote,
        quote_hash=_sha(quote),
    )


def test_exact_region_metrics_separate_application_and_union_character_views() -> None:
    result = compare_exact_regions(
        _system_state(applications=[_app("s1", 0, 5), _app("s2", 4, 12)]),
        _human_package(),
    )

    assert result["scope"] == "label_agnostic_anchored_region_overlap"
    assert result["application_counts"] == {
        "human_total": 3,
        "human_overlapping_any_system": 3,
        "human_exact_boundary_any_system": 2,
        "system_total": 2,
        "system_overlapping_any_human": 2,
        "system_exact_boundary_any_human": 1,
        "system_unanchored_or_invalid": 0,
    }
    assert result["character_union"] == {
        "human_chars": 10,
        "system_chars": 12,
        "intersection_chars": 7,
        "union_chars": 15,
        "recall": 0.7,
        "precision": pytest.approx(7 / 12),
        "iou": pytest.approx(7 / 15),
    }
    assert result["human_category_rows"] == [
        {
            "code_id": "human-a",
            "application_count": 2,
            "overlapping_application_count": 2,
            "exact_boundary_application_count": 1,
        },
        {
            "code_id": "human-b",
            "application_count": 1,
            "overlapping_application_count": 1,
            "exact_boundary_application_count": 1,
        },
    ]
    assert result["step_down"] == {
        "human_exact": ["h1", "h2"],
        "human_partial": ["h3"],
        "human_unmatched": [],
        "system_exact": ["s1"],
        "system_partial": ["s2"],
        "system_unmatched": [],
        "system_invalid": [],
    }
    assert result["claim_boundary"]["d3_label_validity"] is False
    assert result["claim_boundary"]["human_agreement"] is False


def test_exact_region_metrics_handle_disjoint_and_empty_system_predictions() -> None:
    disjoint = compare_exact_regions(
        _system_state(applications=[_app("s3", 15, 20)]), _human_package()
    )
    assert disjoint["character_union"]["intersection_chars"] == 0
    assert disjoint["character_union"]["recall"] == 0.0
    assert disjoint["character_union"]["precision"] == 0.0
    assert disjoint["character_union"]["iou"] == 0.0

    empty = compare_exact_regions(_system_state(applications=[]), _human_package())
    assert empty["character_union"]["system_chars"] == 0
    assert empty["character_union"]["precision"] is None
    assert empty["character_union"]["recall"] == 0.0
    assert empty["character_union"]["iou"] == 0.0


def test_exact_region_metrics_fail_closed_on_bad_system_anchor_or_namespace_leak() -> None:
    invalid = _app("bad", 0, 5)
    invalid.quote_text = "wrong"
    with pytest.raises(ValueError, match="round-trip"):
        compare_exact_regions(_system_state(applications=[invalid]), _human_package())

    state = _system_state(applications=[])
    state.codebook.codes.append(Code(id="human-a", name="leaked"))
    with pytest.raises(ValueError, match="namespace"):
        compare_exact_regions(state, _human_package())


def test_article_reference_requires_hash_page_anchor_and_unique_rows() -> None:
    quote = "A bounded explicit conclusion."
    package = {
        "schema_version": 1,
        "package_type": "qualitative_coding.article_finding_reference",
        "article_doi": "10.test/article",
        "article_sha256": "a" * 64,
        "constructed_before_system_run": True,
        "construction": "researcher_constructed_from_explicit_article_conclusions",
        "findings": [{
            "id": "finding-01",
            "summary": "Bounded finding",
            "page": 2,
            "section": "Conclusion",
            "anchor_quote": quote,
            "anchor_sha256": _sha(quote),
        }],
        "caveats": ["Researcher-constructed comparator; not gold."],
    }
    validated = validate_article_reference(
        package,
        article_sha256="a" * 64,
        page_texts=["first", "A bounded\nexplicit conclusion."],
    )
    assert validated == package

    with pytest.raises(ValueError, match="PDF SHA-256"):
        validate_article_reference(
            package, article_sha256="b" * 64, page_texts=["first", quote]
        )
    package["findings"][0]["page"] = 1
    with pytest.raises(ValueError, match="not found"):
        validate_article_reference(
            package, article_sha256="a" * 64, page_texts=["first", quote]
        )


def test_semantic_prompts_are_blinded_deterministic_and_dual_orientation() -> None:
    left = [{"id": "l1", "title": "Open data", "description": "Share data"}]
    right = [{"id": "r1", "title": "Data sharing", "description": "Open datasets"}]
    first = build_dual_orientation_prompts(
        left, right, comparison_kind="code_category", protocol_seed="frozen-v1"
    )
    second = build_dual_orientation_prompts(
        left, right, comparison_kind="code_category", protocol_seed="frozen-v1"
    )
    assert first == second
    assert set(first["execution_order"]) == {"left_as_a", "right_as_a"}
    assert len(first["records"]) == 2
    for record in first["records"]:
        assert "human" not in record["prompt"].casefold()
        assert "system" not in record["prompt"].casefold()


def test_semantic_response_and_lexical_baseline_fail_closed() -> None:
    valid = validate_semantic_judge_response(
        {"rows": [{"item_a_id": "a", "matches": [{
            "item_b_id": "b", "relation": "strong", "rationale": "Same concept"
        }]}]},
        item_a_ids=["a"],
        item_b_ids=["b"],
    )
    assert valid["rows"][0]["matches"][0]["item_b_id"] == "b"
    with pytest.raises(ValueError, match="unknown B"):
        validate_semantic_judge_response(
            {"rows": [{"item_a_id": "a", "matches": [{
                "item_b_id": "unknown", "relation": "partial", "rationale": "No"
            }]}]}, item_a_ids=["a"], item_b_ids=["b"]
        )

    rows = lexical_baseline(
        [{"id": "a", "title": "Open data", "description": "share datasets"}],
        [
            {"id": "b1", "title": "Training", "description": "statistics"},
            {"id": "b2", "title": "Data sharing", "description": "open datasets"},
        ],
    )
    assert rows[0]["best_match_id"] == "b2"
