from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone


@dataclass(frozen=True)
class DateEstimate:
    label: str
    confidence: str
    year: int | None
    month: int | None
    source: str = "calibrated_id_estimate"


ANCHORS: tuple[tuple[int, date], ...] = (
    (100000, date(2013, 8, 1)),
    (1000000, date(2013, 11, 1)),
    (10000000, date(2014, 3, 1)),
    (50000000, date(2014, 12, 1)),
    (100000000, date(2015, 7, 1)),
    (500000000, date(2016, 11, 1)),
    (1000000000, date(2017, 11, 1)),
    (1500000000, date(2018, 9, 1)),
    (2000000000, date(2019, 6, 1)),
    (3000000000, date(2020, 11, 1)),
    (4000000000, date(2021, 8, 1)),
    (5000000000, date(2022, 5, 1)),
    (6000000000, date(2023, 2, 1)),
    (6500000000, date(2023, 8, 1)),
    (7000000000, date(2024, 2, 1)),
    (7400000000, date(2024, 8, 1)),
    (7800000000, date(2025, 2, 1)),
    (8050000000, date(2025, 10, 1)),
    (8150000000, date(2026, 2, 1)),
    (8260000000, date(2026, 5, 1)),
    (8350000000, date(2026, 6, 1)),
)


def _to_ordinal(value: date) -> int:
    return value.toordinal()


def _from_ordinal(value: float) -> date:
    return date.fromordinal(round(value))


def estimate_registration_date(user_id: int | None, correction: dict | None = None) -> DateEstimate:
    if not user_id or user_id <= 0:
        return DateEstimate("Unknown", "unknown", None, None)

    if correction and correction.get("year") and correction.get("month"):
        year = int(correction["year"])
        month = int(correction["month"])
        return DateEstimate(f"{date(year, month, 1):%B %Y}", "verified_correction", year, month, "owner_correction")

    anchors = ANCHORS
    if user_id <= anchors[0][0]:
        anchor = anchors[0][1]
        return DateEstimate(f"Before {anchor:%B %Y}", "low", anchor.year, anchor.month)
    if user_id >= anchors[-1][0]:
        anchor = anchors[-1][1]
        now = datetime.now(timezone.utc).date()
        if anchor > now:
            anchor = now.replace(day=1)
        return DateEstimate(f"{anchor:%B %Y} or later", "low", anchor.year, anchor.month)

    previous_id, previous_date = anchors[0]
    for next_id, next_date in anchors[1:]:
        if previous_id <= user_id <= next_id:
            span = next_id - previous_id
            progress = (user_id - previous_id) / span if span else 0
            estimated = _from_ordinal(_to_ordinal(previous_date) + progress * (_to_ordinal(next_date) - _to_ordinal(previous_date)))
            confidence = "high" if span <= 150000000 else "medium"
            return DateEstimate(f"{estimated:%B %Y}", confidence, estimated.year, estimated.month)
        previous_id, previous_date = next_id, next_date

    return DateEstimate("Unknown", "unknown", None, None)
