import pytest

from import_entry.paging import build_page_print, format_page_print, page_for_line


@pytest.mark.parametrize(
    "line, pattern, page",
    [
        # with_sep: 2 items on page 1, then 5 per page
        (1, "with_sep", 1),
        (2, "with_sep", 1),
        (3, "with_sep", 2),
        (7, "with_sep", 2),
        (8, "with_sep", 3),
        (16, "with_sep", 4),
        (17, "with_sep", 4),
        (105, "with_sep", 22),
        # no_sep: 3 items on page 1, then 6 per page
        (3, "no_sep", 1),
        (4, "no_sep", 2),
        (5, "no_sep", 2),
        (6, "no_sep", 2),
        (9, "no_sep", 2),
        (10, "no_sep", 3),
    ],
)
def test_page_for_line(line, pattern, page):
    assert page_for_line(line, pattern) == page


def test_rejects_bad_input():
    with pytest.raises(ValueError):
        page_for_line(0, "with_sep")
    with pytest.raises(ValueError):
        page_for_line(5, "third_template")


@pytest.mark.parametrize(
    "position, page_count, expected",
    [
        (1, 2, "1"),  # (1, 1, 1): all adjacent duplicates collapse
        (2, 2, "1,2,1"),  # only *consecutive* duplicates are dropped (original behaviour)
        (22, 68, "1,22,67"),
        (4, 6, "1,4,5"),
        (1, 4, "1,3"),
        (2, 4, "1,2,3"),
    ],
)
def test_page_print_string(position, page_count, expected):
    assert format_page_print(build_page_print(position, page_count)) == expected
