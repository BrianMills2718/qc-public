import hashlib

from qc_clean.core.relationship_evidence import bind_relationship_evidence_applications
from qc_clean.schemas.domain import CodeApplication, CodeRelationship, Document


def _application(
    application_id: str,
    code_id: str,
    quote: str,
    start: int,
    *,
    valid: bool = True,
) -> CodeApplication:
    return CodeApplication(
        id=application_id,
        code_id=code_id,
        doc_id="doc",
        quote_text=quote,
        start_char=start,
        end_char=start + len(quote),
        quote_hash=hashlib.sha256(quote.encode()).hexdigest() if valid else "wrong",
    )


def test_binds_only_exact_unique_verified_endpoint_application():
    document = Document(id="doc", name="Interview", content="alpha beta gamma")
    applications = [
        _application("source", "A", "alpha", 0),
        _application("target", "B", "beta", 6),
        _application("other-code", "C", "gamma", 11),
    ]
    relationship = CodeRelationship(
        source_code_id="A",
        target_code_id="B",
        evidence=["alpha", "gamma", "Beta"],
    )

    bind_relationship_evidence_applications(
        [relationship],
        applications,
        [document],
    )

    assert relationship.evidence_application_ids == ["source"]


def test_ambiguous_paraphrased_and_corrupt_evidence_remain_unanchored():
    document = Document(id="doc", name="Interview", content="alpha beta gamma")
    cases = [
        (
            "ambiguous",
            [_application("one", "A", "alpha", 0), _application("two", "B", "alpha", 0)],
            "alpha",
        ),
        ("paraphrase", [_application("one", "A", "alpha", 0)], "alpha idea"),
        ("corrupt", [_application("one", "A", "alpha", 0, valid=False)], "alpha"),
    ]
    for _, applications, evidence in cases:
        relationship = CodeRelationship(
            source_code_id="A",
            target_code_id="B",
            evidence=[evidence],
        )
        bind_relationship_evidence_applications(
            [relationship],
            applications,
            [document],
        )
        assert relationship.evidence_application_ids == []
