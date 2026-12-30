"""ARES-01 mission entry point.

Pipeline:
    1. read the four dataset CSVs,
    2. clean the sensor records and compute sector statistics,
    3. analyse the current resources and their risk,
    4. apply the chosen strategies and compute colony hours,
    5. write report.html, mission_result.json and sensors_clean.csv.

Usage:
    python main.py
    python main.py --team "Komanda adı" --actions A5,A6,A2,A4
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

import normalization
import report
from resources import (
    find_resource,
    least_hours_resource,
    read_resources,
    read_sectors,
    total_population,
)
from strategy import (
    MAX_ACTIONS,
    TARGET_HOURS,
    EnergyPlan,
    compare_plans,
    read_strategies,
    select_strategies,
)

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = BASE_DIR / "PROJECT_MARS_Dataset_Yekun"
DEFAULT_OUT_DIR = BASE_DIR

# Strategy picked by the team: restore the solar panels (A6), use the reserve
# battery (A5), limit logistics (A2) and put the habitat on saving mode (A4).
# This keeps the research lab and the greenhouse running while reaching the
# 10-hour target.
DEFAULT_ACTIONS = ("A5", "A6", "A2", "A4")
DEFAULT_TEAM = "ARES-01"


class MissionManager:
    """Coordinates loading, cleaning, planning and reporting."""

    def __init__(self, data_dir, out_dir, team=DEFAULT_TEAM, action_ids=DEFAULT_ACTIONS):
        self.data_dir = Path(data_dir)
        self.out_dir = Path(out_dir)
        self.team = team
        self.action_ids = list(action_ids)

        self.raw_rows = []
        self.clean = {}
        self.sector_stats = {}
        self.sectors = []
        self.resources = []
        self.strategies = {}
        self.energy = None
        self.baseline = None
        self.plan = None
        self.alternatives = []
        self.written = []

    def load(self):
        """Read every dataset CSV; errors are raised as ValueError."""
        self.raw_rows = normalization.read_sensor_rows(self.data_dir / "sensors_dirty.csv")
        self.sectors = read_sectors(self.data_dir / "sectors.csv")
        self.resources = read_resources(self.data_dir / "resources.csv")
        self.strategies = read_strategies(self.data_dir / "strategies.csv")
        self.energy = find_resource(self.resources, "energy")
        return self

    def clean_sensor_data(self):
        """Normalise sensor rows and compute per-sector statistics."""
        self.clean = normalization.normalize_records(self.raw_rows)
        self.sector_stats = normalization.sensor_statistics(self.clean["valid"])
        return self.clean

    def build_plans(self):
        """Validate the chosen actions and build baseline/after plans."""
        chosen = select_strategies(self.strategies, self.action_ids)
        self.baseline = EnergyPlan(self.energy)
        self.plan = EnergyPlan(self.energy, chosen)
        self.alternatives = compare_plans(
            self.strategies,
            self.energy,
            self.resources,
            limit=5,
        )
        return self.plan

    def _quality_reasons(self):
        total = self.clean["total_rows"] or 1
        reasons = []
        for code, count in sorted(
            self.clean["removed_by_reason"].items(), key=lambda item: (-item[1], item[0])
        ):
            reasons.append(
                {
                    "code": code,
                    "label": normalization.REASON_LABELS.get(code, code),
                    "count": count,
                    "share": count / total * 100.0,
                }
            )
        return reasons

    def _sector_rows(self):
        names = {sector["sector_id"]: sector["name"] for sector in self.sectors}
        rows = []
        for sector_id, stats in self.sector_stats.items():
            rows.append(
                {
                    "sector_id": sector_id,
                    "name": names.get(sector_id, sector_id),
                    "metric": stats["metric"],
                    "unit": stats["unit"],
                    "count": stats["count"],
                    "min": stats["min"],
                    "max": stats["max"],
                    "mean": stats["mean"],
                }
            )
        return rows

    def _explanation(self, before, after):
        plan = self.plan
        lines = [
            (
                f"Başlanğıc vəziyyətdə enerji ehtiyatı {before['energy_remaining']:.2f} kWh, "
                f"xalis istehlak {before['consumption']:.2f} kWh/saat idi; bu, "
                f"{before['hours_remaining']:.2f} saat enerji verirdi və koloniyanın ən qısa "
                f"müddətini məhz enerji müəyyən edirdi."
            ),
            (
                f"Seçilmiş {len(plan.strategies)} tədbir ({', '.join(plan.action_ids)}) ehtiyata "
                f"+{plan.added_energy:.2f} kWh əlavə edir və saatlıq xərci "
                f"{plan.total_saving:.2f} kWh azaldır."
            ),
            (
                f"Nəticədə enerji {after['energy_remaining']:.2f} kWh "
                f"({after['energy_percent']:.2f} %), istehlak {after['consumption']:.2f} kWh/saat, "
                f"enerji müddəti {after['hours_remaining']:.2f} saat, koloniya müddəti "
                f"{after['colony_hours']:.2f} saat olur (hədəf {TARGET_HOURS:.0f} saat)."
            ),
        ]
        margin = after["colony_hours"] - TARGET_HOURS
        if margin >= 0:
            lines.append(
                f"Hədəf {margin:.2f} saat marja ilə ödənilir, buna görə missiya statusu "
                f"{after['status']} seçilir."
            )
        else:
            lines.append(
                f"Hədəf {abs(margin):.2f} saat ödənilmir; status {after['status']} olaraq qalır və "
                f"əlavə tədbir tələb olunur."
            )

        skipped = [
            strategy
            for strategy in self.strategies.values()
            if strategy.action_id not in set(plan.action_ids)
        ]
        if skipped:
            listed = "; ".join(
                f"{s.action_id} — {s.name} ({s.tradeoff})" for s in skipped
            )
            lines.append(
                f"Seçilməyən tədbirlər: {listed}. Onlar daha çox qənaət verə bilər, lakin hər birinin "
                f"mənfi tərəfi var; seçilmiş kombinasiya hədəfi artıqlaması ilə ödədiyi üçün əlavə "
                f"riskə ehtiyac qalmır."
            )
        return lines

    def build_context(self):
        """Assemble everything the HTML/JSON layer needs."""
        before = self.baseline.summary(self.resources)
        after = self.plan.summary(self.resources)
        priority = least_hours_resource(self.resources)
        chosen_ids = list(self.plan.action_ids)
        alternatives = []
        for candidate in self.alternatives:
            item = dict(candidate)
            item["chosen"] = item["action_ids"] == chosen_ids
            alternatives.append(item)
        if not any(item["chosen"] for item in alternatives):
            chosen_summary = dict(after)
            chosen_summary["chosen"] = True
            alternatives.append(chosen_summary)
        return {
            "team": self.team,
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "source_files": [
                "sectors.csv",
                "resources.csv",
                "sensors_dirty.csv",
                "strategies.csv",
            ],
            "population": total_population(self.sectors),
            "quality": {
                "total_rows": self.clean["total_rows"],
                "valid": self.clean["valid_count"],
                "removed": self.clean["removed"],
                "reasons": self._quality_reasons(),
            },
            "sectors": self._sector_rows(),
            "resources": [resource.to_dict() for resource in self.resources],
            "priority": (
                {
                    "resource_id": priority.resource_id,
                    "name": priority.name,
                    "hours": priority.hours_remaining,
                }
                if priority
                else None
            ),
            "plan": {
                "action_ids": chosen_ids,
                "actions": [strategy.to_dict() for strategy in self.plan.strategies],
                "target": TARGET_HOURS,
                "before": before,
                "after": after,
                "explanation": self._explanation(before, after),
            },
            "alternatives": alternatives,
        }

    def write_outputs(self, context):
        """Write every deliverable file and remember the paths."""
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.written = [
            report.write_html_report(context, self.out_dir / "report.html"),
            report.write_mission_result(context, self.out_dir / "mission_result.json"),
            normalization.write_clean_csv(
                self.clean["valid"], self.out_dir / "sensors_clean.csv"
            ),
        ]
        return self.written

    def run(self):
        """Run the whole pipeline and print a short console summary."""
        self.load()
        self.clean_sensor_data()
        self.build_plans()
        context = self.build_context()
        self.write_outputs(context)

        plan = context["plan"]
        after = plan["after"]
        print(f"Missiya nəticəsi — {self.team}")
        print(
            f"  Qeydlər    : {context['quality']['valid']} etibarlı / "
            f"{context['quality']['total_rows']} sətir (atılan {context['quality']['removed']})"
        )
        print(f"  Tədbirlər  : {', '.join(plan['action_ids'])}")
        print(
            f"  Enerji     : {after['energy_remaining']:.2f} kWh "
            f"({after['energy_percent']:.2f} %)"
        )
        print(f"  İstehlak   : {after['consumption']:.2f} kWh/saat")
        print(
            f"  Koloniya   : {after['colony_hours']:.2f} saat "
            f"(hədəf {plan['target']:.0f}) → {after['status']}"
        )
        for path in self.written:
            print(f"  Yazıldı    : {path}")
        return context


def parse_args(argv=None):
    """Command line options."""
    parser = argparse.ArgumentParser(description="ARES-01 bərpa hesabatı")
    parser.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR), help="CSV qovluğu")
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR), help="nəticə qovluğu")
    parser.add_argument("--team", default=DEFAULT_TEAM, help="komanda adı")
    parser.add_argument(
        "--actions",
        default=",".join(DEFAULT_ACTIONS),
        help=f"vergüllə ayrılmış tədbir kodları (maksimum {MAX_ACTIONS})",
    )
    return parser.parse_args(argv)


def parse_action_ids(text):
    """Split a comma separated action list into clean codes."""
    return [part.strip() for part in str(text).split(",") if part.strip()]


def main(argv=None):
    """CLI wrapper with a single error boundary."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = parse_args(argv)
    manager = MissionManager(
        data_dir=args.data_dir,
        out_dir=args.out_dir,
        team=args.team,
        action_ids=parse_action_ids(args.actions),
    )
    try:
        manager.run()
    except (ValueError, OSError) as exc:
        print(f"Xəta: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
