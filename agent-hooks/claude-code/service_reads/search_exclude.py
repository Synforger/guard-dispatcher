"""Narrows a search that would read inside an area the session may not read: one term for each of
those areas' channels is added to the call's input, so the search leaves them out.

Called by area-guard.py when it is about to refuse a call for what it reads; it hands the answer to
Claude Code as the call's new input. Judged from the lines of the areas' `reads.txt` and the call
alone. Whenever the narrowed call cannot be known to stay out of those areas there is no answer,
and the refusal stands.
"""

from __future__ import annotations

import re
import unicodedata
from typing import NamedTuple

from service_reads import rules

#: An `exclude` line as the scan reads it (`kept_excludes`): (destination pattern, the areas the line
#: may leave out, the argument the terms go into, the term with one `{<condition of a read line>}`).
Exclusion = tuple[str, frozenset[str], str, str]

#: The terms the real search was seen to keep to in one call.
TERMS_TRIED = 5
#: The most terms one call is given: past twice what was tried, nothing says they all hold.
MAX_TERMS = 2 * TERMS_TRIED
#: A value a term can name: one channel written out, no glob and no list.
PLAIN_VALUE = re.compile(r"[A-Za-z0-9_-]+")
#: The arguments, besides `keywords` and the one the terms go into, that choose no conversation or
#: only narrow which are looked at. Any other (a channel the search leans to, a question in free
#: words) could bring back what is left out.
HARMLESS_ARGUMENTS = frozenset({
    "after", "before", "channel_types", "content_types", "cursor", "include_bots", "include_context",
    "limit", "max_context_length", "only_my_channels", "response_format", "sort", "sort_dir"})
#: A word the call may already have where the terms go: a modifier that picks by sender, kind or
#: time. Anything else (a channel, `OR`, a bracket, a quote left open) could undo the terms after it.
KEPT_WORD = re.compile(r"-?(?:from|with|creator|has|hasmy|is|before|after|on|during):[\w.@<>:+-]+")
#: What a keyword may not hold: a channel (`in:`, `-in:`), a bracket, a bar or a quote.
KEYWORD_SYNTAX = re.compile(r"""in:|[()|"'“”‘’]""")
#: Words that join or turn around what stands beside them.
OPERATORS = frozenset({"or", "and", "not", "-"})
#: What a narrowed search is told to answer in, whatever the call asked for: the form that gives each
#: result's channel by id, which the check after the call needs (narrowed_after.py).
ANSWER_FORM = {"response_format": "detailed"}


class Narrowed(NamedTuple):
    """A call's input with the terms added and the answer's form set, and what was added to which
    argument."""

    arguments: dict
    argument: str
    added: str


def narrowed(exclusions: list[Exclusion], lines: list[rules.Line], destination: str, arguments: dict,
             readable: set[str], beyond: set[str]) -> Narrowed | None:
    """The call to `destination` narrowed to stay out of every area in `beyond`, or None when that
    cannot be told. The channels of the areas in `readable`, which the session may read, stay in."""
    for pattern, covered, argument, term in exclusions:
        if rules.matches(destination, pattern) and beyond <= covered:
            break
    else:
        return None
    if set(arguments) - HARMLESS_ARGUMENTS - {"keywords", argument}:
        return None
    given = arguments.get(argument, "")
    if not (_plain_keywords(arguments.get("keywords", [])) and _kept_words(given)):
        return None
    terms = _terms(term, lines, destination, readable, beyond)
    if terms is None:
        return None
    changed = {**arguments, argument: " ".join([*given.split(), *terms]), **ANSWER_FORM}
    return Narrowed(changed, argument, " ".join(terms))


def _plain_keywords(keywords: object) -> bool:
    """Whether the keywords are words to look for and nothing the search reads as its own syntax."""
    if not isinstance(keywords, list) or not all(isinstance(keyword, str) for keyword in keywords):
        return False
    folded = [unicodedata.normalize("NFKC", keyword).casefold() for keyword in keywords]
    return not any(KEYWORD_SYNTAX.search(keyword) or OPERATORS & set(keyword.split()) for keyword in folded)


def _kept_words(given: object) -> bool:
    return isinstance(given, str) and all(KEPT_WORD.fullmatch(word) for word in given.split())


def _terms(term: str, lines: list[rules.Line], destination: str, readable: set[str],
           beyond: set[str]) -> list[str] | None:
    """A term for each channel the lines place in an area outside `readable`. None when they cannot
    leave all of `beyond` out: a channel that is not written out (a glob, a list), an area with no
    channel or with channels no line names, or more terms than MAX_TERMS."""
    before, _, rest = term.partition("{")
    key, _, after = rest.partition("}")
    values: list[str] = []
    named: set[str] = set()
    for _, area, conditions in lines:
        if area in readable:
            continue
        for name, shape in conditions:
            if name != key:
                continue
            if not PLAIN_VALUE.fullmatch(shape):
                return None
            values.append(shape)
            named.add(area)
    values = list(dict.fromkeys(values))
    if not beyond <= named or len(values) > MAX_TERMS:
        return None
    if any(_takes_the_rest(area, lines, key, destination) for area in beyond):
        return None
    return [f"{before}{value}{after}" for value in values]


def _takes_the_rest(area: str, lines: list[rules.Line], key: str, destination: str) -> bool:
    """Whether `area` holds channels no line names, which leaving out the named ones would keep in:
    a line of it with no conditions covers a tool where the lines tell channels apart, or is one
    of those tools and not the search being narrowed."""
    apart = [pattern for pattern, _, conditions in lines if any(name == key for name, _ in conditions)]
    rests = [pattern for pattern, owner, conditions in lines if owner == area and not conditions]
    return any(rules.matches(told, rest) or (rules.matches(rest, told) and not rules.matches(destination, rest))
               for rest in rests for told in apart)
