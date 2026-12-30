"""Streamlit version of the ARES-01 mission presentation with 3D animations.

Run:
    streamlit run streamlit_app.py

The deck reuses the exact slide builders of ``presentation.py`` (same pipeline,
same numbers, same Azerbaijani text) and adds interactive 3D Plotly scenes
from ``streamlit_3d.py``:

* slide 1  — rotating 3D Mars globe with sector beacons
* slide 3  — 3D sensor cloud of cleaned records (grow-in + orbit)
* slide 6  — 3D bars of remaining hours per resource + target plane
* slide 7  — 3D colony hours: baseline vs chosen strategy vs maximum + target plane

No number is typed by hand: everything comes from ``main.py``'s MissionManager.
"""

from __future__ import annotations

import html
import re
import sys
import time
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import main as mission_main  # noqa: E402
import presentation as deck  # noqa: E402
import streamlit_3d as s3  # noqa: E402

DEFAULT_TEAM = mission_main.DEFAULT_TEAM
DEFAULT_ACTIONS = ("A5", "A6", "A3")
ALL_ACTIONS = ("A5", "A6", "A3", "A2", "A4", "A1")
AUTO_DELAY = 12.0

TITLES = [
    "Titul · 3D Mars",
    "Missiya",
    "Data keyfiyyəti · 3D sensor buludu",
    "Sektor statistikası",
    "Arxitektura",
    "Resurs analizi · 3D barlar",
    "Dar boğaz · 3D koloniya müddəti",
    "Tədbirlər A1–A6",
    "Strategiya müqayisəsi",
    "Qərar və əsaslandırma",
    "Əvvəl → sonra",
    "Testlər",
    "Demo · terminal",
    "Yekun",
]

esc = deck.esc
fmt = deck.fmt

_COUNT_RE = re.compile(r'<span class="count"([^>]*)>.*?</span>', re.S)
_TO_RE = re.compile(r'data-to="([^"]+)"')
_DEC_RE = re.compile(r'data-decimals="([^"]+)"')


def finalize(markup):
    """Resolve JS counters to their final numbers and mark the slide visible."""
    def repl(match):
        attrs = match.group(1)
        to = _TO_RE.search(attrs)
        if not to:
            return match.group(0)
        dec = _DEC_RE.search(attrs)
        digits = int(dec.group(1)) if dec else 0
        return f"{float(to.group(1)):.{digits}f}"

    markup = _COUNT_RE.sub(repl, markup)
    return markup.replace('class="slide"', 'class="slide active"', 1)


def inject_css():
    parts = []
    for name in ("presentation.css", "streamlit.css"):
        path = BASE_DIR / name
        if path.exists():
            parts.append(path.read_text(encoding="utf-8"))
    st.markdown("<style>" + "\n".join(parts) + "</style>", unsafe_allow_html=True)


@st.cache_resource(show_spinner="Mission pipeline işləyir…")
def load_mission(team, actions):
    """Run the real pipeline once per (team, actions) combination."""
    manager = mission_main.MissionManager(
        data_dir=mission_main.DEFAULT_DATA_DIR,
        out_dir=mission_main.DEFAULT_OUT_DIR,
        team=team,
        action_ids=list(actions),
    )
    manager.load()
    manager.clean_sensor_data()
    manager.build_plans()
    context = manager.build_context()
    records = list(manager.clean["valid"])
    return manager, context, records


@st.cache_data(show_spinner=False)
def cached_tests():
    return deck.collect_tests()


@st.cache_data(show_spinner=False)
def cached_stats():
    return deck.code_stats()


@st.cache_data(show_spinner=False)
def frag_mars(sectors):
    return s3.mars_html(sectors)


@st.cache_data(show_spinner=False)
def frag_sensors(records):
    return s3.figure_html(s3.sensor_figure(records))


@st.cache_data(show_spinner=False)
def frag_resources(context):
    return s3.figure_html(s3.resource_figure(context))


@st.cache_data(show_spinner=False)
def frag_colony(context):
    return s3.figure_html(s3.colony_figure(context))


def d3_label(text):
    return f'<div class="d3-label">{esc(text)}</div>'


def embed(html_text, height):
    """Embed a Plotly fragment; st.iframe is the current API, components.html the legacy one."""
    if hasattr(st, "iframe"):
        st.iframe(html_text, width="stretch", height=height)
    else:
        components.html(html_text, height=height, scrolling=False)


# ---------------------------------------------------------------- fragments


def terminal_html(ctx, tests):
    """Static terminal with staggered line reveal (no JS needed)."""
    rows = []
    for idx, line in enumerate(deck.demo_lines(ctx, tests)):
        cls = (" " + line["cls"]) if line.get("cls") else ""
        delay = 0.25 + idx * 0.24
        rows.append(
            f'<div class="term-line{cls}" style="--d:{delay:.2f}s">{esc(line["text"])}</div>'
        )
    rows.append('<span class="term-cursor" style="--d:3.2s"></span>')
    return f'''<div class="terminal anim pop" style="--d:.1s">
  <div class="term-bar">
    <span class="tdot r"></span><span class="tdot y"></span><span class="tdot g"></span>
    <span class="term-title">ares-01 — terminal</span>
  </div>
  <div class="term-body" style="white-space:pre-wrap">{"".join(rows)}</div>
</div>'''


def side_info_html(ctx, tests, stats):
    after = ctx["plan"]["after"]
    status = after["status"]
    color = "#5fd08a" if status == "STABILIZED" else "#ef5f52"
    classes, functions = stats
    return f'''<div class="side-block">
  <b>{esc(ctx["team"])}</b> · strategiya <b>{" + ".join(ctx["plan"]["action_ids"])}</b><br>
  Koloniya: <b style="color:{color}">{fmt(after["colony_hours"])} saat · {esc(status)}</b><br>
  Enerji: <b>{fmt(after["energy_remaining"])} kWh</b> · istehlak <b>{fmt(after["consumption"])}</b> kWh/saat<br>
  Sensor: <b>{ctx["quality"]["valid"]}</b> etibarlı / {ctx["quality"]["total_rows"]} sətir<br>
  Kod: {classes} sinif · {functions} funksiya · {len(tests)} test
</div>'''


def slide_cover_html(ctx):
    target = ctx["plan"]["target"]
    return finalize(f'''<section class="slide">
  <div class="inner">
    <div class="anim eyebrow" style="--d:.05s">PROJECT MARS · STREAMLIT TƏQDİMAT · 3D</div>
    <h1 class="anim big" style="--d:.12s">ARES-01 <span class="grad">Bərpa Hesabatı</span></h1>
    <p class="anim lead" style="--d:.3s">{ctx["population"]} nəfərlik koloniyanı {fmt(target, 0)} saatdan
    çox yaşadan strategiya: sensor məlumatlarının bərpası, resurs riski və qərarın əsaslandırılması.</p>
    <div class="anim meta" style="--d:.46s">
      <span class="pill"><strong>Komanda:</strong> {esc(ctx["team"])}</span>
      <span class="pill"><strong>Hesabat:</strong> {esc(ctx["generated_at"])}</span>
      <span class="pill">Streamlit · Plotly 3D</span>
    </div>
    <div class="anim hint-nav" style="--d:.6s"><kbd>Sidebar</kbd> slayd seçimi · <kbd>‹</kbd> <kbd>›</kbd> düymələri ·
    3D səhnələr avtomatik fırlanır</div>
  </div>
</section>''')


def slide_demo_html(ctx, tests):
    return finalize(f'''<section class="slide">
  <div class="inner">
    {deck.header("4 · Demo", "Bir əmrlə bütün pipeline")}
    {terminal_html(ctx, tests)}
    <p class="note anim center" style="--d:.35s">Əmr: <span class="note-strong">python main.py</span> ·
    nəticə faylları: <span class="note-strong">report.html</span>,
    <span class="note-strong">mission_result.json</span>,
    <span class="note-strong">sensors_clean.csv</span></p>
  </div>
</section>''')


def render_slide(idx, manager, context, records, tests, stats):
    """Draw one slide; the slide bodies are the same builders as the static deck."""
    if idx == 0:
        left, right = st.columns([1.06, 0.94], gap="large")
        with left:
            st.markdown(slide_cover_html(context), unsafe_allow_html=True)
        with right:
            embed(frag_mars(context["sectors"]), 470)
        st.markdown(
            '<p class="note center">3D planet: 5 sektor markerası — markerin üzərinə gəlin, '
            'həmin sektorun statistikası görünür.</p>',
            unsafe_allow_html=True,
        )
    elif idx == 1:
        st.markdown(finalize(deck.slide_mission(context)), unsafe_allow_html=True)
    elif idx == 2:
        st.markdown(finalize(deck.slide_quality(context)), unsafe_allow_html=True)
        st.markdown(
            d3_label(f"3D sensor buludu · {len(records)} etibarlı qeyd spiral boyunca · fırlanan kamera"),
            unsafe_allow_html=True,
        )
        embed(frag_sensors(records), 480)
    elif idx == 3:
        st.markdown(finalize(deck.slide_sectors(context)), unsafe_allow_html=True)
    elif idx == 4:
        st.markdown(finalize(deck.slide_architecture(stats, len(tests))), unsafe_allow_html=True)
    elif idx == 5:
        st.markdown(finalize(deck.slide_resources(context)), unsafe_allow_html=True)
        st.markdown(
            d3_label("3D resurs barları · hündürlük = qalan saat · şəffaf müstəvi = hədəf xətti"),
            unsafe_allow_html=True,
        )
        embed(frag_resources(context), 500)
    elif idx == 6:
        st.markdown(finalize(deck.slide_bottleneck(context)), unsafe_allow_html=True)
        st.markdown(
            d3_label("3D koloniya müddəti · baza, seçilmiş strategiya, maksimum və hədəf müstəvisi"),
            unsafe_allow_html=True,
        )
        embed(frag_colony(context), 500)
    elif idx == 7:
        st.markdown(finalize(deck.slide_actions(context, manager)), unsafe_allow_html=True)
    elif idx == 8:
        st.markdown(finalize(deck.slide_comparison(context, manager)), unsafe_allow_html=True)
    elif idx == 9:
        st.markdown(finalize(deck.slide_strategy(context)), unsafe_allow_html=True)
    elif idx == 10:
        st.markdown(finalize(deck.slide_before_after(context)), unsafe_allow_html=True)
    elif idx == 11:
        st.markdown(finalize(deck.slide_tests(tests)), unsafe_allow_html=True)
    elif idx == 12:
        st.markdown(slide_demo_html(context, tests), unsafe_allow_html=True)
    else:
        st.markdown(finalize(deck.slide_final(context, tests)), unsafe_allow_html=True)


def _on_nav():
    st.session_state.slide = int(st.session_state.nav)


def _parse_slide_param(raw, total):
    if raw is None:
        return None
    if isinstance(raw, (list, tuple)):
        raw = raw[0] if raw else None
    try:
        number = int(str(raw).strip().lstrip("#"))
    except (TypeError, ValueError):
        return None
    return max(0, min(total - 1, number - 1))


def request_jump(target):
    st.session_state["_jump"] = int(target)
    st.rerun()


def main():
    st.set_page_config(
        page_title="ARES-01 · Streamlit Təqdimat",
        page_icon="🛰️",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_css()
    total = len(TITLES)
    st.session_state.setdefault("slide", 0)
    st.session_state.setdefault("nav", 0)
    st.session_state.setdefault("autoplay", False)

    if "_boot" not in st.session_state:
        st.session_state["_boot"] = True
        if "slide" in st.query_params:
            picked = _parse_slide_param(st.query_params.get("slide"), total)
            if picked is not None:
                st.session_state.slide = picked
                st.session_state.nav = picked

    jump = st.session_state.pop("_jump", None)
    if jump is not None:
        target = max(0, min(total - 1, int(jump)))
        st.session_state.slide = target
        st.session_state.nav = target

    with st.sidebar:
        st.markdown(
            '<div class="side-brand">ARES<span>-01</span> · Təqdimat</div>'
            '<div class="side-sub">Streamlit + Plotly 3D · 14 slayd · eyni pipeline</div>',
            unsafe_allow_html=True,
        )
        st.radio(
            "Slaydlar",
            options=list(range(total)),
            format_func=lambda i: f"{i + 1:02d} · {TITLES[i]}",
            key="nav",
            on_change=_on_nav,
            label_visibility="collapsed",
        )
        st.markdown("---")
        st.markdown("**Parametrlər**")
        team_input = st.text_input("Komanda adı", value=DEFAULT_TEAM, key="team_box")
        picked = st.multiselect(
            "Tədbirlər (maks. 4)",
            options=ALL_ACTIONS,
            default=list(DEFAULT_ACTIONS),
            max_selections=4,
            key="actions_box",
            help="Dəyişdikdə bütün rəqəmlər, cədvəllər və 3D səhnələr yenidən hesablanır.",
        )
        if not picked:
            st.caption("Tədbir seçilməyib — hesablama üçün standart A5, A6, A3 istifadə olunur.")
        auto = st.toggle(f"Avtomatik keçid ({int(AUTO_DELAY)} san)", key="autoplay")
        info_box = st.empty()
        st.markdown(
            '<div class="side-block">3D səhnələr Plotly WebGL ilə CDN-dən yüklənir. İnternet olmadan '
            '3D hissələr boş qalır, slaydların qalanı işləyir. Tam oflayn versiya üçün '
            '<b>presentation.html</b> faylını açın.</div>',
            unsafe_allow_html=True,
        )

    team = (team_input or "").strip() or DEFAULT_TEAM
    actions = tuple(picked) if picked else DEFAULT_ACTIONS

    manager, context, records = load_mission(team, actions)
    tests = cached_tests()
    stats = cached_stats()
    info_box.markdown(side_info_html(context, tests, stats), unsafe_allow_html=True)

    idx = int(st.session_state.slide)
    dots = "".join(
        '<span class="{}"></span>'.format("on" if i == idx else ("past" if i < idx else ""))
        for i in range(total)
    )
    st.markdown(
        f'<div class="deck-top"><span>Slayd <span class="deck-now">{idx + 1:02d}</span> / {total:02d}</span>'
        f'<span>{esc(TITLES[idx])}</span></div>'
        f'<div class="deck-progress"><i style="width:{(idx + 1) / total * 100:.1f}%"></i></div>'
        f'<div class="deck-dots">{dots}</div>',
        unsafe_allow_html=True,
    )

    nav_prev, nav_next, nav_space, nav_first = st.columns([1.1, 1.1, 3.8, 1.4], vertical_alignment="center")
    with nav_prev:
        if st.button("‹ Əvvəlki", use_container_width=True, disabled=idx == 0, key="btn_prev"):
            request_jump(idx - 1)
    with nav_next:
        if st.button("Növbəti ›", use_container_width=True, type="primary", disabled=idx == total - 1, key="btn_next"):
            request_jump(idx + 1)
    with nav_space:
        hint = (
            "Avtomatik keçid aktivdir — hər slayd {} saniyə.".format(int(AUTO_DELAY))
            if auto
            else "3D səhnələr: slayd 1 (Mars), 3 (sensor buludu), 6 (resurs barları), 7 (koloniya müddəti)."
        )
        st.markdown(f'<div class="deck-hint" style="text-align:left;margin-top:2px">{esc(hint)}</div>', unsafe_allow_html=True)
    with nav_first:
        if st.button("Başlanğıca", use_container_width=True, disabled=idx == 0, key="btn_first"):
            request_jump(0)

    render_slide(idx, manager, context, records, tests, stats)

    st.markdown(
        '<div class="deck-hint">Eyni təqdimatın oflayn, tək fayllı versiyası: '
        '<b>presentation.html</b> · bu Streamlit versiyası 3D səhnələr əlavə edir.</div>',
        unsafe_allow_html=True,
    )

    if auto:
        time.sleep(AUTO_DELAY)
        request_jump(0 if idx == total - 1 else idx + 1)


if __name__ == "__main__":
    main()

