import hashlib

from qc_clean.core.thematic_coverage import (
    BoundEvidenceEmphasis,
    BoundThematicEvidenceSpan,
    PrimaryCodingUnit,
)
from qc_clean.schemas.domain import CodeApplication
from scripts.enrich_state_evidence import (
    _full_context_application,
    _speakers_for_context,
)


def test_speakers_for_context_reports_each_source_speaker() -> None:
    content = "Interviewer: Why?\n\nInterviewee 10: Because it matters."
    start = content.index("Why?")

    assert _speakers_for_context(content, start, len(content), "") == (
        "Interviewer and Interviewee 10"
    )


def test_full_context_application_preserves_quote_and_highlights_inside_it() -> None:
    content = (
        "Interviewer: Yeah, it's good to know that you have the feeling it really "
        "should be very early on the Bachelor level.\n\n"
        "Interviewee 10: Yeah, I think so. Not everyone goes into academia, but "
        "it is still important to know this."
    )
    quote_start = content.index("Yeah, it's good")
    quote_text = content[quote_start:]
    original = CodeApplication(
        id="application-1",
        code_id="TRAINING",
        doc_id="interview-a10",
        quote_text=quote_text,
        speaker="Interviewer",
        start_char=quote_start,
        end_char=len(content),
        quote_hash=hashlib.sha256(quote_text.encode()).hexdigest(),
    )
    phrase = "very early on the Bachelor level"
    phrase_start = content.index(phrase)
    span = BoundThematicEvidenceSpan(
        unit_id="unit-1",
        code_id="TRAINING",
        doc_id="interview-a10",
        start_char=phrase_start,
        end_char=phrase_start + len(phrase),
        quote_text=phrase,
        quote_sha256=hashlib.sha256(phrase.encode()).hexdigest(),
        emphasis=(
            BoundEvidenceEmphasis(
                start_char=phrase_start,
                end_char=phrase_start + len(phrase),
                exact_text=phrase,
                exact_hash=hashlib.sha256(phrase.encode()).hexdigest(),
            ),
        ),
    )

    unit = PrimaryCodingUnit(
        unit_id="unit-1",
        doc_id="interview-a10",
        speaker="Interviewer",
        primary_text=quote_text,
        start_char=quote_start,
        end_char=len(content),
    )
    enriched = _full_context_application(original, [span], content, unit)

    assert enriched.id == original.id
    assert enriched.start_char == original.start_char
    assert enriched.end_char == original.end_char
    assert enriched.quote_text == original.quote_text
    assert enriched.quote_hash == original.quote_hash
    assert enriched.speaker == "Interviewer and Interviewee 10"
    assert [item.exact_text for item in enriched.emphasis] == [phrase]
