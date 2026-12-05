"""
    Tests for :func:`ccai.uia.namepatterns.match_name_pattern`, the name pattern
    grammar shared by the Linux and macOS finders and the declarative hints.
"""

from ccai import testbase
from ccai.testbase.properties import run_property, st

from ccai.uia.namepatterns import match_name_pattern


def test_contains_patterns():
    """
        ``~text`` and ``*text*`` match names containing *text* (MYT-830).
    """
    testbase.assert_true(match_name_pattern("~Office", "LibreOffice Calc"), "tilde contains")
    testbase.assert_true(match_name_pattern("*Office*", "LibreOffice Calc"), "star contains")
    testbase.assert_false(match_name_pattern("*Writer*", "LibreOffice Calc"), "star missing substring")
    testbase.assert_false(match_name_pattern("~Writer", "LibreOffice Calc"), "tilde missing substring")

    return


def test_prefix_and_suffix_patterns():
    """
        ``text*`` matches a prefix and ``*text`` a suffix; ``*`` matches anything.
    """
    testbase.assert_true(match_name_pattern("Libre*", "LibreOffice Calc"), "prefix")
    testbase.assert_true(match_name_pattern("*Calc", "LibreOffice Calc"), "suffix")
    testbase.assert_true(match_name_pattern("*", "LibreOffice Calc"), "any")
    testbase.assert_false(match_name_pattern("Calc*", "LibreOffice Calc"), "wrong prefix")
    testbase.assert_false(match_name_pattern("*Libre", "LibreOffice Calc"), "wrong suffix")

    return


def test_plain_values_compare_for_equality():
    """
        Values without a leading or trailing pattern character, and a None name,
        are compared exactly.
    """
    alphabet = "abcXYZ019 "

    def check(name: str, pattern: str) -> None:
        testbase.assert_equal(match_name_pattern(pattern, name), name == pattern,
                              "name={!r} pattern={!r}".format(name, pattern))
        return

    run_property(check, max_examples=60,
                 name=st.text(alphabet=alphabet, min_size=0, max_size=4),
                 pattern=st.text(alphabet=alphabet, min_size=0, max_size=4))

    testbase.assert_true(match_name_pattern("", None), "None reads as an empty name")
    testbase.assert_false(match_name_pattern("OK", None), "None never equals a name")

    return
