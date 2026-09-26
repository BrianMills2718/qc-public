"""Deterministic identity binding for already-asserted code relationships.

This module never decides whether a semantic relationship exists. It only links
an LLM-produced evidence string to an existing endpoint application when the
identity match is exact, unique, and still source-verifiable.
"""

from __future__ import annotations

from qc_clean.core.grounding import quote_hash
from qc_clean.schemas.domain import CodeApplication, CodeRelationship, Document


def bind_relationship_evidence_applications(
    relationships: list[CodeRelationship],
    applications: list[CodeApplication],
    documents: list[Document],
) -> None:
    """Attach exact unique verified endpoint applications in place."""
    documents_by_id = {document.id: document for document in documents}
    for relationship in relationships:
        endpoint_ids = {
            relationship.source_code_id,
            relationship.target_code_id,
        }
        bound = set(relationship.evidence_application_ids)
        endpoint_apps = [
            application
            for application in applications
            if application.code_id in endpoint_ids
        ]
        for evidence_text in relationship.evidence:
            candidates = [
                application
                for application in endpoint_apps
                if application.quote_text.strip() == evidence_text.strip()
            ]
            if len(candidates) != 1:
                continue
            candidate = candidates[0]
            if _is_source_verified(candidate, documents_by_id):
                bound.add(candidate.id)
        relationship.evidence_application_ids = sorted(bound)


def _is_source_verified(
    application: CodeApplication,
    documents_by_id: dict[str, Document],
) -> bool:
    document = documents_by_id.get(application.doc_id)
    if (
        document is None
        or application.start_char is None
        or application.end_char is None
        or application.quote_hash is None
        or application.start_char < 0
        or application.end_char <= application.start_char
        or application.end_char > len(document.content)
    ):
        return False
    source_text = document.content[application.start_char : application.end_char]
    return (
        source_text == application.quote_text
        and quote_hash(document.content, application.start_char, application.end_char)
        == application.quote_hash
    )
