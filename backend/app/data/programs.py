"""Programas de fidelidade: identidade, aliança e cobertura REAL neste sistema.

`seats_source` é o identificador do programa no Seats.aero. Onde é None, nenhuma API autorizada
foi localizada: o programa aparece na interface como "sem fonte automática", nunca como "sem oferta".
A lista `partners` é indicativa (acordos mudam) e serve só para sugerir onde conferir a emissão.
"""

STAR = ["LH", "LX", "OS", "SN", "UA", "AC", "TP", "TK", "SQ", "NH", "CM", "AV", "ET", "SA", "LO", "A3", "MS"]
ONEWORLD = ["AA", "BA", "IB", "QR", "JL", "CX", "QF", "AY", "AT", "RJ", "AS", "MH"]
SKYTEAM = ["AF", "KL", "DL", "AM", "KE", "UX", "SV", "VS", "ME", "RO", "SK", "VN"]

PROGRAMS: dict[str, dict] = {
    "smiles": dict(name="Smiles (GOL)", airlines=["G3"], alliance=None, seats_source="smiles",
                   partners=["G3", "AF", "KL", "AA"], url="https://www.smiles.com.br", market="BR"),
    "latam": dict(name="LATAM Pass", airlines=["LA"], alliance=None, seats_source=None,
                  partners=["LA", "DL"], url="https://latampass.latam.com", market="BR"),
    "azul": dict(name="Azul Fidelidade", airlines=["AD"], alliance=None, seats_source="azul",
                 partners=["AD", "UA", "TP"], url="https://www.voeazul.com.br", market="BR"),
    "livelo": dict(name="Livelo", airlines=[], alliance=None, seats_source=None, partners=[],
                   url="https://www.livelo.com.br", market="BR", bank=True),
    "tap": dict(name="TAP Miles&Go", airlines=["TP"], alliance="Star Alliance", seats_source=None,
                partners=STAR, url="https://www.flytap.com", market="BR"),
    "flyingblue": dict(name="Flying Blue (Air France/KLM)", airlines=["AF", "KL"], alliance="SkyTeam",
                       seats_source="flyingblue", partners=SKYTEAM + ["G3"], url="https://www.flyingblue.com"),
    "iberia": dict(name="Iberia Club", airlines=["IB"], alliance="oneworld", seats_source="iberia",
                   partners=ONEWORLD, url="https://www.iberia.com"),
    "british": dict(name="British Airways Club", airlines=["BA"], alliance="oneworld", seats_source=None,
                    partners=ONEWORLD, url="https://www.britishairways.com"),
    "united": dict(name="United MileagePlus", airlines=["UA"], alliance="Star Alliance", seats_source="united",
                   partners=STAR + ["AD"], url="https://www.united.com"),
    "aeroplan": dict(name="Air Canada Aeroplan", airlines=["AC"], alliance="Star Alliance",
                     seats_source="aeroplan", partners=STAR + ["AD", "G3"], url="https://www.aircanada.com/aeroplan"),
    "american": dict(name="American AAdvantage", airlines=["AA"], alliance="oneworld", seats_source="american",
                     partners=ONEWORLD + ["G3"], url="https://www.aa.com"),
    "emirates": dict(name="Emirates Skywards", airlines=["EK"], alliance=None, seats_source="emirates",
                     partners=["EK", "G3"], url="https://www.emirates.com"),
    "qatar": dict(name="Qatar Privilege Club", airlines=["QR"], alliance="oneworld", seats_source="qatar",
                  partners=ONEWORLD, url="https://www.qatarairways.com"),
    "delta": dict(name="Delta SkyMiles", airlines=["DL"], alliance="SkyTeam", seats_source="delta",
                  partners=SKYTEAM + ["LA"], url="https://www.delta.com"),
    "connectmiles": dict(name="Copa ConnectMiles", airlines=["CM"], alliance="Star Alliance",
                         seats_source="connectmiles", partners=STAR, url="https://www.copaair.com"),
    "alaska": dict(name="Alaska Mileage Plan / Atmos", airlines=["AS"], alliance="oneworld",
                   seats_source="alaska", partners=ONEWORLD, url="https://www.alaskaair.com"),
    "turkish": dict(name="Turkish Miles&Smiles", airlines=["TK"], alliance="Star Alliance",
                    seats_source="turkish", partners=STAR, url="https://www.turkishairlines.com"),
}

BY_SEATS_SOURCE = {p["seats_source"]: k for k, p in PROGRAMS.items() if p["seats_source"]}

AIRLINES = {
    "G3": "GOL", "LA": "LATAM", "JJ": "LATAM Brasil", "AD": "Azul", "TP": "TAP", "AF": "Air France", "KL": "KLM",
    "IB": "Iberia", "BA": "British Airways", "UA": "United", "AC": "Air Canada", "AA": "American", "EK": "Emirates",
    "QR": "Qatar Airways", "DL": "Delta", "CM": "Copa", "AV": "Avianca", "LH": "Lufthansa", "LX": "SWISS",
    "TK": "Turkish", "AR": "Aerolíneas Argentinas", "UX": "Air Europa", "AZ": "ITA Airways", "AM": "Aeroméxico",
    "ET": "Ethiopian", "SA": "South African", "AT": "Royal Air Maroc", "JA": "JetSMART", "H2": "Sky Airline",
    "B6": "JetBlue", "NK": "Spirit", "F9": "Frontier", "WS": "WestJet", "OP": "Boliviana (consulte)",
    "FO": "Flybondi", "VS": "Virgin Atlantic", "OS": "Austrian", "SN": "Brussels", "FR": "Ryanair",
    "U2": "easyJet", "VY": "Vueling", "OB": "BoA", "AS": "Alaska", "WN": "Southwest", "TS": "Air Transat",
    "DM": "Arajet", "CA": "Air China", "YU": "EuroAtlantic", "DT": "TAAG Angola", "LP": "LATAM Peru",
    "VR": "Cabo Verde Airlines", "EY": "Etihad", "AY": "Finnair", "EB": "Wamos Air", "JL": "Japan Airlines",
}
AIRLINES.pop("OP")


def program_name(code: str | None) -> str | None:
    return PROGRAMS[code]["name"] if code in PROGRAMS else code


def airline_name(code: str) -> str:
    return AIRLINES.get(code, code)


def programs_for_airline(code: str) -> list[str]:
    """Programas que costumam emitir voos dessa companhia, inclusive de parceiras."""
    return [k for k, p in PROGRAMS.items() if code in p["airlines"] or code in p["partners"]]
