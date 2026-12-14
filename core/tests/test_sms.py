from datetime import date

import pytest

from bish_core.sms import Command, ParseError, needs_confirmation, parse, sms_segments


@pytest.mark.parametrize("text", ["AV 12", "av 12", "AV12", "av:12", "AV 12 vials", "ASV 12",
                                  "antivenom 12", "एभी १२", "  AV   12  "])
def test_av_variants(text):
    p = parse(text)
    assert p.command is Command.AV and p.qty == 12 and p.product is None


def test_av_with_product():
    p = parse("AV 12 PSV")
    assert p.qty == 12 and p.product == "PSV"


def test_recv_parses_lot_and_month_end_expiry():
    p = parse("RECV 40 B2311 EXP 0927")
    assert (p.command, p.qty, p.lot, p.expiry) == (Command.RECV, 40, "B2311", date(2027, 9, 30))


def test_recv_rejects_bad_month():
    assert isinstance(parse("RECV 40 B2311 EXP 1327"), ParseError)


def test_alias_never_rewrites_lot_numbers():
    # a substring replace would have turned ASV2311 into AV2311
    p = parse("RECV 10 ASV2311 EXP 0128")
    assert p.lot == "ASV2311"


def test_used_out_need_temp():
    assert parse("USED 4").qty == 4
    assert parse("USED 4 B2311").lot == "B2311"
    o = parse("OUT 10 TO KAI-07")
    assert (o.command, o.qty, o.target) == (Command.OUT, 10, "KAI-07")
    assert parse("NEED 20").command is Command.NEED
    assert parse("TEMP FAIL").temp_ok is False
    assert parse("temp ok").temp_ok is True


def test_snake_keeps_place_text():
    p = parse("SNAKE Tikapur")
    assert p.command is Command.SNAKE and p.place == "Tikapur"


@pytest.mark.parametrize("text", ["", "AV", "AV twelve", "FOO 3", "OUT 10 KAI", "AV 12 13", "STATUS now",
                                  "AV 99999"])
def test_rejections(text):
    assert isinstance(parse(text), ParseError)


def test_plausibility():
    assert needs_confirmation(120, historical_max=30)
    assert not needs_confirmation(50, historical_max=30)
    assert needs_confirmation(500, historical_max=None)      # new facility: national cap
    assert not needs_confirmation(40, historical_max=None)


def test_segments():
    assert sms_segments("a" * 160) == 1
    assert sms_segments("a" * 161) == 2
    assert sms_segments("क" * 70) == 1
    assert sms_segments("क" * 71) == 2
