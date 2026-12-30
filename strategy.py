"""Strategy (action) model and energy planning for ARES-01.

A strategy changes the energy stock (one-off kWh) or the hourly net
consumption (kWh/h). Other resources are not affected by the simplified
model used in the briefing.
"""

from __future__ import annotations

from itertools import combinations

from resources import read_csv_dicts, read_number

STRATEGY_COLUMNS = (
    "action_id",
    "name",
    "energy_add_kwh",
    "saving_kwh_per_hour",
    "tradeoff",
    "sector_id",
)

MAX_ACTIONS = 4
TARGET_HOURS = 10.0


class Strategy:
    """One possible action with its energy effect and trade-off."""

    def __init__(self, action_id, name, energy_add_kwh, saving_kwh_per_hour, tradeoff, sector_id):
        if not action_id:
            raise ValueError("action_id boş ola bilməz")
        if energy_add_kwh < 0 or saving_kwh_per_hour < 0:
            raise ValueError(f"{action_id}: enerji təsiri mənfi ola bilməz")
        self.action_id = action_id
        self.name = name
        self.energy_add_kwh = energy_add_kwh
        self.saving_kwh_per_hour = saving_kwh_per_hour
        self.tradeoff = tradeoff
        self.sector_id = sector_id

    @property
    def adds_energy(self):
        """True when the action adds one-off energy to the stock."""
        return self.energy_add_kwh > 0

    @property
    def effect_label(self):
        """Human readable effect, e.g. '+300 kWh' or '-25 kWh/saat'."""
        parts = []
        if self.energy_add_kwh:
            parts.append(f"+{self.energy_add_kwh:g} kWh")
        if self.saving_kwh_per_hour:
            parts.append(f"-{self.saving_kwh_per_hour:g} kWh/saat")
        return " / ".join(parts) if parts else "təsir yoxdur"

    def to_dict(self):
        return {
            "action_id": self.action_id,
            "name": self.name,
            "energy_add_kwh": round(self.energy_add_kwh, 2),
            "saving_kwh_per_hour": round(self.saving_kwh_per_hour, 2),
            "tradeoff": self.tradeoff,
            "sector_id": self.sector_id,
            "effect": self.effect_label,
        }

    def __repr__(self):
        return f"Strategy({self.action_id!r}, {self.name!r})"


def read_strategies(csv_path):
    """Load ``strategies.csv`` into an ordered {action_id: Strategy} dict."""
    rows = read_csv_dicts(csv_path, STRATEGY_COLUMNS)
    if not rows:
        raise ValueError(f"{csv_path}: tədbir sətri yoxdur")
    strategies = {}
    for row in rows:
        action_id = row["action_id"].upper()
        if not action_id:
            raise ValueError(f"{csv_path}: boş action_id")
        if action_id in strategies:
            raise ValueError(f"{csv_path}: təkrarlanan action_id {action_id}")
        strategies[action_id] = Strategy(
            action_id=action_id,
            name=row["name"],
            energy_add_kwh=read_number(row["energy_add_kwh"], "energy_add_kwh", csv_path),
            saving_kwh_per_hour=read_number(
                row["saving_kwh_per_hour"], "saving_kwh_per_hour", csv_path
            ),
            tradeoff=row["tradeoff"],
            sector_id=row["sector_id"],
        )
    return strategies


def select_strategies(available, action_ids):
    """Validate requested action codes and return Strategy objects.

    Unknown codes, repeated codes and more than MAX_ACTIONS actions are
    rejected with ValueError.
    """
    chosen = []
    seen = set()
    for raw in action_ids:
        action_id = str(raw).strip().upper()
        if not action_id:
            raise ValueError("Boş tədbir kodu")
        if action_id in seen:
            raise ValueError(f"Tədbir təkrar seçilə bilməz: {action_id}")
        if action_id not in available:
            raise ValueError(f"Naməlum tədbir kodu: {action_id}")
        seen.add(action_id)
        chosen.append(available[action_id])
    if len(chosen) > MAX_ACTIONS:
        raise ValueError(f"Ən çoxu {MAX_ACTIONS} tədbir seçilə bilər")
    return chosen


class EnergyPlan:
    """Effect of a set of strategies on the energy resource."""

    def __init__(self, energy, strategies=()):
        if energy.unit != "kWh":
            raise ValueError(f"Enerji resursu kWh olmalıdır, alındı: {energy.unit!r}")
        self.energy = energy
        self.strategies = list(strategies)

    @property
    def action_ids(self):
        return [strategy.action_id for strategy in self.strategies]

    @property
    def added_energy(self):
        return sum(strategy.energy_add_kwh for strategy in self.strategies)

    @property
    def total_saving(self):
        return sum(strategy.saving_kwh_per_hour for strategy in self.strategies)

    @property
    def energy_remaining(self):
        return self.energy.available + self.added_energy

    @property
    def consumption(self):
        return max(self.energy.consumption - self.total_saving, 0.0)

    @property
    def energy_percent(self):
        return self.energy_remaining / self.energy.capacity * 100.0

    @property
    def hours_remaining(self):
        """Hours the new energy stock lasts, or None when nothing is consumed."""
        if self.energy_remaining <= 0:
            return 0.0
        if self.consumption == 0:
            return None
        return self.energy_remaining / self.consumption

    def resource_hours(self, resources):
        """Hours per resource id, with the energy resource replaced by the plan."""
        hours = {}
        for resource in resources:
            if resource.resource_id == self.energy.resource_id:
                hours[resource.resource_id] = self.hours_remaining
            else:
                hours[resource.resource_id] = resource.hours_remaining
        return hours

    def colony_hours(self, resources):
        """Smallest remaining duration among all resources (None if none deplete)."""
        values = [hours for hours in self.resource_hours(resources).values() if hours is not None]
        if not values:
            return None
        return min(values)

    def status(self, resources, target=TARGET_HOURS):
        """STABILIZED when the colony reaches the target, else INSUFFICIENT."""
        colony = self.colony_hours(resources)
        if colony is None:
            return "STABILIZED"
        return "STABILIZED" if colony >= target else "INSUFFICIENT"

    def summary(self, resources, target=TARGET_HOURS):
        hours = self.hours_remaining
        colony = self.colony_hours(resources)
        return {
            "action_ids": self.action_ids,
            "energy_remaining": self.energy_remaining,
            "energy_percent": self.energy_percent,
            "consumption": self.consumption,
            "hours_remaining": hours,
            "colony_hours": colony,
            "status": self.status(resources, target),
        }


def compare_plans(strategies, energy, resources, max_actions=MAX_ACTIONS, limit=5, target=TARGET_HOURS):
    """Rank every 1..max_actions combination by colony hours (best first).

    Used only for the comparison table in the report; the mission strategy
    itself is chosen explicitly in main.py.
    """
    pool = sorted(strategies.values(), key=lambda strategy: strategy.action_id)
    plans = []
    for size in range(1, max_actions + 1):
        for combo in combinations(pool, size):
            plan = EnergyPlan(energy, combo)
            summary = plan.summary(resources, target)
            summary["total_saving"] = plan.total_saving
            summary["added_energy"] = plan.added_energy
            plans.append(summary)

    def sort_key(summary):
        hours = summary["colony_hours"]
        # Plans without depletion are ranked first, then by hours, then by code.
        return (hours is None, -(hours if hours is not None else 0.0), summary["action_ids"])

    plans.sort(key=sort_key)
    return plans[:limit]
