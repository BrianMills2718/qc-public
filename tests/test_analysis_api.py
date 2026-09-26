"""HTTP contracts for the Packet 1 analysis workspace."""

import hashlib

from fastapi import FastAPI
from fastapi.testclient import TestClient

from qc_clean.core.persistence.project_store import ProjectStore
from qc_clean.plugins.api.api_server import QCAPIServer
from qc_clean.schemas.domain import (
    Code,
    CodeApplication,
    CodeRelationship,
    Codebook,
    Corpus,
    Document,
    ProjectState,
    Segment,
)


def _client(monkeypatch, tmp_path) -> TestClient:
    document = Document(id="d1", name="Avery.txt", content="Evidence is visible.")
    quote = document.content
    ProjectStore(projects_dir=tmp_path).save(ProjectState(
        id="analysis-api", name="API fixture", corpus=Corpus(documents=[document]),
        codebook=Codebook(codes=[Code(id="VISIBLE", name="Visible")]),
        code_applications=[CodeApplication(
            id="A1", code_id="VISIBLE", doc_id="d1", quote_text=quote,
            start_char=0, end_char=len(quote),
            quote_hash=hashlib.sha256(quote.encode("utf-8")).hexdigest(),
        )],
        segments=[Segment(
            id="segment-1",
            doc_id="d1",
            start_char=0,
            end_char=len(quote),
            text=quote,
            decision="coded",
        )],
    ))
    monkeypatch.setattr("qc_clean.core.persistence.project_store.DEFAULT_PROJECTS_DIR", tmp_path)
    server = QCAPIServer(config={"background_processing_enabled": False})
    server._app = FastAPI()
    server._register_default_endpoints()
    return TestClient(server._app)


def test_matrix_and_evidence_are_bounded_source_safe_reads(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)

    matrix = client.get("/projects/analysis-api/analysis/matrix")
    assert matrix.status_code == 200
    assert matrix.json()["basis"]["layer"] == "model"
    assert matrix.json()["rows"][0]["cells"][0] == {
        "code_id": "VISIBLE", "document_id": "d1", "count": 1,
        "verified_count": 1, "unanchored_count": 0,
    }
    page = client.get("/projects/analysis-api/analysis/evidence?code_id=VISIBLE&document_id=d1")
    assert page.status_code == 200
    assert page.json()["evidence"][0]["quote_text"] == "Evidence is visible."
    assert page.json()["evidence"][0]["integrity"] == "verified"


def test_analysis_http_errors_are_explicit(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)

    assert client.get("/projects/missing/analysis/matrix").status_code == 404
    assert client.get("/projects/analysis-api/analysis/evidence?code_id=missing").status_code == 404
    assert client.get("/projects/analysis-api/analysis/evidence?code_id=VISIBLE&limit=101").status_code == 422
    assert client.get("/projects/analysis-api/analysis/evidence?code_id=VISIBLE&offset=2").status_code == 422
    assert client.get("/projects/analysis-api/analysis/matrix?layer=other").status_code == 422


def test_source_sequence_api_returns_exact_ordered_evidence_without_write(
    monkeypatch,
    tmp_path,
):
    client = _client(monkeypatch, tmp_path)
    project_path = tmp_path / "analysis-api.json"
    before = project_path.read_bytes()

    response = client.get(
        "/projects/analysis-api/analysis/sequence"
        "?document_id=d1&layer=model&code_id=VISIBLE"
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["basis"]["ordering"] == "source_character_offset"
    assert payload["basis"]["time_semantics"] == "none"
    assert payload["matched_event_count"] == 1
    assert payload["events"][0]["segment_id"] == "segment-1"
    assert payload["events"][0]["text"] == "Evidence is visible."
    assert payload["events"][0]["applications"][0]["record_id"] == "A1"
    assert project_path.read_bytes() == before


def test_source_sequence_api_has_distinct_identity_query_and_integrity_errors(
    monkeypatch,
    tmp_path,
):
    client = _client(monkeypatch, tmp_path)

    assert client.get(
        "/projects/missing/analysis/sequence?document_id=d1"
    ).status_code == 404
    assert client.get(
        "/projects/analysis-api/analysis/sequence?document_id=missing"
    ).status_code == 404
    assert client.get(
        "/projects/analysis-api/analysis/sequence"
        "?document_id=d1&code_id=missing"
    ).status_code == 404
    assert client.get(
        "/projects/analysis-api/analysis/sequence?document_id=d1&layer=other"
    ).status_code == 422
    assert client.get(
        "/projects/analysis-api/analysis/sequence?document_id=d1&offset=2"
    ).status_code == 422

    store = ProjectStore(projects_dir=tmp_path)
    state = store.load("analysis-api")
    state.segments[0].text = "corrupt"
    store.save(state)
    assert client.get(
        "/projects/analysis-api/analysis/sequence?document_id=d1"
    ).status_code == 409


def _analysis_subject_payload(
    *,
    expected_config_sha256=None,
    case_label: str = "Avery",
):
    return {
        "expected_config_sha256": expected_config_sha256,
        "configuration": {
            "schema_version": 1,
            "cases": [{
                "id": "case-1",
                "label": case_label,
                "kind": "participant",
                "provenance": {
                    "source_kind": "fixture",
                    "source_label": "API contract fixture",
                    "created_at": "2026-07-25T00:00:00",
                },
            }],
            "memberships": [{
                "id": "membership-1",
                "case_id": "case-1",
                "document_id": "d1",
                "scope": {"kind": "whole_document"},
                "provenance": {
                    "source_kind": "fixture",
                    "source_label": "API contract fixture",
                    "created_at": "2026-07-25T00:00:00",
                },
            }],
            "attribute_definitions": [{
                "id": "role-family",
                "name": "Role family",
                "subject_kind": "case",
                "case_kind": "participant",
                "sensitivity": "ordinary",
                "comparison_allowed": True,
                "source_description": "Explicit fixture declaration",
                "provenance": {
                    "source_kind": "fixture",
                    "source_label": "API contract fixture",
                    "created_at": "2026-07-25T00:00:00",
                },
                "value_type": "categorical",
                "options": [
                    {"id": "lead", "label": "Lead"},
                    {"id": "support", "label": "Support"},
                ],
            }],
            "attribute_assignments": [{
                "attribute_id": "role-family",
                "subject_kind": "case",
                "subject_id": "case-1",
                "provenance": {
                    "source_kind": "fixture",
                    "source_label": "API contract fixture",
                    "created_at": "2026-07-25T00:00:00",
                },
                "state": "value",
                "value": "lead",
            }],
        },
    }


def _attribute_comparison_payload(**overrides):
    return {
        "subject_kind": "case",
        "attribute_definition_id": "role-family",
        "code_id": "VISIBLE",
        "layer": "model",
        "measure": "subject_prevalence",
        "missing_policy": "include_as_groups",
        **overrides,
    }


def test_analysis_subject_api_persists_and_reloads_configuration(
    monkeypatch,
    tmp_path,
):
    client = _client(monkeypatch, tmp_path)
    initial = client.get("/projects/analysis-api/analysis-subjects")
    assert initial.status_code == 200
    assert initial.json() == {
        "project_id": "analysis-api",
        "configuration": None,
        "config_sha256": None,
    }

    created = client.put(
        "/projects/analysis-api/analysis-subjects",
        json=_analysis_subject_payload(),
    )

    assert created.status_code == 200
    assert created.json()["configuration"]["revision"] == 1
    reloaded = ProjectStore(projects_dir=tmp_path).load("analysis-api")
    assert reloaded.analysis_subject_configuration is not None
    assert reloaded.analysis_subject_configuration.cases[0].label == "Avery"
    assert client.get(
        "/projects/analysis-api/analysis-subjects"
    ).json() == created.json()


def test_attribute_comparison_api_returns_exact_groups_and_evidence_without_write(
    monkeypatch,
    tmp_path,
):
    client = _client(monkeypatch, tmp_path)
    created = client.put(
        "/projects/analysis-api/analysis-subjects",
        json=_analysis_subject_payload(),
    )
    assert created.status_code == 200
    project_path = tmp_path / "analysis-api.json"
    before = project_path.read_bytes()

    comparison = client.post(
        "/projects/analysis-api/analysis/attribute-comparisons",
        json=_attribute_comparison_payload(),
    )

    assert comparison.status_code == 200
    assert comparison.json()["totals"]["positive_subject_count"] == 1
    assert comparison.json()["groups"][0]["key"] == {
        "kind": "categorical_option",
        "option_id": "lead",
    }
    assert comparison.json()["groups"][0]["prevalence"] == 1.0
    evidence = client.post(
        "/projects/analysis-api/analysis/attribute-comparisons/evidence",
        json={
            **_attribute_comparison_payload(),
            "group_key": {
                "kind": "categorical_option",
                "option_id": "lead",
            },
            "limit": 50,
            "offset": 0,
        },
    )
    assert evidence.status_code == 200
    assert evidence.json()["page_kind"] == "subject_group"
    assert evidence.json()["subjects"][0]["applications"][0]["record_id"] == "A1"
    assert project_path.read_bytes() == before


def test_attribute_analysis_api_statuses_and_failures_do_not_write(
    monkeypatch,
    tmp_path,
):
    client = _client(monkeypatch, tmp_path)
    created = client.put(
        "/projects/analysis-api/analysis-subjects",
        json=_analysis_subject_payload(),
    )
    digest = created.json()["config_sha256"]
    project_path = tmp_path / "analysis-api.json"
    before = project_path.read_bytes()

    stale = client.put(
        "/projects/analysis-api/analysis-subjects",
        json=_analysis_subject_payload(
            expected_config_sha256="0" * 64,
            case_label="Changed",
        ),
    )
    assert stale.status_code == 409
    assert project_path.read_bytes() == before
    assert ProjectStore(
        projects_dir=tmp_path
    ).load("analysis-api").analysis_subject_configuration.cases[0].label == "Avery"

    human = client.post(
        "/projects/analysis-api/analysis/attribute-comparisons",
        json=_attribute_comparison_payload(layer="human"),
    )
    assert human.status_code == 409
    assert human.json()["detail"].startswith("human_coverage_unavailable")
    assert client.post(
        "/projects/analysis-api/analysis/attribute-comparisons",
        json=_attribute_comparison_payload(layer="other"),
    ).status_code == 422
    assert client.post(
        "/projects/analysis-api/analysis/attribute-comparisons",
        json=_attribute_comparison_payload(code_id="missing"),
    ).status_code == 404
    assert client.post(
        "/projects/analysis-api/analysis/attribute-comparisons/evidence",
        json={
            **_attribute_comparison_payload(),
            "group_key": {
                "kind": "categorical_option",
                "option_id": "lead",
            },
            "offset": 2,
        },
    ).status_code == 422
    assert client.get(
        "/projects/missing/analysis-subjects"
    ).status_code == 404
    assert client.put(
        "/projects/analysis-api/analysis-subjects",
        json={
            **_analysis_subject_payload(expected_config_sha256=digest),
            "unexpected": True,
        },
    ).status_code == 422
    assert project_path.read_bytes() == before


def test_missing_graph_project_is_a_human_readable_error(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)

    response = client.get("/graph/missing")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("text/html")
    assert "Analysis workspace unavailable" in response.text
    assert "Project not found: missing" in response.text


def test_theme_and_attention_reads_are_typed(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)

    theme = client.get("/projects/analysis-api/analysis/themes/VISIBLE")
    assert theme.status_code == 200
    assert theme.json()["code"]["code_id"] == "VISIBLE"
    attention = client.get("/projects/analysis-api/analysis/attention")
    assert attention.status_code == 200
    assert attention.json()["counts_by_severity"]


def test_evidence_collection_api_persists_verified_member_and_memo(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)

    created = client.post("/projects/analysis-api/evidence-collections", json={"name": "Visibility"})
    assert created.status_code == 201
    collection_id = created.json()["id"]
    member = client.post(
        f"/projects/analysis-api/evidence-collections/{collection_id}/members",
        json={"record_id": "A1"},
    )
    assert member.status_code == 201
    memo = client.post(
        f"/projects/analysis-api/evidence-collections/{collection_id}/memos",
        json={"title": "Note", "content": "Inspect this evidence."},
    )
    assert memo.status_code == 201
    archived = client.post(f"/projects/analysis-api/evidence-collections/{collection_id}/archive")
    assert archived.status_code == 200
    assert client.get("/projects/analysis-api/evidence-collections").json()["items"] == []
    retained = client.get("/projects/analysis-api/evidence-collections?include_archived=true")
    assert retained.json()["items"][0]["memos"][0]["title"] == "Note"


def test_evidence_collection_api_rejects_unknown_record(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    collection_id = client.post("/projects/analysis-api/evidence-collections", json={"name": "Visibility"}).json()["id"]

    response = client.post(
        f"/projects/analysis-api/evidence-collections/{collection_id}/members",
        json={"record_id": "missing"},
    )

    assert response.status_code == 404


def test_cooccurrence_evidence_api_returns_404_when_no_derived_pair(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)

    response = client.get(
        "/projects/analysis-api/analysis/cooccurrence/evidence?left_code_id=VISIBLE&right_code_id=OTHER"
    )

    assert response.status_code == 404


def test_relationship_explorer_apis_return_verified_source_records(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    store = ProjectStore(projects_dir=tmp_path)
    state = store.load("analysis-api")
    quote = "visible"
    start = state.corpus.documents[0].content.index(quote)
    state.codebook.codes.append(Code(id="OTHER", name="Other"))
    state.code_applications.append(CodeApplication(
        id="A2",
        code_id="OTHER",
        doc_id="d1",
        quote_text=quote,
        start_char=start,
        end_char=start + len(quote),
        quote_hash=hashlib.sha256(quote.encode()).hexdigest(),
    ))
    state.code_relationships.append(CodeRelationship(
        id="R1",
        source_code_id="VISIBLE",
        target_code_id="OTHER",
        relationship_type="qualifies",
        evidence_application_ids=["A1", "A2"],
    ))
    state.stale_recode_required = True
    store.save(state)

    derived = client.get("/projects/analysis-api/analysis/cooccurrence")
    asserted = client.get("/projects/analysis-api/analysis/code-relationships")
    asserted_evidence = client.get(
        "/projects/analysis-api/analysis/code-relationships/R1/evidence"
    )

    assert derived.status_code == 200
    assert derived.json()["edges"][0]["edge_kind"] == "derived_cooccurrence"
    assert derived.json()["stale_recode_required"] is True
    assert derived.json()["warnings"]
    assert asserted.status_code == 200
    assert asserted.json()["relationships"][0]["evidence_integrity"] == "verified"
    assert asserted.json()["stale_recode_required"] is True
    assert asserted.json()["warnings"]
    assert asserted_evidence.status_code == 200
    assert asserted_evidence.json()["stale_recode_required"] is True
    records = asserted_evidence.json()["evidence"]
    assert [record["record_id"] for record in records] == ["A1", "A2"]
    assert all(record["integrity"] == "verified" for record in records)


def test_saved_query_api_persists_runs_pages_and_deletes(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    payload = {
        "name": "Visible evidence",
        "layer": "model",
        "ast": {
            "operator": "and",
            "include_code_ids": ["VISIBLE"],
            "exclude_code_ids": [],
            "proximity": None,
        },
    }

    created = client.post(
        "/projects/analysis-api/analysis/saved-queries",
        json=payload,
    )
    assert created.status_code == 201
    query_id = created.json()["id"]
    listed = client.get("/projects/analysis-api/analysis/saved-queries")
    assert [item["id"] for item in listed.json()["items"]] == [query_id]

    result = client.post(
        f"/projects/analysis-api/analysis/saved-queries/{query_id}/run"
    )
    assert result.status_code == 200
    assert result.json()["total"] == 1
    assert result.json()["matches"][0]["segments"][0]["segment_id"] == "segment-1"
    assert result.json()["matches"][0]["evidence"][0]["record_id"] == "A1"

    beyond = client.post(
        f"/projects/analysis-api/analysis/saved-queries/{query_id}/run?offset=2"
    )
    assert beyond.status_code == 422
    deleted = client.delete(
        f"/projects/analysis-api/analysis/saved-queries/{query_id}"
    )
    assert deleted.status_code == 200
    assert deleted.json()["deleted_query_id"] == query_id
    assert client.get(
        "/projects/analysis-api/analysis/saved-queries"
    ).json()["items"] == []


def test_saved_query_api_rejects_invalid_unknown_and_stale_without_write(
    monkeypatch,
    tmp_path,
):
    client = _client(monkeypatch, tmp_path)
    invalid = client.post(
        "/projects/analysis-api/analysis/saved-queries",
        json={
            "name": "Unknown",
            "ast": {
                "operator": "and",
                "include_code_ids": ["MISSING"],
                "unexpected": True,
            },
        },
    )
    assert invalid.status_code == 422
    assert client.get(
        "/projects/analysis-api/analysis/saved-queries"
    ).json()["items"] == []

    created = client.post(
        "/projects/analysis-api/analysis/saved-queries",
        json={
            "name": "Visible",
            "ast": {
                "operator": "and",
                "include_code_ids": ["VISIBLE"],
            },
        },
    )
    query_id = created.json()["id"]
    store = ProjectStore(projects_dir=tmp_path)
    state = store.load("analysis-api")
    state.stale_recode_required = True
    store.save(state)

    stale = client.post(
        f"/projects/analysis-api/analysis/saved-queries/{query_id}/run"
    )
    assert stale.status_code == 409
    assert len(
        client.get(
            "/projects/analysis-api/analysis/saved-queries"
        ).json()["items"]
    ) == 1
