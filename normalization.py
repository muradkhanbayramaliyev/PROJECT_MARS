"""Data recovery and normalization for ARES-01 sensor records.

Only the standard library (csv, math, datetime) is used.
"""

from __future__ import annotations

import csv
import math
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

EXPECTED_COLUMNS = (
    "record_id",
    "timestamp",
    "sensor_id",
    "sector_id",
    "metric",
    "value",
    "unit",
)

DATE_FORMATS = (
    "%Y-%m-%d %H:%M",
    "%d.%m.%Y %H:%M",
    "%d/%m/%Y %H:%M",
)

# sector_id -> (expected metric, expected unit, min value, max value)
SECTOR_RULES = {
    "OXY-02": ("oxygen", "%", 0.0, 100.0),
    "PWR-03": ("energy", "%", 0.0, 100.0),
    "H2O-04": ("water", "%", 0.0, 100.0),
    "AGR-05": ("food", "%", 0.0, 100.0),
    "HAB-01": ("temperature", "C", -50.0, 60.0),
}

# Human-readable labels (Azerbaijani) for the reporting layer.
REASON_LABELS = {
    "empty_row": "Boş sətir",
    "malformed_row": "7 sütundan fərqli sətir",
    "duplicate_row": "Təkrar sətir",
    "blank_record_id": "Boş ID",
    "invalid_timestamp": "Oxunmayan tarix",
    "unknown_sector": "Naməlum sektor",
    "metric_unit_mismatch": "Uyğun gəlməyən metric/vahid",
    "invalid_value": "Qeyri-ədədi / sonlu olmayan dəyər",
    "out_of_range": "Etibarlı aralıqdan kənar dəyər",
}


def read_sensor_rows(csv_path):
    """Read a sensor CSV and return all data rows as lists of raw strings.

    The header must match EXPECTED_COLUMNS; otherwise ValueError is raised.
    Empty lines and rows with a wrong number of fields are kept here so
    normalize_records() can count and report them.
    """
    path = Path(csv_path)
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh)
        header = next(reader, None)
        if header is None:
            raise ValueError(f"{path} boşdur")
        header = [cell.strip() for cell in header]
        if tuple(header) != EXPECTED_COLUMNS:
            raise ValueError(f"{path}: gözlənilməyən başlıq {header}")
        return list(reader)


def parse_timestamp(text):
    """Parse one of the three accepted date formats to 'YYYY-MM-DD HH:MM'.

    Returns None when the text does not match any accepted format.
    """
    raw = (text or "").strip()
    for fmt in DATE_FORMATS:
        try:
            parsed = datetime.strptime(raw, fmt)
        except ValueError:
            continue
        return parsed.strftime("%Y-%m-%d %H:%M")
    return None


def parse_value(text):
    """Normalize a sensor value to a finite float.

    Accepts decimal commas and a trailing percent sign. Returns None for
    blanks, non-numeric text and NaN/inf values.
    """
    raw = (text or "").strip()
    if raw.endswith("%"):
        raw = raw[:-1].strip()
    raw = raw.replace(",", ".")
    if not raw:
        return None
    try:
        value = float(raw)
    except ValueError:
        return None
    if not math.isfinite(value):
        return None
    return value


def normalize_record(row):
    """Validate and normalize one well-formed 7-field row.

    Returns (record_dict, None) when valid or (None, reason_code) when not.
    Checks are ordered so each invalid row receives exactly one reason.
    """
    record_id = row[0].strip()
    if not record_id:
        return None, "blank_record_id"

    timestamp = parse_timestamp(row[1])
    if timestamp is None:
        return None, "invalid_timestamp"

    sector_id = row[3].strip().upper()
    if sector_id not in SECTOR_RULES:
        return None, "unknown_sector"

    metric = row[4].strip().lower()
    unit = row[6].strip()
    expected_metric, expected_unit, low, high = SECTOR_RULES[sector_id]
    if metric != expected_metric or unit != expected_unit:
        return None, "metric_unit_mismatch"

    value = parse_value(row[5])
    if value is None:
        return None, "invalid_value"
    if not (low <= value <= high):
        return None, "out_of_range"

    return {
        "record_id": record_id,
        "timestamp": timestamp,
        "sensor_id": row[2].strip(),
        "sector_id": sector_id,
        "metric": metric,
        "value": value,
        "unit": unit,
    }, None


def normalize_records(rows):
    """Clean raw sensor rows.

    * empty rows and rows with != 7 fields are removed;
    * for exact duplicate rows only the first occurrence is kept;
    * every remaining row is validated by normalize_record().

    Returns a dict with valid records, removal counts and totals.
    """
    reasons = Counter()
    valid = []
    seen = set()

    for row in rows:
        if len(row) == 0 or all(not cell.strip() for cell in row):
            reasons["empty_row"] += 1
            continue
        if len(row) != len(EXPECTED_COLUMNS):
            reasons["malformed_row"] += 1
            continue
        raw_key = tuple(row)
        if raw_key in seen:
            reasons["duplicate_row"] += 1
            continue
        seen.add(raw_key)

        record, reason = normalize_record(row)
        if reason is not None:
            reasons[reason] += 1
            continue
        valid.append(record)

    removed = sum(reasons.values())
    return {
        "valid": valid,
        "removed": removed,
        "removed_by_reason": dict(reasons),
        "total_rows": len(rows),
        "valid_count": len(valid),
    }


def sensor_statistics(valid_records):
    """Compute count/min/max/mean per sector from clean records only.

    Units are never mixed: each sector only accepts its own metric and unit.
    A sector without clean records reports count 0 and None statistics.
    """
    grouped = defaultdict(list)
    for record in valid_records:
        grouped[record["sector_id"]].append(record["value"])

    stats = {}
    for sector_id, (metric, unit, _low, _high) in SECTOR_RULES.items():
        values = grouped.get(sector_id, [])
        if not values:
            stats[sector_id] = {
                "metric": metric,
                "unit": unit,
                "count": 0,
                "min": None,
                "max": None,
                "mean": None,
            }
            continue
        stats[sector_id] = {
            "metric": metric,
            "unit": unit,
            "count": len(values),
            "min": min(values),
            "max": max(values),
            "mean": sum(values) / len(values),
        }
    return stats


def write_clean_csv(valid_records, csv_path):
    """Write the clean records to a CSV file with a standard header."""
    path = Path(csv_path)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=EXPECTED_COLUMNS)
        writer.writeheader()
        writer.writerows(valid_records)
    return path


def _demo():
    base = Path(__file__).resolve().parent / "PROJECT_MARS_Dataset_Yekun"
    rows = read_sensor_rows(base / "sensors_dirty.csv")
    result = normalize_records(rows)
    print(f"raw={result['total_rows']} valid={result['valid_count']} removed={result['removed']}")
    for reason, count in sorted(result["removed_by_reason"].items()):
        print(f"  {reason}: {count}")
    for sector, s in sensor_statistics(result["valid"]).items():
        if s["count"]:
            print(f"{sector}: n={s['count']} min={s['min']:.2f} max={s['max']:.2f} mean={s['mean']:.2f} {s['unit']}")
        else:
            print(f"{sector}: məlumat yoxdur")


if __name__ == "__main__":
    _demo()
