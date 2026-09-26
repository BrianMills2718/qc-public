"""Persisting a developed grounded theory on ProjectState, and the opt-in stage.

Before this, `project run --methodology grounded_theory` ended at core categories
and a theoretical model: the demonstration's propositions, properties/dimensions
and qualifying evidence were reachable only from scripts pinned to the Open
Science corpus.
"""

from pathlib import Path

from qc_clean.core.pipeline.pipeline_factory import create_pipeline
from qc_clean.core.pipeline.stages.gt_development import project_state_digest
from qc_clean.core.public_demo import load_public_example
from qc_clean.schemas.domain import ProjectState
from qc_clean.schemas.grounded_theory import GroundedTheoryDevelopmentPackage


def _demo_state() -> ProjectState:
    root = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    _manifest, state = load_public_example(root)
    return state


def test_development_is_opt_in_for_grounded_theory():
    default = [s.name() for s in create_pipeline("grounded_theory").stages]
    enabled = [s.name() for s in create_pipeline(
        "grounded_theory", enable_theory_development=True
    ).stages]
    assert "gt_development" not in default, "development must not run by default: it costs a model call"
    assert "gt_development" in enabled
    assert len(enabled) - len(default) == 1, "enabling development must add exactly one stage"


def test_development_runs_after_theory_integration():
    names = [s.name() for s in create_pipeline(
        "grounded_theory", enable_theory_development=True
    ).stages]
    assert names.index("gt_development") > names.index("gt_theory_integration")
    assert names.index("gt_development") < names.index("negative_case_analysis")


def test_development_is_not_offered_on_the_thematic_path():
    for methodology in ("default", "thematic_analysis"):
        names = [s.name() for s in create_pipeline(
            methodology, enable_theory_development=True
        ).stages]
        assert "gt_development" not in names, (
            f"{methodology} has no grounded-theory objects to develop"
        )


def test_project_state_persists_a_developed_theory():
    """The package must survive a JSON round trip as a typed object, not a dict."""
    root = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    package = GroundedTheoryDevelopmentPackage.model_validate_json(
        (root / "grounded_theory_development.json").read_bytes()
    )
    state = ProjectState(id="t", name="t")
    assert state.grounded_theory_development is None
    state.grounded_theory_development = package

    restored = ProjectState.model_validate_json(state.model_dump_json())
    assert isinstance(restored.grounded_theory_development, GroundedTheoryDevelopmentPackage)
    proposal = restored.grounded_theory_development.proposal
    assert proposal.propositions, "propositions must survive persistence"
    assert proposal.categories[0].dimensions, (
        "dimensions must survive: they are what mapping onto CoreCategory would have lost"
    )
    assert any(p.qualifying_source_unit_ids for p in proposal.propositions), (
        "qualifying evidence must survive: mapping onto contrary_anchors would have "
        "conflated qualifying with challenging"
    )


def test_state_digest_is_stable_and_sensitive():
    state = _demo_state()
    assert project_state_digest(state) == project_state_digest(state)
    changed = state.model_copy(update={"name": state.name + " (edited)"})
    assert project_state_digest(changed) != project_state_digest(state)
