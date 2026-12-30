import datetime

from apps.samples import rules


def test_the_old_catalogue_is_kept() -> None:
    assert rules.TESTDEF["proctor"].standard == "ASTM D1557-12(2021)"
    assert rules.TESTDEF["atter"].standard == "ASTM D4318-26"
    assert rules.TESTDEF["chem"].standard == "—"
    assert len(rules.TESTDEF) == 13
    assert rules.SAMPTYPE["soil"].default == ("sieve", "atter", "proctor")
    assert rules.SAMPTYPE["abc"].default == ("sieve", "atter", "proctor", "cbr")
    assert rules.SAMPTYPE["sand"].optional == (
        "sandeq",
        "thermal",
        "elec",
        "chem",
        "organic",
    )
    assert rules.SAMPTYPE["aggregate"].default == ("sieve", "cbr")


def test_abc_and_aggregate_share_the_ag_counter() -> None:
    assert rules.counter_key("abc") == rules.counter_key("aggregate") == "SAMPLE:AG"
    assert rules.counter_key("soil") == "SAMPLE:SL"
    assert rules.counter_key("sand") == "SAMPLE:SA"


def test_photo_minimum_and_disposal_date() -> None:
    assert rules.min_photos("client") == 1
    assert rules.min_photos("tech") == 2
    assert rules.dispose_on(datetime.date(2026, 12, 25)) == datetime.date(2027, 1, 9)


def test_unknown_test_keeps_its_key() -> None:
    assert rules.label_of("sieve") == "Sieve Analysis — غربلة"
    assert rules.label_of("zzz") == "zzz"
