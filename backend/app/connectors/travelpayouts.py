"""Travelpayouts / Aviasales Data API: tarifas que usuários reais encontraram nos últimos dias.

É CACHE, não busca ao vivo. Excelente para descobrir; exige confirmação antes de comprar.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from urllib.parse import parse_qs, urljoin, urlsplit

from ..config import get_settings
from ..data import geo
from .base import Connector, ConnectorError, Query, RawOffer, Result, clamp_window, months_between, nights_ok


class Travelpayouts(Connector):
    name = "travelpayouts"
    label = "Travelpayouts (Aviasales)"
    kind = "cash"
    supports_any_destination = True

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.s = get_settings()
        self.daily_limit = self.s.travelpayouts_daily_limit

    def configured(self) -> bool:
        return bool(self.s.travelpayouts_token)

    def _get(self, path: str, params: dict) -> list[dict]:
        clean = {k: (str(v).lower() if isinstance(v, bool) else v) for k, v in params.items() if v is not None}
        body = self.request("GET", self.s.travelpayouts_base_url + path, path.rsplit("/", 1)[-1], params=clean,
                            headers={"X-Access-Token": self.s.travelpayouts_token.get_secret_value()})
        if not isinstance(body, dict) or body.get("success") is False:
            raise ConnectorError("Travelpayouts recusou a consulta.")
        data = body.get("data") or []
        return list(data.values()) if isinstance(data, dict) else data

    def _fetch(self, path: str, params: dict) -> list[dict]:
        """Tenta o mercado configurado (br); se vier vazio, usa o padrão da API."""
        rows = self._get(path, params | {"market": self.s.travelpayouts_market or None})
        if not rows and self.s.travelpayouts_market:
            rows = self._get(path, params)
        return rows

    def search(self, q: Query) -> Result:
        res = Result()
        if q.cabin != "economy":
            res.notes.append("Travelpayouts só cobre classe econômica; fonte ignorada nesta busca.")
            res.skipped = True
            return res
        start, end = clamp_window(q)
        origins = list(dict.fromkeys(geo.metro(o) for o in q.origins))
        dests: list[str | None] = list(dict.fromkeys(geo.metro(d) for d in q.destinations)) or [None]
        same_day = start == end
        months = [start.isoformat()] if same_day else months_between(start, end)
        if len(dests) > 4:
            dests = [None]  # muitos destinos: uma consulta aberta por mês, filtrada depois, gasta bem menos
        jobs = [(o, d, m) for o in origins for d in dests for m in months if d != o]
        return self._run(res, lambda j: self._one(q, *j, start, end), jobs)

    def _run(self, res: Result, fn, jobs: list) -> Result:
        """Executa em paralelo. Falha parcial vira aviso; falha total vira erro."""
        failures: list[ConnectorError] = []

        def safe(job):
            try:
                return fn(job)
            except ConnectorError as e:
                failures.append(e)
                return []

        with ThreadPoolExecutor(max_workers=6) as pool:
            for part in pool.map(safe, jobs):
                res.offers += part
        if failures and len(failures) == len(jobs):
            raise failures[0]
        if failures:
            res.notes.append(f"Travelpayouts: {len(failures)} de {len(jobs)} consultas falharam ({failures[0]})")
        res.offers = _dedupe(res.offers)
        return res

    def _one(self, q: Query, o: str, d: str | None, when: str | None, start: date, end: date) -> list[RawOffer]:
        rt = q.trip_type == "round"
        ret = None
        if rt and q.return_from and q.return_from == q.return_to:
            ret = q.return_from.isoformat()
        rows = self._fetch("/aviasales/v3/prices_for_dates", {
            "origin": o, "destination": d, "departure_at": when, "return_at": ret, "one_way": not rt,
            "direct": q.max_stops == 0, "currency": "brl", "sorting": "price", "unique": d is None,
            "limit": 1000, "page": 1})
        return self._parse(rows, q, start, end)

    def all_dates(self, q: Query) -> Result:
        """Todas as datas conhecidas de cada rota, com uma chamada por rota: sem o mês, a API devolve todos."""
        res = Result()
        start, end = clamp_window(q)
        jobs = [(o, d) for o in dict.fromkeys(geo.metro(x) for x in q.origins)
                for d in dict.fromkeys(geo.metro(x) for x in q.destinations) if o != d]
        return self._run(res, lambda j: self._one(q, *j, None, start, end), jobs)

    def calendar(self, q: Query) -> Result:
        """Menor preço por dia de partida, um mês por chamada."""
        res = Result()
        if q.cabin != "economy":
            res.notes.append("Travelpayouts só cobre classe econômica; fonte ignorada nesta busca.")
            res.skipped = True
            return res
        start, end = clamp_window(q)
        jobs = [(o, d, m) for o in dict.fromkeys(geo.metro(x) for x in q.origins)
                for d in dict.fromkeys(geo.metro(x) for x in q.destinations) if o != d
                for m in months_between(start, end)]

        def one(job):
            o, d, m = job
            p = {"origin": o, "destination": d, "group_by": "departure_at", "departure_at": m,
                 "currency": "brl", "direct": q.max_stops == 0}
            if q.trip_type == "round":
                p |= {"min_trip_duration": q.min_nights or 1, "max_trip_duration": q.max_nights or 30}
            return self._parse(self._fetch("/aviasales/v3/grouped_prices", p), q, start, end)

        return self._run(res, one, jobs)

    def _parse(self, rows: list[dict], q: Query, start: date, end: date) -> list[RawOffer]:
        out = []
        for r in rows:
            try:
                dep_at, ret_at = r["departure_at"], r.get("return_at") or None
                dep = date.fromisoformat(dep_at[:10])
                ret = date.fromisoformat(ret_at[:10]) if ret_at else None
                price = float(r["price"])
                o = r.get("origin_airport") or r["origin"]
                d = r.get("destination_airport") or r["destination"]
            except (KeyError, TypeError, ValueError):
                continue
            if price <= 0 or not start <= dep <= end or (q.trip_type == "oneway") != (ret is None):
                continue
            if not nights_ok(q, dep, ret) or o not in q.origins or (q.destinations and d not in q.destinations):
                continue
            if ret and ((q.return_from and ret < q.return_from) or (q.return_to and ret > q.return_to)):
                continue
            stops = [x for x in (r.get("transfers"), r.get("return_transfers") if ret else None) if x is not None]
            worst = max(stops) if stops else None
            if q.max_stops is not None and worst is not None and worst > q.max_stops:
                continue
            out.append(RawOffer(
                source=self.name, kind="cash", data_status="cached", origin=o, destination=d,
                trip_type=q.trip_type, depart_date=dep, return_date=ret, depart_at=dep_at, return_at=ret_at,
                airlines=[r["airline"]] if r.get("airline") else [], price=price, currency="BRL",
                duration_min=r.get("duration_to") or (r.get("duration") if not ret else None), stops=worst,
                link=urljoin("https://www.aviasales.com", r["link"]) if r.get("link") else None,
                observed_at=_seen_at(r.get("link"))))
        return out


def _seen_at(link: str | None) -> datetime | None:
    """O link traz search_date=DDMMAAAA: o dia em que alguém encontrou esse preço."""
    try:
        d = parse_qs(urlsplit(link or "").query)["search_date"][0]
        # Só vem o dia. Meio-dia UTC mantém a data certa no Brasil; nunca no futuro.
        return min(datetime.strptime(d, "%d%m%Y").replace(hour=12, tzinfo=UTC), datetime.now(UTC))
    except (KeyError, ValueError):
        return None


def _dedupe(offers: list[RawOffer]) -> list[RawOffer]:
    best: dict[str, RawOffer] = {}
    for o in offers:
        k = o.fingerprint()
        if k not in best or (o.price or 0) < (best[k].price or 0):
            best[k] = o
    return list(best.values())
