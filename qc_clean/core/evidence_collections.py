"""Source-safe researcher evidence collections."""

from __future__ import annotations

import hashlib
from datetime import datetime

from qc_clean.schemas.domain import CollectionMemo, EvidenceCollection, EvidenceCollectionMember, ProjectState


class EvidenceCollectionError(ValueError):
    """Raised when a collection operation cannot preserve source truth."""


def create_collection(state: ProjectState, *, name: str, description: str = "") -> EvidenceCollection:
    if not name.strip():
        raise EvidenceCollectionError("Collection name is required")
    collection = EvidenceCollection(name=name.strip(), description=description.strip())
    state.evidence_collections.append(collection)
    return collection


def add_member(state: ProjectState, *, collection_id: str, record_id: str) -> EvidenceCollectionMember:
    collection = _collection(state, collection_id)
    if collection.archived:
        raise EvidenceCollectionError("Archived collections cannot be changed")
    application = next((item for item in state.code_applications if item.id == record_id), None)
    if application is None:
        raise EvidenceCollectionError(f"Unknown model coding record: {record_id}")
    if application.code_id not in {code.id for code in state.codebook.codes if not code.deprecated}:
        raise EvidenceCollectionError(f"Coding record {record_id!r} references an inactive code")
    document = next((item for item in state.corpus.documents if item.id == application.doc_id), None)
    if document is None or application.start_char is None or application.end_char is None or application.quote_hash is None:
        raise EvidenceCollectionError(f"Coding record {record_id!r} lacks a verified source anchor")
    if (
        application.start_char < 0
        or application.end_char <= application.start_char
        or application.end_char > len(document.content)
    ):
        raise EvidenceCollectionError(f"Coding record {record_id!r} has invalid source offsets")
    source = document.content[application.start_char:application.end_char]
    if source != application.quote_text or hashlib.sha256(source.encode()).hexdigest() != application.quote_hash:
        raise EvidenceCollectionError(f"Coding record {record_id!r} no longer matches source")
    if any(item.source_record_id == record_id and item.code_id == application.code_id for item in collection.members):
        raise EvidenceCollectionError("Collection already contains this coding record")
    member = EvidenceCollectionMember(
        source_record_id=record_id,
        code_id=application.code_id,
        doc_id=application.doc_id,
        start_char=application.start_char,
        end_char=application.end_char,
        quote_text=source,
        quote_hash=application.quote_hash,
        claim_ids=sorted(
            claim.id for claim in state.claims
            if record_id in claim.scope.application_ids
        ),
    )
    collection.members.append(member)
    return member


def archive_collection(state: ProjectState, collection_id: str) -> EvidenceCollection:
    collection = _collection(state, collection_id)
    collection.archived = True
    collection.archived_at = datetime.now().isoformat()
    return collection


def verify_collection(state: ProjectState, collection: EvidenceCollection) -> None:
    """Fail when a retained active collection member no longer matches source."""
    if collection.archived:
        return
    active_codes = {code.id for code in state.codebook.codes if not code.deprecated}
    documents = {document.id: document for document in state.corpus.documents}
    for member in collection.members:
        document = documents.get(member.doc_id)
        if member.code_id not in active_codes or document is None:
            raise EvidenceCollectionError(f"Collection member {member.id!r} has an inactive reference")
        if member.start_char < 0 or member.end_char <= member.start_char or member.end_char > len(document.content):
            raise EvidenceCollectionError(f"Collection member {member.id!r} has invalid source offsets")
        source = document.content[member.start_char:member.end_char]
        if source != member.quote_text or hashlib.sha256(source.encode()).hexdigest() != member.quote_hash:
            raise EvidenceCollectionError(f"Collection member {member.id!r} no longer matches source")


def add_memo(state: ProjectState, *, collection_id: str, title: str, content: str) -> CollectionMemo:
    collection = _collection(state, collection_id)
    if collection.archived or not title.strip() or not content.strip():
        raise EvidenceCollectionError("Active collection, memo title, and memo content are required")
    memo = CollectionMemo(collection_id=collection.id, title=title.strip(), content=content.strip())
    state.collection_memos.append(memo)
    return memo


def _collection(state: ProjectState, collection_id: str) -> EvidenceCollection:
    collection = next((item for item in state.evidence_collections if item.id == collection_id), None)
    if collection is None:
        raise EvidenceCollectionError(f"Unknown evidence collection: {collection_id}")
    return collection
