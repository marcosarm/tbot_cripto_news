from datetime import datetime, timezone

from tbot_cripto_news.events import DirectionHint, SourceType
from tbot_cripto_news.sources import SourceConfig
from tbot_cripto_news.telegram import parse_telegram_channel_events


def test_parse_binance_telegram_listing_event() -> None:
    source = SourceConfig(
        source_id="binance_announcements",
        source_name="Binance Announcements",
        source_type=SourceType.EXCHANGE_ANNOUNCEMENT,
        collector="telegram_public_channel",
        enabled=True,
        homepage_url="https://t.me/s/binance_announcements",
        author_handle="binance_announcements",
        tags=("binance", "listing"),
        metadata={"channel_url": "https://t.me/s/binance_announcements"},
    )
    html = """
    <div class="tgme_widget_message_wrap js-widget_message_wrap">
      <div class="tgme_widget_message text_not_supported_wrap js-widget_message" data-post="binance_announcements/8620">
        <div class="tgme_widget_message_text js-message_text" dir="auto">
          <b>Binance Will List Re (RE) with Seed Tag Applied</b><br/><br/>
          Binance will list Re (RE) and open trading for RE/USDT at 2026-06-18 14:00 (UTC).<br/>
          <a href="https://www.binance.com/en/support/announcement/detail/abc123?utm_source=Telegram">Learn more here</a>
        </div>
        <a class="tgme_widget_message_date" href="https://t.me/binance_announcements/8620">
          <time datetime="2026-06-18T09:54:53+00:00" class="time">09:54</time>
        </a>
      </div>
    </div>
    """

    events = parse_telegram_channel_events(html, source, observed_at=datetime(2026, 6, 18, 10, 0, tzinfo=timezone.utc))

    assert len(events) == 1
    event = events[0]
    assert event.assets == ("RE",)
    assert event.event_time == datetime(2026, 6, 18, 14, 0, tzinfo=timezone.utc)
    assert event.published_at == datetime(2026, 6, 18, 9, 54, 53, tzinfo=timezone.utc)
    assert event.source_url == "https://www.binance.com/en/support/announcement/detail/abc123"
    assert event.direction_hint == DirectionHint.VOLATILITY
    assert event.metadata["telegram_permalink"] == "https://t.me/binance_announcements/8620"
    assert event.metadata["event_time_precision"] == "minute"
    assert event.metadata["binance_event_kind"] == "listing"
    assert event.metadata["event_type"] == "binance_listing"
    assert "binance_listing" in event.tags
