# SPDX-License-Identifier: Apache-2.0
from claimforge.update import check, parse_version, tag_from_url


def test_version_parsing():
    assert parse_version("v1.2.3") == (1, 2, 3)
    assert parse_version("0.1.0") == (0, 1, 0)
    assert parse_version("no digits") is None


def test_the_tag_is_read_from_the_redirect_target():
    assert tag_from_url("https://github.com/beici-dev/claimforge/releases/tag/v0.1.1") == "v0.1.1"
    assert tag_from_url("https://github.com/beici-dev/claimforge/releases") is None


def test_a_newer_release_is_reported():
    result = check("0.1.0", fetcher=lambda: {"tag": "v0.2.0", "url": "u", "published": ""})
    assert result["status"] == "newer"
    assert result["latest"] == "v0.2.0"


def test_the_same_version_is_current():
    result = check("0.1.0", fetcher=lambda: {"tag": "v0.1.0", "url": "u", "published": ""})
    assert result["status"] == "current"


def test_an_older_release_is_not_an_upgrade():
    result = check("0.2.0", fetcher=lambda: {"tag": "v0.1.0", "url": "u", "published": ""})
    assert result["status"] == "current"


def test_a_network_failure_is_a_status_not_a_crash():
    def boom():
        raise OSError("offline")
    result = check("0.1.0", fetcher=boom)
    assert result["status"] == "error"
    assert "offline" in result["message"]
