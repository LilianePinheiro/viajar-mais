"""Aeroportos, regiões metropolitanas e distâncias."""
import json
import math
import pathlib
import unicodedata
from functools import lru_cache

RIO = ["GIG", "SDU"]
SAO_PAULO = ["GRU", "CGH", "VCP"]
PRIORITY = RIO + SAO_PAULO
BR_HUBS = ["BSB", "CNF", "CWB", "POA", "SSA", "REC", "FOR"]

# Código de cidade IATA -> aeroportos. Usado para consultar fontes que trabalham por cidade.
METROS: dict[str, list[str]] = {
    "RIO": RIO, "SAO": ["GRU", "CGH"], "BHZ": ["CNF", "PLU"],
    "BUE": ["EZE", "AEP"], "NYC": ["JFK", "EWR", "LGA"], "WAS": ["IAD", "DCA"], "CHI": ["ORD", "MDW"],
    "HOU": ["IAH", "HOU"], "ORL": ["MCO", "SFB"], "YTO": ["YYZ", "YTZ"], "YMQ": ["YUL"],
    "LON": ["LHR", "LGW", "STN", "LTN", "LCY", "SEN"], "PAR": ["CDG", "ORY", "BVA"],
    "ROM": ["FCO", "CIA"], "MIL": ["MXP", "LIN", "BGY"], "BER": ["BER"], "STO": ["ARN", "BMA", "NYO"],
    "TYO": ["HND", "NRT"], "OSA": ["KIX", "ITM"], "SEL": ["ICN", "GMP"], "BJS": ["PEK", "PKX"],
    "SHA": ["PVG", "SHA"], "IST": ["IST", "SAW"],
}
_AIRPORT_TO_METRO = {a: m for m, aps in METROS.items() for a in aps}

# Alternativas de desembarque usadas na prática (com deslocamento por terra ou voo curto).
DEST_ALTERNATIVES: dict[str, list[str]] = {
    "MCO": ["MIA", "FLL", "TPA"], "MIA": ["FLL", "MCO", "PBI"], "FLL": ["MIA", "MCO"],
    "LIS": ["OPO", "MAD"], "OPO": ["LIS", "MAD"], "MAD": ["BCN", "LIS"], "BCN": ["MAD"],
    "CDG": ["ORY", "BRU", "AMS"], "LHR": ["LGW", "STN"], "FCO": ["CIA", "NAP", "MXP"],
    "MXP": ["LIN", "BGY", "ZRH"], "JFK": ["EWR", "LGA", "PHL", "BOS"], "EZE": ["AEP", "MVD"],
    "LAX": ["SNA", "ONT", "SAN"], "NRT": ["HND"], "HND": ["NRT"], "CUN": ["MEX"],
}

# Destinos consultados na exploração em milhas, porque essa fonte exige informar o destino.
AWARD_EXPLORE_DESTINATIONS = [
    "MIA", "MCO", "FLL", "JFK", "EWR", "IAD", "ATL", "DFW", "LAX", "YYZ", "LIS", "OPO", "MAD", "BCN", "CDG",
    "AMS", "FRA", "MUC", "LHR", "FCO", "MXP", "ZRH", "IST", "DOH", "DXB", "JNB", "CPT", "EZE", "AEP", "SCL",
    "MVD", "LIM", "BOG", "CTG", "PTY", "CUN", "MEX", "PUJ", "SSA", "REC", "FOR", "NAT", "MCZ", "FLN", "IGU",
    "BPS", "JPA", "POA", "CWB", "BSB", "MAO", "BEL", "GRU", "GIG", "CNF",
]

_CITY_PT = {
    "MCO": "Orlando", "SFB": "Orlando", "LIS": "Lisboa", "JFK": "Nova York", "LGA": "Nova York",
    "EWR": "Nova York (Newark)", "LHR": "Londres", "LGW": "Londres", "STN": "Londres", "LTN": "Londres",
    "LCY": "Londres", "SEN": "Londres", "CDG": "Paris", "ORY": "Paris", "BVA": "Paris (Beauvais)", "FCO": "Roma",
    "CIA": "Roma", "MXP": "Milão", "LIN": "Milão", "BGY": "Milão (Bérgamo)", "EZE": "Buenos Aires",
    "AEP": "Buenos Aires", "MVD": "Montevidéu", "BOG": "Bogotá", "PTY": "Cidade do Panamá",
    "MEX": "Cidade do México", "IAD": "Washington", "DCA": "Washington", "GIG": "Rio de Janeiro",
    "AMS": "Amsterdã", "FRA": "Frankfurt", "MUC": "Munique", "ZRH": "Zurique", "GVA": "Genebra", "BRU": "Bruxelas",
    "ATH": "Atenas", "IST": "Istambul", "SAW": "Istambul", "VIE": "Viena", "PRG": "Praga", "CPH": "Copenhague",
    "WAW": "Varsóvia", "BUD": "Budapeste", "VCE": "Veneza", "NAP": "Nápoles", "FLR": "Florença",
    "SVQ": "Sevilha", "HND": "Tóquio", "NRT": "Tóquio", "PEK": "Pequim", "PKX": "Pequim", "PVG": "Xangai",
    "ICN": "Seul", "GMP": "Seul", "DEL": "Nova Délhi", "BKK": "Bangkok", "SIN": "Singapura", "CAI": "Cairo",
    "CPT": "Cidade do Cabo", "JNB": "Joanesburgo", "PUJ": "Punta Cana", "MSY": "Nova Orleans",
    "CNF": "Belo Horizonte", "PLU": "Belo Horizonte", "BPS": "Porto Seguro", "IGU": "Foz do Iguaçu",
    "VCP": "Campinas", "ARN": "Estocolmo", "DUB": "Dublin", "EDI": "Edimburgo", "LAX": "Los Angeles",
    "BRC": "Bariloche", "SCL": "Santiago", "TLV": "Tel Aviv", "AUH": "Abu Dhabi", "HAV": "Havana",
}


@lru_cache
def airports() -> dict[str, dict]:
    raw = json.loads((pathlib.Path(__file__).parent / "airports.json").read_text(encoding="utf-8"))
    for a in raw:
        a["city"] = _CITY_PT.get(a["code"], a["city"])
        a["metro"] = _AIRPORT_TO_METRO.get(a["code"], a["code"])
    return {a["code"]: a for a in raw}


def airport(code: str) -> dict | None:
    return airports().get(code)


def country(code: str) -> str | None:
    a = airports().get(code)
    return a["country"] if a else None


def is_national(origin: str, destination: str) -> bool:
    return country(origin) == "BR" and country(destination) == "BR"


def metro(code: str) -> str:
    return _AIRPORT_TO_METRO.get(code, code)


def expand(codes: list[str]) -> list[str]:
    """Aceita aeroporto (GIG) ou cidade (RIO) e devolve aeroportos, sem repetição.

    SAO inclui também VCP, que tem código de cidade próprio (CPQ) mas atende São Paulo.
    """
    out: list[str] = []
    for raw in codes:
        c = raw.strip().upper()
        group = SAO_PAULO if c == "SAO" else METROS.get(c, [c]) if c not in airports() else [c]
        for a in group:
            if a in airports() and a not in out:
                out.append(a)
    return out


def distance_km(a: str, b: str) -> float | None:
    x, y = airports().get(a), airports().get(b)
    if not x or not y:
        return None
    p1, p2 = math.radians(x["lat"]), math.radians(y["lat"])
    dl = math.radians(y["lon"] - x["lon"])
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def fold(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()


def search_places(term: str, limit: int = 12) -> list[dict]:
    """Autocompletar por código, cidade ou país. País devolve o conjunto dos principais aeroportos."""
    q = fold(term.strip())
    if not q:
        return []
    hits: list[tuple[int, dict]] = []
    countries: dict[str, str] = {}
    for a in airports().values():
        countries[a["country"]] = a["country_name"]
        code, city, name = a["code"].lower(), fold(a["city"]), fold(a["name"])
        if code == q:
            s = 100
        elif city.startswith(q):
            s = 60
        elif code.startswith(q):
            s = 30
        elif q in city or q in name:
            s = 20
        else:
            continue
        s += a["size"] * 5 + (20 if a["code"] in PRIORITY else 0)
        hits.append((s, {"type": "airport", "code": a["code"], "label": f"{a['city']} ({a['code']})",
                         "detail": f"{a['name']}, {a['country_name']}", "airports": [a["code"]]}))
    for m, aps in [("RIO", RIO), ("SAO", SAO_PAULO)] + [(k, v) for k, v in METROS.items() if k not in ("RIO", "SAO")]:
        if len(aps) < 2:
            continue
        label = airports()[aps[0]]["city"]
        if m.lower() == q or fold(label).startswith(q):
            hits.append((99, {"type": "city", "code": m, "label": f"{label}, todos os aeroportos",
                              "detail": ", ".join(aps), "airports": aps}))
    for iso, name in countries.items():
        if len(q) >= 3 and fold(name).startswith(q):
            tops = country_airports(iso)
            if tops:
                hits.append((90, {"type": "country", "code": iso, "label": f"{name}, país inteiro",
                                  "detail": "Principais: " + ", ".join(tops), "airports": tops}))
    hits.sort(key=lambda h: (-h[0], h[1]["label"]))
    return [h[1] for h in hits[:limit]]


# Países com muitos aeroportos grandes: portas de entrada usuais para quem sai do Brasil.
_GATEWAYS = {
    "US": ["MIA", "MCO", "FLL", "JFK", "EWR", "ATL", "DFW", "IAH", "IAD", "ORD", "LAX", "BOS"],
    "BR": PRIORITY + BR_HUBS + ["NAT", "MCZ", "FLN", "IGU", "BPS", "BEL", "MAO", "JPA"],
    "PT": ["LIS", "OPO", "FAO", "FNC"], "ES": ["MAD", "BCN", "AGP", "SVQ", "VLC"],
    "IT": ["FCO", "MXP", "VCE", "NAP", "BLQ", "FLR"], "FR": ["CDG", "ORY", "NCE", "LYS", "MRS"],
    "GB": ["LHR", "LGW", "MAN", "EDI", "STN"], "DE": ["FRA", "MUC", "BER", "DUS", "HAM"],
    "AR": ["EZE", "AEP", "BRC", "COR", "MDZ"], "CL": ["SCL", "PUQ", "CJC", "IPC"],
    "MX": ["CUN", "MEX", "GDL", "SJD"], "JP": ["HND", "NRT", "KIX"], "CA": ["YYZ", "YUL", "YVR"],
}


def country_airports(iso: str, limit: int = 15) -> list[str]:
    if iso in _GATEWAYS:
        return _GATEWAYS[iso]
    rows = [a for a in airports().values() if a["country"] == iso]
    rows.sort(key=lambda a: (-a["size"], a["code"]))
    return [a["code"] for a in rows[: min(limit, 5)]]


def destination_alternatives(code: str, limit: int = 5, radius_km: int = 400) -> list[str]:
    out = [a for a in METROS.get(metro(code), []) if a != code]
    out += [a for a in DEST_ALTERNATIVES.get(code, []) if a not in out]
    if len(out) < limit and code not in DEST_ALTERNATIVES:
        near = [(distance_km(code, a["code"]), a["code"]) for a in airports().values()
                if a["size"] == 3 and a["code"] != code]
        out += [c for d, c in sorted(near) if d <= radius_km and c not in out]
    return out[:limit]
