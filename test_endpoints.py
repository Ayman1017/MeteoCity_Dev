"""Quick smoke-test for all changed endpoints."""
import json
import requests

BASE = "http://localhost:5000"

def post_json(path, body):
    return requests.post(BASE + path, data=json.dumps(body),
                         headers={"Content-Type": "application/json"}, timeout=8)

# Health
r = requests.get(BASE + "/health", timeout=5)
print(f"GET /health               -> {r.status_code}: {r.text[:60]}")

# Login
r = post_json("/auth/login", {"username": "testuser", "password": "test123"})
print(f"POST /auth/login          -> {r.status_code}")
d = r.json()
role     = d.get("role")
username = d.get("username")
token    = d.get("access_token", "")
print(f"  role={role}  username={username}  token={'present' if token else 'MISSING'}")

hdrs = {"Authorization": "Bearer " + token}

# Stations with city_name
r = requests.get(BASE + "/api/stations", headers=hdrs, params={"city_name": "Milan"}, timeout=8)
print(f"GET /api/stations?city_name=Milan -> {r.status_code}")
if r.ok:
    rows = r.json()
    keys = list(rows[0].keys()) if rows else []
    print(f"  count={len(rows)}  keys={keys}")

# Observations with new city param
r = requests.get(BASE + "/api/observations", headers=hdrs,
                 params={"city": "milan", "start": "2026-05-01", "end": "2026-06-01", "limit": 3},
                 timeout=15)
print(f"GET /api/observations?city=milan  -> {r.status_code}")
if r.ok:
    data = r.json()
    obs  = data.get("observations", [])
    keys = list(obs[0].keys()) if obs else []
    print(f"  total={data['total']}  station_name present={'station_name' in keys}  keys={keys}")

# Register new roles
for role_val in ["student", "ngo"]:
    uname = f"test_{role_val}_demo"
    r = post_json("/auth/register", {"username": uname, "password": "demo123", "role": role_val})
    msg = r.json().get("message") or r.json().get("error", "")
    print(f"POST /auth/register role={role_val:10s} -> {r.status_code}: {msg[:60]}")

print("\nAll checks done.")
