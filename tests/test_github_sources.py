from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

from tbot_cripto_news.events import SourceType
from tbot_cripto_news.github_sources import collect_github_source
from tbot_cripto_news.sources import SourceConfig


def _source(event_types: list[str]) -> SourceConfig:
    return SourceConfig(
        source_id="abc_core_github",
        source_name="ABC Core GitHub",
        source_type=SourceType.GITHUB_RELEASE,
        collector="github_api",
        enabled=True,
        assets=("ABC",),
        homepage_url="https://github.com/example/abc",
        tags=("official", "abc"),
        metadata={
            "github_owner": "example",
            "github_repo": "abc",
            "github_branch": "main",
            "github_event_types": event_types,
            "symbols": ["ABCUSDT"],
        },
    )


def test_collect_github_source_parses_releases_and_commits() -> None:
    observed_at = datetime(2026, 7, 6, 12, 0, tzinfo=timezone.utc)

    def fake_fetcher(url: str, *, timeout_seconds: float = 20.0, token: str | None = None):
        query = parse_qs(urlsplit(url).query)
        if urlsplit(url).path.endswith("/releases"):
            assert query["per_page"] == ["2"]
            assert query["page"] == ["1"]
            return [
                {
                    "id": 123,
                    "tag_name": "v1.2.3",
                    "name": "ABC v1.2.3",
                    "body": "<p>Consensus upgrade included.</p>",
                    "html_url": "https://github.com/example/abc/releases/tag/v1.2.3",
                    "published_at": "2026-07-05T10:15:00Z",
                    "created_at": "2026-07-05T10:00:00Z",
                    "draft": False,
                    "prerelease": False,
                }
            ]
        if urlsplit(url).path.endswith("/commits"):
            assert query["sha"] == ["main"]
            assert query["per_page"] == ["2"]
            assert query["page"] == ["1"]
            return [
                {
                    "sha": "abcdef1234567890",
                    "html_url": "https://github.com/example/abc/commit/abcdef1234567890",
                    "commit": {
                        "message": "Improve validator scheduling\n\nMore details.",
                        "author": {"name": "Alice", "date": "2026-07-04T08:30:00Z"},
                        "committer": {"name": "Bob", "date": "2026-07-04T09:00:00Z"},
                    },
                }
            ]
        raise AssertionError(url)

    events = collect_github_source(
        _source(["release", "commit"]),
        observed_at=observed_at,
        limit=2,
        fetcher=fake_fetcher,
    )

    assert {event.source_type for event in events} == {SourceType.GITHUB_RELEASE, SourceType.GITHUB_COMMIT}
    release = next(event for event in events if event.source_type == SourceType.GITHUB_RELEASE)
    commit = next(event for event in events if event.source_type == SourceType.GITHUB_COMMIT)

    assert release.raw_text == "ABC v1.2.3 Consensus upgrade included."
    assert release.event_time == datetime(2026, 7, 5, 10, 15, tzinfo=timezone.utc)
    assert release.metadata["event_type"] == "github_release"
    assert release.metadata["github_ref"] == "v1.2.3"
    assert release.metadata["symbols"] == ["ABCUSDT"]

    assert commit.raw_text == "Improve validator scheduling example/abc abcdef123456"
    assert commit.event_time == datetime(2026, 7, 4, 8, 30, tzinfo=timezone.utc)
    assert commit.metadata["event_type"] == "github_commit"
    assert commit.metadata["github_sha"] == "abcdef1234567890"


def test_collect_github_source_parses_tags_without_event_time() -> None:
    def fake_fetcher(url: str, *, timeout_seconds: float = 20.0, token: str | None = None):
        assert url.endswith("/git/matching-refs/tags")
        return [{"ref": "v2.0.0", "object": {"sha": "1234567890abcdef"}}]

    events = collect_github_source(
        _source(["tag"]),
        observed_at=datetime(2026, 7, 6, 12, 0, tzinfo=timezone.utc),
        limit=1,
        fetcher=fake_fetcher,
    )

    assert len(events) == 1
    assert events[0].source_type == SourceType.GITHUB_TAG
    assert events[0].event_time is None
    assert events[0].metadata["event_type"] == "github_tag"
    assert events[0].metadata["event_time_precision"] == "observed_only"


def test_collect_github_source_passes_commit_window_and_pages() -> None:
    observed_at = datetime(2026, 7, 6, 12, 0, tzinfo=timezone.utc)
    calls: list[str] = []

    def fake_fetcher(url: str, *, timeout_seconds: float = 20.0, token: str | None = None):
        calls.append(url)
        query = parse_qs(urlsplit(url).query)
        assert query["sha"] == ["main"]
        assert query["since"] == ["2026-06-01T00:00:00Z"]
        assert query["until"] == ["2026-06-30T00:00:00Z"]
        if query["page"] == ["1"]:
            return [
                {
                    "sha": "1111111111111111",
                    "html_url": "https://github.com/example/abc/commit/1111111111111111",
                    "commit": {
                        "message": "First historical commit",
                        "author": {"name": "Alice", "date": "2026-06-20T08:30:00Z"},
                    },
                },
                *[
                    {
                        "sha": f"22222222222222{index:02d}",
                        "html_url": f"https://github.com/example/abc/commit/22222222222222{index:02d}",
                        "commit": {
                            "message": "Out of window commit",
                            "author": {"name": "Alice", "date": "2026-05-20T08:30:00Z"},
                        },
                    }
                    for index in range(99)
                ],
            ]
        if query["page"] == ["2"]:
            return [
                {
                    "sha": "3333333333333333",
                    "html_url": "https://github.com/example/abc/commit/3333333333333333",
                    "commit": {
                        "message": "Second historical commit",
                        "author": {"name": "Alice", "date": "2026-06-21T08:30:00Z"},
                    },
                }
            ]
        raise AssertionError(url)

    events = collect_github_source(
        _source(["commit"]),
        observed_at=observed_at,
        since=datetime(2026, 6, 1, tzinfo=timezone.utc),
        until=datetime(2026, 6, 30, tzinfo=timezone.utc),
        per_event_limit=150,
        max_pages=2,
        fetcher=fake_fetcher,
    )

    assert len(calls) == 2
    assert [event.metadata["github_sha"] for event in events] == ["3333333333333333", "1111111111111111"]
    assert all(event.metadata["event_type"] == "github_commit" for event in events)
