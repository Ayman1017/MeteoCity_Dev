import json

with open("dashboard/MeteoCity_Dashboard.ipynb", encoding="utf-8") as f:
    nb = json.load(f)

cells = nb["cells"]
src   = ["".join(c["source"]) for c in cells]
all_s = "\n".join(src)
n_stop = all_s.count("mr.Stop()")

# Per-cell checks (0-indexed)
def has(idx, text):
    return text in src[idx]

checks = [
    # Structure
    ("14 cells total",                        len(cells) == 14),
    ("showCode: false",                        nb["metadata"]["mercury"]["showCode"] == False),
    # AUTH_LOGIC (cell 1)
    ("Flask /health check in AUTH_LOGIC",      has(1, "/health")),
    ("Explicit JSON body (data=_body)",        has(1, "data=_body")),
    ("Content-Type set",                       has(1, "Content-Type")),
    ("_uname from _login_user.get",            has(1, "_login_user.get")),
    ("_logged_in = bool(_token)",              has(1, "_logged_in  = bool(_token)")),
    ("_debug_lines list in AUTH_LOGIC",        has(1, "_debug_lines")),
    ("login_btn value logged",                 has(1, "login_btn.value")),
    # LOGIN_PAGE (cell 2) — display only, NO mr.Stop()
    ("LOGIN_PAGE displays login form",         has(2, "display(HTML(")),
    ("LOGIN_PAGE has NO mr.Stop()",            not has(2, "mr.Stop()")),
    ("Debug block in LOGIN_PAGE",              has(2, "_debug_html")),
    ("Error block in LOGIN_PAGE",              has(2, "_err_html")),
    ("/health debug line shown",               has(2, "_dbg_escaped")),
    # LOGIN_GATE (cell 3) — mr.Stop() only, NO display
    ("LOGIN_GATE has mr.Stop()",               has(3, "mr.Stop()")),
    ("LOGIN_GATE has NO display()",            not has(3, "display(")),
    # HEADER (cell 4)
    ("_can_trend flag in HEADER",              has(4, "_can_trend")),
    ("_can_stats flag in HEADER",              has(4, "_can_stats")),
    ("Title banner displayed",                 has(4, "City Heat Monitor")),
    # REFDATA (cell 5)
    ("REFDATA has try/except",                 has(5, "try:")),
    ("REFDATA empty-df fallback",              has(5, "columns=")),
    # WIDGETS (cell 6)
    ("search_btn defined in WIDGETS",          has(6, "search_btn")),
    # SEARCH_PROMPT (cell 7) — display only, NO mr.Stop()
    ("SEARCH_PROMPT displays prompt",          has(7, "Ready to explore")),
    ("SEARCH_PROMPT has NO mr.Stop()",         not has(7, "mr.Stop()")),
    ("_section() helper defined",              has(7, "def _section(")),
    ("Filter banner always shown",             "Filters" in src[7] or "Active" in src[7]),
    # SEARCH_GATE (cell 8) — mr.Stop() only
    ("SEARCH_GATE has mr.Stop()",              has(8, "mr.Stop()")),
    ("SEARCH_GATE has NO display()",           not has(8, "display(")),
    # Data cells (9-13)
    ("MAP cell present",                       has(9,  "folium.Map(")),
    ("CHART cell with pagination",             has(10, "_fetch_obs")),
    ("TREND cell with heatmap",                has(11, "Heatmap")),
    ("TREND guarded by _can_trend",            has(11, "_can_trend")),
    ("STATS guarded by _can_stats",            has(12, "_can_stats")),
    ("STATS handles 403",                      has(12, "403")),
    ("EXPORT has mr.Download",                 has(13, "mr.Download(")),
    # Overall
    ("mr.Stop() count >= 4",                   n_stop >= 4),
    ("ConnectionError handled",                "ConnectionError" in all_s),
    ("HTTP 401 handled",                       "== 401" in all_s),
]

print(f"Cells: {len(cells)}  |  Total source: {len(all_s):,} chars  |  mr.Stop() calls: {n_stop}")
print()
for name, result in checks:
    print(f"  [{'PASS' if result else 'FAIL'}] {name}")

passed = sum(1 for _, r in checks if r)
print(f"\n{passed}/{len(checks)} checks passed")
