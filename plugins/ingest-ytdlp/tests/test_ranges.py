from fractions import Fraction

from ingest_plugin import ranges


def test_file_range_gets_handles_for_widening_later():
    assert ranges(Fraction(65), Fraction(110)) == {"in_ms": 55000, "out_ms": 120000, "trim_in_ms": 65000,
                                                   "trim_out_ms": 110000}  # fmt: skip


def test_handles_stop_at_the_file_start():
    assert ranges(Fraction(4), Fraction(30))["in_ms"] == 0
    assert ranges(None, None) == {"in_ms": 0, "out_ms": None, "trim_in_ms": None, "trim_out_ms": None}


def test_downloaded_section_is_relative_to_its_start():
    # moment 1:02:30-1:03:15 downloaded as 1:02:20-1:03:25: the reel starts 10 s into the file
    r = ranges(Fraction(3750), Fraction(3795), origin=Fraction(3740))
    assert (r["trim_in_ms"], r["trim_out_ms"]) == (10000, 55000)
