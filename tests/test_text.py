"""Tests des nombres à la française (qhse.text)."""

from qhse.text import fr, fr_p, k_euros


def test_fr_thousands_and_decimal_comma():
    assert fr(1234.5) == "1 234,5"
    assert fr(1234567.891, 2) == "1 234 567,89"


def test_fr_sign_and_unit():
    assert fr(0.153, 0, sign=True, unit=" %") == "+0 %"
    assert fr(-2.25, 2, unit=" µm") == "-2,25 µm"


def test_fr_p_never_zero():
    assert fr_p(0.0004) == "< 0,001"
    assert fr_p(0.0123) == "0,012"
    assert fr_p(0.42) == "0,420"


def test_k_euros():
    assert k_euros(29381) == "29,4 k€"
    assert k_euros(279_000) == "279,0 k€"
