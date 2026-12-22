"""Servidor que IMITA os contratos das APIs externas, só para testes automatizados.

Os preços são inventados de propósito. Nada em app/ importa este arquivo.
"""
import hashlib
from datetime import UTC, date, datetime, timedelta

from fastapi import FastAPI, Header, HTTPException, Request

app = FastAPI()
state = {"telegram": [], "calls": [], "fail": set(), "duffel_live": True, "factor": 1.0}
CITY = {"GIG": "RIO", "SDU": "RIO", "GRU": "SAO", "CGH": "SAO", "MCO": "ORL", "LIS": "LIS", "MIA": "MIA",
        "EZE": "BUE", "CNF": "BHZ", "JFK": "NYC"}
MAIN = {"RIO": "GIG", "SAO": "GRU", "ORL": "MCO", "BHZ": "CNF", "BUE": "EZE", "NYC": "JFK"}
BASE = {"ORL": 4200, "MIA": 3300, "LIS": 4600, "BUE": 1500, "NYC": 4000, "SSA": 900, "REC": 950, "FOR": 1000,
        "BSB": 600, "SAO": 420, "RIO": 430, "BHZ": 500, "SCL": 1700, "CDG": 5200, "MAD": 4500, "CUN": 3900}
OFFSET = {"RIO": 1.15, "SAO": 0.95, "BHZ": 1.1, "BSB": 1.05, "VCP": 0.93}


def noise(*k) -> float:
    return int(hashlib.md5("|".join(map(str, k)).encode()).hexdigest()[:4], 16) / 65535


def ticket(o, d, dep: date, rt: bool) -> dict:
    n = noise(o, d, dep)
    price = (BASE.get(d, 5000) * OFFSET.get(o, 1.2) * (0.75 + 0.7 * n) * (0.7 + 0.6 * noise(o, d, dep.month)) 
             * (1 if rt else 0.55) * state["factor"])
    far = d in ("ORL", "MIA", "LIS", "NYC", "CDG", "MAD", "CUN")
    t = {"origin": o, "destination": d, "origin_airport": MAIN.get(o, o), "destination_airport": MAIN.get(d, d),
         "price": round(price), "airline": ["LA", "G3", "AD", "CM"][int(n * 3.99)], "flight_number": "100",
         "departure_at": f"{dep}T{'21' if far else '08'}:00:00-03:00", "transfers": int(n * 2.5),
         "duration_to": 560 if far else 70, "duration": 1200 if far else 140, "link": f"/search/{o}{dep:%d%m}{d}1?t=x&search_date=01122026"}
    if rt:
        t |= {"return_at": f"{dep + timedelta(days=10)}T18:00:00-03:00", "return_transfers": 0}
    return t


def month_days(when: str) -> list[date]:
    if len(when) == 10:
        return [date.fromisoformat(when)]
    first = date.fromisoformat(when + "-01")
    return [first + timedelta(days=i) for i in range(31) if (first + timedelta(days=i)).month == first.month]


def guard(name):
    state["calls"].append(name)
    if name in state["fail"]:
        raise HTTPException(500, "falha")


@app.get("/aviasales/v3/prices_for_dates")
def prices(origin: str, departure_at: str = "", destination: str | None = None, one_way: bool = True,
           unique: bool = False, x_access_token: str = Header()):
    guard("travelpayouts")
    if x_access_token != "tp-token":
        raise HTTPException(401)
    rt = not one_way
    if destination:
        months = [departure_at] if departure_at else ["2027-02", "2027-03", "2027-04", "2027-05"]
        rows = [ticket(origin, destination, d, rt) for m in months for d in month_days(m)] if destination in BASE else []
    else:
        rows = [min((ticket(origin, x, d, rt) for d in month_days(departure_at)), key=lambda t: t["price"])
                for x in BASE if x != origin]
    return {"success": True, "currency": "brl", "data": rows}


@app.get("/aviasales/v3/grouped_prices")
def grouped(origin: str, destination: str, departure_at: str, min_trip_duration: int | None = None):
    guard("travelpayouts")
    return {"success": True, "data": {str(d): ticket(origin, destination, d, bool(min_trip_duration))
                                      for d in month_days(departure_at)}}


@app.post("/air/offer_requests", status_code=201)
async def duffel(request: Request, duffel_version: str = Header(), authorization: str = Header()):
    guard("duffel")
    if authorization != "Bearer duffel_live_x" or duffel_version != "v2":
        raise HTTPException(401)
    data = (await request.json())["data"]
    n, slices = len(data["passengers"]), []
    for s in data["slices"]:
        slices.append({"duration": "PT9H20M", "segments": [{
            "origin": {"iata_code": s["origin"]}, "destination": {"iata_code": s["destination"]},
            "departing_at": f"{s['departure_date']}T21:00:00", "operating_carrier": {"iata_code": "AA"},
            "passengers": [{"baggages": [{"type": "checked", "quantity": 1}]}]}]})
    at = datetime.now(UTC)
    return {"data": {"offers": [{
        "id": f"off_{i}", "live_mode": state["duffel_live"], "total_amount": f"{(500 + 100 * i) * n:.2f}",
        "total_currency": "USD", "tax_amount": f"{80 * n:.2f}", "tax_currency": "USD",
        "owner": {"iata_code": "AA"}, "slices": slices, "created_at": at.isoformat(),
        "expires_at": (at + timedelta(minutes=20)).isoformat()} for i in range(3)]}}


@app.get("/partnerapi/search")
def seats(origin_airport: str, destination_airport: str, start_date: date, end_date: date, cabin: str,
          skip: int = 0, partner_authorization: str = Header()):
    guard("seats_aero")
    if partner_authorization != "sa-key":
        raise HTTPException(401)
    rows = []
    for o in origin_airport.split(","):
        for d in destination_airport.split(","):
            if o not in ("GIG", "GRU", "MIA", "MCO", "LIS") or d not in ("GIG", "GRU", "MIA", "MCO", "LIS") or o == d:
                continue
            for i, src in enumerate(["smiles", "azul", "united"]):
                for k in range(0, 60, 9):
                    day = start_date + timedelta(days=k + i)
                    if day > end_date:
                        continue
                    rows.append({
                        "ID": f"{src}-{o}-{d}-{k}", "Date": str(day), "Source": src,
                        "Route": {"OriginAirport": o, "DestinationAirport": d, "Source": src},
                        "YAvailable": True, "YMileageCost": str(30000 + int(60000 * noise(o, d, src, k))),
                        "YRemainingSeats": 4 if k % 2 else 0, "YAirlines": "AA, G3", "YDirect": k % 2 == 0,
                        "YTotalTaxes": 0 if src == "united" else 4500, "TaxesCurrency": "USD",
                        "UpdatedAt": (datetime.now(UTC) - timedelta(hours=5)).isoformat()})
    page = rows[skip:skip + 200]
    return {"data": page, "count": len(page), "hasMore": skip + 200 < len(rows), "cursor": 123}


@app.get("/partnerapi/trips/{ref}")
def trips(ref: str):
    return {"data": [{"Cabin": "economy", "MileageCost": 41000, "TotalTaxes": 4500, "TaxesCurrency": "USD",
                      "FlightNumbers": "AA904", "DepartsAt": "2027-01-10T22:00:00Z", "RemainingSeats": 4, "Stops": 0}],
            "booking_links": [{"label": "Reservar em Smiles", "link": "https://www.smiles.com.br/x", "primary": True},
                              {"label": "ruim", "link": "javascript:alert(1)"}]}


@app.get("/odata/{resource}")
def ptax(resource: str, request: Request):
    guard("ptax")
    cur = request.query_params["@moeda"].strip("'")
    rate = {"USD": 5.0, "EUR": 6.0}.get(cur)
    return {"value": [{"cotacaoVenda": rate - 1, "dataHoraCotacao": "2026-12-18 13:00:00"},
                      {"cotacaoVenda": rate, "dataHoraCotacao": "2026-12-21 13:00:00"}] if rate else []}


@app.get("/bot{token}/getUpdates")
def updates(token: str):
    if token != "tg-token":
        raise HTTPException(401)
    return {"ok": True, "result": [{"message": {"chat": {"id": c, "type": "private" if c > 0 else "group"}}} for c in state.get("chats", [])]}


@app.post("/bot{token}/sendMessage")
async def telegram(token: str, request: Request):
    if token != "tg-token":
        raise HTTPException(401)
    if "telegram" in state["fail"]:
        raise HTTPException(500)
    state["telegram"].append((await request.json())["text"])
    return {"ok": True}
