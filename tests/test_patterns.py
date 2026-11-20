import pytest

from import_entry.patterns import detect_pattern_type, extract_entry_number, normalize_entry_number


@pytest.mark.parametrize(
    "text, expected",
    [
        ("IMPORT ENTRY A013 0-6708-13029 page 1", "A013 0-6708-13029"),
        ("IMPORT ENTRY A0030680210966 page 1", "A0030680210966"),
        ("no entry number here", None),
        ("", None),
        (None, None),
    ],
)
def test_extract_entry_number(text, expected):
    assert extract_entry_number(text) == expected


def test_both_formats_normalise_to_digits_only_key():
    assert normalize_entry_number("A013 0-6708-13029") == "A01306708" + "13029"
    assert normalize_entry_number("A0030680210966") == "A0030680210966"
    assert normalize_entry_number(None) is None


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("A013 0-6708-13029", "with_sep"),
        ("A0030680210966", "no_sep"),
        ("garbage", None),
        (None, None),
        (float("nan"), None),  # what pandas gives for an unmatched lookup
    ],
)
def test_detect_pattern_type_never_guesses(raw, expected):
    assert detect_pattern_type(raw) == expected
