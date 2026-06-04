from userinfobot.registration import estimate_registration_date


def test_known_2026_range_estimates_may_2026():
    estimate = estimate_registration_date(8265364068)

    assert estimate.year == 2026
    assert estimate.month == 5
    assert "May 2026" in estimate.label


def test_owner_correction_wins():
    estimate = estimate_registration_date(1234567890, {"year": 2024, "month": 7})

    assert estimate.label == "July 2024"
    assert estimate.confidence == "verified_correction"


def test_unknown_for_missing_id():
    estimate = estimate_registration_date(None)

    assert estimate.label == "Unknown"
    assert estimate.confidence == "unknown"
