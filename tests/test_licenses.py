import pytest
from oenocorpus.licenses import normalize_license, is_admissible, LICENSES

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
])
def test_normalize(raw, expected):
    assert normalize_license(raw) == expected

def test_admissible():
    assert is_admissible("CC-BY-4.0") and is_admissible("CC-BY-3.0") and is_admissible("eu-reuse")
    assert not is_admissible("CC-BY-NC-4.0")
    assert not is_admissible("CC-BY-ND-4.0")
    assert not is_admissible("unknown")

def test_normalize_always_in_closed_list():
    assert normalize_license("qualunque cosa") in LICENSES
