import hashlib
import json
from types import SimpleNamespace

import pytest

from qc_clean.core.dual_layer_evidence import (
    EvidenceConsumerProfile,
    dual_layer_consumer_payload,
    dual_layer_evidence_from_project_state,
    dual_layer_evidence_payload,
    project_dual_layer_evidence,
)
from qc_clean.core.thematic_coverage import (
    BoundThematicEvidenceSpan,
    PrimaryCodingUnit,
)
from qc_clean.core.persistence.project_store import ProjectStore
from qc_clean.schemas.analysis_schemas import ThematicCoverageDecision
from qc_clean.schemas.domain import (
    Code,
    CodeApplication,
    Codebook,
    Corpus,
    Document,
    ProjectState,
    Segment,
)


def _fixture():
    text = "A contextual passage with core evidence."
    document = Document(id="d", name="source.txt", content=text)
    unit = PrimaryCodingUnit("u", "d", text, 0, len(text))
    decisions = [ThematicCoverageDecision(unit_id="u", code_ids=["C"])]
    cores = [
        BoundThematicEvidenceSpan(
            unit_id="u",
            code_id="C",
            doc_id="d",
            start_char=2,
            end_char=12,
            quote_text=text[2:12],
            quote_sha256=hashlib.sha256(text[2:12].encode()).hexdigest(),
        ),
        BoundThematicEvidenceSpan(
            unit_id="u",
            code_id="C",
            doc_id="d",
            start_char=25,
            end_char=38,
            quote_text=text[25:38],
            quote_sha256=hashlib.sha256(text[25:38].encode()).hexdigest(),
        ),
    ]
    return document, unit, decisions, cores


def test_dual_layer_projection_preserves_cores_and_context() -> None:
    document, unit, decisions, cores = _fixture()
    rows = project_dual_layer_evidence([document], [unit], decisions, cores)
    assert len(rows) == 1
    assert rows[0].exact_cores == tuple(cores)
    context = rows[0].context_passage
    assert (context.start_char, context.end_char) == (0, len(document.content))
    assert context.quote_text == document.content
    assert context.quote_sha256 == hashlib.sha256(document.content.encode()).hexdigest()
    payload = dual_layer_evidence_payload(rows)
    assert payload["schema_version"] == 1
    assert len(payload["targets"][0]["exact_cores"]) == 2


@pytest.mark.parametrize("mutation, match", [
    ("missing", "lacks an exact core"),
    ("wrong_hash", "does not verify"),
    ("cross_document", "violates context containment"),
    ("wrong_speaker", "violates context containment"),
    ("whole_context", "violates context containment"),
    ("duplicate", "violates context containment"),
])
def test_dual_layer_projection_fails_closed(mutation: str, match: str) -> None:
    document, unit, decisions, cores = _fixture()
    selected = list(cores)
    if mutation == "missing":
        selected = []
    elif mutation == "wrong_hash":
        selected[0] = BoundThematicEvidenceSpan(
            **{**selected[0].__dict__, "quote_sha256": "0" * 64}
        )
    elif mutation == "cross_document":
        selected[0] = BoundThematicEvidenceSpan(
            **{**selected[0].__dict__, "doc_id": "other"}
        )
    elif mutation == "wrong_speaker":
        selected[0] = BoundThematicEvidenceSpan(
            **{**selected[0].__dict__, "speaker": "Other"}
        )
    elif mutation == "whole_context":
        selected[0] = BoundThematicEvidenceSpan(
            **{
                **selected[0].__dict__,
                "start_char": 0,
                "end_char": len(document.content),
                "quote_text": document.content,
                "quote_sha256": hashlib.sha256(document.content.encode()).hexdigest(),
            }
        )
    else:
        selected.append(selected[0])
    with pytest.raises(ValueError, match=match):
        project_dual_layer_evidence([document], [unit], decisions, selected)


def test_dual_layer_projection_rejects_non_source_primary_unit() -> None:
    document, unit, decisions, cores = _fixture()
    bad_unit = PrimaryCodingUnit(
        unit.unit_id,
        unit.doc_id,
        "X" + unit.primary_text[1:],
        unit.start_char,
        unit.end_char,
    )
    with pytest.raises(ValueError, match="primary unit does not round-trip"):
        project_dual_layer_evidence([document], [bad_unit], decisions, cores)


@pytest.mark.parametrize(
    "profile, layer, expected_fields, absent_fields",
    [
        (
            EvidenceConsumerProfile.GROUNDING_CORE,
            "exact_core",
            {"exact_cores"},
            {"context_passage", "core_highlights"},
        ),
        (
            EvidenceConsumerProfile.COMPARISON_CORE,
            "exact_core",
            {"exact_cores"},
            {"context_passage", "core_highlights"},
        ),
        (
            EvidenceConsumerProfile.QUALITATIVE_REVIEW,
            "context_with_core_highlights",
            {"context_passage", "core_highlights"},
            {"exact_cores"},
        ),
        (
            EvidenceConsumerProfile.COMPARISON_CONTEXT,
            "context_passage",
            {"context_passage"},
            {"exact_cores", "core_highlights"},
        ),
    ],
)
def test_consumer_profiles_select_and_label_layers(
    profile,
    layer,
    expected_fields,
    absent_fields,
) -> None:
    document, unit, decisions, cores = _fixture()
    rows = project_dual_layer_evidence([document], [unit], decisions, cores)
    payload = dual_layer_consumer_payload(rows, profile)
    assert payload["consumer_profile"] == profile.value
    assert payload["selected_layer"] == layer
    assert expected_fields <= set(payload["targets"][0])
    assert not (absent_fields & set(payload["targets"][0]))


def test_consumer_profile_is_required_and_fail_closed() -> None:
    with pytest.raises(ValueError, match="Unknown dual-layer"):
        dual_layer_consumer_payload([], "automatic")  # type: ignore[arg-type]


def _narrow_state() -> ProjectState:
    text = "Context before exact core after."
    start = text.index("exact core")
    end = start + len("exact core")
    document = Document(id="d", name="source.txt", content=text)
    return ProjectState(
        id="narrow",
        name="Narrow",
        corpus=Corpus(documents=[document]),
        codebook=Codebook(codes=[Code(id="C", name="Code")]),
        segments=[
            Segment(
                id="u",
                doc_id="d",
                index=0,
                start_char=0,
                end_char=len(text),
                text=text,
                decision="coded",
            )
        ],
        code_applications=[
            CodeApplication(
                id="a",
                code_id="C",
                doc_id="d",
                quote_text=text[start:end],
                start_char=start,
                end_char=end,
                quote_hash=hashlib.sha256(text[start:end].encode()).hexdigest(),
            )
        ],
    )


def test_dual_layer_reconstructs_from_narrow_project_state() -> None:
    rows = dual_layer_evidence_from_project_state(_narrow_state())
    assert len(rows) == 1
    assert rows[0].exact_cores[0].quote_text == "exact core"
    assert rows[0].context_passage.quote_text == "Context before exact core after."


@pytest.mark.parametrize("field, value", [
    ("code_id", "UNKNOWN"),
    ("speaker", "Other"),
])
def test_dual_layer_state_adapter_rejects_silent_provenance_repair(
    field,
    value,
) -> None:
    state = _narrow_state()
    setattr(state.code_applications[0], field, value)
    with pytest.raises(ValueError, match="does not verify"):
        dual_layer_evidence_from_project_state(state)


def test_project_evidence_cli_requires_explicit_profile_and_writes_layer(
    tmp_path,
) -> None:
    from qc_clean.core.cli.commands.project import _export_project_evidence

    store = ProjectStore(projects_dir=tmp_path / "projects")
    store.save(_narrow_state())
    output = tmp_path / "evidence.json"
    result = _export_project_evidence(
        store,
        SimpleNamespace(
            project_id="narrow",
            profile="qualitative_review",
            output_file=str(output),
            no_overwrite=True,
        ),
    )
    assert result == 0
    payload = json.loads(output.read_text())
    assert payload["consumer_profile"] == "qualitative_review"
    assert payload["selected_layer"] == "context_with_core_highlights"
    assert "context_passage" in payload["targets"][0]
    assert "core_highlights" in payload["targets"][0]

    assert _export_project_evidence(
        store,
        SimpleNamespace(
            project_id="narrow",
            profile="grounding_core",
            output_file=str(output),
            no_overwrite=True,
        ),
    ) == 1
