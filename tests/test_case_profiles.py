from copy import deepcopy

import pytest

from qc_clean.core.case_profiles import (
    CaseProfile,
    CaseProfileAssertion,
    CaseProfilePackage,
    prune_case_profile_references,
    project_case_profiles,
    validate_case_profile_package,
)
from qc_clean.schemas.domain import Code, CodeApplication, Document, ProjectState


def _state() -> ProjectState:
    state = ProjectState(name="cases")
    state.corpus.documents = [
        Document(id="doc-a", name="Interview A", content="Open access matters."),
        Document(id="doc-b", name="Interview B", content="Privacy limits sharing."),
    ]
    state.codebook.codes = [
        Code(id="ACCESS", name="Access", description="Access", semantic_definition="Access"),
        Code(id="PRIVACY", name="Privacy", description="Privacy", semantic_definition="Privacy"),
    ]
    state.code_applications = [
        CodeApplication(
            id="app-a", code_id="ACCESS", doc_id="doc-a", quote_text="Open access matters."
        ),
        CodeApplication(
            id="app-b", code_id="PRIVACY", doc_id="doc-b", quote_text="Privacy limits sharing."
        ),
    ]
    return state


def _package() -> CaseProfilePackage:
    return CaseProfilePackage(
        analytic_goal_sha256="a" * 64,
        model_name="test-model",
        profiles=[
            CaseProfile(
                document_id="doc-a",
                overview="This case values access.",
                positions=[
                    CaseProfileAssertion(
                        text="Values open access.",
                        application_ids=["app-a"],
                    ),
                    CaseProfileAssertion(
                        text="Treats access as important.",
                        application_ids=["app-a"],
                    ),
                ],
            ),
            CaseProfile(
                document_id="doc-b",
                overview="This case emphasizes privacy.",
                positions=[
                    CaseProfileAssertion(
                        text="Privacy can limit sharing.",
                        application_ids=["app-b"],
                    ),
                    CaseProfileAssertion(
                        text="Sharing is conditional.",
                        application_ids=["app-b"],
                    ),
                ],
            ),
        ],
    )


def test_case_profiles_resolve_only_verified_source_evidence() -> None:
    read = project_case_profiles(_package(), _state())
    assert len(read.profiles) == 2
    assert read.profiles[0].positions[0].evidence[0].quote_text == "Open access matters."
    assert read.profiles[0].positions[0].codes == [("ACCESS", "Access")]


@pytest.mark.parametrize(
    "mutation, message",
    [
        (lambda package: package.profiles.pop(), "does not cover every source document"),
        (
            lambda package: package.profiles.append(deepcopy(package.profiles[0])),
            "duplicate documents",
        ),
        (
            lambda package: setattr(
                package.profiles[0].positions[0], "application_ids", ["unknown-app"]
            ),
            "unknown application",
        ),
        (
            lambda package: setattr(
                package.profiles[0].positions[0], "application_ids", ["app-b"]
            ),
            "cross-document application",
        ),
    ],
)
def test_case_profiles_fail_closed_on_identity_drift(mutation, message: str) -> None:
    package = _package()
    mutation(package)
    with pytest.raises(ValueError, match=message):
        validate_case_profile_package(package, _state())


def test_prune_case_profile_references_preserves_supported_assertion() -> None:
    state = _state()
    state.code_applications.append(
        CodeApplication(
            id="removed-app",
            code_id="ACCESS",
            doc_id="doc-a",
            quote_text="Open access matters.",
        )
    )
    package = _package()
    package.profiles[0].positions[0].application_ids.append("removed-app")
    state.code_applications = [
        application
        for application in state.code_applications
        if application.id != "removed-app"
    ]

    pruned, audit = prune_case_profile_references(package, state)

    assert pruned.profiles[0].positions[0].application_ids == ["app-a"]
    assert audit.touched_assertion_count == 1
    assert audit.removed_reference_count == 1


def test_prune_case_profile_references_rejects_unsupported_assertion() -> None:
    package = _package()
    package.profiles[0].positions[0].application_ids = ["removed-app"]

    with pytest.raises(ValueError, match="lost its entire evidence basis"):
        prune_case_profile_references(package, _state())
