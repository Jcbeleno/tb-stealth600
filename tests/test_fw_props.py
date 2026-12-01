"""CA1 (optional extra): properties of the version parser/comparator. Hypothesis is not installed nor required."""
import pytest

hypothesis = pytest.importorskip("hypothesis")  # Arch/CachyOS: sudo pacman -S python-hypothesis
from hypothesis import given, strategies as st  # noqa: E402

import tb600_fw as fw  # noqa: E402

parts = st.lists(st.integers(min_value=0, max_value=99999), min_size=1, max_size=4)
dotted = parts.map(lambda p: ".".join(map(str, p)))


@given(parts)
def test_ca1_parse_round_trip(p):
    assert fw.parse_version(".".join(map(str, p))) == tuple(p)


@given(dotted, dotted)
def test_ca1_compare_antisymmetric(a, b):
    ab, ba = fw.compare(a, b), fw.compare(b, a)
    assert (ab, ba) in {("update", "newer_installed"), ("newer_installed", "update"), ("current", "current")}


@given(dotted)
def test_ca1_trailing_zeros_do_not_matter(a):
    assert fw.compare(a, a) == "current"
    assert fw.compare(a, a + ".0") == "current"


@given(dotted, dotted, dotted)
def test_ca1_compare_transitive(a, b, c):
    if fw.compare(a, b) == "update" and fw.compare(b, c) == "update":
        assert fw.compare(a, c) == "update"
