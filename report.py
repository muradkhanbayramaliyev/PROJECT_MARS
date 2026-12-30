"""HTML report and JSON result generation for the ARES-01 mission.

Every number in the report comes from the mission context built in
main.py; nothing is typed into the HTML by hand.
"""

from __future__ import annotations

import html
import json
from pathlib import Path

RISK_CLASSES = {
    "CRITICAL": "critical",
    "WARNING": "warning",
    "MONITOR": "monitor",
    "STABLE": "stable",
}

STATUS_CLASSES = {
    "STABILIZED": "stabilized",
    "INSUFFICIENT": "insufficient",
}

STYLE = """
:root {
  --bg: #12100e;
  --panel: #1c1917;
  --panel-alt: #221f1c;
  --line: #3a342f;
  --text: #ece6df;
  --muted: #a89f94;
  --accent: #e2703a;
  --ok: #4caf7d;
  --warn: #e0a63c;
  --bad: #e05a4f;
  --monitor: #4f8fe0;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  padding: 0 0 48px;
  background: radial-gradient(circle at top, #2a1c14 0%, var(--bg) 55%);
  color: var(--text);
  font-family: "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  line-height: 1.5;
}
header.hero {
  padding: 40px 32px 24px;
  border-bottom: 1px solid var(--line);
  background: linear-gradient(120deg, rgba(226, 112, 58, 0.18), transparent 65%);
}
header.hero h1 { margin: 0 0 6px; font-size: 30px; letter-spacing: 0.5px; }
header.hero p { margin: 2px 0; color: var(--muted); font-size: 14px; }
main { max-width: 1120px; margin: 0 auto; padding: 0 24px; }
section { margin-top: 32px; }
h2 {
  font-size: 19px;
  margin: 0 0 14px;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--line);
  color: var(--accent);
  letter-spacing: 0.4px;
}
h3 { font-size: 15px; margin: 18px 0 8px; color: var(--text); }
p, li { font-size: 14px; }
ul.explain { margin: 8px 0 0; padding-left: 20px; }
ul.explain li { margin-bottom: 6px; color: var(--muted); }
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; }
.card {
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 14px 16px;
}
.card .label { font-size: 12px; text-transform: uppercase; letter-spacing: 0.8px; color: var(--muted); }
.card .value { font-size: 24px; font-weight: 600; margin-top: 4px; }
.card .hint { font-size: 12px; color: var(--muted); margin-top: 2px; }
table { width: 100%; border-collapse: collapse; background: var(--panel); border-radius: 10px; overflow: hidden; }
th, td { padding: 9px 12px; text-align: left; font-size: 13.5px; border-bottom: 1px solid var(--line); }
th { background: var(--panel-alt); color: var(--muted); font-weight: 600; text-transform: uppercase; font-size: 11.5px; letter-spacing: 0.6px; }
tbody tr:last-child td { border-bottom: none; }
tbody tr.priority { background: rgba(226, 112, 58, 0.12); }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
.badge {
  display: inline-block;
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 700;
  letter-spacing: 0.6px;
}
.badge.critical, .badge.insufficient { background: rgba(224, 90, 79, 0.2); color: var(--bad); }
.badge.warning { background: rgba(224, 166, 60, 0.2); color: var(--warn); }
.badge.monitor { background: rgba(79, 143, 224, 0.2); color: var(--monitor); }
.badge.stable, .badge.stabilized { background: rgba(76, 175, 125, 0.2); color: var(--ok); }
.up { color: var(--ok); font-weight: 600; }
.down { color: var(--bad); font-weight: 600; }
.flat { color: var(--muted); }
.note { color: var(--muted); font-size: 13px; margin-top: 8px; }
footer { max-width: 1120px; margin: 36px auto 0; padding: 16px 24px 0; border-top: 1px solid var(--line); color: var(--muted); font-size: 12.5px; }
@media (max-width: 640px) {
  header.hero { padding: 28px 18px 18px; }
  main { padding: 0 14px; }
  th, td { padding: 7px 8px; font-size: 12.5px; }
}
"""


def _escape(value):
    """Escape a value for safe HTML output."""
    return html.escape(str(value))


def format_number(value, digits=2):
    """Format a number with fixed decimals, or an em dash for None."""
    if value is None:
        return "—"
    return f"{value:.{digits}f}"


def format_delta(before, after, digits=2, unit="", lower_is_better=False):
    """HTML snippet showing the change between two values.

    ``lower_is_better`` flips the colour: a drop in consumption is good.
    """
    if before is None or after is None:
        return '<span class="flat">—</span>'
    diff = after - before
    if abs(diff) < 10 ** (-digits) / 2:
        return '<span class="flat">0</span>'
    improved = diff < 0 if lower_is_better else diff > 0
    css = "up" if improved else "down"
    sign = "+" if diff > 0 else "−"
    return f'<span class="{css}">{sign}{format_number(abs(diff), digits)}{_escape(unit)}</span>'


def _badge(kind, mapping):
    css = mapping.get(kind, "flat")
    return f'<span class="badge {css}">{_escape(kind)}</span>'


def _table(headers, rows, css_class="", row_classes=None, numeric_from=1):
    """Build an HTML table from headers and rows of already formatted cells."""
    if not rows:
        return '<p class="note">Məlumat yoxdur.</p>'
    head = "".join(
        f'<th class="num">{_escape(title)}</th>' if index >= numeric_from else f"<th>{_escape(title)}</th>"
        for index, title in enumerate(headers)
    )
    body = []
    for index, row in enumerate(rows):
        css = ""
        if row_classes and index < len(row_classes) and row_classes[index]:
            css = f' class="{row_classes[index]}"'
        cells = []
        for column, cell in enumerate(row):
            if column >= numeric_from:
                cells.append(f'<td class="num">{cell}</td>')
            else:
                cells.append(f"<td>{cell}</td>")
        body.append(f"<tr{css}>{''.join(cells)}</tr>")
    return (
        f'<table class="{css_class}"><thead><tr>{head}</tr></thead>'
        f'<tbody>{"".join(body)}</tbody></table>'
    )


def _summary_cards(context):
    quality = context["quality"]
    plan = context["plan"]
    after = plan["after"]
    target = plan["target"]
    cards = [
        ("Etibarlı qeyd", format_number(quality["valid"], 0), f'{format_number(quality["total_rows"], 0)} sətirdən'),
        ("Atılan qeyd", format_number(quality["removed"], 0), "səbəblər aşağıda"),
        ("Enerji ehtiyatı", format_number(after["energy_remaining"]), "kWh"),
        ("Xalis istehlak", format_number(after["consumption"]), "kWh/saat"),
        ("Koloniya müddəti", format_number(after["colony_hours"]), f"hədəf {format_number(target, 0)} saat"),
        ("Missiya statusu", _badge(after["status"], STATUS_CLASSES), "seçilmiş strategiya ilə"),
    ]
    parts = []
    for label, value, hint in cards:
        parts.append(
            f'<div class="card"><div class="label">{_escape(label)}</div>'
            f'<div class="value">{value}</div><div class="hint">{_escape(hint)}</div></div>'
        )
    return f'<div class="cards">{"".join(parts)}</div>'


def _quality_section(context):
    quality = context["quality"]
    rows = [
        [
            _escape(reason["label"]),
            format_number(reason["count"], 0),
            format_number(reason["share"], 2) + " %",
        ]
        for reason in quality["reasons"]
    ]
    table = _table(("Atılma səbəbi", "Say", "Pay"), rows, numeric_from=1)
    return (
        f"<p>Ümumi sətir: <strong>{format_number(quality['total_rows'], 0)}</strong> · "
        f"etibarlı: <strong>{format_number(quality['valid'], 0)}</strong> · "
        f"atılan: <strong>{format_number(quality['removed'], 0)}</strong></p>"
        f"{table}"
    )


def _sector_section(context):
    rows = []
    for sector in context["sectors"]:
        if sector["count"]:
            rows.append(
                [
                    f'{_escape(sector["sector_id"])} <span class="note">{_escape(sector["name"])}</span>',
                    f'{_escape(sector["metric"])} / {_escape(sector["unit"])}',
                    format_number(sector["count"], 0),
                    format_number(sector["min"]),
                    format_number(sector["max"]),
                    format_number(sector["mean"]),
                ]
            )
        else:
            rows.append(
                [
                    f'{_escape(sector["sector_id"])} <span class="note">{_escape(sector["name"])}</span>',
                    f'{_escape(sector["metric"])} / {_escape(sector["unit"])}',
                    "0",
                    "—",
                    "—",
                    "məlumat yoxdur",
                ]
            )
    table = _table(("Sektor", "Metric / vahid", "Say", "Min", "Maks", "Orta"), rows, numeric_from=2)
    return f"{table}<p class=\"note\">Statistika yalnız təmizlənmiş qeydlərdən hesablanır; % və °C vahidləri qarışdırılmır.</p>"


def _resource_section(context):
    priority_id = context["priority"]["resource_id"] if context["priority"] else None
    rows = []
    classes = []
    for resource in context["resources"]:
        rows.append(
            [
                _escape(resource["resource_id"]),
                f'{_escape(resource["name"])} <span class="note">({_escape(resource["unit"])})</span>',
                _escape(resource["sector_id"]),
                format_number(resource["capacity"]),
                format_number(resource["available"]),
                format_number(resource["consumption"]),
                format_number(resource["percent"]) + " %",
                format_number(resource["hours"]),
                _badge(resource["risk"], RISK_CLASSES),
            ]
        )
        classes.append("priority" if resource["resource_id"] == priority_id else "")
    table = _table(
        ("ID", "Resurs", "Sektor", "Tutum", "Ehtiyat", "İstehlak", "Ehtiyat %", "Qalan saat", "Risk"),
        rows,
        row_classes=classes,
        numeric_from=3,
    )
    priority = context["priority"]
    if priority:
        note = (
            f'Prioritet resurs: <strong>{_escape(priority["resource_id"])} — {_escape(priority["name"])}</strong>, '
            f'ən az qalan müddət {format_number(priority["hours"])} saat.'
        )
    else:
        note = "Heç bir resurs tükənmir."
    return f"{table}<p class=\"note\">{note} Cari ehtiyat yalnız resources.csv faylından götürülür.</p>"


def _strategy_section(context):
    plan = context["plan"]
    rows = [
        [
            _escape(action["action_id"]),
            _escape(action["name"]),
            _escape(action["effect"]),
            _escape(action["tradeoff"]),
            _escape(action["sector_id"]),
        ]
        for action in plan["actions"]
    ]
    actions_table = _table(("Kod", "Tədbir", "Təsir", "Mənfi tərəf", "Sektor"), rows, numeric_from=99)

    before = plan["before"]
    after = plan["after"]
    compare_rows = [
        [
            "Enerji ehtiyatı (kWh)",
            format_number(before["energy_remaining"]),
            format_number(after["energy_remaining"]),
            format_delta(before["energy_remaining"], after["energy_remaining"]),
        ],
        [
            "Ehtiyat faizi (%)",
            format_number(before["energy_percent"]),
            format_number(after["energy_percent"]),
            format_delta(before["energy_percent"], after["energy_percent"], unit=" %"),
        ],
        [
            "Xalis istehlak (kWh/saat)",
            format_number(before["consumption"]),
            format_number(after["consumption"]),
            format_delta(before["consumption"], after["consumption"], lower_is_better=True),
        ],
        [
            "Enerji müddəti (saat)",
            format_number(before["hours_remaining"]),
            format_number(after["hours_remaining"]),
            format_delta(before["hours_remaining"], after["hours_remaining"]),
        ],
        [
            "Koloniya müddəti (saat)",
            format_number(before["colony_hours"]),
            format_number(after["colony_hours"]),
            format_delta(before["colony_hours"], after["colony_hours"]),
        ],
        [
            "Status",
            _badge(before["status"], STATUS_CLASSES),
            _badge(after["status"], STATUS_CLASSES),
            "—",
        ],
    ]
    compare_table = _table(("Göstərici", "Əvvəl", "Sonra", "Dəyişmə"), compare_rows, numeric_from=1)

    alt_rows = []
    alt_classes = []
    for alternative in context["alternatives"]:
        alt_rows.append(
            [
                _escape(", ".join(alternative["action_ids"])) if alternative["action_ids"] else "—",
                format_number(alternative["energy_remaining"]),
                format_number(alternative["consumption"]),
                format_number(alternative["colony_hours"]),
                _badge(alternative["status"], STATUS_CLASSES),
            ]
        )
        alt_classes.append("priority" if alternative.get("chosen") else "")
    alt_table = _table(
        ("Tədbirlər", "Enerji (kWh)", "İstehlak (kWh/saat)", "Koloniya saatı", "Status"),
        alt_rows,
        numeric_from=1,
        row_classes=alt_classes,
    )

    explanation = "".join(f"<li>{_escape(line)}</li>" for line in plan["explanation"])
    return (
        f"<h3>Seçilmiş tədbirlər</h3>{actions_table}"
        f"<h3>Əvvəl / sonra</h3>{compare_table}"
        f"<h3>Əsaslandırma</h3><ul class=\"explain\">{explanation}</ul>"
        f"<h3>Alternativ kombinasiyalar</h3>{alt_table}"
        f"<p class=\"note\">Tədbirlər yalnız enerji resursuna təsir edir; digər resursların müddəti dəyişmir. "
        f"İşıqlandırılmış sətir seçilmiş strategiyadır.</p>"
    )


def render_html(context):
    """Render the complete report as one self-contained HTML document."""
    plan = context["plan"]
    title = f"ARES-01 Missiya Hesabatı — {context['team']}"
    return f"""<!DOCTYPE html>
<html lang="az">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_escape(title)}</title>
<style>{STYLE}</style>
</head>
<body>
<header class="hero">
  <h1>ARES-01 Bərpa Hesabatı</h1>
  <p>Komanda: {_escape(context['team'])} · Hesabat tarixi: {_escape(context['generated_at'])}</p>
  <p>Mənbə fayllar: {_escape(', '.join(context['source_files']))} · Koloniya əhalisi: {format_number(context['population'], 0)} nəfər</p>
</header>
<main>
  <section>
    <h2>Missiya icmalı</h2>
    {_summary_cards(context)}
  </section>
  <section>
    <h2>1. Data keyfiyyəti</h2>
    {_quality_section(context)}
  </section>
  <section>
    <h2>2. Sektor statistikası</h2>
    {_sector_section(context)}
  </section>
  <section>
    <h2>3. Resurs analizi</h2>
    {_resource_section(context)}
  </section>
  <section>
    <h2>4. Strategiya</h2>
    {_strategy_section(context)}
  </section>
</main>
<footer>
  Hesabat Python tərəfindən avtomatik yaradılıb · Hədəf: {format_number(plan['target'], 0)} saat ·
  Nəticə: {_badge(plan['after']['status'], STATUS_CLASSES)}
</footer>
</body>
</html>
"""


def _round_or_none(value, digits=2):
    return None if value is None else round(value, digits)


def build_mission_result(context):
    """Build the mission_result.json payload from the computed context."""
    plan = context["plan"]
    after = plan["after"]
    return {
        "team": context["team"],
        "valid": context["quality"]["valid"],
        "removed": context["quality"]["removed"],
        "action_ids": list(plan["action_ids"]),
        "energy_remaining": round(after["energy_remaining"], 2),
        "energy_percent": round(after["energy_percent"], 2),
        "consumption": round(after["consumption"], 2),
        "hours_remaining": _round_or_none(after["hours_remaining"]),
        "colony_hours": _round_or_none(after["colony_hours"]),
        "mission_status": after["status"],
    }


def write_html_report(context, path):
    """Write report.html and return its path."""
    target = Path(path)
    target.write_text(render_html(context), encoding="utf-8")
    return target


def write_mission_result(context, path):
    """Write mission_result.json and return its path."""
    target = Path(path)
    payload = build_mission_result(context)
    target.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return target
