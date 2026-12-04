from datetime import datetime, timezone

from voc.collection.csv_upload import read_many
from voc.storage import repository as repo
from voc.storage.normalize import normalize_row, parse_rating, parse_ts, unguard


def test_parse_ts_formats():
    want = datetime(2023, 3, 31, 18, 18, 2, tzinfo=timezone.utc)
    assert parse_ts("2023-03-31T18:18:02+0000") == want
    assert parse_ts("2023-03-31T18:18:02Z") == want
    assert parse_ts("2023-03-31T23:48:02+05:30") == want
    assert parse_ts(1680286682000) == want
    assert parse_ts("") is None


def test_rating_and_guard():
    assert parse_rating("FIVE") == 5 and parse_rating("2") == 2 and parse_rating("") is None
    assert unguard("'@user hello") == "@user hello"
    assert unguard("'quoted") == "'quoted"


def test_ingest_dedupes_and_threads(engine, sample_csvs):
    repo.ensure_tenant(engine, "t1", "Test")
    rows = [normalize_row(r, "t1", f) for f, r in read_many(sample_csvs)]
    assert len(rows) == 8
    assert repo.upsert_verbatims(engine, rows) == {"inserted": 4, "updated": 0, "unchanged": 0}
    # Re-running creates no duplicates (F006 acceptance)
    assert repo.upsert_verbatims(engine, rows)["inserted"] == 0
    df = repo.load_verbatims(engine, "t1")
    assert len(df) == 4
    assert repo.thread_tree(df) == {"18322051708073060": ["17986806769810987"]}


def test_tenant_isolation(engine, sample_csvs):
    for t in ("a", "b"):
        repo.ensure_tenant(engine, t, t)
    rows = [normalize_row(r, "a", f) for f, r in read_many(sample_csvs)]
    repo.upsert_verbatims(engine, rows)
    assert len(repo.load_verbatims(engine, "b")) == 0
