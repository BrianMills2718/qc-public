import pytest

from qc_clean.core.codebook_diff import codebook_version_diff
from qc_clean.core.codebook_groups import set_mutually_exclusive_groups
from qc_clean.core.manual_coding import record_manual_coding
from qc_clean.schemas.domain import (
    Code, CodeApplication, Codebook, Corpus, Document, HumanCodingDecisionRequest,
    MutuallyExclusiveCodeGroup, MutuallyExclusiveGroupsRequest, ProjectState,
)


def _state():
    return ProjectState(
        corpus=Corpus(documents=[Document(id="d", name="d", content="evidence")]),
        codebook=Codebook(version=1, codes=[Code(id="yes", name="Yes"), Code(id="no", name="No")]),
        code_applications=[CodeApplication(id="a", code_id="yes", doc_id="d", quote_text="evidence", start_char=0, end_char=8, codebook_version=1)],
    )


def test_exclusive_groups_version_codebook_and_block_conflicting_manual_application():
    state = _state()
    set_mutually_exclusive_groups(state, MutuallyExclusiveGroupsRequest(groups=[
        MutuallyExclusiveCodeGroup(id="stance", name="Stance", code_ids=["yes", "no"])
    ]))
    assert state.codebook.version == 2
    assert state.stale_recode_required is True
    with pytest.raises(ValueError, match="mutually exclusive"):
        record_manual_coding(state, HumanCodingDecisionRequest(
            doc_id="d", start_char=0, end_char=8, code_ids=["yes", "no"], disposition="applied", actor="coder", codebook_version=2,
        ))


def test_version_diff_reports_structural_change_and_stale_impact():
    state = _state()
    set_mutually_exclusive_groups(state, MutuallyExclusiveGroupsRequest(groups=[
        MutuallyExclusiveCodeGroup(id="stance", name="Stance", code_ids=["yes", "no"])
    ]))
    diff = codebook_version_diff(state, 1)
    assert diff["from_version"] == 1
    assert diff["to_version"] == 2
    assert diff["stale_application_count"] == 1
