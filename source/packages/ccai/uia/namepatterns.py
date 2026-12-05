"""
    .. module:: namepatterns
    :platform: Darwin, Linux, Unix, Windows
    :synopsis: The name pattern grammar shared by the element finders and the declarative hints.

    .. moduleauthor:: Myron Walker <myron.walker@gmail.com>
"""

__author__ = "Myron Walker"
__copyright__ = "Copyright 2026, Code Craft AI LLC"
__credits__ = []


from typing import Optional


def match_name_pattern(pattern: str, value: Optional[str]) -> bool:
    """
        Matches a name against a finder pattern:

        * ``~text`` matches names containing *text*
        * ``*text*`` matches names containing *text*
        * ``text*`` matches names starting with *text*
        * ``*text`` matches names ending with *text*
        * anything else must equal the name exactly

        :param pattern: The pattern to match.
        :param value: The name to test; None is treated as an empty name.

        :returns: True when the name matches the pattern.
    """
    name = value if value is not None else ""

    if pattern.startswith('~'):
        rtnval = pattern[1:] in name
    elif len(pattern) >= 2 and pattern.startswith('*') and pattern.endswith('*'):
        rtnval = pattern[1:-1] in name
    elif pattern.endswith('*'):
        rtnval = name.startswith(pattern[:-1])
    elif pattern.startswith('*'):
        rtnval = name.endswith(pattern[1:])
    else:
        rtnval = name == pattern

    return rtnval
