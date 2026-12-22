"""Duffel: tarifas ao vivo. Este conector SÓ pesquisa; não existe código de reserva no projeto.

Contrato conferido no SDK oficial @duffel/api 4.33 (POST /air/offer_requests, Duffel-Version v2).
"""
from datetime import date

from ..config import get_settings
from .base import Connector, Query, RawOffer, Result, iso_minutes, nights_ok, parse_ts

CABINS = {"economy": "economy", "premium": "premium_economy", "business": "business", "first": "first"}
CABINS_BACK = {v: k for k, v in CABINS.items()}


class Duffel(Connector):
    name = "duffel"
    label = "Duffel"
    kind = "cash"

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.s = get_settings()
        self.daily_limit = self.s.duffel_daily_limit

    def configured(self) -> bool:
        return bool(self.s.duffel_token)

    def search(self, q: Query) -> Result:
        res = Result()
        fixed_return = q.return_from is not None and q.return_from == q.return_to
        exact = q.date_from == q.date_to and (q.trip_type == "oneway" or fixed_return)
        if not exact or not q.destinations:
            res.notes.append("Duffel só responde com destino e datas exatas; use “Confirmar ao vivo” nas ofertas.")
            res.skipped = True
            return res
        pairs = [(o, d) for o in q.origins for d in q.destinations if o != d]
        if len(pairs) > 6:
            res.notes.append(f"Duffel: consultadas 6 de {len(pairs)} combinações de aeroportos, para conter custo.")
        for o, d in pairs[:6]:
            legs = [(o, d, q.date_from)] + ([(d, o, q.return_from)] if q.trip_type == "round" else [])
            offers, notes = self.price_legs(legs, q.cabin, q.passengers, q.max_stops)
            res.offers += [x for x in offers if nights_ok(q, x.depart_date, x.return_date)]
            res.notes += [n for n in notes if n not in res.notes]
        return res

    def price_legs(self, legs: list[tuple[str, str, date]], cabin: str, passengers: int,
                   max_stops: int | None = None) -> tuple[list[RawOffer], list[str]]:
        data = {"slices": [{"origin": o, "destination": d, "departure_date": w.isoformat()} for o, d, w in legs],
                "passengers": [{"type": "adult"}] * passengers, "cabin_class": CABINS[cabin]}
        if max_stops is not None:
            data["max_connections"] = max_stops
        body = self.request(
            "POST", self.s.duffel_base_url + "/air/offer_requests", "offer_requests",
            params={"return_offers": "true", "supplier_timeout": 20000}, json={"data": data},
            headers={"Authorization": f"Bearer {self.s.duffel_token.get_secret_value()}", "Duffel-Version": "v2"})
        raw = (body.get("data") or {}).get("offers") or []
        real = [o for o in raw if o.get("live_mode") is True]
        notes = []
        if raw and not real:
            notes.append("A chave Duffel é de TESTE: as tarifas são fictícias e foram descartadas. Use uma chave live.")
        out = [x for x in (self._parse(o, cabin, passengers, legs) for o in real) if x]
        return sorted(out, key=lambda x: x.price)[:60], notes

    def _parse(self, o: dict, cabin: str, passengers: int, legs) -> RawOffer | None:
        try:
            slices = o["slices"]
            total = float(o["total_amount"]) / passengers
            first, last = slices[0]["segments"], slices[-1]["segments"]
            carriers = [s["operating_carrier"].get("iata_code") for sl in slices for s in sl["segments"]]
            owner = o["owner"].get("iata_code")
        except (KeyError, TypeError, ValueError, IndexError):
            return None
        is_round = len(slices) == 2 and legs[0][0] == legs[1][1] and legs[0][1] == legs[1][0]
        bags = first[0].get("passengers", [{}])[0].get("baggages", []) if first else []
        checked = sum(b.get("quantity", 0) for b in bags if b.get("type") == "checked")
        airlines = list(dict.fromkeys(c for c in [owner, *carriers] if c))
        return RawOffer(
            source=self.name, kind="cash", data_status="live",
            origin=first[0]["origin"]["iata_code"], destination=first[-1]["destination"]["iata_code"],
            trip_type="round" if is_round else "oneway",
            depart_date=legs[0][2], return_date=legs[1][2] if is_round else None,
            depart_at=first[0].get("departing_at"), return_at=last[0].get("departing_at") if is_round else None,
            cabin=cabin, airlines=airlines, price=round(total, 2), currency=o["total_currency"],
            taxes=round(float(o["tax_amount"]) / passengers, 2) if o.get("tax_amount") else None,
            taxes_currency=o.get("tax_currency"), duration_min=iso_minutes(slices[0].get("duration")),
            stops=max(len(s["segments"]) - 1 for s in slices),
            baggage=f"{checked} mala(s) despachada(s)" if checked else "sem mala despachada",
            source_ref=o.get("id"), observed_at=parse_ts(o.get("created_at")), expires_at=parse_ts(o.get("expires_at")))
