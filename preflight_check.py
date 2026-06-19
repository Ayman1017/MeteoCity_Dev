import sys
import os

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

print("-- Checking imports --")
from backend.config import config_by_name
print("  config_by_name OK:", list(config_by_name.keys()))

from backend.models import db, User, City, WeatherStation, Observation, DataVariable
print("  models OK")

from backend.app import create_app
print("  create_app OK")

from backend.routes.auth import auth_bp
from backend.routes.cities import cities_bp
from backend.routes.stations import stations_bp
from backend.routes.observations import observations_bp
from backend.routes.statistics import statistics_bp
from backend.routes.map_data import map_data_bp
from backend.routes.export import export_bp
print("  all 7 blueprints imported OK")

print()
print("-- App config and DB check --")
app = create_app()
with app.app_context():
    city_count    = City.query.count()
    station_count = WeatherStation.query.count()
    obs_count     = Observation.query.count()
    print("  DB connection : OK")
    print("  Cities        :", city_count)
    print("  Stations      :", station_count)
    print("  Observations  :", obs_count)
    print("  Debug mode    :", app.config["DEBUG"])
    print("  JWT key set   :", bool(app.config["JWT_SECRET_KEY"]))

    rules = sorted(str(r) for r in app.url_map.iter_rules())
    print()
    print("-- Registered routes (" + str(len(rules)) + ") --")
    for r in rules:
        print("  ", r)

print()
print("All checks PASSED.")
