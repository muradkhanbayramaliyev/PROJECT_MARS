"""3D animated Plotly figures for the Streamlit presentation.

Every figure is built from the same mission context as the static deck:
* ``sensor_figure``   — 3D cloud of cleaned sensor records (grow + orbit)
* ``resource_figure`` — 3D bars of remaining hours per resource (grow + orbit)
* ``colony_figure``   — 3D before/after colony hours with the target plane

``figure_html`` wraps a figure into a fragment that auto-plays inside a
Streamlit ``components.html`` iframe (Plotly.js is loaded from CDN).
"""

from __future__ import annotations

import math
from datetime import datetime

import plotly.graph_objects as go

from strategy import TARGET_HOURS

ACCENT = "#e2703a"
ACCENT2 = "#ffb347"
OK = "#5fd08a"
WARN = "#f0b24a"
BAD = "#ef5f52"
MONITOR = "#5b9bf0"

RISK_COLORS = {"CRITICAL": BAD, "WARNING": WARN, "MONITOR": MONITOR, "STABLE": OK}
SECTOR_COLORS = {
    "OXY-02": "#5b9bf0",
    "PWR-03": "#ffb347",
    "H2O-04": "#4fd1c5",
    "AGR-05": "#5fd08a",
    "HAB-01": "#ef5f52",
}
FALLBACK_COLORS = ["#ffb347", "#5fd08a", "#5b9bf0", "#ef5f52", "#4fd1c5"]

# Triangles of a unit cube built from vertices ordered as _cuboid_vertices.
_I = (0, 0, 4, 4, 0, 0, 1, 1, 2, 2, 3, 3)
_J = (2, 3, 5, 6, 1, 5, 2, 6, 3, 7, 0, 4)
_K = (1, 2, 6, 7, 5, 4, 6, 5, 7, 6, 4, 7)

PLOTLY_CONFIG = {"displayModeBar": False, "responsive": True}

_AUTOPLAY_SCRIPT = """<script>
(function () {
  var tries = 0;
  function play() {
    tries += 1;
    var gd = document.querySelector('.plotly-graph-div');
    if (!gd) {
      if (tries < 60) { setTimeout(play, 50); }
      return;
    }
    var frames = gd.frames || (gd._transitionData && gd._transitionData._frames) || [];
    if (!frames.length || typeof window.Plotly === 'undefined' || typeof Plotly.animate !== 'function') {
      if (tries < 80) { setTimeout(play, 50); }
      return;
    }
    var names = frames.map(function (frame) { return frame.name; });
    setTimeout(function () {
      Promise.resolve(Plotly.animate(gd, names, {
        frame: { duration: 84, redraw: true },
        transition: { duration: 60 },
        mode: 'immediate'
      })).catch(function () {});
    }, 160);
  }
  play();
})();
</script>"""


def cuboid_vertices(x0, y0, z0, dx, dy, dz):
    """Return x, y, z lists of 8 vertices of an axis aligned cuboid."""
    x1, y1, z1 = x0 + dx, y0 + dy, z0 + dz
    vertices = [
        (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
        (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
    ]
    return [v[0] for v in vertices], [v[1] for v in vertices], [v[2] for v in vertices]


def _camera(angle, radius, height, center_z=0.0):
    return dict(
        eye=dict(x=radius * math.cos(angle), y=radius * math.sin(angle), z=height),
        center=dict(x=0, y=0, z=center_z),
        up=dict(x=0, y=0, z=1),
    )


def _play_button():
    return dict(
        type="buttons",
        showactive=False,
        x=0.03,
        y=0.03,
        xanchor="left",
        yanchor="bottom",
        buttons=[
            dict(
                label="▶ Yenidən oynat",
                method="animate",
                args=[
                    None,
                    {
                        "frame": {"duration": 72, "redraw": True},
                        "transition": {"duration": 55},
                        "fromcurrent": True,
                    },
                ],
            )
        ],
        bgcolor="rgba(25,21,19,.85)",
        bordercolor="#3a2f27",
        borderwidth=1,
        font=dict(size=10, color="#f2ebe3"),
    )


def _base_layout(title, scene, margin_top=34):
    return dict(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=0, r=0, t=margin_top, b=0),
        font=dict(color="#f2ebe3", family="Segoe UI, Arial, sans-serif"),
        title=dict(
            text=title,
            x=0.5,
            xanchor="center",
            font=dict(size=13, color="#b3a596"),
        ),
        scene=scene,
        showlegend=False,
        updatemenus=[_play_button()],
        transition=dict(duration=55),
    )


def sensor_figure(records, frames=16, per_sector=46):
    """3D spiral cloud of cleaned records: grow-in + orbiting camera."""
    grouped = {}
    order = []
    for rec in records:
        sid = rec["sector_id"]
        if sid not in grouped:
            grouped[sid] = []
            order.append(sid)
        grouped[sid].append(rec)
    order.sort()

    times = [datetime.strptime(rec["timestamp"], "%Y-%m-%d %H:%M") for rec in records]
    t0 = min(times)
    total_hours = max((t - t0).total_seconds() / 3600.0 for t in times) or 1.0

    series = []
    for idx, sid in enumerate(order):
        recs = grouped[sid]
        stride = max(1, len(recs) // per_sector)
        picked = recs[::stride][:per_sector]
        offset = idx * 2 * math.pi / max(1, len(order))
        xs, ys, zs, texts = [], [], [], []
        for rec in picked:
            moment = datetime.strptime(rec["timestamp"], "%Y-%m-%d %H:%M")
            hours = (moment - t0).total_seconds() / 3600.0
            angle = 2 * math.pi * (hours / total_hours) * 1.55 + offset
            value = rec["value"]
            radius = 3.4 + value * 0.052
            xs.append(radius * math.cos(angle))
            ys.append(radius * math.sin(angle))
            zs.append(value)
            texts.append(
                f'{sid} · {rec["metric"]}\n{rec["timestamp"]}\n{value:.2f} {rec["unit"]}'
            )
        color = SECTOR_COLORS.get(sid, FALLBACK_COLORS[idx % len(FALLBACK_COLORS)])
        series.append({"sid": sid, "color": color, "x": xs, "y": ys, "z": zs, "text": texts})

    def trace_for(item, progress):
        count = max(3, int(round(len(item["x"]) * progress)))
        return go.Scatter3d(
            x=item["x"][:count],
            y=item["y"][:count],
            z=item["z"][:count],
            mode="markers",
            name=item["sid"],
            marker=dict(size=3.4, color=item["color"], opacity=0.88),
            text=item["text"][:count],
            hoverinfo="text",
            showlegend=True,
        )

    start_angle, sweep, radius, cam_z, center_z = -1.32, 0.82, 1.95, 0.95, -0.02
    frame_list = []
    for fi in range(1, frames + 1):
        progress = fi / frames
        angle = start_angle + sweep * progress
        frame_list.append(
            go.Frame(
                name=str(fi),
                data=[trace_for(item, progress) for item in series],
                layout=dict(scene=dict(camera=_camera(angle, radius, cam_z, center_z))),
            )
        )

    scene = dict(
        bgcolor="rgba(0,0,0,0)",
        aspectmode="manual",
        aspectratio=dict(x=1.0, y=1.0, z=0.82),
        xaxis=dict(visible=False),
        yaxis=dict(visible=False),
        zaxis=dict(
            title=dict(text="dəyər", font=dict(size=10, color="#b3a596")),
            color="#b3a596",
            gridcolor="#2a221c",
            zerolinecolor="#3a2f27",
            tickfont=dict(size=9, color="#8d8175"),
            range=[0, 96],
            showbackground=False,
        ),
        camera=_camera(start_angle, radius, cam_z, center_z),
    )
    fig = go.Figure(data=[trace_for(item, 1.0) for item in series], frames=frame_list)
    fig.update_layout(
        **_base_layout(f"3D sensor buludu · {len(records)} etibarlı qeydin nümunəsi", scene),
    )
    fig.update_layout(
        showlegend=True,
        legend=dict(
            orientation="h",
            x=0.5,
            xanchor="center",
            y=0.0,
            yanchor="bottom",
            font=dict(size=10, color="#b3a596"),
            bgcolor="rgba(0,0,0,0)",
        ),
    )
    return fig


_FRAGMENT_HEAD = (
    '<style>html,body{margin:0;padding:0;background:#140f0d;overflow:hidden}'
    '.plotly-graph-div{background:transparent}</style>'
)


def figure_html(fig, height=470):
    """Return a Plotly HTML fragment that auto-plays its frames."""
    fragment = fig.to_html(
        include_plotlyjs="cdn",
        full_html=False,
        config=PLOTLY_CONFIG,
        default_height=f"{height}px",
        default_width="100%",
    )
    return _FRAGMENT_HEAD + fragment + _AUTOPLAY_SCRIPT


def _hours_bars(rows, target, title, z_max=None):
    """3D bar chart: rows = [(label, hours, color, note)], grows in, camera orbits."""
    values = [r[1] for r in rows if r[1] is not None]
    top = z_max or (max(values + [target]) * 1.25) or 1.0
    n = len(rows)
    bar = 0.34
    dx, dy = bar, bar

    def bar_trace(idx, row, height):
        label, _, color, note = row
        x0 = idx - n / 2.0 + 0.5 - dx / 2
        y0 = -dy / 2
        xs, ys, zs = cuboid_vertices(x0, y0, 0.0, dx, dy, height)
        return go.Mesh3d(
            x=xs, y=ys, z=zs, i=_I, j=_J, k=_K,
            color=color, opacity=0.88, flatshading=True,
            name=label, text=note, hoverinfo="text", showlegend=False,
        )

    data = [bar_trace(idx, row, row[1] if row[1] is not None else 0.0) for idx, row in enumerate(rows)]

    # Target plane (translucent) spanning the full width of the chart.
    px = [-n / 2 - 0.35, n / 2 + 0.35, n / 2 + 0.35, -n / 2 - 0.35]
    data.append(
        go.Mesh3d(
            x=px, y=[-0.42, -0.42, 0.42, 0.42], z=[target] * 4,
            i=[0, 0], j=[1, 2], k=[2, 3],
            color=ACCENT2, opacity=0.22, hoverinfo="skip", showlegend=False,
            name="hədəf",
        )
    )

    # Bar names float above their final heights (never clipped by the floor).
    data.append(
        go.Scatter3d(
            x=[idx - n / 2.0 + 0.5 for idx in range(n)],
            y=[0.0] * n,
            z=[min((r[1] if r[1] is not None else 0.0) + top * 0.05, top * 0.97) for r in rows],
            mode="text",
            text=[r[0] for r in rows],
            textfont=dict(size=11, color="#f2ebe3"),
            textposition="top center",
            hoverinfo="skip",
            showlegend=False,
        )
    )

    frames = []
    steps = 20
    for fi in range(1, steps + 1):
        progress = fi / steps
        eased = 1 - (1 - progress) ** 3
        frame_data = []
        for idx, row in enumerate(rows):
            full = row[1] if row[1] is not None else 0.0
            frame_data.append(bar_trace(idx, row, max(0.4, full * eased)))
        angle = -1.25 + 0.65 * eased
        frames.append(
            go.Frame(
                name=str(fi),
                data=frame_data,
                traces=list(range(len(rows))),
                layout=dict(scene=dict(camera=_camera(angle, 1.56, 1.42))),
            )
        )

    scene = dict(
        bgcolor="rgba(0,0,0,0)",
        aspectmode="manual",
        aspectratio=dict(x=1.0, y=0.3, z=0.85),
        xaxis=dict(
            tickvals=list(range(n)),
            ticktext=[""] * n,
            title=dict(text=""),
            showticklabels=False,
            showgrid=False, zeroline=False, showbackground=False,
        ),
        yaxis=dict(visible=False),
        zaxis=dict(
            title=dict(text="saat", font=dict(size=10, color="#b3a596")),
            color="#b3a596", gridcolor="#2a221c", zerolinecolor="#3a2f27",
            tickfont=dict(size=9, color="#8d8175"),
            range=[0, top], showbackground=False,
        ),
        camera=_camera(-1.25, 1.56, 1.42),
    )
    fig = go.Figure(data=data, frames=frames)
    fig.update_layout(**_base_layout(title, scene))
    return fig


def resource_figure(context):
    """3D bars of remaining hours per resource + target plane + spin."""
    resources = context["resources"]
    priority = context.get("priority") or {}
    finite = [r["hours"] for r in resources if r["hours"] is not None]
    z_max = max(finite + [TARGET_HOURS]) * 1.4 if finite else TARGET_HOURS * 1.4
    rows = []
    for res in resources:
        hours = res["hours"]
        note = (
            f'{res["resource_id"]} · {res["name"]}<br>'
            f'{res["available"]:g} / {res["capacity"]:g} {res["unit"]} · {res["percent"]:.1f}%<br>'
            + ("istehlak 0 → tükənmir" if hours is None else f'{hours:.2f} saat · {res["risk"]}')
        )
        color = RISK_COLORS.get(res["risk"], OK)
        label = res["resource_id"]
        if res["resource_id"] == priority.get("resource_id"):
            label += " ★"
        rows.append((label, hours, color, note, res, z_max))
    # trim row tuples back to 4 items for _hours_bars
    plain = [(r[0], r[1], r[2], r[3]) for r in rows]
    title = (
        f'3D resurs müddəti (saat) · prioritet: {priority.get("resource_id", "—")} '
        f'{priority.get("name", "")} — hədəf {context["plan"]["target"]:g} saat'
    )
    return _hours_bars(plain, TARGET_HOURS, title, z_max=z_max)


def colony_figure(context):
    """3D bars: baseline, chosen strategy and best alternative vs target plane."""
    plan = context["plan"]
    before, after = plan["before"], plan["after"]
    rows = [
        ("Baza", before["colony_hours"], BAD, f'Baza (tədbirsiz) · {fmt_hours(before)} · {before["status"]}'),
        (
            "Seçilmiş",
            after["colony_hours"],
            OK,
            f'Seçilmiş {" + ".join(plan["action_ids"])} · {fmt_hours(after)} · {after["status"]}',
        ),
    ]
    best = None
    for alt in context.get("alternatives", []):
        hours = alt.get("colony_hours")
        if hours is None:
            continue
        if best is None or hours > best["colony_hours"]:
            best = alt
    if best and not best.get("chosen"):
        rows.append(
            ("Maksimum", best["colony_hours"], MONITOR,
             f'Maksimum mümkün {" + ".join(best["action_ids"])} · {fmt_hours(best)} · {best["status"]}')
        )
    finite = [r[1] for r in rows if r[1] is not None]
    z_max = max(finite + [TARGET_HOURS]) * 1.3 or TARGET_HOURS
    title = f'3D koloniya müddəti (saat) · hədəf müstəvisi {plan["target"]:g} saat'
    return _hours_bars(rows, TARGET_HOURS, title, z_max=z_max)


def fmt_hours(summary):
    hours = summary.get("colony_hours")
    return "∞" if hours is None else f"{hours:.2f} saat"


def _hash01(i, j, k):
    """Deterministic pseudo-random in [0, 1) — no RNG state, reproducible deck."""
    value = math.sin(i * 12.9898 + j * 78.233 + k * 37.719) * 43758.5453
    return value - math.floor(value)


def _sphere_mesh(lat_steps=26, lon_steps=44, radius=1.0):
    """Build a UV-sphere Mesh3d with Mars-like rust/ochre/dust colour bands."""
    xs, ys, zs, colors, ii, jj, kk = [], [], [], [], [], [], []
    for a in range(lat_steps + 1):
        theta = math.pi * a / lat_steps  # 0 = north pole
        for b in range(lon_steps + 1):
            phi = 2 * math.pi * b / lon_steps
            x = radius * math.sin(theta) * math.cos(phi)
            y = radius * math.sin(theta) * math.sin(phi)
            z = radius * math.cos(theta)
            xs.append(x)
            ys.append(y)
            zs.append(z)
            # Synodic wave noise → dark basalt patches, bright dust basins, polar caps.
            noise = (
                math.sin(theta * 5.0 + phi * 2.0) * 0.5
                + math.sin(theta * 11.0 - phi * 5.0) * 0.3
                + (_hash01(a, b, 7) - 0.5) * 0.55
                + math.sin(theta * 23.0 + phi * 13.0) * 0.16
            )
            cap = 1.0 if (theta < 0.2 or theta > math.pi - 0.24) else 0.0
            if cap:
                r, g, bl = 0.93, 0.90, 0.86
            else:
                tone = max(0.0, min(1.0, 0.5 + noise * 0.42))
                # Dark basalt (0.34,0.13,0.08) → rust (0.80,0.36,0.18) → dust (0.94,0.66,0.42)
                if tone < 0.5:
                    t = tone / 0.5
                    r = 0.34 + (0.80 - 0.34) * t
                    g = 0.13 + (0.36 - 0.13) * t
                    bl = 0.08 + (0.18 - 0.08) * t
                else:
                    t = (tone - 0.5) / 0.5
                    r = 0.80 + (0.94 - 0.80) * t
                    g = 0.36 + (0.66 - 0.36) * t
                    bl = 0.18 + (0.42 - 0.18) * t
            colors.append(f"rgb({int(r * 255)},{int(g * 255)},{int(bl * 255)})")
    row = lon_steps + 1
    for a in range(lat_steps):
        for b in range(lon_steps):
            p0 = a * row + b
            p1 = p0 + 1
            p2 = p0 + row
            p3 = p2 + 1
            ii.extend([p0, p1])
            jj.extend([p2, p3])
            kk.extend([p1, p2])
    return xs, ys, zs, colors, ii, jj, kk


def mars_figure(sectors, frames=30):
    """Rotating 3D Mars globe with sector beacons at fixed lat/lon positions."""
    xs, ys, zs, colors, ii, jj, kk = _sphere_mesh()
    data = [
        go.Mesh3d(
            x=xs, y=ys, z=zs, i=ii, j=jj, k=kk,
            vertexcolor=colors, opacity=1.0, flatshading=False,
            lighting=dict(ambient=0.42, diffuse=0.85, roughness=0.9, specular=0.08, fresnel=0.12),
            lightposition=dict(x=4, y=6, z=5),
            hoverinfo="skip", showlegend=False, name="Mars",
        )
    ]
    # Sector beacons: deterministic positions on the globe; hover shows that sector's stats.
    palette = [ACCENT2, OK, MONITOR, BAD, "#4fd1c5"]
    beacon_text = []
    bx, by, bz, bcolor = [], [], [], []
    count = max(1, len(sectors))
    for idx, sector in enumerate(sectors):
        lat = -0.55 + 1.1 * ((idx * 0.618) % 1.0)       # golden-ratio spread
        lon = 2 * math.pi * idx / count
        r = 1.035
        bx.append(r * math.cos(lat) * math.cos(lon))
        by.append(r * math.cos(lat) * math.sin(lon))
        bz.append(r * math.sin(lat))
        bcolor.append(palette[idx % len(palette)])
        beacon_text.append(
            f'{sector["sector_id"]} · {sector["name"]}<br>'
            f'{sector["metric"]} ({sector["unit"]}) · {sector["count"]} qeyd<br>'
            f'min {sector["min"]:g} · maks {sector["max"]:g} · orta {sector["mean"]:.2f}'
        )
    data.append(
        go.Scatter3d(
            x=bx, y=by, z=bz, mode="markers+text",
            marker=dict(size=9, color=bcolor, symbol="diamond", line=dict(width=1, color="#1a1512")),
            text=[s["sector_id"] for s in sectors],
            textposition="top center",
            textfont=dict(size=10, color="#fff7ee"),
            hovertext=beacon_text, hoverinfo="text", showlegend=False, name="Sektorlar",
        )
    )
    # Atmosphere halo: slightly larger wireframe-ish translucent shell.
    halo_x, halo_y, halo_z = [], [], []
    for b in range(0, 61):
        phi = 2 * math.pi * b / 60
        halo_x.append(1.09 * math.cos(phi))
        halo_y.append(1.09 * math.sin(phi))
        halo_z.append(0.0)
    data.append(
        go.Scatter3d(
            x=halo_x, y=halo_y, z=halo_z, mode="lines",
            line=dict(color=ACCENT2, width=2.2), opacity=0.5,
            hoverinfo="skip", showlegend=False, name="Atmosfer",
        )
    )

    frame_list = []
    radius = 1.0
    for fi in range(frames + 1):
        angle = 2 * math.pi * fi / frames
        frame_list.append(
            go.Frame(
                name=str(fi),
                layout=dict(scene=dict(camera=dict(
                    eye=dict(x=radius * 1.72 * math.cos(angle), y=radius * 1.72 * math.sin(angle), z=0.5),
                    center=dict(x=0, y=0, z=0), up=dict(x=0, y=0, z=1),
                ))),
            )
        )
    scene = dict(
        bgcolor="rgba(0,0,0,0)",
        aspectmode="data",
        xaxis=dict(visible=False, range=[-1.35, 1.35]),
        yaxis=dict(visible=False, range=[-1.35, 1.35]),
        zaxis=dict(visible=False, range=[-1.35, 1.35]),
        camera=dict(
            eye=dict(x=1.72, y=0.0, z=0.5), center=dict(x=0, y=0, z=0), up=dict(x=0, y=0, z=1),
        ),
    )
    fig = go.Figure(data=data, frames=frame_list)
    layout = _base_layout("Mars · 360° fırlanan 3D planet", scene, margin_top=24)
    layout["height"] = 470
    layout["margin"] = dict(l=0, r=0, t=24, b=0)
    layout["updatemenus"] = []
    fig.update_layout(**layout)
    return fig


def mars_html(sectors, height=470):
    """Rotating globe fragment that loops continuously via Plotly.animate."""
    fig = mars_figure(sectors)
    fragment = fig.to_html(
        include_plotlyjs="cdn",
        full_html=False,
        config=PLOTLY_CONFIG,
        default_height=f"{height}px",
        default_width="100%",
    )
    loop_script = """<script>
(function () {
  var tries = 0;
  function play() {
    tries += 1;
    var gd = document.querySelector('.plotly-graph-div');
    var frames = gd ? (gd.frames || (gd._transitionData && gd._transitionData._frames) || []) : [];
    if ((!window.Plotly || !gd || !frames.length) && tries < 80) {
      setTimeout(play, 50);
      return;
    }
    if (!window.Plotly || !gd || !frames.length) { return; }
    var names = frames.map(function (frame) { return frame.name; });
    function loop() {
      if (!document.body.contains(gd)) { return; }
      Promise.resolve(Plotly.animate(gd, names, {
        frame: { duration: 118, redraw: true },
        transition: { duration: 100 },
        mode: 'immediate'
      })).then(function () {
        if (document.body.contains(gd)) { loop(); }
      }).catch(function () {});
    }
    setTimeout(loop, 260);
  }
  play();
})();
</script>"""
    return _FRAGMENT_HEAD + fragment + loop_script


# ==== 3D CONTINUE ====
