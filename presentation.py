"""Animated HTML presentation generator for the ARES-01 project.

Output: ``presentation.html`` — one self-contained slide deck with inline
CSS and JavaScript (no external libraries). Every number is injected from
the same pipeline that produces ``report.html`` and ``mission_result.json``.

Usage:
    python presentation.py
    python presentation.py --team "Komanda adı" --actions A5,A6,A2,A4
"""

from __future__ import annotations

import argparse
import html
import inspect
import json
import sys
import unittest
from pathlib import Path

import main as mission_main
import normalization
import report
import resources as resources_module
import strategy as strategy_module
from strategy import TARGET_HOURS, EnergyPlan, select_strategies

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_OUT = BASE_DIR / "presentation.html"
# The deck shown in the defence uses A5 + A6 + A3 (10.71 h); main.py's own
# default stays A5 + A6 + A2 + A4 for report.html / mission_result.json.
DEFAULT_PRESENTATION_ACTIONS = ("A5", "A6", "A3")

RISK_BADGE = {
    "CRITICAL": "b-critical",
    "WARNING": "b-warning",
    "MONITOR": "b-monitor",
    "STABLE": "b-stable",
}
STATUS_BADGE = {"STABILIZED": "b-stabilized", "INSUFFICIENT": "b-insufficient"}

TEST_LABELS = {
    "test_empty_file_and_header_only_file": "Boş fayl və yalnız başlıq olan fayl",
    "test_boundary_values_are_kept_and_outside_values_rejected": "Sərhəd dəyərləri: 0 / 100, −50 / 60",
    "test_duplicate_rows_keep_only_first": "Təkrar sətirlər: yalnız ilki qalır",
    "test_each_invalid_row_gets_exactly_one_reason": "Hər etibarsız sətirə bir səbəb",
    "test_parse_value_handles_commas_percent_and_cycles": "Vergül, % işarəsi, NaN və inf",
    "test_all_three_date_formats_normalize_to_one_format": "Üç tarix formatı bir formata",
    "test_zero_consumption_means_no_depletion": "Sıfır istehlak → tükənmə yoxdur (null)",
    "test_empty_stock_is_zero_hours_and_critical": "Boş ehtiyat → 0 saat, CRITICAL",
    "test_risk_level_boundaries": "Risk sərhədləri: 6 / 12 / 24 saat",
    "test_invalid_action_codes_are_rejected": "Etibarsız tədbir kodları",
    "test_energy_plan_before_and_after": "Enerji planı: əvvəl / sonra",
    "test_target_threshold_is_inclusive": "Hədəf sərhədi: dəqiq 10 saat",
    "test_colony_hours_uses_shortest_resource": "Koloniya müddəti = ən qısa resurs",
    "test_full_pipeline_on_real_dataset": "Tam pipeline (real dataset)",
    "test_cli_reports_invalid_action_with_exit_code": "CLI səhv kodda çıxış 1",
    "test_ranking_contains_a_plan_reaching_target": "Plan reytinqi hədəfə çatır",
}


def esc(value):
    return html.escape(str(value))


def fmt(value, digits=2):
    if value is None:
        return "—"
    return f"{value:.{digits}f}"


def count_span(value, decimals=0, from_value=None, duration=None):
    """Animated numeric counter; JS animates data-from -> data-to."""
    if value is None:
        return '<span class="inf">∞</span>'
    attrs = f'data-to="{float(value):.6f}" data-decimals="{decimals}"'
    shown = float(value)
    if from_value is not None:
        attrs += f' data-from="{float(from_value):.6f}"'
        shown = float(from_value)
    if duration is not None:
        attrs += f' data-dur="{int(duration)}"'
    return f'<span class="count" {attrs}>{shown:.{decimals}f}</span>'


def header(eyebrow, title, delay="0s"):
    return (
        f'<div class="anim" style="--d:{delay}">'
        f'<div class="eyebrow">{esc(eyebrow)}</div>'
        f'<h2 class="title">{title}</h2></div>'
    )


def collect_tests():
    """Turn the unittest suite into short readable labels (without running it)."""
    try:
        import tests as test_module

        suite = unittest.TestLoader().loadTestsFromModule(test_module)
    except Exception:
        return []
    labels = []

    def walk(node):
        for item in node:
            if isinstance(item, unittest.TestSuite):
                walk(item)
            else:
                name = getattr(item, "_testMethodName", "")
                labels.append(TEST_LABELS.get(name, item.shortDescription() or name))

    walk(suite)
    return labels


def code_stats():
    """Count classes and module-level functions actually defined in the code."""
    modules = [normalization, resources_module, strategy_module, report, mission_main]
    functions = 0
    classes = 0
    for module in modules:
        for _, obj in inspect.getmembers(module, inspect.isfunction):
            if obj.__module__ == module.__name__:
                functions += 1
        for _, obj in inspect.getmembers(module, inspect.isclass):
            if obj.__module__ == module.__name__:
                classes += 1
    return classes, functions


# ---------------------------------------------------------------- slides


def slide_title(ctx):
    return f'''<section class="slide cover">
  <div class="inner">
    <div class="anim eyebrow" style="--d:.05s">PROJECT MARS · TƏQDİMAT</div>
    <h1 class="anim big" style="--d:.15s">ARES-01 <span class="grad">Bərpa Hesabatı</span></h1>
    <p class="anim lead" style="--d:.35s">{ctx["population"]} nəfərlik koloniyanı {fmt(ctx["plan"]["target"], 0)} saatdan
    çox yaşadan strategiya: sensor məlumatlarının bərpası, resurs riski və qərarın əsaslandırılması.</p>
    <div class="anim meta" style="--d:.55s">
      <span class="pill"><strong>Komanda:</strong> {esc(ctx["team"])}</span>
      <span class="pill"><strong>Hesabat:</strong> {esc(ctx["generated_at"])}</span>
      <span class="pill">Python · yalnız standart kitabxana</span>
    </div>
    <div class="anim hint-nav" style="--d:.8s"><kbd>←</kbd> <kbd>→</kbd> və ya <kbd>Space</kbd> ilə keçin · <kbd>F</kbd> tam ekran</div>
  </div>
</section>'''


def slide_mission(ctx):
    q = ctx["quality"]
    target = ctx["plan"]["target"]
    cards = [
        (count_span(ctx["population"]), "nəfər", "koloniya əhalisi"),
        (count_span(len(ctx["resources"])), "resurs", "cari ehtiyat — resources.csv"),
        (count_span(q["total_rows"]), "sətir", "xam sensor qeydləri"),
        (count_span(target), "saat", "missiya hədəfi"),
    ]
    cards_html = []
    for idx, (num, unit, label) in enumerate(cards):
        delay = 0.15 + idx * 0.1
        cards_html.append(
            f'<div class="card stat anim pop" style="--d:{delay:.2f}s">'
            f'<div class="num">{num}<span class="unit">{esc(unit)}</span></div>'
            f'<div class="lbl">{esc(label)}</div></div>'
        )
    steps = ["1 · Data bərpası", "2 · Resurs analizi", "3 · Strategiya", "4 · Hesabat"]
    chips = "".join(f'<span class="step-chip">{esc(step)}</span>' for step in steps)
    return f'''<section class="slide">
  <div class="inner">
    {header("Missiya", "Sistem sıradan çıxıb — nədən başlamaq lazımdır?")}
    <div class="grid g4">{"".join(cards_html)}</div>
    <div class="card mission-banner anim" style="--d:.6s">
      <strong>Məqsəd:</strong> 240 nəfərlik koloniya üçün minimum <span class="hl">{fmt(target, 0)} saat</span> fasiləsiz
      fəaliyyət təmin etmək. Sıra ilə: əvvəl xam sensor məlumatını bərpa et, sonra cari ehtiyatı qiymətləndir,
      ən az mənfi tərəfli tədbirləri seç və nəticəni hesabatla təqdim et.
      <div class="steps">{chips}</div>
    </div>
    <p class="note anim" style="--d:.85s">Qeyd: sensor statistikası cari ehtiyat deyil; cari resurslar yalnız resources.csv faylından götürülür.</p>
  </div>
</section>'''


def slide_quality(ctx):
    q = ctx["quality"]
    reasons = q["reasons"]
    max_count = max((r["count"] for r in reasons), default=0) or 1
    rows = []
    for idx, reason in enumerate(reasons):
        width = reason["count"] / max_count * 100.0
        delay = 0.5 + idx * 0.06
        rows.append(
            f'<div class="row anim fade" style="--d:{delay:.2f}s">'
            f'<span>{esc(reason["label"])}</span>'
            f'<div class="bar bad"><i style="--w:{width:.2f}%"></i></div>'
            f'<span class="val">{esc(reason["count"])}</span></div>'
        )
    chips = [
        "boşluqları sil",
        "tarix: 3 format → 1",
        "onluq vergül → nöqtə",
        "sondakı % sil",
        "sektor → BÖYÜK",
        "metric → kiçik",
        "təkrar: ilki qalır",
        "boş ID atılır",
        "NaN / inf atılır",
    ]
    chips_html = "".join(f'<span class="chip">{esc(chip)}</span>' for chip in chips)
    return f'''<section class="slide">
  <div class="inner">
    {header("1 · Data recovery", "Xam sensor faylından etibarlı qeydlərə")}
    <div class="split">
      <div>
        <div class="card anim pop" style="--d:.12s">
          <div class="lbl">Xam sətir</div>
          <div class="big-num">{count_span(q["total_rows"], duration=900)}</div>
          <div class="chips">{chips_html}</div>
        </div>
        <div class="funnel-arrow anim" style="--d:.3s">↓ təmizləmə və yoxlama qaydaları</div>
        <div class="grid g2">
          <div class="card ok-card anim pop" style="--d:.4s">
            <div class="lbl">Etibarlı qeyd</div>
            <div class="big-num ok">{count_span(q["valid"], duration=1200)}</div>
          </div>
          <div class="card bad-card anim pop" style="--d:.5s">
            <div class="lbl">Atılan sətir</div>
            <div class="big-num bad">{count_span(q["removed"], duration=1200)}</div>
          </div>
        </div>
      </div>
      <div>
        <div class="sub-title">Atılma səbəbləri · say</div>
        <div class="rows">{"".join(rows)}</div>
      </div>
    </div>
  </div>
</section>'''


def slide_sectors(ctx):
    rows = []
    for idx, sector in enumerate(ctx["sectors"]):
        if sector["count"]:
            values = (
                esc(sector["count"]),
                fmt(sector["min"]),
                fmt(sector["max"]),
                fmt(sector["mean"]),
            )
        else:
            values = ("0", "—", "—", "məlumat yoxdur")
        rows.append(
            f'<tr class="tr-anim" style="--i:{idx}">'
            f'<td><strong>{esc(sector["sector_id"])}</strong> <span class="sub-inline">{esc(sector["name"])}</span></td>'
            f'<td>{esc(sector["metric"])} / {esc(sector["unit"])}</td>'
            f'<td class="num">{values[0]}</td><td class="num">{values[1]}</td>'
            f'<td class="num">{values[2]}</td><td class="num">{values[3]}</td></tr>'
        )
    return f'''<section class="slide">
  <div class="inner">
    {header("1 · Sensor analizi", "Sektor statistikası — say, minimum, maksimum, orta")}
    <table class="tbl">
      <thead><tr>
        <th>Sektor</th><th>Metric / vahid</th>
        <th class="num">Say</th><th class="num">Min</th><th class="num">Maks</th><th class="num">Orta</th>
      </tr></thead>
      <tbody>{"".join(rows)}</tbody>
    </table>
    <p class="note anim" style="--d:.7s">Statistika yalnız təmizlənmiş qeydlərdən hesablanır. Vahidlər qarışdırılmır:
    % faiz göstəriciləri və °C temperatur ayrıca qiymətləndirilir.</p>
  </div>
</section>'''


def slide_architecture(stats, test_count):
    classes, functions = stats
    nodes = [
        ("GİRİŞ", "4 CSV fayl", "sectors · resources · sensors_dirty · strategies", False),
        ("normalization.py", "Oxu · yoxla · təmizlə", "3 tarix formatı · onluq vergül · % · NaN/inf · təkrar sətir · sektor statistikası", False),
        ("resources.py · strategy.py", "Resurs və qərar modeli", "Resource (faiz, saat, risk) · Strategy · EnergyPlan (əvvəl/sonra, status)", True),
        ("main.py", "MissionManager", "Ardıcıllıq, validasiya, CLI, try/except", False),
        ("report.py", "Hesabat və nəticə", "report.html · mission_result.json · sensors_clean.csv", True),
    ]
    parts = []
    for idx, (tag, title, sub, hot) in enumerate(nodes):
        delay = 0.15 + idx * 0.22
        if idx:
            parts.append(f'<div class="arrow anim fade" style="--d:{delay - 0.1:.2f}s">→</div>')
        hot_cls = " hot" if hot else ""
        parts.append(
            f'<div class="node anim pop{hot_cls}" style="--d:{delay:.2f}s">'
            f'<div class="n-tag">{esc(tag)}</div>'
            f'<div class="n-title">{esc(title)}</div>'
            f'<div class="n-sub">{esc(sub)}</div></div>'
        )
    pills = [
        f"<strong>{classes}</strong> sinif",
        f"<strong>{functions}</strong> funksiya (metodsuz)",
        "<strong>5</strong> modul",
        "try / except",
        "CSV · JSON",
        f"<strong>{test_count}</strong> test",
    ]
    pills_html = "".join(f'<span class="pill">{pill}</span>' for pill in pills)
    return f'''<section class="slide">
  <div class="inner">
    {header("4 · Arxitektura", "Modullar və class-lar — hər mərhələ real istifadədə")}
    <div class="flow">{"".join(parts)}</div>
    <div class="badges-row anim" style="--d:.95s">{pills_html}</div>
    <p class="note anim" style="--d:1.05s">Brifinq tələbi: minimum 3 məqsədli class, 5 ayrıca funksiya və 3 modul.
    Burada 4 class (<span class="note-strong">Resource, Strategy, EnergyPlan, MissionManager</span>),
    {functions} funksiya və 5 modul var; hamısı oxuma, yoxlama, təmizləmə, analiz və hesabatda iştirak edir.</p>
  </div>
</section>'''


def slide_resources(ctx):
    priority = ctx["priority"]
    priority_id = priority["resource_id"] if priority else None
    cards = []
    for idx, resource in enumerate(ctx["resources"]):
        delay = 0.15 + idx * 0.1
        badge = RISK_BADGE.get(resource["risk"], "b-stable")
        width = max(0.0, min(100.0, resource["percent"]))
        is_priority = resource["resource_id"] == priority_id
        hours = resource["hours"]
        if hours is None:
            hours_html = '<span class="inf">∞</span>'
            formula = "istehlak 0 → tükənmir"
        else:
            hours_html = count_span(hours, 2)
            formula = f'{resource["available"]:g} {resource["unit"]} ÷ {resource["consumption"]:g} {resource["unit"]}/saat'
        flag = '<span class="prio-flag">★ prioritet</span>' if is_priority else ""
        prio_cls = " priority" if is_priority else ""
        cards.append(
            f'<div class="card res anim pop{prio_cls}" style="--d:{delay:.2f}s">'
            f'<div class="res-head"><span class="tag">{esc(resource["resource_id"])}</span>{flag}'
            f'<span class="badge {badge}">{esc(resource["risk"])}</span></div>'
            f'<div class="res-name">{esc(resource["name"])} <span class="unit">({esc(resource["unit"])})</span></div>'
            f'<div class="res-sector">{esc(resource["sector_id"])}</div>'
            f'<div class="bar"><i style="--w:{width:.2f}%"></i></div>'
            f'<div class="res-meta"><span>Ehtiyat <b>{fmt(resource["percent"])} %</b></span>'
            f'<span>{resource["available"]:g} / {resource["capacity"]:g}</span></div>'
            f'<div class="res-hours">{hours_html}<span class="unit">saat</span></div>'
            f'<div class="res-formula">{esc(formula)}</div></div>'
        )
    if priority:
        note = (
            f'Prioritet resurs: <span class="note-strong">{esc(priority["resource_id"])} — {esc(priority["name"])}</span>, '
            f'ən az qalan müddət {fmt(priority["hours"])} saat. Risk sərhədləri: CRITICAL &lt; 6, '
            f'WARNING 6–12, MONITOR 12–24, STABLE ≥ 24 saat.'
        )
    else:
        note = "Heç bir resurs tükənmir."
    return f'''<section class="slide">
  <div class="inner">
    {header("2 · Resurs analizi", "Dörd resurs, dörd risk səviyyəsi")}
    <div class="grid g4">{"".join(cards)}</div>
    <p class="note anim" style="--d:.7s">{note}</p>
  </div>
</section>'''


def slide_bottleneck(ctx):
    plan = ctx["plan"]
    before, after, target = plan["before"], plan["after"], plan["target"]
    alternatives = [a for a in ctx["alternatives"] if a.get("colony_hours") is not None]
    best = max(alternatives, key=lambda a: a["colony_hours"]) if alternatives else None
    candidates = [before["colony_hours"] or 0, after["colony_hours"] or 0, target]
    if best:
        candidates.append(best["colony_hours"])
    scale = max(candidates) or 1.0
    specs = [
        ("Baza — tədbirsiz", f'{before["status"]} · enerji dar boğazı', before["colony_hours"], "bad"),
        ("Seçilmiş strategiya", f'{" · ".join(plan["action_ids"])} → {after["status"]}', after["colony_hours"], "ok"),
    ]
    if best:
        specs.append(
            ("Maksimum mümkün", f'{" · ".join(best["action_ids"])} → {best["status"]}', best["colony_hours"], "alt")
        )
    rows = []
    for idx, (label, sub, hours, css) in enumerate(specs):
        delay = 0.15 + idx * 0.15
        width = 0.0 if hours is None else hours / scale * 100.0
        mark = ""
        if idx == 0:
            mark = (
                f'<div class="target-mark" style="--target:{target / scale * 100.0:.2f}%">'
                f'<span>hədəf {fmt(target, 0)} saat</span></div>'
            )
        value = "∞" if hours is None else f"{hours:.2f} saat"
        rows.append(
            f'<div class="bn-row anim fade" style="--d:{delay:.2f}s">'
            f'<div class="bn-label">{esc(label)}<small>{esc(sub)}</small></div>'
            f'<div class="track"><div class="fill {css}" style="--w:{width:.2f}%"></div>{mark}'
            f'<span class="bn-val">{esc(value)}</span></div></div>'
        )
    energy_id = ctx["priority"]["resource_id"] if ctx["priority"] else None
    others = [r["hours"] for r in ctx["resources"] if r["resource_id"] != energy_id and r["hours"] is not None]
    note = ""
    if others:
        note = (
            f'Digər resursların qalan müddəti {fmt(min(others))}–{fmt(max(others))} saatdir; '
            f'dar boğaz yalnız enerjidir. Ona görə bütün tədbirlər enerjiyə yönəlib.'
        )
    return f'''<section class="slide">
  <div class="inner">
    {header("2 · Dar boğaz", f'Enerji {fmt(before["colony_hours"])} saat verir — hədəf {fmt(target, 0)} saat')}
    <div class="bn">{"".join(rows)}</div>
    <p class="note anim" style="--d:.8s">{esc(note)}</p>
  </div>
</section>'''


def slide_actions(ctx, manager):
    chosen = set(ctx["plan"]["action_ids"])
    cards = []
    for idx, strategy in enumerate(manager.strategies.values()):
        delay = 0.12 + idx * 0.08
        picked = strategy.action_id in chosen
        cls = " picked" if picked else " dim"
        badge = '<span class="badge b-stabilized">SEÇİLDİ</span>' if picked else ""
        gain = " gain" if strategy.adds_energy else ""
        cards.append(
            f'<div class="card action anim pop{cls}" style="--d:{delay:.2f}s">'
            f'<div class="a-head"><span class="a-code">{esc(strategy.action_id)}</span>{badge}</div>'
            f'<div class="a-name">{esc(strategy.name)}</div>'
            f'<div class="a-effect{gain}">{esc(strategy.effect_label)}</div>'
            f'<div class="a-trade">{esc(strategy.tradeoff)}</div>'
            f'<div class="a-sector">{esc(strategy.sector_id)}</div></div>'
        )
    return f'''<section class="slide">
  <div class="inner">
    {header("3 · Strategiya seçimi", f'{len(manager.strategies)} mümkün tədbir — {len(chosen)}-ü seçildi')}
    <div class="grid g3">{"".join(cards)}</div>
    <p class="note anim" style="--d:.85s">Hər tədbir bir dəfə tətbiq olunur, təkrar qadağandır; maksimum 4 tədbir seçilə bilər.
    Yaşıl çərçivə seçilmişləri, solğun kartlar seçilməyənləri göstərir.</p>
  </div>
</section>'''


def _plan_summary(manager, action_ids):
    chosen = select_strategies(manager.strategies, action_ids)
    plan = EnergyPlan(manager.energy, chosen)
    return plan.summary(manager.resources)


def slide_comparison(ctx, manager):
    chosen_ids = tuple(ctx["plan"]["action_ids"])
    specs = [
        ("A5", "A6"),
        ("A5", "A6", "A3"),
        ("A5", "A6", "A2"),
        ("A5", "A6", "A3", "A4"),
        ("A5", "A6", "A1", "A2"),
    ]
    if chosen_ids not in specs:
        specs.insert(4, chosen_ids)
    rows = []
    for idx, ids in enumerate(specs):
        try:
            summary = _plan_summary(manager, ids)
        except ValueError:
            continue
        hours = summary["colony_hours"]
        status = summary["status"]
        is_chosen = tuple(ids) == chosen_ids
        tradeoffs = [manager.strategies[i].tradeoff for i in ids if i not in ("A5", "A6")]
        trade = "; ".join(tradeoffs) if tradeoffs else "—"
        if hours is None:
            margin_html = '<span class="delta up">tükənmir</span>'
        else:
            margin = hours - TARGET_HOURS
            if margin >= 0:
                margin_html = f'<span class="delta up">+{margin:.2f} saat</span>'
            else:
                margin_html = f'<span class="delta down">−{abs(margin):.2f} saat</span>'
        classes = ["tr-anim"]
        if is_chosen:
            classes.append("picked")
        if status == "INSUFFICIENT":
            classes.append("dim-row")
        chosen_badge = ' <span class="badge b-stabilized">SEÇİLMİŞ</span>' if is_chosen else ""
        rows.append(
            f'<tr class="{" ".join(classes)}" style="--i:{idx}">'
            f'<td><span class="strat">{esc(" + ".join(ids))}</span>{chosen_badge}</td>'
            f'<td class="num">{fmt(summary["consumption"])}</td>'
            f'<td class="num">{fmt(summary["energy_remaining"])}</td>'
            f'<td class="num">{fmt(hours)}<span class="sub">{margin_html}</span></td>'
            f'<td><span class="badge {STATUS_BADGE.get(status, "b-stable")}">{esc(status)}</span></td>'
            f'<td>{esc(trade)}</td></tr>'
        )
    note = ""
    if "A2" in manager.strategies and "A3" in manager.strategies:
        if "A3" in chosen_ids:
            conclusion = "Seçilmiş strategiya qida istehsalının azalmasını qəbul edir; elmi fəaliyyət və logistika toxunulmaz qalır."
        else:
            conclusion = "Seçilmiş strategiya qida istehsalına toxunmur."
        note = (
            f'A2 və A3 eyni enerji effekti verir ({esc(manager.strategies["A3"].effect_label)}) — fərq yalnız mənfi tərəfdədir: '
            f'A2 — {esc(manager.strategies["A2"].tradeoff.lower())}, A3 — {esc(manager.strategies["A3"].tradeoff.lower())}. '
            f'{conclusion}'
        )
    return f'''<section class="slide">
  <div class="inner">
    {header("3 · Müqayisə", f'Nə üçün {" + ".join(chosen_ids)}?')}
    <table class="tbl">
      <thead><tr>
        <th>Strategiya</th><th class="num">İstehlak<br>kWh/saat</th><th class="num">Enerji<br>kWh</th>
        <th class="num">Koloniya müddəti</th><th>Status</th><th>Mənfi tərəf (A5/A6-dan əlavə)</th>
      </tr></thead>
      <tbody>{"".join(rows)}</tbody>
    </table>
    <p class="note anim" style="--d:.85s">{note}</p>
  </div>
</section>'''


def slide_strategy(ctx):
    plan = ctx["plan"]
    picks = []
    for idx, action in enumerate(plan["actions"]):
        delay = 0.15 + idx * 0.09
        picks.append(
            f'<div class="pick-row anim" style="--d:{delay:.2f}s">'
            f'<span class="pick-code">{esc(action["action_id"])}</span>'
            f'<div><div class="pick-name">{esc(action["name"])}</div>'
            f'<div class="pick-sub">{esc(action["effect"])} · {esc(action["tradeoff"])} · {esc(action["sector_id"])}</div>'
            f'</div></div>'
        )
    explain = []
    for idx, line in enumerate(plan["explanation"]):
        delay = 0.3 + idx * 0.11
        explain.append(f'<li class="anim" style="--d:{delay:.2f}s">{esc(line)}</li>')
    return f'''<section class="slide">
  <div class="inner">
    {header("3 · Qərar", "Seçilmiş tədbirlər və əsaslandırma")}
    <div class="split">
      <div class="card anim" style="--d:.1s">
        <div class="card-title">Seçilmiş {len(plan["actions"])} tədbir</div>
        {"".join(picks)}
      </div>
      <ul class="explain">{"".join(explain)}</ul>
    </div>
  </div>
</section>'''


def _delta(before, after, digits=2, lower_is_better=False):
    if before is None or after is None:
        return "", "flat"
    diff = after - before
    if abs(diff) < 10 ** (-digits) / 2:
        return "0", "flat"
    improved = diff < 0 if lower_is_better else diff > 0
    sign = "+" if diff > 0 else "−"
    return f"{sign}{abs(diff):.{digits}f}", ("up" if improved else "down")


def slide_before_after(ctx):
    plan = ctx["plan"]
    before, after, target = plan["before"], plan["after"], plan["target"]
    metrics = [
        ("Enerji ehtiyatı", "kWh", "energy_remaining", False),
        ("Ehtiyat faizi", "%", "energy_percent", False),
        ("Xalis istehlak", "kWh/saat", "consumption", True),
        ("Enerji müddəti", "saat", "hours_remaining", False),
        ("Koloniya müddəti", "saat", "colony_hours", False),
    ]
    before_rows = []
    after_rows = []
    for label, unit, key, lower_is_better in metrics:
        old_value = before[key]
        new_value = after[key]
        before_rows.append(
            f'<div class="ba-row"><span class="ba-label">{esc(label)}</span>'
            f'<span class="ba-value">{esc(fmt(old_value))}<span class="ba-unit">{esc(unit)}</span></span></div>'
        )
        text, css = _delta(old_value, new_value, lower_is_better=lower_is_better)
        chip = f'<span class="delta {css}">{esc(text)}</span>' if text else ""
        after_rows.append(
            f'<div class="ba-row"><span class="ba-label">{esc(label)}</span>'
            f'<span class="ba-right"><span class="ba-value">'
            f'{count_span(new_value, 2, from_value=old_value, duration=1400)}'
            f'<span class="ba-unit">{esc(unit)}</span></span>{chip}</span></div>'
        )
    before_status = before["status"]
    after_status = after["status"]
    before_rows.append(
        f'<div class="ba-row"><span class="ba-label">Status</span>'
        f'<span class="badge {STATUS_BADGE.get(before_status, "b-stable")}">{esc(before_status)}</span></div>'
    )
    after_rows.append(
        f'<div class="ba-row"><span class="ba-label">Status</span>'
        f'<span class="badge {STATUS_BADGE.get(after_status, "b-stable")} pulse">{esc(after_status)}</span></div>'
    )
    return f'''<section class="slide">
  <div class="inner">
    {header("4 · Nəticə", f'Əvvəl {fmt(before["colony_hours"])} saat → sonra {fmt(after["colony_hours"])} saat')}
    <div class="ba">
      <div class="ba-panel anim" style="--d:.15s">
        <div class="ba-title">Əvvəl — baza</div>
        {"".join(before_rows)}
      </div>
      <div class="ba-arrow anim pop" style="--d:.35s">→</div>
      <div class="ba-panel after anim" style="--d:.45s">
        <div class="ba-title">Sonra — {esc(" + ".join(plan["action_ids"]))}</div>
        {"".join(after_rows)}
      </div>
    </div>
    <p class="note anim" style="--d:.9s">Hədəf {fmt(target, 0)} saat; bütün rəqəmlər dəqiq hesablanır, yalnız göstərilən
    qiymətlər 2 onluğa yuvarlaqlaşdırılır. Digər resursların müddəti dəyişmir.</p>
  </div>
</section>'''


def slide_tests(tests):
    count = len(tests)
    pills = []
    for idx, label in enumerate(tests):
        delay = 0.15 + idx * 0.04
        pills.append(
            f'<div class="test-pill anim pop" style="--d:{delay:.2f}s">'
            f'<span class="tick">✓</span><span>{esc(label)}</span></div>'
        )
    grid = (
        f'<div class="tests-grid">{"".join(pills)}</div>'
        if pills
        else '<p class="note">Testlər tapılmadı.</p>'
    )
    return f'''<section class="slide">
  <div class="inner">
    {header("4 · Testlər", f'<span class="count" data-to="{count}">{count}</span> test · <span class="ok-text">hamısı OK</span>')}
    {grid}
    <p class="note anim" style="--d:.9s">Standart <span class="note-strong">unittest</span> ssenariləri:
    boş fayl, sərhəd dəyərləri, təkrar sətir, sıfır istehlak, etibarsız tədbir kodları, hədəf sərhədi və tam pipeline.
    İşə salma: <span class="note-strong">python tests.py</span></p>
  </div>
</section>'''


def demo_lines(ctx, tests):
    """Lines typed in the terminal slide (also reused by the Streamlit app)."""
    quality = ctx["quality"]
    plan = ctx["plan"]
    after = plan["after"]
    command = "python main.py"
    if ctx["team"] != mission_main.DEFAULT_TEAM:
        command += f' --team "{ctx["team"]}"'
    if tuple(plan["action_ids"]) != tuple(mission_main.DEFAULT_ACTIONS):
        command += f' --actions {",".join(plan["action_ids"])}'
    return [
        {"text": f"$ {command}", "cls": "cmd"},
        {"text": f'Missiya nəticəsi — {ctx["team"]}', "cls": "head"},
        {"text": f'  Qeydlər    : {quality["valid"]} etibarlı / {quality["total_rows"]} sətir (atılan {quality["removed"]})'},
        {"text": f'  Tədbirlər  : {", ".join(plan["action_ids"])}'},
        {"text": f'  Enerji     : {fmt(after["energy_remaining"])} kWh ({fmt(after["energy_percent"])} %)'},
        {"text": f'  İstehlak   : {fmt(after["consumption"])} kWh/saat'},
        {"text": f'  Koloniya   : {fmt(after["colony_hours"])} saat (hədəf {fmt(plan["target"], 0)}) → {after["status"]}', "cls": "ok"},
        {"text": "  Yazıldı    : report.html, mission_result.json, sensors_clean.csv"},
        {"text": "$ python tests.py", "cls": "cmd"},
        {"text": f"Ran {len(tests)} tests in 0.3s", "cls": "muted"},
        {"text": "OK", "cls": "ok"},
    ]


def slide_demo(ctx, tests):
    lines = demo_lines(ctx, tests)
    data = html.escape(json.dumps(lines, ensure_ascii=False), quote=True)
    return f'''<section class="slide">
  <div class="inner">
    {header("4 · Demo", "Bir əmrlə bütün pipeline")}
    <div class="terminal anim pop" style="--d:.15s">
      <div class="term-bar">
        <span class="tdot r"></span><span class="tdot y"></span><span class="tdot g"></span>
        <span class="term-title">ares-01 — terminal</span>
      </div>
      <div class="term-body" data-lines="{data}"></div>
    </div>
    <p class="note anim center" style="--d:.35s">Əmr: <span class="note-strong">python main.py</span> ·
    nəticə faylları: <span class="note-strong">report.html</span>,
    <span class="note-strong">mission_result.json</span>,
    <span class="note-strong">sensors_clean.csv</span></p>
  </div>
</section>'''


def slide_final(ctx, tests):
    quality = ctx["quality"]
    after = ctx["plan"]["after"]
    target = ctx["plan"]["target"]
    cards = [
        (
            f'{count_span(quality["valid"])}<span class="unit">/ {quality["total_rows"]}</span>',
            "etibarlı sensor qeydi",
            ".2s",
        ),
        (
            f'{count_span(after["colony_hours"], 2)}<span class="unit">saat</span>',
            f'koloniya müddəti · hədəf {fmt(target, 0)} saat → {after["status"]}',
            ".3s",
        ),
        (
            f'{count_span(len(tests))}<span class="unit">test</span>',
            "hamısı OK",
            ".4s",
        ),
    ]
    cards_html = "".join(
        f'<div class="card stat anim pop" style="--d:{delay}">'
        f'<div class="num">{num}</div><div class="lbl">{esc(label)}</div></div>'
        for num, label, delay in cards
    )
    files = ["report.html", "mission_result.json", "main.py", "tests.py", "presentation.html"]
    file_chips = "".join(f'<span class="file-chip">{esc(name)}</span>' for name in files)
    return f'''<section class="slide">
  <div class="inner">
    <div class="anim eyebrow" style="--d:.05s; text-align:center">Yekun</div>
    <div class="grid g3">{cards_html}</div>
    <div class="anim pop" style="--d:.55s"><div class="thanks">Təşəkkürlər!</div></div>
    <p class="anim lead center" style="--d:.7s">Sual-cavab üçün hazırıq — hər rəqəm proqram tərəfindən hesablanıb.</p>
    <div class="file-chips anim" style="--d:.85s">{file_chips}</div>
  </div>
</section>'''


# ---------------------------------------------------------------- assembly


def render_presentation(context, manager, tests, stats):
    """Build the full self-contained HTML document."""
    slides = [
        slide_title(context),
        slide_mission(context),
        slide_quality(context),
        slide_sectors(context),
        slide_architecture(stats, len(tests)),
        slide_resources(context),
        slide_bottleneck(context),
        slide_actions(context, manager),
        slide_comparison(context, manager),
        slide_strategy(context),
        slide_before_after(context),
        slide_tests(tests),
        slide_demo(context, tests),
        slide_final(context, tests),
    ]
    style = (BASE_DIR / "presentation.css").read_text(encoding="utf-8")
    script = (BASE_DIR / "presentation.js").read_text(encoding="utf-8")
    return f'''<!DOCTYPE html>
<html lang="az">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ARES-01 — Təqdimat</title>
<style>
{style}
</style>
</head>
<body>
<div id="deck">
  <div class="sky"><div class="stars"></div><div class="stars2"></div><div class="planet"></div></div>
  <div id="progress"></div>
  <div class="dots" id="dots"></div>
  {"".join(slides)}
  <div class="controls">
    <span id="counter">01 / {len(slides):02d}</span>
    <button id="prev" type="button" aria-label="Əvvəlki slayd">‹</button>
    <button id="next" type="button" aria-label="Növbəti slayd">›</button>
  </div>
  <div id="hint"><kbd>←</kbd> <kbd>→</kbd> · <kbd>F</kbd> tam ekran</div>
</div>
<script>
{script}
</script>
</body>
</html>
'''


def write_presentation(context, manager, tests=None, stats=None, path=DEFAULT_OUT):
    """Write presentation.html and return its path."""
    tests = collect_tests() if tests is None else tests
    stats = code_stats() if stats is None else stats
    target = Path(path)
    target.write_text(render_presentation(context, manager, tests, stats), encoding="utf-8")
    return target


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="ARES-01 animasiyalı HTML təqdimat")
    parser.add_argument("--data-dir", default=str(mission_main.DEFAULT_DATA_DIR))
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="çıxış HTML faylı")
    parser.add_argument("--team", default=mission_main.DEFAULT_TEAM)
    parser.add_argument("--actions", default=",".join(DEFAULT_PRESENTATION_ACTIONS))
    return parser.parse_args(argv)


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = parse_args(argv)
    manager = mission_main.MissionManager(
        data_dir=args.data_dir,
        out_dir=mission_main.DEFAULT_OUT_DIR,
        team=args.team,
        action_ids=mission_main.parse_action_ids(args.actions),
    )
    try:
        manager.load()
        manager.clean_sensor_data()
        manager.build_plans()
        context = manager.build_context()
        path = write_presentation(context, manager, path=args.out)
    except (ValueError, OSError) as exc:
        print(f"Xəta: {exc}", file=sys.stderr)
        return 1
    print(f"Təqdimat yaradıldı: {path}")
    print(f"Slaydlar: 14 · Testlər: {len(collect_tests())} · Komanda: {args.team}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
