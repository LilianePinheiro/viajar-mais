"""Transforma ofertas no formato da interface, sempre com origem, horário e status do dado."""
from urllib.parse import quote

from ..data import geo
from ..data.programs import PROGRAMS, airline_name, program_name, programs_for_airline
from ..models import Offer
from .scoring import age_hours

STATUS = {"live": "Ao vivo", "cached": "Em cache"}
SOURCES = {"travelpayouts": "Travelpayouts (Aviasales)", "duffel": "Duffel", "seats_aero": "Seats.aero"}


def place(code: str) -> dict:
    a = geo.airport(code)
    return {"code": code, "city": a["city"] if a else code, "country": a["country_name"] if a else None}


def verify_link(o: Offer) -> str:
    """Link para conferir a tarifa por conta própria. É só navegação: nada é extraído dessa página."""
    q = f"Flights from {o.origin} to {o.destination} on {o.depart_date}"
    q += f" through {o.return_date}" if o.return_date else " one way"
    return "https://www.google.com/travel/flights?hl=pt-BR&curr=BRL&q=" + quote(q)


def offer(o: Offer, passengers: int = 1) -> dict:
    n = passengers
    prog = PROGRAMS.get(o.program or "")
    issuers = []
    if o.kind == "cash" and o.airlines:
        issuers = [program_name(p) for p in programs_for_airline(o.airlines[0])]
    return {
        "id": o.id, "key": o.fingerprint, "kind": o.kind, "source": o.source,
        "source_label": SOURCES.get(o.source, o.source), "status": o.data_status,
        "status_label": STATUS.get(o.data_status, o.data_status), "confirmed": o.data_status == "live",
        "origin": place(o.origin), "destination": place(o.destination), "trip_type": o.trip_type,
        "national": geo.is_national(o.origin, o.destination), "priority": o.origin in geo.PRIORITY,
        "depart_date": o.depart_date.isoformat(), "return_date": o.return_date.isoformat() if o.return_date else None,
        "depart_at": o.depart_at, "return_at": o.return_at, "cabin": o.cabin,
        "airlines": [{"code": a, "name": airline_name(a)} for a in o.airlines],
        "program": o.program, "program_name": program_name(o.program), "price": o.price, "currency": o.currency,
        "price_brl": o.price_brl, "total_brl": round(o.price_brl * n, 2) if o.price_brl is not None else None,
        "miles": o.miles, "total_miles": o.miles * n if o.miles else None,
        "taxes_brl": o.taxes_brl, "total_taxes_brl": round(o.taxes_brl * n, 2) if o.taxes_brl is not None else None,
        "duration_min": o.duration_min, "stops": o.stops, "seats": o.seats, "baggage": o.baggage,
        "link": o.link, "program_url": prog["url"] if prog else None, "verify_link": verify_link(o),
        "partner_programs": issuers[:6], "source_ref": o.source_ref, "passengers": n,
        "observed_at": o.observed_at, "fetched_at": o.fetched_at, "expires_at": o.expires_at,
        "age_hours": round(age_hours(o), 1),
    }
