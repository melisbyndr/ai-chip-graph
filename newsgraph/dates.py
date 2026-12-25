"""Resolve a date phrase against the publication day. Returns None when it is not a single day."""
from __future__ import annotations

from datetime import date, timedelta
import re

MONTHS = {name: i for i, names in enumerate(
    ["jan january", "feb february", "mar march", "apr april", "may", "jun june", "jul july",
     "aug august", "sep sept september", "oct october", "nov november", "dec december"], 1)
    for name in names.split()}
_MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))
MONTH_FIRST = re.compile(rf"\b({_MONTH})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s+(\d{{4}})\b)?", re.I)
DAY_FIRST = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MONTH})\b\.?(?:,?\s+(\d{{4}})\b)?", re.I)
ISO = re.compile(r"\b(\d{4})-(\d\d)-(\d\d)\b")
IMMEDIATE = re.compile(r"\b(?:effective immediately|with immediate effect|immediately|today)\b", re.I)
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
WEEKDAY = re.compile(r"\b(" + "|".join(WEEKDAYS) + r")\b", re.I)


def _nearest_year(month: int, day: int, published: date) -> date | None:
    options = []
    for year in (published.year - 1, published.year, published.year + 1):
        try:
            options.append(date(year, month, day))
        except ValueError:
            pass
    return min(options, key=lambda d: abs((d - published).days), default=None)


def resolve(phrase: str, published: date) -> tuple[date, bool] | None:
    """Return (day, year_was_inferred). Months, quarters and ranges are not days."""
    found = set()
    for y, m, d in ISO.findall(phrase):
        found.add((int(y), int(m), int(d)))
    for m, d, y in MONTH_FIRST.findall(phrase):
        found.add((int(y) if y else None, MONTHS[m.lower()], int(d)))
    if not found:
        for d, m, y in DAY_FIRST.findall(phrase):
            found.add((int(y) if y else None, MONTHS[m.lower()], int(d)))
    if len(found) > 1:
        return None
    if found:
        year, month, day = found.pop()
        if year is None:
            resolved = _nearest_year(month, day, published)
            return (resolved, True) if resolved else None
        try:
            return date(year, month, day), False
        except ValueError:
            return None
    weekday = WEEKDAY.search(phrase)
    if weekday:  # News copy uses a bare weekday for the most recent one.
        back = (published.weekday() - WEEKDAYS.index(weekday[1].lower())) % 7
        return published - timedelta(days=back), True
    if IMMEDIATE.search(phrase):
        return published, False
    return None
