import hashlib

import pytest

from qc_clean.core.evidence_collections import (
    EvidenceCollectionError,
    add_member,
    add_memo,
    archive_collection,
    create_collection,
    verify_collection,
)
from qc_clean.schemas.domain import Code, CodeApplication, Codebook, Corpus, Document, ProjectState


def _state() -> ProjectState:
    document = Document(id="doc", name="source.txt", content="Verified evidence.")
    return ProjectState(
        corpus=Corpus(documents=[document]),
        codebook=Codebook(codes=[Code(id="CODE", name="Code")]),
        code_applications=[CodeApplication(
            id="app", code_id="CODE", doc_id="doc", quote_text=document.content,
            start_char=0, end_char=len(document.content),
            quote_hash=hashlib.sha256(document.content.encode()).hexdigest(),
        )],
    )


def test_collection_retains_verified_evidence_and_researcher_memo():
    state = _state()
    collection = create_collection(state, name="Coordination")

    member = add_member(state, collection_id=collection.id, record_id="app")
    memo = add_memo(state, collection_id=collection.id, title="Note", content="Inspect this.")

    assert member.quote_text == "Verified evidence."
    assert memo.collection_id == collection.id


def test_collection_rejects_corrupt_duplicate_and_archived_membership():
    state = _state()
    collection = create_collection(state, name="Coordination")
    add_member(state, collection_id=collection.id, record_id="app")
    with pytest.raises(EvidenceCollectionError, match="already contains"):
        add_member(state, collection_id=collection.id, record_id="app")
    archive_collection(state, collection.id)
    with pytest.raises(EvidenceCollectionError, match="Archived"):
        add_member(state, collection_id=collection.id, record_id="app")


def test_collection_fails_loudly_when_source_or_offsets_are_corrupt():
    state = _state()
    state.code_applications[0].start_char = -1
    collection = create_collection(state, name="Coordination")

    with pytest.raises(EvidenceCollectionError, match="invalid source offsets"):
        add_member(state, collection_id=collection.id, record_id="app")


def test_active_collection_read_reverifies_saved_member():
    state = _state()
    collection = create_collection(state, name="Coordination")
    add_member(state, collection_id=collection.id, record_id="app")
    state.corpus.documents[0].content = "Modified evidence."

    with pytest.raises(EvidenceCollectionError, match="no longer matches source"):
        verify_collection(state, collection)
