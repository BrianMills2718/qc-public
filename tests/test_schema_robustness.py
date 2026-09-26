"""Regression tests for LLM-output schema robustness.

LLMs do not reliably populate every schema field even under JSON mode (see the
"Design Lessons" in CLAUDE.md). Every List/Dict field on an LLM-facing schema
must therefore carry a ``default_factory`` so an omitted field validates to an
empty collection instead of raising. These tests feed each schema the minimal
set of *required scalar* fields with all collection fields omitted, and assert
the collections default safely. A regression that drops a ``default_factory``
would otherwise pass the entire mocked unit suite and only surface in live E2E.
"""

import pytest
from pydantic import ValidationError

from qc_clean.schemas.analysis_schemas import (
    AnalysisSynthesis,
    CodeHierarchy,
    EntityMapping,
    SpeakerAnalysis,
    SynthesisStatementSupport,
    ThematicCode,
)
from qc_clean.schemas.gt_schemas import (
    AxialRelationship,
    CoreCategory,
    OpenCode,
    TheoreticalModel,
)
from qc_clean.schemas.domain import Synthesis, SynthesisRelationshipCoverageRecord
from qc_clean.core.pipeline.stages.negative_case import NegativeCaseResponse


def test_open_code_collections_default_when_omitted():
    code = OpenCode.model_validate(
        {"code_name": "trust", "description": "d", "frequency": 3, "confidence": 0.5}
    )
    assert code.properties == []
    assert code.dimensions == []
    assert code.supporting_quotes == []
    assert code.child_codes == []


def test_axial_relationship_collections_default_when_omitted():
    rel = AxialRelationship.model_validate(
        {
            "central_category": "a",
            "related_category": "b",
            "relationship_type": "causal",
            "strength": 0.7,
        }
    )
    assert rel.conditions == []
    assert rel.consequences == []
    assert rel.supporting_evidence == []


def test_core_category_collections_default_when_omitted():
    cat = CoreCategory.model_validate(
        {
            "category_name": "n",
            "definition": "d",
            "central_phenomenon": "p",
            "explanatory_power": "e",
            "integration_rationale": "r",
        }
    )
    assert cat.related_categories == []
    assert cat.theoretical_properties == []


def test_theoretical_model_collections_default_and_core_category_property():
    model = TheoreticalModel.model_validate(
        {"model_name": "m", "theoretical_framework": "f"}
    )
    assert model.core_categories == []
    assert model.propositions == []
    # Backward-compat accessor must not raise on the empty list.
    assert model.core_category == ""


def test_thematic_code_example_quotes_default_when_omitted():
    code = ThematicCode.model_validate(
        {
            "id": "TRUST",
            "name": "Trust",
            "description": "d",
            "semantic_definition": "s",
            "level": 0,
            "mention_count": 2,
            "discovery_confidence": 0.5,
        }
    )
    assert code.example_quotes == []


def test_code_hierarchy_codes_default_when_omitted():
    hierarchy = CodeHierarchy.model_validate(
        {"total_codes": 0, "analysis_confidence": 0.5}
    )
    assert hierarchy.codes == []


def test_speaker_analysis_collections_default_when_omitted():
    analysis = SpeakerAnalysis.model_validate({})
    assert analysis.participants == []
    assert analysis.consensus_themes == []
    assert analysis.divergent_viewpoints == []
    assert analysis.perspective_mapping == []


def test_entity_mapping_collections_default_when_omitted():
    mapping = EntityMapping.model_validate({})
    assert mapping.entities == []
    assert mapping.relationships == []
    assert mapping.cause_effect_chains == []


def test_analysis_synthesis_collections_default_when_omitted():
    synthesis = AnalysisSynthesis.model_validate({"executive_summary": "summary"})
    assert synthesis.key_findings == []
    assert synthesis.key_finding_support == []
    assert synthesis.cross_cutting_pattern_support == []
    assert synthesis.actionable_recommendations == []
    assert synthesis.confidence_assessment == []


def test_analysis_synthesis_rejects_removed_relationship_coverage():
    with pytest.raises(ValidationError):
        AnalysisSynthesis.model_validate(
            {
                "executive_summary": "summary",
                "relationship_coverage": [],
            }
        )


def test_synthesis_statement_application_support_defaults_when_omitted():
    support = SynthesisStatementSupport.model_validate({"statement_index": 0})
    assert support.supporting_code_ids == []
    assert support.supporting_application_ids == []


def test_synthesis_statement_support_rejects_negative_index():
    with pytest.raises(ValidationError):
        SynthesisStatementSupport.model_validate({"statement_index": -1})


@pytest.mark.parametrize(
    "extra_field",
    [
        {"statement": "duplicated prose"},
        {"supporting_code_ids": ["MODEL_SUPPLIED"]},
    ],
)
def test_synthesis_statement_support_rejects_redundant_model_fields(extra_field):
    with pytest.raises(ValidationError):
        SynthesisStatementSupport.model_validate(
            {"statement_index": 0, **extra_field}
        )


@pytest.mark.parametrize(
    "value",
    [
        {"disposition": "represented"},
        {
            "disposition": "represented",
            "statement_kind": "key_finding",
            "statement_index": 0,
            "omission_reason": "insufficient_exact_relationship_evidence",
        },
        {"disposition": "omitted"},
        {
            "disposition": "omitted",
            "statement_kind": "key_finding",
            "statement_index": 0,
            "omission_reason": "insufficient_exact_relationship_evidence",
        },
    ],
)
def test_persisted_synthesis_relationship_coverage_shapes_fail_closed(value):
    with pytest.raises(ValueError):
        SynthesisRelationshipCoverageRecord.model_validate(value)


def test_synthesis_migrates_legacy_text_relationship_coverage():
    synthesis = Synthesis.model_validate(
        {
            "key_findings": ["finding"],
            "relationship_coverage": {
                "represented": {
                    "disposition": "represented",
                    "statement": "finding",
                    "omission_reason": "",
                },
                "omitted": {
                    "disposition": "omitted",
                    "statement": "",
                    "omission_reason": "Legacy free-text reason",
                },
            },
        }
    )

    represented = synthesis.relationship_coverage["represented"]
    assert represented.statement_kind == "key_finding"
    assert represented.statement_index == 0
    assert represented.omission_reason == "none"
    omitted = synthesis.relationship_coverage["omitted"]
    assert omitted.contract_version == 1
    assert omitted.statement_kind == "none"
    assert omitted.statement_index == -1
    assert omitted.omission_reason == "legacy_unclassified"
    assert omitted.legacy_omission_reason == "Legacy free-text reason"
    assert (
        omitted.model_dump()["legacy_omission_reason"]
        == "Legacy free-text reason"
    )
    assert "relationship_coverage" not in synthesis.model_dump()


def test_typed_relationship_coverage_serialization_has_no_free_text_field():
    record = SynthesisRelationshipCoverageRecord(
        disposition="omitted",
        omission_reason="insufficient_exact_relationship_evidence",
    )

    assert "legacy_omission_reason" not in record.model_dump()


def test_negative_case_response_collections_default_when_omitted():
    response = NegativeCaseResponse.model_validate({"overall_assessment": "none found"})
    assert response.negative_cases == []


@pytest.mark.parametrize(
    "model_cls, kwargs, list_fields",
    [
        (OpenCode, {"code_name": "c", "description": "d", "frequency": 1, "confidence": 0.5},
         ["properties", "dimensions", "supporting_quotes", "child_codes"]),
        (TheoreticalModel, {"model_name": "m", "theoretical_framework": "f"},
         ["core_categories", "propositions", "conceptual_relationships"]),
    ],
)
def test_omitted_list_fields_are_independent_instances(model_cls, kwargs, list_fields):
    """default_factory (not a shared mutable default) must give each instance its own list."""
    a = model_cls.model_validate(dict(kwargs))
    b = model_cls.model_validate(dict(kwargs))
    for field in list_fields:
        getattr(a, field).append("x")
        assert getattr(b, field) == [], f"{model_cls.__name__}.{field} shares a mutable default"


# --- value-range clamping (LLM out-of-range must not crash the stage) ---------

def test_confidence_out_of_range_clamps_not_crashes():
    """Providers don't decode-enforce minimum/maximum; an out-of-range LLM value
    must clamp into [0,1], never raise (which would kill the stage)."""
    from qc_clean.schemas.analysis_schemas import (
        EntityRelationship, ThemeConfidence, ThematicCode,
    )
    from qc_clean.schemas.gt_schemas import AxialRelationship, OpenCode

    tc = ThematicCode.model_validate(
        {"id": "X", "name": "n", "description": "d", "semantic_definition": "s",
         "level": 0, "mention_count": 1, "discovery_confidence": 1.7})
    assert tc.discovery_confidence == 1.0

    er = EntityRelationship.model_validate(
        {"entity_1": "a", "entity_2": "b", "relationship_type": "x", "strength": -0.5})
    assert er.strength == 0.0

    th = ThemeConfidence.model_validate({"theme": "t", "level": "high", "score": 2.0})
    assert th.score == 1.0

    oc = OpenCode.model_validate(
        {"code_name": "c", "description": "d", "frequency": 1, "confidence": 5.0})
    assert oc.confidence == 1.0

    ax = AxialRelationship.model_validate(
        {"central_category": "a", "related_category": "b",
         "relationship_type": "causal", "strength": 9.9})
    assert ax.strength == 1.0
