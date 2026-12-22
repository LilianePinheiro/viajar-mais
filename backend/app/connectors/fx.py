"""Câmbio oficial: PTAX do Banco Central (dados abertos, sem chave). Guarda a cotação de venda."""
from datetime import timedelta

from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import FxRate, now
from .base import Connector, ConnectorError, Result

CURRENCIES = ["USD", "EUR", "GBP", "CAD", "AUD", "CHF"]


class Ptax(Connector):
    name = "ptax"
    label = "Banco Central (PTAX)"
    kind = "fx"

    def configured(self) -> bool:
        return True

    def search(self, q) -> Result:
        return Result()

    def latest(self, currency: str) -> tuple[float, str]:
        end = now().date()
        start = end - timedelta(days=10)
        # A URL é montada à mão: o serviço OData do BC espera "@" e "$" sem codificação.
        url = (f"{get_settings().ptax_base_url}/CotacaoMoedaPeriodo(moeda=@moeda,dataInicial=@dataInicial,"
               f"dataFinalCotacao=@dataFinalCotacao)?@moeda='{currency}'&@dataInicial='{start:%m-%d-%Y}'"
               f"&@dataFinalCotacao='{end:%m-%d-%Y}'&$format=json")
        body = self.request("GET", url, "CotacaoMoedaPeriodo")
        rows = [r for r in body.get("value") or [] if r.get("cotacaoVenda")]
        if not rows:
            raise ConnectorError(f"PTAX sem cotação recente para {currency}.")
        last = max(rows, key=lambda r: r["dataHoraCotacao"])
        return float(last["cotacaoVenda"]), last["dataHoraCotacao"]


def refresh_rates(db: Session, connector: Ptax) -> dict[str, float]:
    out, last_error = {}, None
    for c in CURRENCIES:
        try:
            rate, at = connector.latest(c)
        except ConnectorError as e:
            last_error = e
            continue
        db.merge(FxRate(currency=c, brl=rate, source="Banco Central PTAX (venda)", quoted_at=at, fetched_at=now()))
        out[c] = rate
    db.commit()
    if not out and last_error:
        raise last_error
    return out
