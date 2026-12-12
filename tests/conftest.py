import pytest

from oenocorpus.census import http
from oenocorpus.census.http import make_client


@pytest.fixture(autouse=True)
def _reset_throttle():
    http._last_call.clear()


@pytest.fixture
def client():
    with make_client("tester@example.com") as c:
        yield c
