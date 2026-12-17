from datetime import timedelta, timezone
from decimal import Decimal
from pathlib import Path

from scripts.import_csv import (
    discover_csv_files,
    normalize_database_url,
    parse_header_timestamp,
    parse_numeric_value,
    validate_and_transform_csv,
)


def test_normalize_database_url():
    assert normalize_database_url("postgres://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert normalize_database_url("postgresql://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert (
        normalize_database_url("postgresql+psycopg://u:p@h/db")
        == "postgresql+psycopg://u:p@h/db"
    )


def test_parse_header_timestamp_preserves_colombia_offset():
    dt = parse_header_timestamp(
        "Sun Feb 08 2026 12:59:40 GMT-0500 (hora estándar de Colombia)"
    )
    assert dt.year == 2026
    assert dt.month == 2
    assert dt.day == 8
    assert dt.hour == 12
    assert dt.minute == 59
    assert dt.second == 40
    assert dt.utcoffset() == timedelta(hours=-5)
    assert dt.tzinfo == timezone(timedelta(hours=-5))


def test_parse_numeric_value():
    assert parse_numeric_value("18647") == Decimal("18647.000000")
    assert parse_numeric_value("18647.5") == Decimal("18647.500000")


def test_discover_csv_files_ignores_macosx(tmp_path: Path):
    (tmp_path / "valid.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    (tmp_path / "._valid.csv").write_text("junk", encoding="utf-8")
    macosx = tmp_path / "__MACOSX"
    macosx.mkdir()
    (macosx / "valid.csv").write_text("junk", encoding="utf-8")

    found = discover_csv_files(tmp_path, recursive=True)
    assert [p.name for p in found] == ["valid.csv"]


def test_validate_and_transform_csv(tmp_path: Path):
    csv_file = tmp_path / "sample.csv"
    csv_file.write_text(
        "Plot name,metric (sf_metric),Value Prefix,Value Suffix,"
        "Sun Feb 01 2026 06:59:40 GMT-0500 (hora estándar de Colombia),"
        "Sun Feb 01 2026 06:59:50 GMT-0500 (hora estándar de Colombia)\n"
        "NOW,synthetic_monitoring_visible_stores,,,18647,18846\n",
        encoding="utf-8",
    )

    records, res = validate_and_transform_csv(csv_file)
    assert res.original_rows == 1
    assert res.generated_observations == 2
    assert res.format_errors == 0
    assert len(records) == 2
    assert records[0]["plot_name"] == "NOW"
    assert records[0]["metric_name"] == "synthetic_monitoring_visible_stores"
    assert records[0]["value"] == Decimal("18647.000000")
    assert records[0]["value_prefix"] is None
    assert records[0]["source_file"] == "sample.csv"
