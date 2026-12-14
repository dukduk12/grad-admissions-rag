import time

import pytest

from backend.admissions.infrastructure.scraper import Collector


class FakeResponse:
    status_code = 302
    headers = {"Location": "https://example.org/private"}


class FakeSession:
    def __init__(self):
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return FakeResponse()


class AllowRobots:
    def can_fetch(self, agent, url):
        return True


def test_redirect_to_unapproved_domain_is_blocked_before_fetch():
    collector = Collector.__new__(Collector)
    collector.config = {"domain": "admission.snu.ac.kr"}
    collector.agent = "test"
    collector.delay = 1
    collector.last_request = time.monotonic()
    collector.robot = AllowRobots()
    collector.session = FakeSession()
    with pytest.raises(ValueError, match="outside allowed domain"):
        collector.get("https://admission.snu.ac.kr/graduate/general/notice")
    assert len(collector.session.calls) == 1
    assert collector.session.calls[0][1]["allow_redirects"] is False
