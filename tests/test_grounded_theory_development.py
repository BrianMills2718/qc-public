import hashlib
from pathlib import Path

import pytest

from qc_clean.core.grounded_theory_development import (
    GroundedTheoryCategory,
    GroundedTheoryCategoryAdequacy,
    GroundedTheoryCategoryChange,
    GroundedTheoryComparison,
    GroundedTheoryCoreProcess,
    GroundedTheoryDevelopmentAppraisal,
    GroundedTheoryDevelopmentMemo,
    GroundedTheoryDevelopmentPackage,
    GroundedTheoryDevelopmentPropositionAppraisal,
    GroundedTheoryDevelopmentProposal,
    GroundedTheoryDevelopmentProposition,
    GroundedTheoryDevelopmentRelationship,
    GroundedTheoryDevelopmentRun,
    GroundedTheoryIncident,
    GroundedTheoryIterationRecord,
    GroundedTheoryNarrativeFinding,
    GroundedTheoryNarrativeReport,
    GroundedTheorySamplingQuestion,
    GroundedTheoryEffectivePropositionAnnotation,
    GroundedTheoryQuantitativeFollowUp,
    GroundedTheorySplitEvidenceAssessment,
    GroundedTheorySplitEvidenceItem,
    GroundedTheoryTheoryGraphRead,
    GroundedTheoryTheoryModelRead,
    GroundedTheoryTheoryViewPackage,
    grounded_theory_candidate_set_sha256,
    grounded_theory_proposition_candidate_ids,
    project_grounded_theory_development,
    project_grounded_theory_theory_graph,
    project_grounded_theory_theory_model,
    project_grounded_theory_theory_view,
    theory_inferential_label,
    selected_source_units,
    source_units_sha256,
)
from qc_clean.core.public_demo import (
    load_public_example,
    load_public_grounded_theory_full_corpus,
    load_public_grounded_theory_theory_model,
    load_public_grounded_theory_theory_view,
)
from qc_clean.plugins.api.public_demo_ui import (
    _render_grounded_theory_development,
    render_public_grounded_theory_report,
)
from scripts.run_public_grounded_theory_development import _translate_source_refs
from scripts.run_public_grounded_theory_full_corpus import (
    _repair_incomplete_terminal_clause,
    _restore_source_references,
)


DOCUMENT_IDS = [
    "open-science-interview-a03",
    "open-science-interview-a04",
    "open-science-interview-a11",
    "open-science-interview-a19",
    "open-science-interview-a20",
]


def _fixture():
    root = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    manifest, state = load_public_example(root)
    units = selected_source_units(state, DOCUMENT_IDS)
    by_document = {
        document_id: [item for item in units if item.doc_id == document_id]
        for document_id in DOCUMENT_IDS
    }
    selected = [
        by_document[DOCUMENT_IDS[0]][0],
        by_document[DOCUMENT_IDS[1]][0],
        by_document[DOCUMENT_IDS[2]][0],
        by_document[DOCUMENT_IDS[3]][0],
        by_document[DOCUMENT_IDS[4]][0],
        by_document[DOCUMENT_IDS[0]][1],
        by_document[DOCUMENT_IDS[1]][1],
        by_document[DOCUMENT_IDS[2]][1],
    ]
    incidents = [
        GroundedTheoryIncident(
            open_code=f"Incident {index}",
            meaning=f"Meaning {index}",
            action_or_process=f"Action {index}",
            properties=[f"Property {index}"],
            dimensions=[f"Low to high {index}"],
            source_unit_ids=[unit.id],
        )
        for index, unit in enumerate(selected, start=1)
    ]
    proposal = GroundedTheoryDevelopmentProposal(
        incidents=incidents,
        comparisons=[
            GroundedTheoryComparison(
                incident_indexes=[1, 2],
                comparison_type="difference",
                observation="The incidents differ in practical access.",
                analytic_consequence="Access becomes a category property.",
            ),
            GroundedTheoryComparison(
                incident_indexes=[2, 3],
                comparison_type="condition",
                observation="Support changes what participants can do.",
                analytic_consequence="Support is treated as a condition.",
            ),
            GroundedTheoryComparison(
                incident_indexes=[4, 5],
                comparison_type="variation",
                observation="Disciplines vary in feasible practices.",
                analytic_consequence="Practice is dimensioned by setting.",
            ),
            GroundedTheoryComparison(
                incident_indexes=[6, 7, 8],
                comparison_type="similarity",
                observation="Participants adapt general ideals locally.",
                analytic_consequence="Adaptation becomes the central process.",
            ),
        ],
        categories=[
            GroundedTheoryCategory(
                name="Practical capacity",
                definition="Resources and skills available for acting.",
                explanatory_role="Conditions whether practice is feasible.",
                properties=["Resources", "Skills"],
                dimensions=["Constrained to supported"],
                incident_indexes=[1, 2, 3],
            ),
            GroundedTheoryCategory(
                name="Situated constraints",
                definition="Legal, ethical, and disciplinary limits.",
                explanatory_role="Shapes permissible forms of openness.",
                properties=["Constraint type"],
                dimensions=["Flexible to binding"],
                incident_indexes=[4, 5],
            ),
            GroundedTheoryCategory(
                name="Adaptive practice",
                definition="How participants make openness workable.",
                explanatory_role="Integrates conditions and responses.",
                properties=["Adaptation strategy"],
                dimensions=["Minimal to extensive"],
                incident_indexes=[6, 7, 8],
            ),
        ],
        memos=[
            GroundedTheoryDevelopmentMemo(
                title="Capacity changes practice",
                comparison_indexes=[1, 2],
                category_indexes=[1, 3],
                observation="Capacity distinguishes ideals from action.",
                analytic_decision="Model capacity as a condition.",
                uncertainty="The small sample may omit other resources.",
                source_unit_ids=[selected[0].id, selected[1].id],
            ),
            GroundedTheoryDevelopmentMemo(
                title="Constraints produce adaptation",
                comparison_indexes=[3, 4],
                category_indexes=[2, 3],
                observation="Constraints alter rather than simply prevent openness.",
                analytic_decision="Make adaptation the central process.",
                uncertainty="Other settings may show refusal rather than adaptation.",
                source_unit_ids=[selected[3].id, selected[4].id],
            ),
        ],
        core_process=GroundedTheoryCoreProcess(
            name="Making openness workable",
            explanation="Participants adapt open practices to situated capacity and constraints.",
            category_indexes=[1, 2, 3],
            conditions=["Capacity and constraints"],
            actions_or_responses=["Adapt practices"],
            consequences=["Workable forms of openness"],
            source_unit_ids=[selected[0].id, selected[3].id, selected[6].id],
        ),
        relationships=[
            GroundedTheoryDevelopmentRelationship(
                source_category_index=1,
                relationship_type="enables",
                target_category_index=3,
                explanation="Capacity enables adaptive practice.",
                source_unit_ids=[selected[0].id, selected[1].id],
            ),
            GroundedTheoryDevelopmentRelationship(
                source_category_index=2,
                relationship_type="constrains",
                target_category_index=3,
                explanation="Situated limits constrain available adaptations.",
                source_unit_ids=[selected[3].id, selected[4].id],
            ),
            GroundedTheoryDevelopmentRelationship(
                source_category_index=3,
                relationship_type="consequence",
                target_category_index=1,
                explanation="Successful adaptation builds practical capacity.",
                source_unit_ids=[selected[5].id, selected[6].id],
            ),
        ],
        propositions=[
            GroundedTheoryDevelopmentProposition(
                statement="Capacity enables researchers to adapt openness to local constraints.",
                category_indexes=[1, 2, 3],
                supporting_source_unit_ids=[selected[0].id, selected[6].id],
                qualifying_source_unit_ids=[selected[3].id],
            ),
            GroundedTheoryDevelopmentProposition(
                statement="Binding constraints narrow the form of workable openness.",
                category_indexes=[2, 3],
                supporting_source_unit_ids=[selected[3].id, selected[4].id],
            ),
        ],
    )
    package = GroundedTheoryDevelopmentPackage(
        source_state_sha256=manifest.state_sha256,
        source_units_sha256=source_units_sha256(units),
        document_ids_in_order=DOCUMENT_IDS,
        run=GroundedTheoryDevelopmentRun(
            model_name="test/model",
            reasoning_effort="medium",
            trace_id="test/gt-development",
            prompt_revision="test-v1",
        ),
        proposal=proposal,
    )
    return manifest, state, package


def test_grounded_theory_development_projects_complete_source_lineage():
    manifest, state, package = _fixture()
    read = project_grounded_theory_development(
        state, package, source_state_sha256=manifest.state_sha256
    )
    assert read.document_names_in_order == [
        "Open Science interview A03",
        "Open Science interview A04",
        "Open Science interview A11",
        "Open Science interview A19",
        "Open Science interview A20",
    ]
    assert len(read.incidents) == 8
    assert len(read.comparisons) == 4
    assert len(read.categories) == 3
    assert read.core_process.name == "Making openness workable"
    assert read.categories[0].evidence[0].text


def test_grounded_theory_development_rejects_unknown_source_unit():
    manifest, state, package = _fixture()
    package.proposal.incidents[0].source_unit_ids = ["missing-source-unit"]
    with pytest.raises(ValueError, match="unknown source units"):
        project_grounded_theory_development(
            state, package, source_state_sha256=manifest.state_sha256
        )


def test_grounded_theory_development_projects_complete_appraisal():
    manifest, state, package = _fixture()
    appraisals = []
    for index, proposition in enumerate(package.proposal.propositions):
        candidate_ids = grounded_theory_proposition_candidate_ids(
            package.proposal, index
        )
        appraisals.append(
            GroundedTheoryDevelopmentPropositionAppraisal(
                proposition_index=index + 1,
                candidate_set_sha256=grounded_theory_candidate_set_sha256(
                    proposition.statement, candidate_ids
                ),
                review_complete=True,
                supporting_source_unit_ids=[candidate_ids[0]],
                fit_status="well_supported",
                fit_rationale="The candidate evidence directly supports the proposition.",
                workability_status="descriptive_only",
                variation_summary="The bounded fixture does not establish further variation.",
                revision_action="retain",
                revision_rationale="No source evidence requires a change.",
                revised_statements=[proposition.statement],
                change_summary="The proposition is retained unchanged.",
                retained_logic="The original relationship remains supported.",
            )
        )
    package = package.model_copy(
        update={
            "schema_version": 2,
            "appraisal": GroundedTheoryDevelopmentAppraisal(
                run=GroundedTheoryDevelopmentRun(
                    model_name="test/appraiser",
                    reasoning_effort="medium",
                    trace_id="test/gt-appraisal",
                    prompt_revision="test-appraisal-v1",
                ),
                proposition_appraisals=appraisals,
            ),
        }
    )

    read = project_grounded_theory_development(
        state, package, source_state_sha256=manifest.state_sha256
    )

    assert read.schema_version == 2
    assert all(item.appraisal is not None for item in read.propositions)
    assert read.propositions[0].appraisal.revision_action == "retain"
    assert read.propositions[0].appraisal.dispositions[0].source_unit_count == 1


def test_grounded_theory_development_projects_full_corpus_iteration_and_adequacy():
    manifest, state, package = _fixture()
    appraisals = []
    for index, proposition in enumerate(package.proposal.propositions):
        candidate_ids = grounded_theory_proposition_candidate_ids(package.proposal, index)
        appraisals.append(
            GroundedTheoryDevelopmentPropositionAppraisal(
                proposition_index=index + 1,
                candidate_set_sha256=grounded_theory_candidate_set_sha256(
                    proposition.statement, candidate_ids
                ),
                review_complete=True,
                supporting_source_unit_ids=[candidate_ids[0]],
                fit_status="well_supported",
                fit_rationale="The candidate evidence supports the proposition.",
                workability_status="descriptive_only",
                variation_summary="Variation remains bounded by the fixture.",
                revision_action="retain",
                revision_rationale="No change is required.",
                revised_statements=[proposition.statement],
                change_summary="Retained.",
                retained_logic="The relationship remains useful.",
            )
        )
    evidence_ids = [item.source_unit_ids[0] for item in package.proposal.incidents]
    run = GroundedTheoryDevelopmentRun(
        model_name="test/full-corpus",
        reasoning_effort="medium",
        trace_id="test/gt-full-corpus",
        prompt_revision="test-full-corpus-v1",
    )
    package = GroundedTheoryDevelopmentPackage(
        schema_version=3,
        source_state_sha256=package.source_state_sha256,
        source_units_sha256=package.source_units_sha256,
        document_ids_in_order=DOCUMENT_IDS,
        run=run,
        proposal=package.proposal,
        appraisal=GroundedTheoryDevelopmentAppraisal(
            run=run, proposition_appraisals=appraisals
        ),
        iteration_history=[
            GroundedTheoryIterationRecord(
                iteration_number=1,
                document_ids_added=DOCUMENT_IDS[:2],
                document_ids_after_iteration=DOCUMENT_IDS[:2],
                batch_incidents=package.proposal.incidents[:2],
                incident_consolidation_memo="The first incidents established the fixture categories.",
                category_changes=[
                    GroundedTheoryCategoryChange(
                        category_name="Practical capacity",
                        change_type="introduced",
                        change_summary="Initial category development.",
                        analytic_consequence="Capacity became an explanatory condition.",
                        source_unit_ids=[evidence_ids[0]],
                    )
                ],
                comparison_memo="The initial cases established the first category structure.",
                remaining_uncertainty="Further cases could alter the category dimensions.",
                run=run,
            ),
            GroundedTheoryIterationRecord(
                iteration_number=2,
                document_ids_added=DOCUMENT_IDS[2:],
                document_ids_after_iteration=DOCUMENT_IDS,
                batch_incidents=package.proposal.incidents[2:5],
                incident_consolidation_memo="The later incidents refined the fixture categories.",
                category_changes=[
                    GroundedTheoryCategoryChange(
                        category_name="Adaptive practice",
                        change_type="refined",
                        change_summary="Later cases differentiated adaptation.",
                        analytic_consequence="Adaptation became the central process.",
                        source_unit_ids=[evidence_ids[2]],
                    )
                ],
                comparison_memo="Later cases refined the process account.",
                remaining_uncertainty="External cases could expose further conditions.",
                run=run,
            ),
        ],
        category_adequacy=[
            GroundedTheoryCategoryAdequacy(
                category_index=index,
                status="provisionally_developed",
                assessment="The fixture supports a useful but bounded category.",
                variation_accounted_for=["Observed fixture variation"],
                unresolved_gaps=["Variation outside the fixture"],
                basis_source_unit_ids=evidence_ids[:2],
            )
            for index in range(1, 4)
        ],
        fixed_corpus_assessment=(
            "The fixed corpus supports a provisional explanatory account, not saturation."
        ),
        theoretical_sampling_questions=[
            GroundedTheorySamplingQuestion(
                question="When does capacity fail to enable adaptive practice?",
                category_indexes=[1, 3],
                evidence_gap="The fixture contains limited low-capacity cases.",
                suggested_next_cases_or_data="Seek low-capacity settings with divergent outcomes.",
            )
        ],
        narrative_report=GroundedTheoryNarrativeReport(
            title="Fixture explanatory account",
            executive_summary="The fixture supports a provisional explanatory account.",
            methods_summary="Two declared comparison rounds developed and consolidated incidents.",
            findings=[
                GroundedTheoryNarrativeFinding(
                    heading=f"Fixture finding {index}",
                    narrative="The fixture connects conditions, responses, and consequences.",
                    proposition_indexes=[1],
                    category_indexes=[index],
                    source_unit_ids=evidence_ids[:2],
                )
                for index in range(1, 4)
            ],
            integrative_discussion="The resulting account remains provisional.",
            limitations=["The fixture is intentionally small."],
        ),
    )

    read = project_grounded_theory_development(
        state, package, source_state_sha256=manifest.state_sha256
    )

    assert read.method_status == "full_corpus_iterative_gt_development"
    assert [item.document_count_after_iteration for item in read.iteration_history] == [2, 5]
    assert len(read.category_adequacy) == 3
    assert read.theoretical_sampling_questions[0].category_names == [
        "Practical capacity",
        "Adaptive practice",
    ]

    invalid = package.model_dump(mode="json")
    invalid["theoretical_sampling_questions"][0]["category_indexes"] = [0]
    with pytest.raises(ValueError, match="invalid categories"):
        GroundedTheoryDevelopmentPackage.model_validate(invalid)


def test_translate_source_refs_repairs_only_fused_valid_aliases():
    aliases = {"U001": "source-1", "U002": "source-2"}

    assert _translate_source_refs(
        {"source_unit_ids": ["U001','U002"]}, aliases
    ) == {"source_unit_ids": ["source-1", "source-2"]}

    with pytest.raises(ValueError, match="unknown source aliases"):
        _translate_source_refs({"source_unit_ids": ["U001,U002"]}, aliases)


def test_full_corpus_reference_repair_extracts_only_known_alias_tokens():
    aliases = {"P013": "source-13", "N241": "source-241"}
    repairs = []

    assert _restore_source_references(
        {"source_unit_ids": ["P013emN241"]}, aliases, repairs
    ) == {"source_unit_ids": ["source-13", "source-241"]}
    assert repairs == ["P013emN241=>P013,N241"]

    assert _restore_source_references(
        {"source_unit_ids": ["N1544"]}, {"N154": "source-154"}, repairs
    ) == {"source_unit_ids": ["source-154"]}
    assert repairs[-1] == "N1544=>N154"

    with pytest.raises(ValueError, match="unknown source aliases"):
        _restore_source_references(
            {"source_unit_ids": ["P013-or-N241"]}, aliases, []
        )


def test_full_corpus_repair_drops_only_incomplete_terminal_clause():
    repaired, changed = _repair_incomplete_terminal_clause(
        "One complete sentence. A mechanically clipped clause and—"
    )
    assert repaired == "One complete sentence."
    assert changed is True

    unchanged, changed = _repair_incomplete_terminal_clause("A complete explanation.")
    assert unchanged == "A complete explanation."
    assert changed is False


def test_installed_full_corpus_grounded_theory_projects_and_renders():
    root = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    development = load_public_grounded_theory_full_corpus(root)
    theory_view = load_public_grounded_theory_theory_view(root, development=development)
    theory_model = load_public_grounded_theory_theory_model(
        root, development=development, theory_view=theory_view
    )
    assert project_grounded_theory_theory_model(development, theory_view) == theory_model
    theory_graph = project_grounded_theory_theory_graph(development, theory_view)

    assert development is not None
    assert development.method_status == "full_corpus_iterative_gt_development"
    assert len(development.document_names_in_order) == 25
    assert len(development.iteration_history) == 5
    assert len(development.category_adequacy) == len(development.categories)
    assert 2 <= len(development.theoretical_sampling_questions) <= 6
    assert len(development.categories) == 8
    assert theory_model.theory_version_id == "open-science-theory-v1"
    assert [item.effective_id for item in theory_model.propositions] == [
        "P1", "P2", "P3", "P4a", "P4b", "P5", "P6"
    ]
    assert theory_model.propositions[0].relation_type == "constitutive"
    assert theory_model.propositions[0].modality == "unspecified"
    p1_root = next(
        item
        for item in theory_model.propositions[0].components
        if item.component_id == theory_model.propositions[0].root_component_id
    )
    assert p1_root.scope.claim_status == "within_candidate_account"
    assert theory_model.propositions[0].projection.semantic_compatibility == "refuse"
    assert [item.relation_type for item in theory_model.propositions] == [
        "constitutive",
        "functional_enablement",
        "processual",
        "associational",
        "associational",
        "processual",
        "functional_enablement",
    ]
    assert theory_model.propositions[2].temporal_form == "ordered_sequence"
    p3_sequence = next(
        item
        for item in theory_model.propositions[2].components
        if item.component_type == "group" and item.operator == "sequence"
    )
    assert p3_sequence.minimum_satisfied == 2
    assert p3_sequence.transition_origin_ref.endswith("-awareness")
    assert len(p3_sequence.permitted_destination_refs) == 2
    assert p3_sequence.intermediate_members_optional is True
    assert any(
        item.component_type == "group"
        and item.group_force == "inclusive_alternative"
        and item.minimum_satisfied == 1
        and not item.ordered
        for item in theory_model.propositions[4].components
    )
    assert any(
        item.component_type == "relation" and item.role_in_parent == "mechanism"
        for item in theory_model.propositions[5].components
    )
    p6_bundle = next(
        item
        for item in theory_model.propositions[6].components
        if item.component_type == "group" and item.group_force == "scope_bundle"
    )
    assert p6_bundle.operator == "descriptive_bundle"
    assert p6_bundle.minimum_satisfied is None
    assert p6_bundle.inference_policy == "descriptive_only"
    assert theory_model.propositions[6].configurational_form == "descriptive_bundle"
    assert len(theory_model.predicate_signatures) == 8
    p4b_signature = next(
        item
        for item in theory_model.predicate_signatures
        if item.predicate == "described_as_associated_with"
    )
    assert p4b_signature.distributive_inference == "explicit_only"
    assert any(
        item.role_in_parent == "comparator"
        for item in theory_model.propositions[3].components
    )
    for proposition in theory_model.propositions:
        assert "".join(item.wording_span for item in proposition.meaning_units) == (
            proposition.authoritative_statement
        )
        assert all(item.disposition == "represented" for item in proposition.meaning_units)
    assert any(
        "attendance, endorsement, or consumption alone" in item.wording_span
        and item.component_refs == ["p3-qualifier-3"]
        for item in theory_model.propositions[2].meaning_units
    )
    assert any(
        "access alone does not ensure" in item.wording_span
        and item.component_refs == ["p6-qualifier-3"]
        for item in theory_model.propositions[6].meaning_units
    )
    p6_intelligible = next(
        item
        for item in theory_model.propositions[6].components
        if item.component_id == "p6-condition-group-intelligible"
    )
    assert p6_intelligible.evidence_status == "component_adjudicated"
    assert all(
        item.referent_ref
        for proposition in theory_model.propositions
        for item in proposition.components
        if item.component_type == "reference"
    )
    assert len(theory_model.quantitative_specification.candidate_constructs) == 10
    assert len(theory_model.quantitative_specification.candidate_paths) == 6
    assert len(theory_model.quantitative_specification.hypothesis_generation_register) == 1
    testing = theory_model.theory_testing_comparison
    assert testing.proposition_id == "P5"
    assert [item.method_id for item in testing.method_designs] == [
        "process_tracing",
        "longitudinal_multilevel_model",
    ]
    source_fitness = testing.process_tracing_source_fitness
    assert theory_model.schema_version == 3
    assert source_fitness.disposition == "exploratory_appraisal_supported"
    assert source_fitness.independent_test_supported is False
    assert source_fitness.process_tracing_execution_supported is False
    assert [item.case_id for item in source_fitness.candidate_case_narratives] == [
        "a18-required-archive-minimum-compliance",
        "a23-one-year-osf-delay",
        "a21-early-sharing-contrast",
    ]
    assert [
        item.evidence[0].source_unit_id
        for item in source_fitness.candidate_case_narratives
    ] == [
        "segment-c3184943e914d3a9506076b3caf8c2dd",
        "segment-1a04c0a8390558804598dd1684655796",
        "segment-9043d15f0b8ede30e3fc993ce4a2ac89",
    ]
    assert [
        item.comparison_role for item in source_fitness.candidate_case_narratives
    ] == [
        "partial_pathway_instance",
        "partial_pathway_instance",
        "contrasting_outcome",
    ]
    assert source_fitness.candidate_case_narratives[0].condition_or_context.startswith(
        "Archiving was required"
    )
    assert source_fitness.candidate_case_narratives[1].reported_outcome.endswith(
        "one year after the publication."
    )
    assert testing.recommended_first_design == "process_tracing"
    assert all(len(item.rival_explanations) >= 2 for item in testing.method_designs)
    assert {item.dimension for item in theory_model.quantitative_specification.readiness_dimensions} >= {
        "Aggregation loss",
        "Configurational loss",
    }
    assert all(item.batch_incidents for item in development.iteration_history)
    assert development.narrative_report is not None
    assert len(theory_graph.nodes) == 79
    assert len(theory_graph.edges) == 95
    theory_nodes = [item for item in theory_graph.nodes if item.node_type == "theory"]
    assert len(theory_nodes) == 1
    assert theory_nodes[0].label == development.core_process.name
    proposition_nodes = [
        item for item in theory_graph.nodes if item.node_type == "proposition"
    ]
    assert [item.proposition_id for item in proposition_nodes] == [
        "P1",
        "P2",
        "P3",
        "P4a",
        "P4b",
        "P5",
        "P6",
    ]
    assert proposition_nodes[0].inferential_intent == "constitutive"
    p5_components = [
        node
        for node in theory_graph.nodes
        if node.node_type == "component" and node.proposition_id == "P5"
    ]
    assert any(node.component_type == "relation" and node.role == "mechanism" for node in p5_components)
    assert len(
        [edge for edge in theory_graph.edges if edge.edge_type == "category_binding"]
    ) == 17
    assert len(
        [edge for edge in theory_graph.edges if edge.edge_type == "theory_proposition"]
    ) == 7
    assert len(
        [edge for edge in theory_graph.edges if edge.edge_type == "category_relationship"]
    ) == 8
    audience_boundary = next(
        node
        for node in theory_graph.nodes
        if node.label == "Terminological and audience boundary work"
    )
    assert audience_boundary.integration_status == "partial_semantic_only"
    assert audience_boundary.connected_proposition_ids == ["P6"]
    assert audience_boundary.semantic_binding_types == ["qualifier_bound"]
    assert audience_boundary.semantic_binding_coverages == ["partial"]
    assert audience_boundary.typed_relationship_ids == []
    assert all(
        node.integration_status != "unconnected"
        for node in theory_graph.nodes
        if node.node_type == "category"
    )
    stale_graph = theory_graph.model_dump()
    next(
        node
        for node in stale_graph["nodes"]
        if node["node_id"] == audience_boundary.node_id
    )["integration_status"] = "unconnected"
    with pytest.raises(ValueError, match="integration status is stale"):
        GroundedTheoryTheoryGraphRead.model_validate(stale_graph)
    integrated_nodes = {item.node_id for item in theory_graph.nodes}
    adjacency = {node_id: set() for node_id in integrated_nodes}
    for edge in theory_graph.edges:
        if edge.source_id in integrated_nodes and edge.target_id in integrated_nodes:
            adjacency[edge.source_id].add(edge.target_id)
            adjacency[edge.target_id].add(edge.source_id)
    reached = {next(iter(integrated_nodes))}
    pending = list(reached)
    while pending:
        current = pending.pop()
        for neighbor in adjacency[current] - reached:
            reached.add(neighbor)
            pending.append(neighbor)
    assert reached == integrated_nodes

    html = _render_grounded_theory_development(development)
    assert "Full-corpus iterative grounded-theory development" in html
    assert "How the theory changed as interviews were added" in html
    assert "7 introduced" in html
    assert "Fixed-corpus adequacy, category by category" in html
    assert "What to sample next" in html

    report_html = render_public_grounded_theory_report(development, theory_view, theory_model)
    assert "Grounded-theory report" in report_html
    assert "The explanatory model" in report_html
    assert "Theoretical categories" in report_html
    assert "How the categories connect" in report_html
    assert "Evidence-appraised propositions" in report_html
    assert "How the theory changed" in report_html
    assert "What the corpus supports—and what to sample next" in report_html
    assert "Provisional grounded-theory account of workable openness in linguistics" in report_html
    assert "Seven effective propositions" in report_html
    assert "Interactive theory graph" in report_html
    assert "Follow one explanation from interviews to research design" in report_html
    assert 'href="#effective-P5"' in report_html
    assert 'data-focus-proposition="P5"' in report_html
    assert 'href="#evidence-P5"' in report_html
    assert 'href="#theory-testing-P5"' in report_html
    assert "P5 · p5-v1" in report_html
    assert "pendingTheoryNodeId='theory-proposition-'" in report_html
    assert "Integrated theory" in report_html
    assert "Show category links" in report_html
    assert "Core theory" in report_html
    assert "theoryView==='integrated'?'theory-core-process':null" in report_html
    assert "data-theory-view=\"propositions\"" in report_html
    assert "/public/example/data/theory-graph" in report_html
    assert "Effective proposition P4a" in report_html
    assert "Effective proposition P4b" in report_html
    assert "Conceptual follow-up only—not an estimated SEM" in report_html
    assert "Inspect semantic structure and quantitative translation" in report_html
    assert "From qualitative theory to a candidate quantitative design" in report_html
    assert "From theory to testing" in report_html
    assert "Within-case process tracing" in report_html
    assert "Longitudinal multilevel choice model" in report_html
    assert "Recommended first test" in report_html
    assert "Exploratory appraisal supported; independent test not supported" in report_html
    assert "Required project archive and minimum-compliance decision" in report_html
    assert "One-year OSF deposit delay" in report_html
    assert "Early sharing despite recognized work and risk" in report_html
    assert "segment-1a04c0a8390558804598dd1684655796" in report_html
    assert "Evidence needed for an authentic test" in report_html
    assert "Cross-case comparison of the current interviews" in report_html
    assert "Condition or context" in report_html
    assert "Reported process" in report_html
    assert "Reported outcome" in report_html
    assert "Partial pathway instance" in report_html
    assert "Contrasting outcome" in report_html
    assert 'href="#fitness-case-a21-early-sharing-contrast"' in report_html
    assert "/public/example/data/theory-model" in report_html
    assert "Corpus-wide challenge search" in report_html
    assert "Open the complete analytic audit" in report_html
    assert "Inspect evidence for the core process" in report_html
    assert "Evidence-based decision" in report_html
    assert "/public/example/cases/open-science-interview-" in report_html


@pytest.mark.parametrize(
    ("effective_id", "mutate", "message"),
    [
        (
            "P1",
            lambda proposition: proposition.update(relation_type="causal"),
            "P1 root semantics drifted",
        ),
        (
            "P3",
            lambda proposition: proposition.update(temporal_form="atemporal"),
            "P3 root semantics drifted",
        ),
        (
            "P5",
            lambda proposition: next(
                item
                for item in proposition["components"]
                if item["component_type"] == "relation"
                and item["parent_component_ref"] == proposition["root_component_id"]
            ).update(role_in_parent="context"),
            "shapes_deliberation_toward contains an undeclared role",
        ),
        (
            "P6",
            lambda proposition: next(
                item
                for item in proposition["components"]
                if item["component_type"] == "group"
            ).update(operator="any_of"),
            "P6 group force, cardinality, operator, and order are inconsistent",
        ),
    ],
)
def test_theory_model_rejects_material_semantic_corruption(
    effective_id, mutate, message
):
    root = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    development = load_public_grounded_theory_full_corpus(root)
    theory_view = load_public_grounded_theory_theory_view(root, development=development)
    theory_model = load_public_grounded_theory_theory_model(
        root, development=development, theory_view=theory_view
    )
    payload = theory_model.model_dump()
    proposition = next(
        item for item in payload["propositions"] if item["effective_id"] == effective_id
    )
    mutate(proposition)
    with pytest.raises(ValueError, match=message):
        GroundedTheoryTheoryModelRead.model_validate(payload)


def test_theory_model_rejects_inconsistent_p5_comparison_role():
    root = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    development = load_public_grounded_theory_full_corpus(root)
    theory_view = load_public_grounded_theory_theory_view(root, development=development)
    theory_model = load_public_grounded_theory_theory_model(
        root, development=development, theory_view=theory_view
    )
    payload = theory_model.model_dump()
    payload["theory_testing_comparison"]["process_tracing_source_fitness"][
        "candidate_case_narratives"
    ][0]["comparison_role"] = "contrasting_outcome"

    with pytest.raises(ValueError, match="inconsistent comparison role"):
        GroundedTheoryTheoryModelRead.model_validate(payload)


def test_theory_model_rejects_component_hierarchy_and_root_semantic_drift():
    root = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    development = load_public_grounded_theory_full_corpus(root)
    theory_view = load_public_grounded_theory_theory_view(root, development=development)
    theory_model = load_public_grounded_theory_theory_model(
        root, development=development, theory_view=theory_view
    )

    root_drift = theory_model.model_dump()
    p1 = next(item for item in root_drift["propositions"] if item["effective_id"] == "P1")
    next(
        item
        for item in p1["components"]
        if item["component_id"] == p1["root_component_id"]
    )["relation_type"] = "causal"
    with pytest.raises(ValueError, match="root semantics drifted"):
        GroundedTheoryTheoryModelRead.model_validate(root_drift)

    orphaned = theory_model.model_dump()
    p5 = next(item for item in orphaned["propositions"] if item["effective_id"] == "P5")
    next(
        item for item in p5["components"] if item["component_id"] == "p5-deliberation-actor"
    )["parent_component_ref"] = None
    with pytest.raises(ValueError, match="orphan component"):
        GroundedTheoryTheoryModelRead.model_validate(orphaned)


def test_theory_model_rejects_partial_binding_and_group_contract_drift():
    root = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    development = load_public_grounded_theory_full_corpus(root)
    theory_view = load_public_grounded_theory_theory_view(root, development=development)
    theory_model = load_public_grounded_theory_theory_model(
        root, development=development, theory_view=theory_view
    )

    missing_feature = theory_model.model_dump()
    p6 = next(
        item for item in missing_feature["propositions"] if item["effective_id"] == "P6"
    )
    c2 = next(
        item
        for item in p6["category_bindings"]
        if item["category_name"] == "Terminological and audience boundary work"
    )
    c2["concept_feature_ref"] = None
    with pytest.raises(ValueError, match="partial category binding requires an exact concept feature"):
        GroundedTheoryTheoryModelRead.model_validate(missing_feature)

    invalid_group = theory_model.model_dump()
    p4b = next(
        item for item in invalid_group["propositions"] if item["effective_id"] == "P4b"
    )
    next(
        item for item in p4b["components"] if item["component_type"] == "group"
    )["minimum_satisfied"] = 2
    with pytest.raises(ValueError, match="group force, cardinality, operator, and order"):
        GroundedTheoryTheoryModelRead.model_validate(invalid_group)

    residual_process = theory_model.model_dump()
    p4a = next(
        item for item in residual_process["propositions"] if item["effective_id"] == "P4a"
    )
    p4a["relation_type"] = "processual"
    p4a_root = next(
        item
        for item in p4a["components"]
        if item["component_id"] == p4a["root_component_id"]
    )
    p4a_root["relation_type"] = "processual"
    with pytest.raises(ValueError, match="processual relation requires"):
        GroundedTheoryTheoryModelRead.model_validate(residual_process)


def test_theory_model_rejects_semantic_coverage_and_predicate_signature_drift():
    root = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    development = load_public_grounded_theory_full_corpus(root)
    theory_view = load_public_grounded_theory_theory_view(root, development=development)
    theory_model = load_public_grounded_theory_theory_model(
        root, development=development, theory_view=theory_view
    )

    coverage_gap = theory_model.model_dump()
    p3 = next(
        item for item in coverage_gap["propositions"] if item["effective_id"] == "P3"
    )
    p3["meaning_units"][1]["start"] += 1
    with pytest.raises(ValueError, match="contiguous partition"):
        GroundedTheoryTheoryModelRead.model_validate(coverage_gap)

    one_state_sequence = theory_model.model_dump()
    p3 = next(
        item
        for item in one_state_sequence["propositions"]
        if item["effective_id"] == "P3"
    )
    next(
        item for item in p3["components"] if item["component_id"] == "p3-pathway-group"
    )["minimum_satisfied"] = 1
    with pytest.raises(ValueError, match="group force, cardinality, operator, and order"):
        GroundedTheoryTheoryModelRead.model_validate(one_state_sequence)

    missing_signature = theory_model.model_dump()
    missing_signature["predicate_signatures"] = [
        item
        for item in missing_signature["predicate_signatures"]
        if item["predicate"] != "supports_movement"
    ]
    with pytest.raises(ValueError, match="supports_movement lacks an enforced signature"):
        GroundedTheoryTheoryModelRead.model_validate(missing_signature)

    scope_drift = theory_model.model_dump()
    p5 = next(
        item for item in scope_drift["propositions"] if item["effective_id"] == "P5"
    )
    next(
        item for item in p5["components"] if item["component_id"] == "p5-deliberation"
    )["scope"]["unit"] = "researcher"
    with pytest.raises(ValueError, match="must inherit its parent scope"):
        GroundedTheoryTheoryModelRead.model_validate(scope_drift)

    lost_boundary = theory_model.model_dump()
    p6 = next(
        item for item in lost_boundary["propositions"] if item["effective_id"] == "P6"
    )
    next(
        item
        for item in p6["meaning_units"]
        if "access alone does not ensure" in item["wording_span"]
    )["component_refs"] = ["p6-root"]
    with pytest.raises(ValueError, match="explicit insufficiency boundary"):
        GroundedTheoryTheoryModelRead.model_validate(lost_boundary)


def _theory_view_package(development, source_sha256: str):
    effective = []
    for source_index, proposition in enumerate(development.propositions, start=1):
        appraisal = proposition.appraisal
        assert appraisal is not None
        for revised_index, statement in enumerate(appraisal.revised_statements, start=1):
            suffix = (
                chr(ord("a") + revised_index - 1)
                if len(appraisal.revised_statements) == 2
                else ""
            )
            effective.append(
                GroundedTheoryEffectivePropositionAnnotation(
                    effective_id=f"P{source_index}{suffix}",
                    source_proposition_index=source_index,
                    revised_statement_index=revised_index,
                    authoritative_statement=statement,
                    inferential_intent="processual",
                    stated_condition=appraisal.stated_condition or "Condition",
                    stated_process_or_response=(
                        appraisal.stated_process_or_response or "Process"
                    ),
                    stated_consequence=appraisal.stated_consequence or "Consequence",
                    boundary_conditions=appraisal.added_scope_conditions,
                    assessment_summary="A bounded process explanation.",
                )
            )
    p4 = development.propositions[3]
    assert p4.appraisal is not None
    stances = {source_id: [] for source_id in p4.appraisal.candidate_source_unit_ids}
    for disposition in p4.appraisal.dispositions:
        if disposition.disposition == "unrelated":
            continue
        for evidence in disposition.evidence:
            stances[evidence.source_unit_id].append(disposition.disposition)
    split = []
    for effective_id, statement in zip(
        ("P4a", "P4b"), p4.appraisal.revised_statements, strict=True
    ):
        split.append(
            GroundedTheorySplitEvidenceAssessment(
                effective_id=effective_id,
                candidate_set_sha256=grounded_theory_candidate_set_sha256(
                    statement, p4.appraisal.candidate_source_unit_ids
                ),
                evidence_items=[
                    GroundedTheorySplitEvidenceItem(
                        source_unit_id=source_id,
                        addressing_status=(
                            "addressing" if stances[source_id] else "non_addressing"
                        ),
                        stances=stances[source_id],
                        rationale="Fixture classification.",
                    )
                    for source_id in p4.appraisal.candidate_source_unit_ids
                ],
            )
        )
    return GroundedTheoryTheoryViewPackage(
        source_grounded_theory_sha256=source_sha256,
        run=development.run,
        theory_summary="Researchers assemble interpretable access under situated support and constraints.",
        effective_propositions=effective,
        split_evidence_assessments=split,
        quantitative_follow_up=GroundedTheoryQuantitativeFollowUp(
            verdict="conceptual_follow_up_only",
            explanation="The artifact suggests constructs but contains no fitted model.",
            candidate_constructs=["Institutional support", "Disclosure burden"],
            candidate_relationships=["Support may reduce burden"],
            requirements_before_estimation=[
                "Define constructs",
                "Develop measures",
                "Collect suitable observations",
            ],
            prohibited_inference="Do not treat qualitative counts as SEM observations.",
        ),
    )


def test_full_corpus_theory_view_projects_seven_version_bound_propositions():
    root = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    development = load_public_grounded_theory_full_corpus(root)
    assert development is not None
    source_sha256 = hashlib.sha256(
        (root / "grounded_theory_full_corpus.json").read_bytes()
    ).hexdigest()
    package = _theory_view_package(development, source_sha256)

    view = project_grounded_theory_theory_view(
        development, package, source_grounded_theory_sha256=source_sha256
    )

    assert view.source_grounded_theory_sha256 == source_sha256
    assert [item.effective_id for item in view.effective_propositions] == [
        "P1",
        "P2",
        "P3",
        "P4a",
        "P4b",
        "P5",
        "P6",
    ]
    p4a, p4b = view.effective_propositions[3:5]
    assert p4a.source_proposition_id == p4b.source_proposition_id
    assert p4a.authoritative_statement != p4b.authoritative_statement
    assert p4a.candidate_set_sha256 != p4b.candidate_set_sha256
    assert len(p4a.evidence_assessments) == p4a.candidate_source_unit_count == 55
    assert len(p4b.evidence_assessments) == p4b.candidate_source_unit_count == 55


def test_theory_view_rejects_statement_drift_and_distinguishes_inferential_types():
    root = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    development = load_public_grounded_theory_full_corpus(root)
    assert development is not None
    source_sha256 = hashlib.sha256(
        (root / "grounded_theory_full_corpus.json").read_bytes()
    ).hexdigest()
    package = _theory_view_package(development, source_sha256)
    drifted = package.model_copy(deep=True)
    drifted.effective_propositions[0].authoritative_statement = "Different meaning."

    with pytest.raises(ValueError, match="wording or revision lineage drifted"):
        project_grounded_theory_theory_view(
            development, drifted, source_grounded_theory_sha256=source_sha256
        )

    assert theory_inferential_label("constitutive") == "Constitutive claim"
    assert theory_inferential_label("causal_hypothesis") == "Causal hypothesis"
