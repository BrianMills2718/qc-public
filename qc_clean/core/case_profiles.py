"""Evidence-grounded per-document case profiles."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.core.prompting import format_untrusted_data_block
from qc_clean.schemas.domain import ProjectState


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CaseProfileAssertion(_StrictModel):
    """One bounded interpretation with exact application identity."""

    text: str = Field(min_length=1, max_length=500)
    application_ids: list[str] = Field(
        min_length=1,
        max_length=8,
        description="Exact application UUIDs, never CODE_ID values",
    )

    @model_validator(mode="after")
    def require_unique_references(self) -> "CaseProfileAssertion":
        if len(self.application_ids) != len(set(self.application_ids)):
            raise ValueError("Case-profile assertion application IDs must be unique")
        return self


class CaseProfile(_StrictModel):
    """One source-document case interpreted under the run's analytic goal."""

    document_id: str = Field(min_length=1)
    overview: str = Field(min_length=1, max_length=1200)
    positions: list[CaseProfileAssertion] = Field(min_length=2, max_length=5)
    tensions: list[CaseProfileAssertion] = Field(default_factory=list, max_length=3)


class CaseProfilePackage(_StrictModel):
    """Hash-bound semantic artifact generated for one frozen analysis run."""

    schema_version: Literal[1] = 1
    analytic_goal_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    model_name: str = Field(min_length=1)
    generated_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    profiles: list[CaseProfile] = Field(min_length=1)


class CaseProfileEvidenceRead(_StrictModel):
    application_id: str
    code_id: str
    code_name: str
    quote_text: str
    speaker: str | None
    start_char: int | None
    emphasis: list[tuple[int, int, str]]


class CaseProfileAssertionRead(_StrictModel):
    assertion_id: str
    text: str
    codes: list[tuple[str, str]]
    evidence: list[CaseProfileEvidenceRead]


class CaseProfileRead(_StrictModel):
    document_id: str
    document_name: str
    overview: str
    emphasized_codes: list[tuple[str, str]]
    positions: list[CaseProfileAssertionRead]
    tensions: list[CaseProfileAssertionRead]


class CaseProfilesRead(_StrictModel):
    schema_version: Literal[1] = 1
    analytic_goal_sha256: str
    model_name: str
    profiles: list[CaseProfileRead]


class CaseProfileReferencePruneAudit(_StrictModel):
    """Accounting for deterministic removal of unavailable evidence IDs."""

    assertion_count: int = Field(ge=0)
    touched_assertion_count: int = Field(ge=0)
    removed_reference_count: int = Field(ge=0)


def prune_case_profile_references(
    package: CaseProfilePackage,
    state: ProjectState,
) -> tuple[CaseProfilePackage, CaseProfileReferencePruneAudit]:
    """Remove unavailable application IDs without rewriting semantic prose.

    An assertion must retain at least one original reference. If source-role
    projection removes its entire evidence basis, the package requires a new
    semantic review and this operation fails instead of preserving unsupported
    text.
    """

    valid_application_ids = {application.id for application in state.code_applications}
    touched = 0
    removed = 0
    assertion_count = 0
    profiles = []
    for profile in package.profiles:
        updates: dict[str, list[CaseProfileAssertion]] = {}
        for field_name in ("positions", "tensions"):
            assertions = []
            for assertion in getattr(profile, field_name):
                assertion_count += 1
                retained_ids = [
                    application_id
                    for application_id in assertion.application_ids
                    if application_id in valid_application_ids
                ]
                removed_here = len(assertion.application_ids) - len(retained_ids)
                if removed_here:
                    touched += 1
                    removed += removed_here
                if not retained_ids:
                    raise ValueError(
                        f"Case-profile assertion in {profile.document_id} lost its "
                        "entire evidence basis"
                    )
                assertions.append(
                    assertion.model_copy(update={"application_ids": retained_ids})
                )
            updates[field_name] = assertions
        profiles.append(profile.model_copy(update=updates))
    pruned = package.model_copy(update={"profiles": profiles})
    validate_case_profile_package(pruned, state)
    return pruned, CaseProfileReferencePruneAudit(
        assertion_count=assertion_count,
        touched_assertion_count=touched,
        removed_reference_count=removed,
    )


def validate_case_profile_package(
    package: CaseProfilePackage,
    state: ProjectState,
    *,
    require_complete: bool = True,
) -> None:
    """Fail closed when semantic references do not match the frozen state."""
    documents = {document.id: document for document in state.corpus.documents}
    applications = {application.id: application for application in state.code_applications}
    profile_ids = [profile.document_id for profile in package.profiles]
    if len(profile_ids) != len(set(profile_ids)):
        raise ValueError("Case-profile package contains duplicate documents")
    unknown_documents = set(profile_ids) - set(documents)
    if unknown_documents:
        raise ValueError(
            "Case-profile package contains unknown documents: "
            + ", ".join(sorted(unknown_documents))
        )
    if require_complete and set(profile_ids) != set(documents):
        missing = set(documents) - set(profile_ids)
        raise ValueError(
            "Case-profile package does not cover every source document: "
            + ", ".join(sorted(missing))
        )
    for profile in package.profiles:
        for assertion in [*profile.positions, *profile.tensions]:
            for application_id in assertion.application_ids:
                application = applications.get(application_id)
                if application is None:
                    raise ValueError(
                        f"Case profile {profile.document_id} cites unknown application "
                        f"{application_id}"
                    )
                if application.doc_id != profile.document_id:
                    raise ValueError(
                        f"Case profile {profile.document_id} cites cross-document "
                        f"application {application_id}"
                    )


def project_case_profiles(
    package: CaseProfilePackage, state: ProjectState
) -> CaseProfilesRead:
    """Resolve trusted source text after validating model-owned identities."""
    validate_case_profile_package(package, state)
    documents = {document.id: document for document in state.corpus.documents}
    codes = {code.id: code.name for code in state.codebook.codes if not code.deprecated}
    applications = {application.id: application for application in state.code_applications}

    def assertion_read(
        assertion: CaseProfileAssertion, *, assertion_id: str
    ) -> CaseProfileAssertionRead:
        return CaseProfileAssertionRead(
            assertion_id=assertion_id,
            text=assertion.text,
            codes=[
                (code_id, codes[code_id])
                for code_id in dict.fromkeys(
                    applications[application_id].code_id
                    for application_id in assertion.application_ids
                )
            ],
            evidence=[
                CaseProfileEvidenceRead(
                    application_id=application_id,
                    code_id=applications[application_id].code_id,
                    code_name=codes[applications[application_id].code_id],
                    quote_text=applications[application_id].quote_text,
                    speaker=applications[application_id].speaker,
                    start_char=applications[application_id].start_char,
                    emphasis=[
                        (item.start_char, item.end_char, item.exact_text)
                        for item in applications[application_id].emphasis
                    ],
                )
                for application_id in assertion.application_ids
            ],
        )

    return CaseProfilesRead(
        analytic_goal_sha256=package.analytic_goal_sha256,
        model_name=package.model_name,
        profiles=[
            CaseProfileRead(
                document_id=profile.document_id,
                document_name=documents[profile.document_id].name,
                overview=profile.overview,
                emphasized_codes=[
                    (code_id, codes[code_id])
                    for code_id in dict.fromkeys(
                        code_id
                        for assertion in [*profile.positions, *profile.tensions]
                        for code_id in (
                            applications[application_id].code_id
                            for application_id in assertion.application_ids
                        )
                    )
                ],
                positions=[
                    assertion_read(
                        item,
                        assertion_id=f"case:{profile.document_id}:position:{index}",
                    )
                    for index, item in enumerate(profile.positions, start=1)
                ],
                tensions=[
                    assertion_read(
                        item,
                        assertion_id=f"case:{profile.document_id}:tension:{index}",
                    )
                    for index, item in enumerate(profile.tensions, start=1)
                ],
            )
            for profile in package.profiles
        ],
    )


def build_case_profile_prompt(state: ProjectState, document_id: str) -> str:
    """Build one bounded case prompt from verified coding applications."""
    document = state.corpus.get_document(document_id)
    if document is None:
        raise ValueError(f"Unknown case-profile document: {document_id}")
    code_names = {code.id: code.name for code in state.codebook.codes if not code.deprecated}
    grouped: dict[tuple[int | None, int | None, str], list] = defaultdict(list)
    for application in state.code_applications:
        if application.doc_id == document_id:
            grouped[(application.start_char, application.end_char, application.quote_text)].append(
                application
            )
    if not grouped:
        raise ValueError(f"Document has no verified coding applications: {document_id}")
    evidence_rows = []
    for index, (_, applications) in enumerate(
        sorted(grouped.items(), key=lambda item: (item[0][0] is None, item[0][0] or 0)),
        start=1,
    ):
        refs = "\n".join(
            f"APPLICATION_ID: {application.id} | CODE_ID: {application.code_id} | CODE_NAME: {code_names[application.code_id]}"
            for application in applications
        )
        evidence_rows.append(
            f"SOURCE UNIT {index}\n{refs}\nTEXT:\n{applications[0].quote_text}"
        )
    goal = state.last_run_analytic_goal.goal if state.last_run_analytic_goal else state.config.analytic_goal
    goal_text = goal.model_dump_json(indent=2) if goal is not None else "No explicit analytic goal supplied."
    evidence = format_untrusted_data_block(
        f"Verified coded evidence for {document.name}", "\n\n".join(evidence_rows)
    )
    return f"""Create one evidence-grounded case profile for the exact source document below.

DOCUMENT_ID (copy exactly): {document.id}
DOCUMENT_NAME: {document.name}

ANALYTIC GOAL:
{goal_text}

RULES:
1. Return document_id exactly as supplied.
2. Write a concise overview of this case under the analytic goal.
3. Return 2-5 atomic positions: what this interviewee claims, values, practices, contests, or experiences.
4. Return up to 3 genuine internal tensions or qualifications; use an empty list if none are evidenced.
5. Every position and tension must cite one or more exact APPLICATION_ID values.
6. Use only supplied application IDs. Code identity is resolved from those applications; do not return separate code IDs. Do not quote or reconstruct source text in the output.
7. Do not infer consensus, prevalence, identity, demographics, or facts outside this one document.

{evidence}
"""


def case_profile_output_schema(state: ProjectState, document_id: str) -> type[BaseModel]:
    """Create a provider schema whose IDs are restricted to this exact case."""
    application_ids = tuple(
        application.id
        for application in state.code_applications
        if application.doc_id == document_id
    )
    if not application_ids:
        raise ValueError(f"Document has no case-profile applications: {document_id}")
    allowed_application_id = Literal.__getitem__(application_ids)
    allowed_document_id = Literal.__getitem__((document_id,))

    class BoundedAssertion(_StrictModel):
        text: str = Field(min_length=1, max_length=500)
        application_ids: list[allowed_application_id] = Field(  # type: ignore[valid-type]
            min_length=1,
            max_length=8,
            description="Select only exact application IDs from the supplied source units",
        )

        @model_validator(mode="after")
        def require_unique_applications(self) -> "BoundedAssertion":
            if len(self.application_ids) != len(set(self.application_ids)):
                raise ValueError("Case-profile application IDs must be unique")
            return self

    class BoundedCaseProfile(_StrictModel):
        document_id: allowed_document_id  # type: ignore[valid-type]
        overview: str = Field(min_length=1, max_length=1200)
        positions: list[BoundedAssertion] = Field(min_length=2, max_length=5)
        tensions: list[BoundedAssertion] = Field(default_factory=list, max_length=3)

    BoundedCaseProfile.__name__ = "BoundedCaseProfile"
    return BoundedCaseProfile
