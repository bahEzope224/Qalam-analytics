"""Recette métier de la planification et de la chaîne de migrations."""

from pathlib import Path

from app.worker import celery_app


def test_celery_routes_ingestion_and_health_jobs():
    """Beat doit publier les tâches attendues sur des files dédiées."""
    schedule = celery_app.conf.beat_schedule

    assert schedule["fetch-all-sites-nightly"]["task"] == (
        "app.tasks.ingestion.fetch_all_sites_metrics"
    )
    assert schedule["fetch-all-sites-nightly"]["options"]["queue"] == "ingestion"
    assert schedule["update-health-scores-every-6h"]["task"] == (
        "app.tasks.ingestion.update_all_health_scores"
    )
    assert schedule["retry-failed-syncs-morning"]["options"]["queue"] == "ingestion"


def test_migrations_have_one_linear_head():
    """Une base vierge doit pouvoir suivre une chaîne Alembic unique jusqu'au head."""
    migration_dir = Path(__file__).parents[1] / "alembic" / "versions"
    revisions = {}
    for migration in migration_dir.glob("*.py"):
        source = migration.read_text(encoding="utf-8")
        revision = next(
            line.split("=", 1)[1].strip().strip("\"'")
            for line in source.splitlines()
            if line.startswith("revision")
        )
        down_revision = next(
            line.split("=", 1)[1].strip().strip("\"'")
            for line in source.splitlines()
            if line.startswith("down_revision")
        )
        revisions[revision] = None if down_revision == "None" else down_revision

    assert revisions["0001"] is None
    assert revisions["1bb4a7146f0a"] == "0001"
    assert revisions["7a3f9c1d5e2b"] == "1bb4a7146f0a"
    assert revisions["9c82e7ab103f"] == "7a3f9c1d5e2b"
    assert sum(revision not in revisions.values() for revision in revisions) == 1
