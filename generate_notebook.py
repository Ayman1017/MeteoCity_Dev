"""
Generates dashboard/MeteoCity_Dashboard.ipynb — Mercury 3.x v5.

Root-cause fixes vs v4
-----------------------
1. display() + mr.Stop() in the same cell: Mercury 3.x clears that cell's
   output when StopExecution propagates, leaving the page blank even though
   the HTML was emitted.  Fixed by splitting every gate into TWO cells:
     Cell A: display-only (completes, output committed to frontend)
     Cell B: mr.Stop()-only (no display — nothing to clear)
   This guarantees the login page and the search prompt are always visible.

2. Unhandled exception in REFDATA api_get(): if Flask's /api/cities fails,
   the exception propagates uncaught, Mercury blanks the whole content area.
   Fixed with try/except + empty-DataFrame fallbacks in REFDATA.

3. Flask not running was only discovered mid-login; added an upfront /health
   check so the error appears immediately with a clear message.

4. Debug output: on every login attempt a collapsible <details> block shows
   the raw /health status, POST /auth/login status code, and response body —
   visible even when login fails — so we can see exactly what Flask returned.

5. Login gate: attempt whenever credentials are filled (handles both the first
   click and subsequent Mercury re-runs triggered by dashboard widget changes).
   login_btn.value is True only on the rerun caused by clicking Login; all
   other widget-change reruns have it False.  Gating ONLY on login_btn would
   log the user out every time they change a city dropdown.  Debug output is
   shown regardless (collapsible, low-noise when things work).

Cell map (14 cells, 0-indexed)
-------------------------------
  0  IMPORTS
  1  AUTH_LOGIC     — widgets + /health + /auth/login, sets _logged_in/_debug
  2  LOGIN_PAGE     — display login form if not logged in  (NO mr.Stop() here)
  3  LOGIN_GATE     — mr.Stop() if not logged in           (NO display here)
  4  HEADER         — title banner + login status + api helpers + role flags
  5  REFDATA        — api_get cities/stations (try/except with empty fallbacks)
  6  WIDGETS        — dashboard sidebar controls
  7  SEARCH_PROMPT  — display "Ready to explore" if search not clicked (NO Stop)
  8  SEARCH_GATE    — mr.Stop() if search not clicked      (NO display here)
  9  MAP            — all roles
 10  CHART          — all roles; defines `records`
 11  TREND          — gov + ngo
 12  STATS          — gov only
 13  EXPORT         — all roles
"""
import json
import os

BASE = os.path.dirname(os.path.abspath(__file__))
OUT  = os.path.join(BASE, "dashboard", "MeteoCity_Dashboard.ipynb")


def code(src: str) -> dict:
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": src.strip("\n"),
    }


# ── Cell sources ───────────────────────────────────────────────────────────────

IMPORTS = """\
import io
import json as _json_lib
import os
import requests
import warnings
from datetime import datetime

warnings.filterwarnings("ignore")

import mercury as mr
import folium
from folium.plugins import MarkerCluster
import plotly.graph_objects as go
import pandas as pd
import numpy as np
from IPython.display import display, HTML\
"""

# ─────────────────────────────────────────────────────────────────────────────
# AUTH_LOGIC — no display(), no mr.Stop()
# Sets: _logged_in, _token, _uname, _urole, _login_error, _debug_lines
#
# LOGIN_PAGE (next cell) does display(); it completes successfully so its
# output is committed to the Mercury frontend BEFORE LOGIN_GATE raises
# StopExecution.  This prevents Mercury from wiping the login form.
# ─────────────────────────────────────────────────────────────────────────────
AUTH_LOGIC = """\
API_BASE = "http://localhost:5000"

# ── Login sidebar controls ────────────────────────────────────────────────────
username_w = mr.TextInput(label="Username", value="testuser", key="auth_user")
password_w = mr.TextInput(label="Password", value="",         key="auth_pass")
login_btn  = mr.Button(label="Login", variant="primary",      key="auth_login")

# ── Initialise state ──────────────────────────────────────────────────────────
_logged_in   = False
_token       = None
_login_user  = None
_uname       = "unknown"
_urole       = "user"
_login_error = None
_debug_lines = []
_flask_ok    = False

# ── 1. Flask reachability check ───────────────────────────────────────────────
try:
    _hc = requests.get(f"{API_BASE}/health", timeout=3)
    _flask_ok = _hc.ok
    _debug_lines.append(f"GET /health -> {_hc.status_code} ({'OK' if _hc.ok else 'ERROR'})")
    _debug_lines.append(f"  body: {_hc.text[:120]}")
except requests.ConnectionError as _ce:
    _flask_ok = False
    _login_error = (
        "Flask is not running at localhost:5000. "
        "Start it with:  python run.py"
    )
    _debug_lines.append(f"GET /health -> ConnectionError: {_ce}")
except Exception as _hce:
    _flask_ok = False
    _login_error = f"Health check error: {_hce}"
    _debug_lines.append(f"GET /health -> {type(_hce).__name__}: {_hce}")

# ── 2. Login attempt ──────────────────────────────────────────────────────────
# Attempt whenever both credentials are present.  This intentionally covers
# two cases:
#   a) User filled in credentials and clicked Login
#   b) Mercury re-ran due to a dashboard widget change (city/station dropdown)
#      after a successful login — we re-authenticate silently so the dashboard
#      does not disappear.  Gating ONLY on login_btn.value would reset the
#      session on every filter change.
_uname_val = str(username_w.value).strip()
_pass_val  = str(password_w.value)
_creds_ok  = bool(_uname_val) and bool(_pass_val)

_debug_lines.append(
    f"login_btn.value={login_btn.value}  "
    f"creds={'present' if _creds_ok else 'missing (need both username+password)'}  "
    f"flask_ok={_flask_ok}"
)

if _flask_ok and _creds_ok:
    try:
        _body = _json_lib.dumps({"username": _uname_val, "password": _pass_val})
        _resp = requests.post(
            f"{API_BASE}/auth/login",
            data=_body,
            headers={
                "Content-Type": "application/json",
                "Accept":       "application/json",
            },
            timeout=8,
        )
        _debug_lines.append(f"POST /auth/login -> {_resp.status_code}")
        _debug_lines.append(f"  body: {_resp.text[:400]}")

        _resp.raise_for_status()

        _data       = _resp.json()
        _token      = _data.get("access_token", "")
        _login_user = _data.get("user", {})
        _uname      = _login_user.get("username", _uname_val)
        _urole      = _login_user.get("role", "user")
        _logged_in  = bool(_token)
        _debug_lines.append(
            f"  -> SUCCESS: user={_uname} role={_urole} "
            f"token={'present' if _token else 'EMPTY - bug!'}"
        )

    except requests.HTTPError as _he:
        _sc = _he.response.status_code if _he.response is not None else 0
        _debug_lines.append(f"  -> HTTPError {_sc}")
        if _sc == 401:
            _login_error = "Invalid username or password."
        elif _sc == 400:
            _login_error = "Bad request — check username/password format."
        elif _sc == 422:
            _login_error = (
                "Server rejected the request (422 Unprocessable Entity). "
                "Check Flask logs."
            )
        else:
            _login_error = f"Server error ({_sc}). Check Flask logs."

    except requests.ConnectionError as _ce:
        _debug_lines.append(f"  -> ConnectionError: {_ce}")
        _login_error = "Connection lost during login — is Flask still running?"

    except Exception as _le:
        _debug_lines.append(f"  -> {type(_le).__name__}: {_le}")
        _login_error = f"Login failed: {_le}"\
"""

# ─────────────────────────────────────────────────────────────────────────────
# LOGIN_PAGE — display the login form when NOT logged in.
# CRITICAL: NO mr.Stop() in this cell.  The cell must complete successfully so
# that its HTML output is committed to the Mercury frontend before the next
# cell (LOGIN_GATE) raises StopExecution.  If StopExecution is raised in the
# same cell as display(), Mercury wipes that cell's output → blank page.
# ─────────────────────────────────────────────────────────────────────────────
LOGIN_PAGE = """\
if not _logged_in:
    # ── Debug block (collapsible) ─────────────────────────────────────────────
    _dbg_escaped = (
        "\n".join(_debug_lines)
        .replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    )
    _debug_html = (
        "<details style='margin-top:14px;'>"
        "<summary style='cursor:pointer;font-size:12px;color:#94a3b8;"
        "user-select:none;'>Show debug info</summary>"
        "<pre style='background:#0f172a;color:#86efac;padding:12px;border-radius:6px;"
        "font-size:11px;margin-top:6px;white-space:pre-wrap;"
        "word-break:break-all;max-height:220px;overflow-y:auto;'>"
        + _dbg_escaped + "</pre></details>"
    )

    # ── Error banner ──────────────────────────────────────────────────────────
    _err_html = ""
    if _login_error:
        _err_html = (
            "<div style='background:#fde8e8;border:1px solid #f5c6cb;"
            "border-radius:8px;padding:10px 14px;font-size:13px;"
            "color:#721c24;margin-bottom:16px;text-align:left;line-height:1.6;'>"
            "<b>&#9888; Login error:</b><br>" + str(_login_error) + "</div>"
        )

    display(HTML(
        "<div style='"
        "background:#1a2744;"
        "background-image:"
        "repeating-linear-gradient(0deg,rgba(100,149,237,0.07) 0,"
        "rgba(100,149,237,0.07) 1px,transparent 1px,transparent 52px),"
        "repeating-linear-gradient(90deg,rgba(100,149,237,0.07) 0,"
        "rgba(100,149,237,0.07) 1px,transparent 1px,transparent 52px);"
        "background-size:52px 52px;"
        "border-radius:14px;min-height:440px;"
        "display:flex;align-items:center;justify-content:center;"
        "padding:48px 24px;'>"

        "<div style='"
        "background:rgba(255,255,255,0.06);"
        "border:1px solid rgba(255,255,255,0.12);"
        "border-radius:14px;padding:40px 44px;"
        "max-width:400px;width:100%;text-align:center;'>"

        "<div style='margin-bottom:20px;'>"
        "<span style='display:inline-block;width:10px;height:10px;"
        "border-radius:50%;background:#3498db;margin:0 4px;'></span>"
        "<span style='display:inline-block;width:14px;height:14px;"
        "border-radius:50%;background:#e74c3c;margin:0 4px;"
        "box-shadow:0 0 0 3px rgba(231,76,60,0.25);'></span>"
        "<span style='display:inline-block;width:10px;height:10px;"
        "border-radius:50%;background:#3498db;margin:0 4px;'></span>"
        "</div>"

        "<h1 style='color:#ffffff;margin:0 0 6px;font-size:26px;"
        "font-weight:700;'>MeteoCity</h1>"
        "<p style='color:#94a3b8;margin:0 0 4px;font-size:14px;'>"
        "City Heat Monitor</p>"
        "<p style='color:#64748b;margin:0 0 24px;font-size:12px;'>"
        "Milan &amp; Rome &#8212; Weather Station Dashboard</p>"

        + _err_html +

        "<div style='background:rgba(255,255,255,0.04);border-radius:8px;"
        "padding:16px 20px;text-align:left;'>"
        "<p style='color:#cbd5e1;font-size:13px;margin:0 0 8px;"
        "font-weight:600;'>Sign in to access the dashboard</p>"
        "<p style='color:#64748b;font-size:12px;margin:0;line-height:1.8;'>"
        "1. Enter <b style='color:#94a3b8;'>username</b> and "
        "<b style='color:#94a3b8;'>password</b> in the sidebar<br>"
        "2. Click <b style='color:#3b82f6;'>Login</b><br>"
        "3. Click <b style='color:#38a169;'>Search</b> to load the map &amp; data"
        "</p></div>"

        + _debug_html +

        "</div></div>"
    ))\
"""

# ─────────────────────────────────────────────────────────────────────────────
# LOGIN_GATE — pure gate, no display.
# Because LOGIN_PAGE already completed, its HTML is already in the frontend.
# StopExecution raised here only clears THIS cell's output (which is empty).
# ─────────────────────────────────────────────────────────────────────────────
LOGIN_GATE = """\
if not _logged_in:
    mr.Stop()\
"""

# ─────────────────────────────────────────────────────────────────────────────
# HEADER — runs only when logged in.
# ─────────────────────────────────────────────────────────────────────────────
HEADER = """\
# ── API helpers ───────────────────────────────────────────────────────────────
def _headers():
    return {"Authorization": "Bearer " + (_token or ""),
            "Accept": "application/json"}

def api_get(path, params=None):
    if not _token:
        raise RuntimeError("Not authenticated")
    clean = {k: v for k, v in (params or {}).items() if v is not None}
    resp  = requests.get(
        f"{API_BASE}/{path.lstrip('/')}",
        headers=_headers(), params=clean, timeout=20,
    )
    resp.raise_for_status()
    return resp.json()

# ── Role capability flags ─────────────────────────────────────────────────────
_can_trend = _urole in ("government", "ngo")
_can_stats = _urole == "government"

# ── Title banner ──────────────────────────────────────────────────────────────
display(HTML(
    "<div style='"
    "background:linear-gradient(135deg,#1a1a2e 0%,#16213e 50%,#0f3460 100%);"
    "padding:26px 32px;border-radius:12px;margin-bottom:12px;"
    "box-shadow:0 4px 24px rgba(0,0,0,0.22);'>"
    "<h1 style='color:#ffffff;margin:0;font-size:26px;font-weight:700;"
    "letter-spacing:0.4px;'>MeteoCity &#8212; City Heat Monitor</h1>"
    "<p style='color:#94a3b8;margin:7px 0 0;font-size:15px;'>"
    "Milan &amp; Rome Weather Station Dashboard</p>"
    "</div>"
))

# ── Login status ──────────────────────────────────────────────────────────────
_BADGE = {
    "government": ("#155724", "#d4edda", "#28a745"),
    "ngo":        ("#004085", "#cce5ff", "#0056b3"),
    "user":       ("#383d41", "#e2e3e5", "#6c757d"),
}
_bg, _bd, _acc = _BADGE.get(_urole, _BADGE["user"])

display(HTML(
    "<div style='background:" + _bg + ";padding:7px 16px;"
    "border-radius:6px;border-left:4px solid " + _acc + ";"
    "font-size:13px;margin-bottom:4px;color:" + _bd + ";'>"
    "&#10003;&nbsp; Logged in as <b>" + _uname + "</b>"
    " &nbsp;|&nbsp; role: <b>" + _urole + "</b>"
    "</div>"
))\
"""

# ─────────────────────────────────────────────────────────────────────────────
# REFDATA — wrapped in try/except with empty-DataFrame fallbacks so an API
# failure never causes an unhandled exception that blanks the content area.
# ─────────────────────────────────────────────────────────────────────────────
REFDATA = """\
_refdata_error = None
try:
    _cities_raw  = api_get("/api/cities")
    cities_df    = pd.DataFrame(_cities_raw)
except Exception as _ce:
    cities_df    = pd.DataFrame(columns=["id", "city_name", "country",
                                         "latitude", "longitude"])
    _refdata_error = f"cities: {_ce}"

try:
    _stations_raw = api_get("/api/stations")
    stations_df   = pd.DataFrame(_stations_raw)
except Exception as _se:
    stations_df   = pd.DataFrame(columns=["station_id", "name", "city_id",
                                           "latitude", "longitude", "elevation"])
    _refdata_error = (_refdata_error or "") + f"  stations: {_se}"

if _refdata_error:
    display(HTML(
        "<div style='background:#fff3cd;padding:9px 16px;border-radius:6px;"
        "border-left:4px solid #e67e22;font-size:13px;margin-bottom:8px;'>"
        "<b>Reference data warning:</b> " + _refdata_error + "<br>"
        "Check that Flask is running and the database is accessible.</div>"
    ))\
"""

# ─────────────────────────────────────────────────────────────────────────────
# WIDGETS — dashboard sidebar controls (appear only after login)
# ─────────────────────────────────────────────────────────────────────────────
WIDGETS = """\
city_w = mr.Select(
    label="City", value="All Cities",
    choices=["All Cities", "Milan", "Rome"], key="dash_city",
)
station_w = mr.Select(
    label="Station", value="All Stations",
    choices=["All Stations",
             "MILAN_MXP", "MILAN_LIN", "MILAN_CTR",
             "ROME_FCO",  "ROME_CIA",  "ROME_CTR"],
    key="dash_station",
)
variable_w = mr.Select(
    label="Variable", value="temperature",
    choices=["temperature", "humidity", "wind_speed"], key="dash_var",
)
start_w    = mr.DateInput(label="Start Date", value="2026-05-10", key="dash_start")
end_w      = mr.DateInput(label="End Date",   value="2026-06-09", key="dash_end")
search_btn = mr.Button(label="Search", variant="success", key="dash_search")\
"""

# ─────────────────────────────────────────────────────────────────────────────
# SEARCH_PROMPT — display the "Ready to explore" state when Search not clicked.
# NO mr.Stop() here — same pattern as LOGIN_PAGE: display must complete first.
# Also translates widget values so the active-filter banner always updates.
# ─────────────────────────────────────────────────────────────────────────────
SEARCH_PROMPT = """\
# ── Section header helper (used by all data cells) ───────────────────────────
def _section(title, color, badge=None):
    b = ""
    if badge:
        b = (
            "<span style='font-size:11px;background:rgba(0,0,0,0.08);"
            "border-radius:4px;padding:2px 8px;margin-left:10px;"
            "font-weight:500;color:" + color + ";vertical-align:middle;'>"
            + badge + "</span>"
        )
    display(HTML(
        "<div style='margin:26px 0 12px;'>"
        "<div style='height:3px;background:linear-gradient(90deg,"
        + color + ",rgba(0,0,0,0));border-radius:2px;margin-bottom:10px;'></div>"
        "<h2 style='color:" + color + ";font-size:20px;margin:0;"
        "font-weight:600;letter-spacing:0.3px;'>"
        + title + b + "</h2></div>"
    ))

# ── Translate widget values ───────────────────────────────────────────────────
_VAR_LABELS = {
    "temperature": "Temperature (C)",
    "humidity":    "Humidity (%)",
    "wind_speed":  "Wind Speed (m/s)",
}

_city_id = None
if city_w.value != "All Cities":
    _m = cities_df[cities_df["city_name"] == city_w.value]
    if not _m.empty:
        _city_id = int(_m.iloc[0]["id"])

_station_id = None if station_w.value == "All Stations" else station_w.value
_variable   = variable_w.value
_ylabel     = _VAR_LABELS.get(_variable, _variable)
_start      = start_w.value if isinstance(start_w.value, str) else start_w.value.isoformat()
_end        = end_w.value   if isinstance(end_w.value,   str) else end_w.value.isoformat()

# ── Active-filter banner (always shown after login) ───────────────────────────
display(HTML(
    "<div style='background:#f0f4ff;padding:9px 16px;border-radius:6px;"
    "border-left:4px solid #4a90d9;margin:4px 0 6px;font-size:14px;'>"
    "<b>Filters</b> &mdash; "
    "City: <b>" + city_w.value + "</b> &nbsp;|&nbsp; "
    "Station: <b>" + station_w.value + "</b> &nbsp;|&nbsp; "
    "Variable: <b>" + _ylabel + "</b> &nbsp;|&nbsp; "
    "Period: <b>" + _start + "</b> to <b>" + _end + "</b>"
    "</div>"
))

# ── "Ready to explore" prompt when Search not yet clicked ─────────────────────
if not search_btn.value:
    display(HTML(
        "<div style='background:#f8fafc;border:2px dashed #cbd5e1;"
        "border-radius:12px;padding:52px 32px;text-align:center;margin-top:18px;'>"
        "<div style='font-size:36px;margin-bottom:14px;'>&#128506;</div>"
        "<h3 style='color:#2d3748;margin:0 0 8px;font-size:18px;"
        "font-weight:600;'>Ready to explore</h3>"
        "<p style='color:#718096;font-size:14px;margin:0;line-height:1.7;'>"
        "Adjust the filters in the sidebar, then click "
        "<b style='color:#38a169;'>Search</b> to load the map, "
        "charts, and export."
        "</p></div>"
    ))\
"""

# ─────────────────────────────────────────────────────────────────────────────
# SEARCH_GATE — pure gate, no display.
# ─────────────────────────────────────────────────────────────────────────────
SEARCH_GATE = """\
if not search_btn.value:
    mr.Stop()\
"""

# ─────────────────────────────────────────────────────────────────────────────
# MAP  (all roles)
# ─────────────────────────────────────────────────────────────────────────────
MAP = """\
_section("Station Map", "#2c7be5")


def _temp_color(t):
    if t is None: return "gray"
    if t >= 32:   return "red"
    if t >= 26:   return "orange"
    if t >= 20:   return "green"
    return "blue"


try:
    geo      = api_get("/api/map_data", {"city_id": _city_id})
    features = geo.get("features", [])
except Exception as _me:
    display(HTML(
        "<p style='color:#888;font-style:italic;'>Map error: " + str(_me) + "</p>"
    ))
    features = []

if not features:
    display(HTML(
        "<p style='color:#666;font-style:italic;margin-top:12px;'>"
        "No station data for the selected filters.</p>"
    ))
else:
    lats = [f["geometry"]["coordinates"][1] for f in features]
    lons = [f["geometry"]["coordinates"][0] for f in features]
    fmap = folium.Map(
        location=[sum(lats) / len(lats), sum(lons) / len(lons)],
        zoom_start=7, tiles="CartoDB positron",
    )
    cluster = MarkerCluster().add_to(fmap)

    for feat in features:
        lon, lat = feat["geometry"]["coordinates"]
        p        = feat["properties"]
        temp     = p.get("temperature")
        hum      = p.get("humidity")
        wind     = p.get("wind_speed")
        temp_s   = f"{temp:.1f} C"   if temp is not None else "N/A"
        hum_s    = f"{hum:.0f} %"    if hum  is not None else "N/A"
        wind_s   = f"{wind:.1f} m/s" if wind is not None else "N/A"

        popup_html = (
            "<b>" + p["name"] + "</b><br>City: " + p["city"] + "<br>"
            "Elevation: " + str(p.get("elevation", "N/A")) + " m<br>"
            "Temp: " + temp_s + " &nbsp;|&nbsp; Hum: " + hum_s
            + " &nbsp;|&nbsp; Wind: " + wind_s + "<br>"
            "Updated: " + str(p.get("last_updated", "N/A"))
        )
        folium.CircleMarker(
            location=[lat, lon], radius=12,
            color=_temp_color(temp), fill=True, fill_opacity=0.82,
            popup=folium.Popup(popup_html, max_width=280),
            tooltip=p["name"] + " - " + temp_s,
        ).add_to(cluster)

    legend = (
        "<div style='position:fixed;bottom:35px;left:35px;background:white;"
        "padding:10px 14px;border-radius:8px;border:1px solid #ddd;"
        "font-size:13px;z-index:9999;line-height:2;"
        "box-shadow:0 2px 8px rgba(0,0,0,0.1);'>"
        "<b style='display:block;margin-bottom:4px;'>Temperature</b>"
        "<span style='color:red'>&#9679;</span> &ge;32 C &mdash; Hot<br>"
        "<span style='color:orange'>&#9679;</span> 26&ndash;31 C &mdash; Warm<br>"
        "<span style='color:green'>&#9679;</span> 20&ndash;25 C &mdash; Mild<br>"
        "<span style='color:#2c7be5'>&#9679;</span> &lt;20 C &mdash; Cool<br>"
        "<span style='color:gray'>&#9679;</span> No data</div>"
    )
    fmap.get_root().html.add_child(folium.Element(legend))
    display(fmap)\
"""

# ─────────────────────────────────────────────────────────────────────────────
# CHART  (all roles) — also populates `records` used by TREND
# ─────────────────────────────────────────────────────────────────────────────
CHART = """\
_section("Time-Series Analysis", "#00b09b")


def _fetch_obs(city_id, station_id, start, end):
    all_obs, offset, limit = [], 0, 1000
    while True:
        try:
            data  = api_get("/api/observations", {
                "city_id": city_id, "station_id": station_id,
                "start": start, "end": end, "limit": limit, "offset": offset,
            })
        except Exception as _fe:
            display(HTML(
                "<p style='color:#888;font-style:italic;'>"
                "Observations error: " + str(_fe) + "</p>"
            ))
            break
        batch = data.get("observations", [])
        all_obs.extend(batch)
        if len(batch) < limit or len(all_obs) >= data.get("total", 0):
            break
        offset += limit
    return all_obs


records = _fetch_obs(_city_id, _station_id, _start, _end)

if not records:
    display(HTML(
        "<p style='color:#666;font-style:italic;'>"
        "No observations found for the selected filters.</p>"
    ))
else:
    df = pd.DataFrame(records)
    df["obs_timestamp"] = pd.to_datetime(df["obs_timestamp"], utc=True)
    df = df.sort_values("obs_timestamp")

    COLORS = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b"]
    fig    = go.Figure()

    for idx, (sid, grp) in enumerate(df.groupby("station_id")):
        grp  = grp.dropna(subset=[_variable]).set_index("obs_timestamp").sort_index()
        if grp.empty:
            continue
        col  = COLORS[idx % len(COLORS)]
        ma24 = grp[_variable].rolling(window=24, min_periods=1).mean()

        fig.add_trace(go.Scatter(
            x=grp.index, y=grp[_variable],
            name=sid + " (raw)", mode="lines",
            line=dict(color=col, width=1), opacity=0.25, legendgroup=sid,
        ))
        fig.add_trace(go.Scatter(
            x=grp.index, y=ma24,
            name=sid + " (24h avg)", mode="lines",
            line=dict(color=col, width=2.5), legendgroup=sid,
        ))

    fig.update_layout(
        title=_ylabel + " - Hourly Readings + 24h Moving Average",
        xaxis_title="Date / Time (UTC)", yaxis_title=_ylabel,
        template="plotly_white", hovermode="x unified", height=460,
        legend=dict(orientation="h", yanchor="bottom", y=1.02,
                    xanchor="right", x=1),
        plot_bgcolor="#fafafa",
        margin=dict(t=70, b=50, l=60, r=20),
    )
    fig.show()\
"""

# ─────────────────────────────────────────────────────────────────────────────
# TREND DASHBOARD  (government + NGO only)
# ─────────────────────────────────────────────────────────────────────────────
TREND = """\
if not _can_trend:
    mr.Stop()

_section("Trend Dashboard", "#6f42c1", badge="Gov + NGO")

if not records:
    display(HTML(
        "<p style='color:#666;font-style:italic;'>"
        "No data available for trend analysis.</p>"
    ))
else:
    df_t = pd.DataFrame(records)
    df_t["obs_timestamp"] = pd.to_datetime(df_t["obs_timestamp"], utc=True)
    df_t = df_t.sort_values("obs_timestamp")

    # ── Daily average bar chart ───────────────────────────────────────────────
    df_t["date"] = df_t["obs_timestamp"].dt.date
    daily = (
        df_t.dropna(subset=[_variable])
            .groupby(["date", "station_id"])[_variable]
            .mean()
            .reset_index()
    )
    daily.columns = ["date", "station_id", "daily_avg"]

    COLORS = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b"]
    fig_daily = go.Figure()
    for idx, sid in enumerate(daily["station_id"].unique()):
        sdf = daily[daily["station_id"] == sid].sort_values("date")
        fig_daily.add_trace(go.Bar(
            x=sdf["date"].astype(str), y=sdf["daily_avg"].round(2),
            name=sid, marker_color=COLORS[idx % len(COLORS)],
        ))
    fig_daily.update_layout(
        barmode="group",
        title="Daily Average " + _ylabel + " by Station",
        xaxis_title="Date", yaxis_title=_ylabel,
        template="plotly_white", height=380,
        legend=dict(orientation="h", yanchor="bottom", y=1.02,
                    xanchor="right", x=1),
        margin=dict(t=70, b=50, l=60, r=20),
    )
    fig_daily.show()

    # ── Hourly pattern heatmap ────────────────────────────────────────────────
    df_t["hour"] = df_t["obs_timestamp"].dt.hour
    hourly = (
        df_t.dropna(subset=[_variable])
            .groupby(["station_id", "hour"])[_variable]
            .mean()
            .reset_index()
    )
    stations_list = sorted(hourly["station_id"].unique())
    hours_list    = list(range(24))
    z_matrix = []
    for sid in stations_list:
        row = []
        for h in hours_list:
            sub = hourly[(hourly["station_id"] == sid) & (hourly["hour"] == h)]
            row.append(round(sub[_variable].values[0], 1) if not sub.empty else None)
        z_matrix.append(row)

    fig_heat = go.Figure(go.Heatmap(
        z=z_matrix,
        x=[f"{h:02d}:00" for h in hours_list],
        y=stations_list,
        colorscale="RdYlBu_r",
        colorbar=dict(title=_ylabel),
        hoverongaps=False,
    ))
    fig_heat.update_layout(
        title="Average " + _ylabel + " by Station and Hour of Day (UTC)",
        xaxis_title="Hour (UTC)", yaxis_title="Station",
        template="plotly_white", height=360,
        margin=dict(t=70, b=60, l=120, r=20),
    )
    fig_heat.show()\
"""

# ─────────────────────────────────────────────────────────────────────────────
# STATS  (government only)
# ─────────────────────────────────────────────────────────────────────────────
STATS = """\
if not _can_stats:
    mr.Stop()

_section("Statistics Summary", "#e67e22", badge="Gov only")

try:
    stats = api_get("/api/statistics", {
        "city_id": _city_id, "station_id": _station_id,
    })
    temp = stats["temperature"]
    hum  = stats["humidity"]
    wind = stats["wind_speed"]

    metrics   = ["Mean", "Max", "Min"]
    temp_vals = [temp.get("avg"), temp.get("max"), temp.get("min")]
    hum_vals  = [hum.get("avg"),  hum.get("max"),  hum.get("min")]
    temp_text = [str(round(v, 1)) if v is not None else "" for v in temp_vals]
    hum_text  = [str(round(v, 1)) if v is not None else "" for v in hum_vals]

    fig = go.Figure(data=[
        go.Bar(name="Temperature (C)", x=metrics, y=temp_vals,
               marker_color="#e74c3c", text=temp_text, textposition="outside"),
        go.Bar(name="Humidity (%)",    x=metrics, y=hum_vals,
               marker_color="#3498db", text=hum_text, textposition="outside"),
    ])
    fig.update_layout(
        barmode="group",
        title="Temperature & Humidity - Mean / Max / Min",
        template="plotly_white", height=370, yaxis_title="Value",
        legend=dict(orientation="h", yanchor="bottom", y=1.02,
                    xanchor="right", x=1),
        margin=dict(t=70, b=40, l=60, r=20),
    )
    fig.show()

    std_t  = temp.get("std");  std_h = hum.get("std")
    w_avg  = wind.get("avg");  total = stats["total_observations"]
    std_ts = str(round(std_t, 2)) + " C"   if std_t  is not None else "N/A"
    std_hs = str(round(std_h, 2)) + " %"   if std_h  is not None else "N/A"
    w_avgs = str(round(w_avg, 1)) + " m/s" if w_avg  is not None else "N/A"

    display(HTML(
        "<div style='display:flex;gap:14px;margin-top:16px;flex-wrap:wrap;'>"

        "<div style='flex:1;min-width:148px;background:#fff5f5;padding:12px 16px;"
        "border-radius:8px;border-left:4px solid #e74c3c;'>"
        "<div style='font-size:11px;text-transform:uppercase;letter-spacing:.8px;"
        "color:#aaa;margin-bottom:4px;'>Temp Std Dev</div>"
        "<div style='font-size:22px;font-weight:700;color:#e74c3c;'>"
        + std_ts + "</div></div>"

        "<div style='flex:1;min-width:148px;background:#eff8ff;padding:12px 16px;"
        "border-radius:8px;border-left:4px solid #3498db;'>"
        "<div style='font-size:11px;text-transform:uppercase;letter-spacing:.8px;"
        "color:#aaa;margin-bottom:4px;'>Humidity Std Dev</div>"
        "<div style='font-size:22px;font-weight:700;color:#3498db;'>"
        + std_hs + "</div></div>"

        "<div style='flex:1;min-width:148px;background:#f0fff4;padding:12px 16px;"
        "border-radius:8px;border-left:4px solid #27ae60;'>"
        "<div style='font-size:11px;text-transform:uppercase;letter-spacing:.8px;"
        "color:#aaa;margin-bottom:4px;'>Avg Wind Speed</div>"
        "<div style='font-size:22px;font-weight:700;color:#27ae60;'>"
        + w_avgs + "</div></div>"

        "<div style='flex:1;min-width:148px;background:#fafafa;padding:12px 16px;"
        "border-radius:8px;border-left:4px solid #95a5a6;'>"
        "<div style='font-size:11px;text-transform:uppercase;letter-spacing:.8px;"
        "color:#aaa;margin-bottom:4px;'>Total Observations</div>"
        "<div style='font-size:22px;font-weight:700;color:#2c3e50;'>"
        + f"{total:,}" + "</div></div>"

        "</div>"
    ))

    if stats.get("per_station"):
        display(HTML(
            "<h4 style='margin:22px 0 8px;color:#555;font-size:15px;'>"
            "Per-Station Breakdown</h4>"
        ))
        ps = pd.DataFrame(stats["per_station"]).set_index("station_id")
        display(ps)

except requests.HTTPError as exc:
    if exc.response is not None and exc.response.status_code == 403:
        display(HTML(
            "<div style='background:#fff3cd;padding:12px 16px;border-radius:6px;"
            "border-left:4px solid #e67e22;font-size:14px;'>"
            "<b>Access restricted.</b> Statistics require a government role.</div>"
        ))
    else:
        raise
except Exception as _se:
    display(HTML(
        "<div style='background:#fff3cd;padding:10px 16px;border-radius:6px;"
        "border-left:4px solid #e74c3c;font-size:14px;'>"
        "Statistics error: " + str(_se) + "</div>"
    ))\
"""

# ─────────────────────────────────────────────────────────────────────────────
# EXPORT  (all roles)
# ─────────────────────────────────────────────────────────────────────────────
EXPORT = """\
_section("Data Export", "#9b59b6")

try:
    _exp_params = {k: v for k, v in {
        "city_id":    _city_id,
        "station_id": _station_id,
        "start":      _start,
        "end":        _end,
    }.items() if v is not None}

    _resp = requests.get(
        f"{API_BASE}/api/export_csv",
        headers=_headers(), params=_exp_params, timeout=30,
    )
    _resp.raise_for_status()

    _csv_text = _resp.text
    _n_rows   = max(_csv_text.count("\\n") - 1, 0)
    _dl_fname = "meteocity_" + _start + "_" + _end + ".csv"

    display(HTML(
        "<div style='background:#f5f0ff;padding:10px 16px;border-radius:6px;"
        "border-left:4px solid #9b59b6;font-size:14px;margin-bottom:12px;'>"
        "<b>" + str(_n_rows) + " rows ready</b>"
        " &mdash; Period: " + _start + " to " + _end + "."
        " Click <b>Download CSV</b> in the sidebar to save."
        "</div>"
    ))

    mr.Download(
        data=_csv_text, filename=_dl_fname,
        label="Download CSV", mime="text/csv", key="csv_download",
    )

except Exception as exc:
    display(HTML(
        "<div style='background:#fff3cd;padding:10px 16px;border-radius:6px;"
        "border-left:4px solid #e74c3c;font-size:14px;'>"
        "Export error: " + str(exc) + "</div>"
    ))\
"""

# ── Assemble notebook ──────────────────────────────────────────────────────────

cells = [
    code(IMPORTS),        # 0
    code(AUTH_LOGIC),     # 1  auth (no display, no Stop)
    code(LOGIN_PAGE),     # 2  display login form if not logged in (no Stop)
    code(LOGIN_GATE),     # 3  mr.Stop() if not logged in (no display)
    code(HEADER),         # 4  title + status + api helpers + role flags
    code(REFDATA),        # 5  cities / stations (try/except)
    code(WIDGETS),        # 6  dashboard sidebar controls
    code(SEARCH_PROMPT),  # 7  _section helper + param translation + prompt (no Stop)
    code(SEARCH_GATE),    # 8  mr.Stop() if search not clicked (no display)
    code(MAP),            # 9  all roles
    code(CHART),          # 10 all roles; defines records
    code(TREND),          # 11 gov + ngo
    code(STATS),          # 12 gov only
    code(EXPORT),         # 13 all roles
]

notebook = {
    "cells": cells,
    "metadata": {
        "kernelspec": {
            "display_name": "Python 3",
            "language": "python",
            "name": "python3",
        },
        "language_info": {
            "codemirror_mode": {"name": "ipython", "version": 3},
            "file_extension": ".py",
            "mimetype": "text/x-python",
            "name": "python",
            "pygments_lexer": "ipython3",
            "version": "3.13.5",
        },
        "mercury": {
            "title": "MeteoCity - City Heat Monitor",
            "description": "Interactive heat monitoring dashboard for Milan and Rome",
            "showCode": False,
        },
    },
    "nbformat": 4,
    "nbformat_minor": 5,
}

with open(OUT, "w", encoding="utf-8") as f:
    json.dump(notebook, f, indent=1, ensure_ascii=False)

print(f"Notebook written -> {OUT}")
print(f"Cells: {len(cells)}")
print("Key: display/Stop split into separate cells | Flask health check | debug block")
