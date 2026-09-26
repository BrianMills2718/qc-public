"""Tests for deterministic reviewer demo packet generation."""

from pathlib import Path

from qc_clean.core.persistence.project_store import ProjectStore
from scripts import build_reviewer_demo


def test_build_reviewer_demo_writes_packet(tmp_path):
    output_dir = tmp_path / "reviewer_demo"

    manifest = build_reviewer_demo.build_reviewer_demo(output_dir)

    expected = {
        "readme",
        "self_review",
        "project_state",
        "markdown_export",
        "json_export",
        "process_tracing_handoff",
        "scorecard",
        "benchmark_manifest",
        "claims_snapshot",
        "patterns_snapshot",
        "abductive_snapshot",
        "review_abductive_candidates_snapshot",
        "review_claims_snapshot",
        "review_codes_snapshot",
        "graph_codes_snapshot",
        "analysis_matrix_snapshot",
        "analysis_visibility_avery_evidence_snapshot",
        "analysis_visibility_theme_snapshot",
        "analysis_attention_snapshot",
        "analysis_cooccurrence_snapshot",
        "analysis_asserted_relationships_snapshot",
        "analysis_asserted_relationship_evidence_snapshot",
        "analysis_subjects_snapshot",
        "analysis_attribute_comparison_snapshot",
        "analysis_attribute_evidence_snapshot",
        "analysis_avery_source_sequence_snapshot",
        "analysis_sourced_writeup_snapshot",
        "evidence_collections_snapshot",
    }
    assert expected.issubset(manifest)
    for key in expected:
        assert Path(manifest[key]).exists(), key

    readme = Path(manifest["readme"]).read_text(encoding="utf-8")
    self_review = Path(manifest["self_review"]).read_text(encoding="utf-8")
    markdown = Path(manifest["markdown_export"]).read_text(encoding="utf-8")

    assert "QC_PROJECTS_DIR" in readme
    assert "project patterns" in readme
    assert "project abductive" in readme
    assert "export-process-tracing-handoff" in readme
    assert "review/abductive-candidates" in readme
    assert "**Write-up**" in readme
    assert "not methodological validity evidence" in self_review
    assert "not SOTA evidence" in self_review
    assert "Workflow Visibility" in markdown
    assert "## Observed Patterns" in markdown
    assert "## Abductive Candidate Explanations" in markdown
    assert "not causal proof" in markdown

    handoff = Path(manifest["process_tracing_handoff"]).read_text(encoding="utf-8")
    assert "qualitative_coding.process_tracing_handoff" in handoff
    assert "comparative_support" not in handoff

    workbench = manifest["workbench"]
    for key in {
        "seed_merge_review",
        "seed_review_project_state",
        "codebook_policy",
        "coding_layers",
        "calibration_readout",
        "hierarchy_readout",
        "walkthrough",
    }:
        assert Path(workbench[key]).exists(), key
    seed_review = Path(workbench["seed_merge_review"]).read_text(encoding="utf-8")
    coding_layers = Path(workbench["coding_layers"]).read_text(encoding="utf-8")
    calibration = Path(workbench["calibration_readout"]).read_text(encoding="utf-8")
    hierarchy = Path(workbench["hierarchy_readout"]).read_text(encoding="utf-8")
    walkthrough = Path(workbench["walkthrough"]).read_text(encoding="utf-8")
    assert '"status": "applied"' in seed_review
    assert "AUTOMATION_INSECURITY" in seed_review
    assert "rejected" in coding_layers
    assert '"blind_fidelity"' in calibration
    assert '"assisted_review"' in calibration
    assert '"stale_recode_required": true' in hierarchy
    assert "Seed-conflict review" in walkthrough

    matrix = Path(manifest["analysis_matrix_snapshot"]).read_text(encoding="utf-8")
    evidence = Path(manifest["analysis_visibility_avery_evidence_snapshot"]).read_text(encoding="utf-8")
    sequence = Path(
        manifest["analysis_avery_source_sequence_snapshot"]
    ).read_text(encoding="utf-8")
    assert '"stale_recode_required": false' in matrix
    assert '"A_VISIBILITY_AVERY"' in evidence
    theme = Path(manifest["analysis_visibility_theme_snapshot"]).read_text(encoding="utf-8")
    attention = Path(manifest["analysis_attention_snapshot"]).read_text(encoding="utf-8")
    assert '"code_id": "C_VISIBILITY"' in theme
    assert '"items"' in attention
    collections = Path(manifest["evidence_collections_snapshot"]).read_text(encoding="utf-8")
    assert "Visibility coordination evidence" in collections
    assert "Coordination memo" in collections
    subjects = Path(manifest["analysis_subjects_snapshot"]).read_text(encoding="utf-8")
    comparison = Path(
        manifest["analysis_attribute_comparison_snapshot"]
    ).read_text(encoding="utf-8")
    attribute_evidence = Path(
        manifest["analysis_attribute_evidence_snapshot"]
    ).read_text(encoding="utf-8")
    assert '"role-family"' in subjects
    assert '"time_semantics": "none"' in sequence
    assert sequence.index('"segment_id": "SEG_doc-avery_0"') < sequence.index(
        '"segment_id": "SEG_doc-avery_1"'
    ) < sequence.index('"segment_id": "SEG_doc-avery_2"')
    assert '"denominator_subject_count": 2' in comparison
    assert '"positive_subject_count": 2' in comparison
    assert '"positive_subject_count": 1' in comparison
    assert '"case-avery"' in attribute_evidence
    sourced_writeup = Path(
        manifest["analysis_sourced_writeup_snapshot"]
    ).read_text(encoding="utf-8")
    assert '"sourced_sections": 6' in sourced_writeup
    assert '"unresolved_propositions": 1' in sourced_writeup
    assert '"heading": "Cross-cutting pattern 1"' in sourced_writeup
    assert '"quote_text": "The triage board helps us see blocked intake work."' in sourced_writeup


def test_reviewer_demo_project_loads_from_env_store(tmp_path, monkeypatch):
    output_dir = tmp_path / "reviewer_demo"
    manifest = build_reviewer_demo.build_reviewer_demo(output_dir)
    monkeypatch.setenv("QC_PROJECTS_DIR", str(output_dir / "projects"))

    state = ProjectStore().load(manifest["project_id"])

    assert state.id == "reviewer-demo"
    assert state.corpus.num_documents == 4
    assert len(state.codebook.codes) == 8
    assert len(state.code_applications) == 17
    assert len(state.entities) == 6
    assert len(state.code_relationships) == 5
    assert len(state.claims) >= 6
    assert len(state.claim_relationships) >= 3
    assert len(state.observed_patterns) >= 3
    assert len(state.abductive_explanations) >= 2
    assert state.corpus_scope is not None
    assert state.analysis_subject_configuration is not None
    assert len(state.analysis_subject_configuration.cases) == 4
