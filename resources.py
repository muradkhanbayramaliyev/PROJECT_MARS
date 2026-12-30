"""Resource and sector models for the ARES-01 colony.

The current stock always comes from ``resources.csv``; historical sensor
records are never summed into it. Only the standard library is used.
"""

from __future__ import annotations

import csv
from pathlib import Path

from normalization import parse_value

RESOURCE_COLUMNS = (
    "resource_id",
    "resource",
    "sector_id",
    "capacity",
    "available",
    "consumption",
    "unit",
)

SECTOR_COLUMNS = ("sector_id", "name", "population", "priority")

# Risk thresholds in hours: lower bound inclusive, upper bound exclusive.
CRITICAL_LIMIT = 6.0
WARNING_LIMIT = 12.0
MONITOR_LIMIT = 24.0


def read_csv_dicts(csv_path, expected_columns):
    """Read a UTF-8 CSV file into a list of stripped dicts.

    The header must match ``expected_columns``; otherwise ValueError is
    raised. Missing files are reported as ValueError as well so callers
    only have to handle one exception type.
    """
    path = Path(csv_path)
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            if reader.fieldnames is None:
                raise ValueError(f"{path} boşdur")
            header = [cell.strip() for cell in reader.fieldnames]
            if tuple(header) != tuple(expected_columns):
                raise ValueError(f"{path}: gözlənilməyən başlıq {header}")
            rows = []
            for raw in reader:
                rows.append(
                    {
                        key.strip(): (value or "").strip()
                        for key, value in raw.items()
                        if key is not None
                    }
                )
            return rows
    except FileNotFoundError as exc:
        raise ValueError(f"Fayl tapılmadı: {path}") from exc


def read_number(text, field, source):
    """Convert CSV text to a finite float or raise ValueError."""
    value = parse_value(text)
    if value is None:
        raise ValueError(f"{source}: '{field}' rəqəm deyil: {text!r}")
    return value


class Resource:
    """A single current resource stock with its depletion risk."""

    def __init__(self, resource_id, name, sector_id, capacity, available, consumption, unit):
        if not resource_id:
            raise ValueError("resource_id boş ola bilməz")
        if capacity <= 0:
            raise ValueError(f"{resource_id}: tutum müsbət olmalıdır")
        if available < 0 or consumption < 0:
            raise ValueError(f"{resource_id}: ehtiyat və istehlak mənfi ola bilməz")
        if available > capacity:
            raise ValueError(f"{resource_id}: ehtiyat tutumu aşır")
        self.resource_id = resource_id
        self.name = name
        self.sector_id = sector_id
        self.capacity = capacity
        self.available = available
        self.consumption = consumption
        self.unit = unit

    @property
    def percent_remaining(self):
        """Available stock as a percentage of capacity."""
        return self.available / self.capacity * 100.0

    @property
    def hours_remaining(self):
        """Hours until the stock runs out.

        Zero stock means zero hours. Zero consumption with a positive stock
        means no depletion at all, which is reported as ``None`` (JSON null).
        """
        if self.available <= 0:
            return 0.0
        if self.consumption == 0:
            return None
        return self.available / self.consumption

    @property
    def risk_level(self):
        """CRITICAL / WARNING / MONITOR / STABLE for the current stock."""
        hours = self.hours_remaining
        if hours is None:
            return "STABLE"
        if hours < CRITICAL_LIMIT:
            return "CRITICAL"
        if hours < WARNING_LIMIT:
            return "WARNING"
        if hours < MONITOR_LIMIT:
            return "MONITOR"
        return "STABLE"

    def to_dict(self):
        """Plain dict with display-ready values (two decimals)."""
        hours = self.hours_remaining
        return {
            "resource_id": self.resource_id,
            "name": self.name,
            "sector_id": self.sector_id,
            "capacity": round(self.capacity, 2),
            "available": round(self.available, 2),
            "consumption": round(self.consumption, 2),
            "unit": self.unit,
            "percent": round(self.percent_remaining, 2),
            "hours": None if hours is None else round(hours, 2),
            "risk": self.risk_level,
        }

    def __repr__(self):
        return f"Resource({self.resource_id!r}, {self.name!r}, {self.available!r} {self.unit})"


def read_resources(csv_path):
    """Load and validate ``resources.csv`` into Resource objects."""
    rows = read_csv_dicts(csv_path, RESOURCE_COLUMNS)
    if not rows:
        raise ValueError(f"{csv_path}: resurs sətri yoxdur")
    resources = []
    seen = set()
    for row in rows:
        resource_id = row["resource_id"]
        if not resource_id:
            raise ValueError(f"{csv_path}: boş resource_id")
        if resource_id in seen:
            raise ValueError(f"{csv_path}: təkrarlanan resource_id {resource_id}")
        seen.add(resource_id)
        resources.append(
            Resource(
                resource_id=resource_id,
                name=row["resource"],
                sector_id=row["sector_id"],
                capacity=read_number(row["capacity"], "capacity", csv_path),
                available=read_number(row["available"], "available", csv_path),
                consumption=read_number(row["consumption"], "consumption", csv_path),
                unit=row["unit"],
            )
        )
    return resources


def read_sectors(csv_path):
    """Load and validate ``sectors.csv`` into plain dicts."""
    rows = read_csv_dicts(csv_path, SECTOR_COLUMNS)
    if not rows:
        raise ValueError(f"{csv_path}: sektor sətri yoxdur")
    sectors = []
    seen = set()
    for row in rows:
        sector_id = row["sector_id"]
        if not sector_id:
            raise ValueError(f"{csv_path}: boş sector_id")
        if sector_id in seen:
            raise ValueError(f"{csv_path}: təkrarlanan sector_id {sector_id}")
        seen.add(sector_id)
        population = read_number(row["population"], "population", csv_path)
        priority = read_number(row["priority"], "priority", csv_path)
        sectors.append(
            {
                "sector_id": sector_id,
                "name": row["name"],
                "population": int(population),
                "priority": int(priority),
            }
        )
    return sectors


def total_population(sectors):
    """Sum of all sector populations."""
    return sum(sector["population"] for sector in sectors)


def find_resource(resources, identifier):
    """Find a resource by id or by (case-insensitive) name."""
    wanted = str(identifier).strip()
    for resource in resources:
        if resource.resource_id == wanted or resource.name.lower() == wanted.lower():
            return resource
    raise ValueError(f"Resurs tapılmadı: {identifier}")


def least_hours_resource(resources):
    """Resource with the smallest remaining hours (priority resource)."""
    depleting = [r for r in resources if r.hours_remaining is not None]
    if not depleting:
        return None
    return min(depleting, key=lambda r: r.hours_remaining)
