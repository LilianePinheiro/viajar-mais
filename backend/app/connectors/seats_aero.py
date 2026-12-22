"""Seats.aero Partner API: disponibilidade de emissões com milhas (em cache na própria fonte).

A chave Pro é para uso pessoal, não comercial, com 1.000 chamadas por dia.
Contrato conferido no SDK publicado (seats-aero-sdk) e em clientes de código aberto. As taxas são lidas
em centavos; ausência ou zero vira "taxa não informada", para nunca fingir uma emissão sem custo.
"""
from datetime import UTC, date, datetime, timedelta

from ..config import get_settings
from ..data.programs import BY_SEATS_SOURCE
from .base import Connector, ConnectorError, Query, RawOffer, Result, clamp_window, parse_ts

CABIN_PREFIX = {"economy": "Y", "premium": "W", "business": "J", "first": "F"}
MAX_PAGES = 3


class SeatsAero(Connector):
    name = "seats_aero"
    label = "Seats.aero"
    kind = "award"

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.s = get_settings()
        self.daily_limit = self.s.seats_aero_daily_limit

    def configured(self) -> bool:
        return bool(self.s.seats_aero_api_key)

    @property
    def _headers(self) -> dict:
        return {"Partner-Authorization": self.s.seats_aero_api_key.get_secret_value()}

    def search(self, q: Query) -> Result:
        """Devolve trechos só de ida. Em ida e volta traz os dois sentidos; o pareamento é feito em services.miles."""
        res = Result()
        if not q.destinations:
            res.notes.append("Seats.aero exige destino; a exploração usa uma lista de destinos populares.")
            return res
        start, end = clamp_window(q)
        res.offers += self._direction(q, q.origins, q.destinations, start, end, res.notes)
        if q.trip_type == "round":
            r1 = q.return_from or start + timedelta(days=q.min_nights or 1)
            r2 = q.return_to or end + timedelta(days=q.max_nights or 30)
            res.offers += self._direction(q, q.destinations, q.origins, r1, r2, res.notes)
        return res

    def _direction(self, q, origins, dests, start: date, end: date, notes: list[str]) -> list[RawOffer]:
        params = {"origin_airport": ",".join(origins), "destination_airport": ",".join(dests),
                  "start_date": start.isoformat(), "end_date": end.isoformat(), "cabin": q.cabin,
                  "take": 1000, "order_by": "lowest_mileage"}
        out: list[RawOffer] = []
        seen: set[str] = set()
        for page in range(MAX_PAGES):
            body = self.request("GET", self.s.seats_aero_base_url + "/search", "search",
                                params=params, headers=self._headers)
            rows = body.get("data")
            if not isinstance(rows, list):
                raise ConnectorError("Seats.aero devolveu um formato inesperado.")
            fresh = [r for r in rows if r.get("ID") not in seen]
            seen |= {r.get("ID") for r in rows}
            out += [o for o in (self._parse(r, q) for r in fresh) if o]
            if not body.get("hasMore") or not fresh:
                break
            if page == MAX_PAGES - 1:
                notes.append("Seats.aero tinha mais resultados que o limite por busca; foram lidas as emissões "
                             "com menos milhas. Reduza a janela de datas para ver todas.")
            params = params | {"skip": len(seen), "cursor": body.get("cursor")}
        return out

    def _parse(self, r: dict, q: Query) -> RawOffer | None:
        p = CABIN_PREFIX[q.cabin]
        route = r.get("Route") or {}
        try:
            miles = int(float(r.get(f"{p}MileageCost") or 0))
            dep = date.fromisoformat(r["Date"][:10])
            origin, dest = route["OriginAirport"], route["DestinationAirport"]
        except (KeyError, TypeError, ValueError):
            return None
        if not r.get(f"{p}Available") or miles <= 0 or dep < datetime.now(UTC).date():
            return None
        direct = bool(r.get(f"{p}Direct"))
        if q.max_stops == 0 and not direct:
            return None
        seats = r.get(f"{p}RemainingSeats") or None
        if seats is not None and seats < q.passengers:
            return None
        raw_tax = r.get(f"{p}TotalTaxes") or r.get(f"{p}Taxes")
        try:
            taxes = round(float(raw_tax) / 100, 2) if raw_tax else None
        except (TypeError, ValueError):
            taxes = None
        currency = r.get("TaxesCurrency") or r.get(f"{p}TaxesCurrency") or None
        if not currency:
            taxes = None
        source = r.get("Source") or route.get("Source")
        airlines = [a.strip() for a in (r.get(f"{p}Airlines") or "").split(",") if a.strip()]
        return RawOffer(
            source=self.name, kind="award", data_status="cached", origin=origin, destination=dest,
            trip_type="oneway", depart_date=dep, cabin=q.cabin, airlines=airlines,
            program=BY_SEATS_SOURCE.get(source, source), miles=miles, taxes=taxes, taxes_currency=currency,
            stops=0 if direct else None, seats=seats, link="https://seats.aero/search", source_ref=r.get("ID"),
            observed_at=parse_ts(r.get("UpdatedAt")))

    def trips(self, availability_id: str, cabin: str) -> dict:
        """Detalhe por voo: horários, taxas e links de emissão no programa."""
        body = self.request("GET", f"{self.s.seats_aero_base_url}/trips/{availability_id}", "trips",
                            headers=self._headers)
        out = []
        for t in body.get("data") or []:
            if t.get("Cabin") and t["Cabin"] != cabin:
                continue
            tax = t.get("TotalTaxes")
            out.append({
                "flights": t.get("FlightNumbers"), "departs_at": t.get("DepartsAt"), "arrives_at": t.get("ArrivesAt"),
                "miles": t.get("MileageCost"), "taxes": round(tax / 100, 2) if tax else None,
                "taxes_currency": t.get("TaxesCurrency"), "seats": t.get("RemainingSeats") or None,
                "stops": t.get("Stops"), "duration_min": t.get("TotalDuration"), "carriers": t.get("Carriers")})
        out.sort(key=lambda t: t["miles"] or 10**9)
        links = [{"label": b.get("label"), "url": b.get("link"), "primary": bool(b.get("primary"))}
                 for b in body.get("booking_links") or [] if str(b.get("link", "")).startswith("https://")]
        return {"trips": out[:10], "links": links}
