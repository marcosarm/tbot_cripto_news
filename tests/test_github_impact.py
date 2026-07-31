from datetime import datetime, timezone

from tbot_cripto_news.events import NewsEvent, SourceType
from tbot_cripto_news.github_impact import (
    build_github_impact_report,
    score_github_event_impact,
)
from tbot_cripto_news.storage import append_events_jsonl, iter_events_jsonl


def _github_event(
    text: str,
    *,
    event_type: str = "github_commit",
    source_type: SourceType = SourceType.GITHUB_COMMIT,
    asset: str = "SOL",
    symbol: str = "SOLUSDT",
) -> NewsEvent:
    event_time = datetime(2026, 7, 6, 12, 0, tzinfo=timezone.utc)
    return NewsEvent.create(
        observed_at=event_time,
        source_type=source_type,
        source_name="Solana Agave GitHub",
        source_url="https://github.com/anza-xyz/agave/commit/abcdef",
        raw_text=text,
        assets=[asset],
        raw_payload={"text": text},
        published_at=event_time,
        event_time=event_time,
        tags=["github", "official", event_type.removeprefix("github_")],
        metadata={
            "collector": "github_api",
            "source_id": "solana_agave_github",
            "event_type": event_type,
            "github_event_type": event_type.removeprefix("github_"),
            "github_owner": "anza-xyz",
            "github_repo": "agave",
            "github_sha": "abcdef123456",
            "symbols": [symbol],
        },
    )


def test_score_github_event_impact_keeps_protocol_runtime_commit() -> None:
    event = _github_event("runtime: improve consensus validator performance in block replay (#1)")

    row = score_github_event_impact(event, min_impact_score=3)

    assert row["keep_for_research"] is True
    assert row["impact_tier"] in {"medium", "high"}
    assert "term:consensus:+3" in row["positive_reasons"]
    assert "path:runtime:+2" in row["positive_reasons"]
    assert row["research_only"] is True
    assert row["promotion_claim"] is False


def test_score_github_event_impact_penalizes_docs_and_ci_noise() -> None:
    event = _github_event("docs: fix typo in CI readme")

    row = score_github_event_impact(event, min_impact_score=3)

    assert row["keep_for_research"] is False
    assert row["impact_tier"] == "noise"
    assert "term:docs:-2" in row["negative_reasons"]
    assert "term:ci:-2" in row["negative_reasons"]


def test_score_github_event_impact_drops_testnet_upgrade() -> None:
    event = _github_event("testnet upgrade")

    row = score_github_event_impact(event, min_impact_score=3)

    assert row["keep_for_research"] is False
    assert row["impact_score"] == 0
    assert "term:upgrade:+3" in row["positive_reasons"]
    assert "term:testnet:-4" in row["negative_reasons"]


def test_score_github_event_impact_keeps_mainnet_upgrade() -> None:
    event = _github_event("mainnet upgrade")

    row = score_github_event_impact(event, min_impact_score=3)

    assert row["keep_for_research"] is True
    assert row["impact_tier"] == "high"
    assert "term:mainnet:+4" in row["positive_reasons"]


def test_release_gets_base_weight_but_draft_is_blocked() -> None:
    event = _github_event(
        "v2.3.0 mainnet validator release",
        event_type="github_release",
        source_type=SourceType.GITHUB_RELEASE,
    )
    event.metadata["github_draft"] = True

    row = score_github_event_impact(event, min_impact_score=3)

    assert row["keep_for_research"] is False
    assert row["impact_score"] >= 3
    assert "metadata:draft:-5" in row["negative_reasons"]


def test_build_github_impact_report_writes_scores_and_filtered_events(tmp_path) -> None:
    input_path = tmp_path / "events.jsonl"
    score_output = tmp_path / "scores.csv"
    events_output = tmp_path / "filtered.jsonl"
    report_output = tmp_path / "report.md"
    kept = _github_event("validator: improve consensus replay performance")
    dropped = _github_event("docs: fix typo in readme")
    append_events_jsonl(input_path, [kept, dropped])

    result = build_github_impact_report(
        input_path=input_path,
        score_output_path=score_output,
        events_output_path=events_output,
        report_output_path=report_output,
        min_impact_score=3,
        assets={"SOL"},
        event_types={"github_commit"},
    )

    filtered_events = list(iter_events_jsonl(events_output))
    assert result["scored_events"] == 2
    assert result["kept_events"] == 1
    assert result["research_boundary"]["real_trading"] is False
    assert filtered_events[0].event_id == kept.event_id
    assert "GitHub Impact Filter" in report_output.read_text(encoding="utf-8")
    assert "docs: fix typo" in score_output.read_text(encoding="utf-8")
