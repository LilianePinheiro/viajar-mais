"""Contrato comum dos conectores. Para adicionar uma fonte: herde de Connector e registre em registry.py."""
import hashlib
import logging
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

import httpx

log = logging.getLogger("viajar.connectors")


class ConnectorError(Exception):
    """Falha de uma fonte, com mensagem que pode ser mostrada ao usuário (sem credenciais)."""


class BudgetExceeded(ConnectorError):
    pass


@dataclass(frozen=True)
class Query:
    origins: tuple[str, ...]
    destinations: tuple[str, ...]  # vazio = qualquer destino
    date_from: date
    date_to: date
    return_from: date | None = None
    return_to: date | None = None
    trip_type: str = "round"  # oneway | round
    cabin: str = "economy"
    passengers: int = 1
    max_stops: int | None = None
    min_nights: int | None = None
    max_nights: int | None = None


@dataclass
class RawOffer:
    source: str
    kind: str
    data_status: str
    origin: str
    destination: str
    trip_type: str
    depart_date: date
    return_date: date | None = None
    depart_at: str | None = None
    return_at: str | None = None
    cabin: str = "economy"
    airlines: list[str] = field(default_factory=list)
    program: str | None = None
    price: float | None = None
    currency: str | None = None
    miles: int | None = None
    taxes: float | None = None
    taxes_currency: str | None = None
    duration_min: int | None = None
    stops: int | None = None
    seats: int | None = None
    baggage: str | None = None
    link: str | None = None
    source_ref: str | None = None
    observed_at: datetime | None = None
    expires_at: datetime | None = None

    def fingerprint(self) -> str:
        key = "|".join(str(x) for x in (
            self.source, self.kind, self.origin, self.destination, self.trip_type, self.depart_date,
            self.return_date, self.cabin, ",".join(self.airlines), self.program, self.stops))
        return hashlib.sha256(key.encode()).hexdigest()


@dataclass
class Result:
    offers: list[RawOffer] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    skipped: bool = False  # a fonte não se aplica a esta busca e nem foi consultada


def months_between(a: date, b: date) -> list[str]:
    out, y, m = [], a.year, a.month
    while (y, m) <= (b.year, b.month):
        out.append(f"{y}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def parse_ts(v: str | None) -> datetime | None:
    if not v:
        return None
    try:
        d = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=UTC)


_ISO = re.compile(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:[\d.]+S)?)?$")


def iso_minutes(v: str | None) -> int | None:
    m = _ISO.match(v or "")
    if not m or not any(m.groups()):
        return None
    d, h, mi = (int(x or 0) for x in m.groups())
    return d * 1440 + h * 60 + mi


def nights_ok(q: Query, dep: date, ret: date | None) -> bool:
    if ret is None:
        return q.trip_type == "oneway"
    n = (ret - dep).days
    return n >= (q.min_nights or 0) and (q.max_nights is None or n <= q.max_nights)


class Connector(ABC):
    name: str
    label: str
    kind: str  # cash | award
    supports_any_destination = False
    daily_limit = 1000

    def __init__(self, meter=None, transport: httpx.BaseTransport | None = None):
        self.meter = meter  # app.services.meter.Meter
        self.client = httpx.Client(timeout=40, transport=transport, headers={"Accept": "application/json"})

    @abstractmethod
    def configured(self) -> bool: ...

    @abstractmethod
    def search(self, q: Query) -> Result: ...

    def request(self, method: str, url: str, endpoint: str, **kw) -> dict:
        """Chamada HTTP com limite diário, registro, e uma nova tentativa só para falha transitória."""
        if self.meter:
            self.meter.check(self.name, self.daily_limit)
        for attempt in (1, 2):
            started = time.monotonic()
            status, error, retry = None, None, False
            try:
                r = self.client.request(method, url, **kw)
                status = r.status_code
                if status == 200 or status == 201:
                    body = r.json()
                    self._record(endpoint, True, status, started)
                    return body
                error, retry = self._explain(status), status in (502, 503, 504)
            except httpx.TimeoutException:
                error, retry = f"{self.label} não respondeu a tempo.", method == "GET"
            except httpx.HTTPError as e:
                error, retry = f"Falha de rede ao consultar {self.label} ({type(e).__name__}).", method == "GET"
            except ValueError:
                error = f"{self.label} devolveu uma resposta que não é JSON."
            self._record(endpoint, False, status, started, error)
            if not retry or attempt == 2:
                raise ConnectorError(error)
            time.sleep(0.8)
        raise AssertionError("inalcançável")

    def _record(self, endpoint, ok, status, started, error=None):
        if self.meter:
            self.meter.record(self.name, endpoint, ok, status, int((time.monotonic() - started) * 1000), error)

    def _explain(self, status: int) -> str:
        if status in (401, 403):
            return f"{self.label} recusou a credencial (HTTP {status}). Confira a chave e o plano da conta."
        if status == 429:
            return f"{self.label} atingiu o limite de consultas (HTTP 429)."
        return f"{self.label} respondeu com erro HTTP {status}."


def clamp_window(q: Query) -> tuple[date, date]:
    today = datetime.now(UTC).date()
    return max(q.date_from, today), min(q.date_to, today + timedelta(days=365))
