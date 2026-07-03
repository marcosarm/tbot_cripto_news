from datetime import datetime, timezone

from tbot_cripto_news.events import SourceType
from tbot_cripto_news.feeds import parse_feed_events, strip_html
from tbot_cripto_news.sources import SourceConfig


def test_strip_html_returns_plain_text() -> None:
    assert strip_html("<p>Hello&nbsp;<strong>ETH</strong></p>") == "Hello ETH"


def test_parse_rss_events() -> None:
    source = SourceConfig(
        source_id="abc_blog",
        source_name="ABC Blog",
        source_type=SourceType.OFFICIAL_BLOG,
        collector="rss",
        enabled=True,
        assets=("ABC",),
        feed_url="https://example.test/feed.xml",
        tags=("official",),
    )
    xml = """<?xml version="1.0"?>
    <rss version="2.0">
      <channel>
        <title>ABC Blog</title>
        <item>
          <title>ABC mainnet upgrade</title>
          <link>https://example.test/abc-mainnet</link>
          <guid>abc-mainnet</guid>
          <pubDate>Wed, 24 Jun 2026 12:00:00 GMT</pubDate>
          <description><![CDATA[<p>Upgrade schedule published.</p>]]></description>
        </item>
      </channel>
    </rss>
    """

    events = parse_feed_events(xml, source, observed_at=datetime(2026, 6, 24, 12, 1, tzinfo=timezone.utc))

    assert len(events) == 1
    assert events[0].source_name == "ABC Blog"
    assert events[0].source_url == "https://example.test/abc-mainnet"
    assert events[0].published_at == datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc)
    assert events[0].raw_text == "ABC mainnet upgrade Upgrade schedule published."
    assert events[0].assets == ("ABC",)
    assert events[0].metadata["source_id"] == "abc_blog"


def test_parse_atom_events() -> None:
    source = SourceConfig(
        source_id="abc_releases",
        source_name="ABC Releases",
        source_type=SourceType.GITHUB_RELEASE,
        collector="atom",
        enabled=True,
        assets=("ABC",),
        feed_url="https://example.test/releases.atom",
        tags=("release",),
    )
    xml = """<?xml version="1.0" encoding="utf-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <entry>
        <id>tag:github.com,2008:Repository/1/v1.2.3</id>
        <title>v1.2.3 released</title>
        <updated>2026-06-24T12:00:00Z</updated>
        <link rel="alternate" href="https://example.test/releases/v1.2.3"/>
        <content type="html">&lt;p&gt;Consensus fix included.&lt;/p&gt;</content>
      </entry>
    </feed>
    """

    events = parse_feed_events(xml, source, observed_at=datetime(2026, 6, 24, 12, 1, tzinfo=timezone.utc))

    assert len(events) == 1
    assert events[0].source_url == "https://example.test/releases/v1.2.3"
    assert events[0].published_at == datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc)
    assert events[0].raw_text == "v1.2.3 released Consensus fix included."
