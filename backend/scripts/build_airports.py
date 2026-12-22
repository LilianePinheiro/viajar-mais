"""Gera app/data/airports.json a partir do CSV público do OurAirports (domínio público).

Uso: uv run python scripts/build_airports.py caminho/airports.csv
Fonte: https://github.com/davidmegginson/ourairports-data
"""
import csv
import json
import pathlib
import sys

from babel import Locale

names = Locale("pt", "BR").territories
rank = {"large_airport": 3, "medium_airport": 2, "small_airport": 1}
out = {}
with open(sys.argv[1], encoding="utf-8") as fh:
    for r in csv.DictReader(fh):
        code = r["iata_code"].strip()
        if len(code) != 3 or r["scheduled_service"] != "yes" or r["type"] not in rank:
            continue
        item = {
            "code": code, "name": r["name"], "city": r["municipality"] or r["name"],
            "country": r["iso_country"], "country_name": names.get(r["iso_country"], r["iso_country"]),
            "lat": round(float(r["latitude_deg"]), 4), "lon": round(float(r["longitude_deg"]), 4),
            "size": rank[r["type"]],
        }
        if code not in out or item["size"] > out[code]["size"]:
            out[code] = item
path = pathlib.Path(__file__).parent.parent / "app/data/airports.json"
path.write_text(json.dumps(sorted(out.values(), key=lambda a: a["code"]), ensure_ascii=False, separators=(",", ":")))
print(len(out), "aeroportos;", sum(a["country"] == "BR" for a in out.values()), "no Brasil")
