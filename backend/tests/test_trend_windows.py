"""Tests des fenêtres utilisées pour les tendances et le score des snapshots."""

from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call

import pytest

from app.models.site import SiteStatus
from app.services.aggregation import (
    AggregationService,
    _period_windows,
    compute_trend,
)


def test_period_windows_have_equal_lengths_without_overlap():
    """Deux périodes de N jours doivent être adjacentes et distinctes."""
    current, previous = _period_windows(30, end_date=date(2026, 10, 15))

    assert current == ("2026-09-16", "2026-10-15")
    assert previous == ("2026-08-17", "2026-09-15")

    current_start, current_end = map(date.fromisoformat, current)
    previous_start, previous_end = map(date.fromisoformat, previous)
    assert (current_end - current_start).days + 1 == 30
    assert (previous_end - previous_start).days + 1 == 30
    assert previous_end + timedelta(days=1) == current_start


def test_equal_periods_produce_zero_trend():
    """La régression signalée : 1 000 visites contre 1 000 doit donner 0 %."""
    assert compute_trend(1000, 1000) == 0.0


@pytest.mark.asyncio
async def test_site_detail_queries_two_equal_non_overlapping_periods():
    """Le détail appelle GA4 avec deux fenêtres de même durée."""
    service = AggregationService(Mock())
    ga4 = Mock()
    ga4.get_period_kpis.side_effect = [
        {"sessions": 1000, "bounce_rate": 0.25},
        {"sessions": 1000},
    ]
    ga4.get_traffic_series.return_value = []
    ga4.get_top_pages.return_value = []
    ga4.get_acquisition_sources.return_value = {
        "organic": 25,
        "direct": 25,
        "social": 25,
        "referral": 25,
    }
    service._get_client = AsyncMock(return_value=ga4)

    result = await service.get_site_detail(
        SimpleNamespace(id=1, name="Site test"), period_days=7
    )

    current, previous = _period_windows(7)
    assert ga4.get_period_kpis.call_args_list == [call(*current), call(*previous)]
    assert result.kpis.trend_pct == 0.0


@pytest.mark.asyncio
async def test_snapshot_score_compares_today_with_previous_day():
    """Un snapshot journalier ne doit plus comparer un jour à trente jours."""
    empty_result = Mock()
    empty_result.scalar_one_or_none.return_value = None
    db = SimpleNamespace(execute=AsyncMock(return_value=empty_result), add=Mock())
    service = AggregationService(db)

    daily_kpis = {
        "sessions": 1000,
        "users": 700,
        "new_users": 300,
        "page_views": 1400,
        "bounce_rate": 0.25,
        "avg_session_duration": 120,
    }
    ga4 = Mock()
    ga4.get_period_kpis.side_effect = [daily_kpis, {"sessions": 1000}]
    ga4.get_acquisition_sources.return_value = {
        "organic": 25,
        "direct": 25,
        "social": 25,
        "referral": 25,
    }
    ga4.get_top_pages.return_value = []
    service._get_client = AsyncMock(return_value=ga4)
    site = SimpleNamespace(
        id=1,
        name="Site test",
        health_score=0,
        status=SiteStatus.warning,
    )

    await service.snapshot_site(site)

    today = date.today().isoformat()
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    assert ga4.get_period_kpis.call_args_list == [
        call(today, today),
        call(yesterday, yesterday),
    ]
    assert site.health_score == 100
    assert site.status == SiteStatus.healthy
