"""
Tests for graph visualization feature.

Covers:
- Graph data endpoint response shapes
- Graph UI HTML rendering
- Edge/node construction from ProjectState
"""

import shutil
import subprocess

import pytest

from qc_clean.plugins.api.graph_ui import render_graph_error_page, render_graph_page
from qc_clean.schemas.domain import (
    Code,
    Codebook,
    CodeRelationship,
    Corpus,
    Document,
    DomainEntityRelationship,
    Entity,
    Methodology,
    ProjectConfig,
    ProjectState,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_state_with_graph_data() -> ProjectState:
    """Create a state with codes, relationships, and entities."""
    state = ProjectState(
        name="graph_test",
        config=ProjectConfig(methodology=Methodology.DEFAULT),
        corpus=Corpus(documents=[
            Document(id="d1", name="doc1.txt", content="Test content"),
        ]),
        codebook=Codebook(codes=[
            Code(id="THEME_A", name="Theme A", description="First theme",
                 level=0, mention_count=5, confidence=0.9,
                 example_quotes=["quote 1", "quote 2"]),
            Code(id="SUB_A1", name="Sub A1", description="Sub-theme of A",
                 level=1, parent_id="THEME_A", mention_count=3, confidence=0.7),
            Code(id="THEME_B", name="Theme B", description="Second theme",
                 level=0, mention_count=4, confidence=0.8),
        ]),
        code_relationships=[
            CodeRelationship(
                source_code_id="THEME_A",
                target_code_id="THEME_B",
                relationship_type="influences",
                strength=0.7,
                evidence=["evidence 1"],
            ),
        ],
        entities=[
            Entity(id="e1", name="AI", entity_type="technology",
                   description="Artificial Intelligence"),
            Entity(id="e2", name="Workflow", entity_type="concept",
                   description="Work processes"),
        ],
        entity_relationships=[
            DomainEntityRelationship(
                entity_1_id="e1",
                entity_2_id="e2",
                relationship_type="transforms",
                strength=0.8,
            ),
        ],
    )
    return state


def _build_code_graph_response(state: ProjectState) -> dict:
    """Simulate the code graph endpoint response."""
    nodes = []
    for code in state.codebook.codes:
        nodes.append({
            "id": code.id,
            "name": code.name,
            "description": code.description,
            "level": code.level,
            "mention_count": code.mention_count,
            "confidence": code.confidence,
            "example_quotes": code.example_quotes[:3],
            "parent_id": code.parent_id,
        })

    code_ids = {c.id for c in state.codebook.codes}
    hierarchy_edges = []
    for code in state.codebook.codes:
        if code.parent_id and code.parent_id in code_ids:
            hierarchy_edges.append({
                "source": code.parent_id,
                "target": code.id,
            })

    relationship_edges = []
    for rel in state.code_relationships:
        relationship_edges.append({
            "source": rel.source_code_id,
            "target": rel.target_code_id,
            "type": rel.relationship_type,
            "strength": rel.strength,
        })

    response = {
        "project_name": state.name,
        "nodes": nodes,
        "hierarchy_edges": hierarchy_edges,
        "relationship_edges": relationship_edges,
    }
    if state.data_warnings:
        response["data_warnings"] = list(state.data_warnings)
    return response


def _build_entity_graph_response(state: ProjectState) -> dict:
    """Simulate the entity graph endpoint response."""
    nodes = []
    for ent in state.entities:
        nodes.append({
            "id": ent.id,
            "name": ent.name,
            "type": ent.entity_type,
            "description": ent.description,
        })

    edges = []
    for rel in state.entity_relationships:
        edges.append({
            "source": rel.entity_1_id,
            "target": rel.entity_2_id,
            "type": rel.relationship_type,
            "strength": rel.strength,
        })

    response = {
        "project_name": state.name,
        "nodes": nodes,
        "edges": edges,
    }
    if state.data_warnings:
        response["data_warnings"] = list(state.data_warnings)
    return response


# ---------------------------------------------------------------------------
# Graph UI HTML tests
# ---------------------------------------------------------------------------

class TestGraphUI:

    def test_render_graph_page(self):
        html = render_graph_page("test-project-123")
        assert "test-project-123" in html
        assert "cytoscape" in html.lower()
        assert "Code Hierarchy" in html
        assert "Code Relationships" in html
        assert "Entity Map" in html
        assert "Analysis Workspace" in html
        assert "Evidence Matrix" in html
        assert "Saved Queries" in html
        assert "Cases &amp; Attributes" in html
        assert "Source Sequence" in html
        assert "Write-up" in html
        assert "/analysis/saved-queries" in html
        assert "/analysis-subjects" in html
        assert "/analysis/attribute-comparisons" in html
        assert "/analysis/sequence" in html
        assert "/analysis/sourced-writeup" in html
        assert "savedQueryForm" in html
        assert "attributeComparisonForm" in html
        assert "sourceSequenceForm" in html
        assert "downloadSourcedWriteup" in html
        assert 'new URLSearchParams(window.location.search).get("view")' in html
        assert "allowedViews.has(requestedView)" in html
        assert "time semantics" in html.lower()
        assert "data-run-saved-query" in html
        assert "data-delete-saved-query" in html
        assert "/analysis/matrix" in html
        assert "/analysis/evidence" in html
        assert "matrixSummary" in html
        assert "data-evidence-page" in html
        assert "data-theme-profile-code-id" in html
        assert "data-attention-page" in html
        assert "Co-occurrence" in html
        assert "Demo walkthrough" in html
        assert "Run &amp; compare Open Science sample" in html
        assert 'href="/demo/open-science"' in html
        assert "/analysis/cooccurrence" in html
        assert "/analysis/code-relationships" in html
        assert "Open asserted evidence" in html
        assert "evidenceDrawer.innerHTML = \"\"" in html
        assert "data-save-evidence-record-id" in html
        assert "saveEvidenceToCollection" in html
        assert 'onclick="selectMatrixCell' not in html
        assert 'onclick="showThemeProfile' not in html
        assert 'role="tablist"' in html
        assert 'aria-selected="true"' in html
        assert "renderGraphError" in html
        assert "Entity fixture intentionally unavailable" not in html
        assert 'src="/demo/assets/cytoscape-3.30.4.min.js"' in html
        assert "https://unpkg.com" not in html

    def test_graph_page_has_download_button(self):
        html = render_graph_page("proj1")
        assert "Download PNG" in html

    def test_verification_hashes_are_tucked_behind_a_disclosure_not_inline(self):
        html = render_graph_page("proj1")

        assert "function verifyDetailsHtml(hash)" in html
        assert 'class="verify-details"' in html
        assert "Verification hash" in html
        # None of the three quote-rendering call sites print a raw
        # "hash: <value>" fragment directly into a reading surface anymore.
        assert '"; hash: "' not in html
        assert "'; hash: '" not in html

    def test_workspace_project_navigation_is_corpus_neutral(self):
        html = render_graph_page("research-project")

        assert '<a href="/workspace">All projects</a>' in html
        assert 'href="/review/research-project"' in html
        assert 'href="/projects/research-project"' in html
        assert "Review &amp; approve" in html
        assert "Raw project data (JSON)" in html
        assert 'PROJECT_ID === "reviewer-demo"' in html
        assert "Analysis walkthrough" in html
        assert "Your analysis is ready" in html
        assert "Take the guided tour" in html

    def test_reviewer_demo_preserves_demo_navigation(self):
        html = render_graph_page("reviewer-demo")

        assert '<a href="/demo/open-science">Run Real Demo</a>' in html
        assert 'href="/review/reviewer-demo"' in html
        assert 'href="/projects/reviewer-demo"' in html
        assert "Review &amp; approve" in html
        assert "Raw project data (JSON)" in html
        # A visitor who reached this page via "Explore a completed analysis"
        # on /workspace must have a way back to it.
        assert '<a href="/workspace">All projects</a>' in html

    def test_walkthrough_page_is_only_the_guided_tour_entry_point(self):
        html = render_graph_page("proj1")

        # The walkthrough view no longer duplicates the tab bar as a second
        # list of view links or cards — every other view is already one
        # click away up top, so this page is just the tour's entry point.
        assert "startTour()" in html
        assert "Take the guided tour" in html
        assert "Open the evidence table" not in html
        assert "See what still needs a look" not in html
        assert "step-more" not in html

    def test_guided_tour_spotlights_real_elements_across_the_actual_views(self):
        html = render_graph_page("proj1")

        assert 'const TOUR_STEPS' in html
        # One step per real tab in the nav bar (Walkthrough itself is the
        # tour's own entry point, not a spotlighted step; it reappears once
        # at the end as the closing recap).
        for view in (
            '"writeup"', '"matrix"', '"attention"', '"cooccurrence"',
            '"saved_queries"', '"cases"', '"sequence"', '"hierarchy"',
            '"relationships"', '"entities"', '"claims"', '"walkthrough"',
        ):
            assert "view: " + view in html
        for selector in (
            '".matrix-table"',
            '".writeup-section"',
            '"#matrixContent"',
            '".relationship-grid"',
            '"#savedQueryForm"',
            '".sequence-layout"',
            '"#cy"',
            '".tabs"',
        ):
            assert selector in html
        assert "function startTour()" in html
        assert "function endTour()" in html
        assert "function goToTourStep(index)" in html

    def test_graph_page_has_search(self):
        html = render_graph_page("proj1")
        assert "searchInput" in html
        assert "searchNodes" in html

    def test_graph_page_handles_repeated_tab_renders(self):
        html = render_graph_page("proj1")

        assert 'const loading = document.getElementById("loadingMsg")' in html
        assert "No parent-child hierarchy links" in html
        assert "What this graph shows" in html

    def test_graph_page_escape_closes_evidence_drawer(self):
        html = render_graph_page("proj1")

        assert 'if (event.key !== "Escape") return;' in html
        assert "evidenceDrawer.hidden = true;" in html
        assert "selectedEvidence = null;" in html

    @pytest.mark.skipif(shutil.which("node") is None, reason="node is unavailable")
    def test_emitted_javascript_parses(self):
        html = render_graph_page("syntax-check")
        script = html.rsplit("<script>", 1)[1].split("</script>", 1)[0]

        result = subprocess.run(
            ["node", "--check", "-"],
            input=script,
            text=True,
            capture_output=True,
            check=False,
        )

        assert result.returncode == 0, result.stderr

    def test_graph_error_page_is_human_readable_and_escaped(self):
        html = render_graph_error_page("<missing>", "Project not found")

        assert "Analysis workspace unavailable" in html
        assert "&lt;missing&gt;" in html
        assert "Project not found" in html


# ---------------------------------------------------------------------------
# Graph data endpoint tests
# ---------------------------------------------------------------------------

class TestCodeGraphEndpoint:

    def test_code_nodes(self):
        state = _make_state_with_graph_data()
        resp = _build_code_graph_response(state)
        assert len(resp["nodes"]) == 3
        names = {n["name"] for n in resp["nodes"]}
        assert "Theme A" in names
        assert "Sub A1" in names
        assert "Theme B" in names

    def test_hierarchy_edges(self):
        state = _make_state_with_graph_data()
        resp = _build_code_graph_response(state)
        assert len(resp["hierarchy_edges"]) == 1
        edge = resp["hierarchy_edges"][0]
        assert edge["source"] == "THEME_A"
        assert edge["target"] == "SUB_A1"

    def test_relationship_edges(self):
        state = _make_state_with_graph_data()
        resp = _build_code_graph_response(state)
        assert len(resp["relationship_edges"]) == 1
        edge = resp["relationship_edges"][0]
        assert edge["type"] == "influences"
        assert edge["strength"] == 0.7

    def test_node_has_required_fields(self):
        state = _make_state_with_graph_data()
        resp = _build_code_graph_response(state)
        node = resp["nodes"][0]
        assert "id" in node
        assert "name" in node
        assert "level" in node
        assert "mention_count" in node
        assert "confidence" in node

    def test_empty_codebook(self):
        state = ProjectState()
        resp = _build_code_graph_response(state)
        assert resp["nodes"] == []
        assert resp["hierarchy_edges"] == []
        assert resp["relationship_edges"] == []

    def test_orphan_parent_id_not_in_hierarchy(self):
        """If parent_id references a non-existent code, no edge should be created."""
        state = ProjectState(
            codebook=Codebook(codes=[
                Code(id="C1", name="Code 1", parent_id="NONEXISTENT"),
            ]),
        )
        resp = _build_code_graph_response(state)
        assert len(resp["nodes"]) == 1
        assert len(resp["hierarchy_edges"]) == 0

    def test_code_graph_surfaces_data_warnings(self):
        state = _make_state_with_graph_data()
        state.data_warnings = ["Incremental recode invalidated code relationships."]
        resp = _build_code_graph_response(state)
        assert resp["data_warnings"] == [
            "Incremental recode invalidated code relationships."
        ]


class TestEntityGraphEndpoint:

    def test_entity_nodes(self):
        state = _make_state_with_graph_data()
        resp = _build_entity_graph_response(state)
        assert len(resp["nodes"]) == 2
        names = {n["name"] for n in resp["nodes"]}
        assert "AI" in names
        assert "Workflow" in names

    def test_entity_edges(self):
        state = _make_state_with_graph_data()
        resp = _build_entity_graph_response(state)
        assert len(resp["edges"]) == 1
        edge = resp["edges"][0]
        assert edge["type"] == "transforms"
        assert edge["strength"] == 0.8

    def test_entity_node_fields(self):
        state = _make_state_with_graph_data()
        resp = _build_entity_graph_response(state)
        node = resp["nodes"][0]
        assert "id" in node
        assert "name" in node
        assert "type" in node
        assert "description" in node

    def test_empty_entities(self):
        state = ProjectState()
        resp = _build_entity_graph_response(state)
        assert resp["nodes"] == []
        assert resp["edges"] == []

    def test_entity_graph_surfaces_data_warnings(self):
        state = _make_state_with_graph_data()
        state.data_warnings = ["Incremental recode invalidated entity relationships."]
        resp = _build_entity_graph_response(state)
        assert resp["data_warnings"] == [
            "Incremental recode invalidated entity relationships."
        ]
