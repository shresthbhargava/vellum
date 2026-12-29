"""Wording stored report data for people."""

import re
from datetime import datetime, timezone

# What the extraction step writes when the idea has no name.
_NO_NAME = {"", "not specified", "unspecified", "n/a"}
_DETERMINER = re.compile(r"(?:an?|the|my|our|some|all|more)\s", re.IGNORECASE)
_VOWEL_SOUND = re.compile(r"(?!(?:user|uni|eu|one))[aeiou]", re.IGNORECASE)


def real_name(name: str | None) -> str:
    """The startup's name, or "" when none was given."""
    name = (name or "").strip()
    return "" if name.lower().rstrip(".") in _NO_NAME else name


def utc_iso(moment: datetime | None) -> str | None:
    """The database stores UTC without saying so; browsers then read it as local time."""
    return moment.replace(tzinfo=timezone.utc).isoformat() if moment else None


def story_view(story: dict) -> dict:
    """Models vary the wording of story parts. Make "As {as_a}, I want {i_want}, so that {so_that}" read well."""
    who = str(story.get("as_a") or "").strip()
    if who and not _DETERMINER.match(who):
        who = f"{'an' if _VOWEL_SOUND.match(who) else 'a'} {who}"

    want = str(story.get("i_want") or "").strip().rstrip(".")
    if want and not want.lower().startswith("to ") and not _DETERMINER.match(want):
        # Keep capitals that belong to the word, as in "SMS".
        want = f"to {want if want[1:2].isupper() else want[0].lower() + want[1:]}"

    benefit = re.sub(r"^so that\s+", "", str(story.get("so_that") or "").strip(), flags=re.IGNORECASE)
    return {**story, "as_a": who, "i_want": want, "so_that": benefit.rstrip(".")}
