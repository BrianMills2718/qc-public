from qc_clean.core.thematic_atomicity_audit import _length_summary


def test_length_summary_is_deterministic_and_empty_safe() -> None:
    assert _length_summary([]) == {
        "count": 0,
        "total_chars": 0,
        "min": None,
        "p50": None,
        "p90": None,
        "max": None,
    }
    assert _length_summary([2, 10, 4, 20, 8]) == {
        "count": 5,
        "total_chars": 44,
        "min": 2,
        "p50": 8,
        "p90": 10,
        "max": 20,
    }
