import pytest
from oenocorpus.licenses import normalize_license, is_admissible, LICENSES, ADMISSIBLE

@pytest.mark.parametrize("raw,expected", [
    ("http://creativecommons.org/licenses/by/4.0", "CC-BY-4.0"),
    ("https://creativecommons.org/licenses/by/4.0/legalcode", "CC-BY-4.0"),
    ("CC BY 4.0", "CC-BY-4.0"),
    ("cc by", "CC-BY-4.0"),
    ("https://creativecommons.org/licenses/by/3.0/", "CC-BY-3.0"),
    ("https://creativecommons.org/licenses/by-nc-nd/4.0/", "CC-BY-NC-ND-4.0"),
    ("cc by-nc", "CC-BY-NC-4.0"),
    ("https://creativecommons.org/publicdomain/zero/1.0/", "CC0-1.0"),
    ("https://www.elsevier.com/tdm/userlicense/1.0/", "unknown"),
    ("", "unknown"),
    (None, "unknown"),
    ("https://creativecommons.org/licenses/by-sa/4.0/", "CC-BY-SA-4.0"),
    ("CC BY-SA 4.0", "CC-BY-SA-4.0"),
    ("https://creativecommons.org/licenses/by-sa/3.0/", "unknown"),
    ("cc by-nd", "CC-BY-ND-4.0"),
    ("CC0", "CC0-1.0"),
    ("cc 0", "CC0-1.0"),
    ("  CC BY 4.0  \n", "CC-BY-4.0"),
    ("CC BY sandbox", "unknown"),
    ("cc by nda", "unknown"),
    ("CC BY–NC–ND 4.0", "unknown"),
    ("CC BY/NC", "unknown"),
    ("CC BY (non-commercial)", "unknown"),
    ("cc by, no derivatives", "unknown"),
    ("CC BY noncommercial", "unknown"),
    ("CC BY noderivs 4.0", "unknown"),
    ("CC BY share alike", "unknown"),
    ("CC BY licence", "CC-BY-4.0"),
])
def test_normalize(raw, expected):
    assert normalize_license(raw) == expected

def test_admissible():
    assert is_admissible("CC-BY-4.0") and is_admissible("CC-BY-3.0")
    assert not is_admissible("CC-BY-NC-4.0")
    assert not is_admissible("CC-BY-ND-4.0")
    assert not is_admissible("unknown")

def test_eu_reuse_is_a_licence_but_not_admissible():
    assert "eu-reuse" in LICENSES
    assert "eu-reuse" not in ADMISSIBLE
    assert not is_admissible("eu-reuse")

def test_admissible_is_subset_of_licenses():
    assert ADMISSIBLE <= LICENSES

def test_normalize_always_in_closed_list():
    assert normalize_license("qualunque cosa") in LICENSES
