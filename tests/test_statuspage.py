from datetime import datetime, timezone

from tbot_cripto_news.events import SourceType
from tbot_cripto_news.sources import SourceConfig
from tbot_cripto_news.statuspage import collect_statuspage_source


def _source() -> SourceConfig:
    return SourceConfig(
        source_id="solana_statuspage_incidents",
        source_name="Solana Status Incidents",
        source_type=SourceType.NETWORK_INCIDENT,
        collector="statuspage_api",
        enabled=True,
        assets=("SOL",),
        homepage_url="https://status.solana.com",
        tags=("official", "solana"),
        metadata={
            "statuspage_component_names": ["Mainnet Beta - Cluster"],
            "statuspage_impacts": ["minor", "major", "critical"],
            "symbols": ["SOLUSDT"],
        },
    )


def test_collect_statuspage_source_uses_first_public_update_and_filters_incidents() -> None:
    payload = {
        "incidents": [
            {
                "id": "incident-mainnet",
                "name": "Mainnet Beta Outage",
                "impact": "critical",
                "status": "resolved",
                "created_at": "2022-06-01T16:50:00Z",
                "resolved_at": "2022-06-01T21:06:03Z",
                "shortlink": "https://stspg.io/example",
                "components": [{"id": "cluster", "name": "Mainnet Beta - Cluster"}],
                "incident_updates": [
                    {
                        "created_at": "2022-06-01T21:06:03Z",
                        "status": "resolved",
                        "body": "The network is operational.",
                    },
                    {
                        "created_at": "2022-06-01T16:55:27Z",
                        "status": "investigating",
                        "body": "Block production has halted.",
                    },
                ],
            },
            {
                "id": "incident-rpc",
                "name": "Public RPC endpoint down",
                "impact": "minor",
                "status": "resolved",
                "created_at": "2022-06-02T10:00:00Z",
                "components": [{"id": "rpc", "name": "US RPC Nodes"}],
                "incident_updates": [
                    {
                        "created_at": "2022-06-02T10:01:00Z",
                        "status": "investigating",
                        "body": "Public endpoint unavailable.",
                    }
                ],
            },
        ]
    }

    events = collect_statuspage_source(
        _source(),
        observed_at=datetime(2026, 7, 30, tzinfo=timezone.utc),
        fetcher=lambda _url, timeout_seconds=20.0: payload,
    )

    assert len(events) == 1
    event = events[0]
    assert event.source_type is SourceType.NETWORK_INCIDENT
    assert event.event_time == datetime(2022, 6, 1, 16, 55, 27, tzinfo=timezone.utc)
    assert event.published_at == event.event_time
    assert event.raw_text == "Mainnet Beta Outage Block production has halted."
    assert event.direction_hint.value == "volatility"
    assert event.metadata["event_type"] == "network_incident_critical"
    assert event.metadata["event_family"] == "network_incident"
    assert event.metadata["statuspage_incident_created_at"] == "2022-06-01T16:50:00Z"
    assert event.metadata["statuspage_update_count"] == 2
    assert event.metadata["symbols"] == ["SOLUSDT"]
    assert event.metadata["real_trading"] is False


def test_collect_statuspage_source_rejects_non_incident_payload() -> None:
    events = collect_statuspage_source(
        _source(),
        fetcher=lambda _url, timeout_seconds=20.0: {"incidents": []},
    )

    assert events == []
