"""Leitor de feeds RSS que o próprio usuário autoriza em PROMO_FEED_URLS.

RSS é o canal que os sites publicam para leitura por máquinas; não há raspagem de página.
Guardamos só título e link. A classificação é por palavras-chave, portanto é um INDÍCIO a conferir.
"""
import re
from calendar import timegm
from datetime import UTC, datetime

import feedparser
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..data.geo import fold
from ..models import Promo

KEYWORDS = {
    "smiles": ["smiles"], "latam": ["latam pass"], "azul": ["azul fidelidade", "tudoazul", "azul pelo mundo"],
    "livelo": ["livelo"], "tap": ["tap miles", "miles&go", "miles & go"], "flyingblue": ["flying blue"],
    "iberia": ["iberia"], "british": ["british airways"], "united": ["mileageplus", "united"],
    "aeroplan": ["aeroplan"], "american": ["aadvantage"], "emirates": ["skywards", "emirates"],
    "qatar": ["privilege club", "qatar"],
}


def classify(title: str) -> tuple[str, list[str], float | None]:
    t = fold(title)
    programs = [p for p, ks in KEYWORDS.items() if any(k in t for k in ks)]
    pct = [float(x) for x in re.findall(r"(\d{1,3})\s?%", t)]
    if "bonus" in t and any(w in t for w in ("transfer", "envi", "pontos do cartao", "livelo", "esfera")):
        return "transfer_bonus", programs, max(pct) if pct else None
    if any(w in t for w in ("milha", "pontos", "milheiro", "clube")):
        return "miles_promo", programs, None
    if any(w in t for w in ("passagen", "passagem", "voos", "voo ")):
        return "fare", programs, None
    return "other", programs, None


def feed_urls() -> list[str]:
    return [u.strip() for u in get_settings().promo_feed_urls.split(",") if u.strip().startswith("https://")]


def refresh_promos(db: Session, meter=None, transport=None) -> tuple[int, list[str]]:
    added, errors = 0, []
    with httpx.Client(timeout=20, follow_redirects=True, transport=transport) as c:
        for url in feed_urls():
            host = httpx.URL(url).host
            try:
                r = c.get(url)
                r.raise_for_status()
                parsed = feedparser.parse(r.content)
                if parsed.bozo and not parsed.entries:
                    raise ValueError("o endereço não devolveu um RSS válido")
            except (httpx.HTTPError, ValueError) as e:
                status = getattr(getattr(e, "response", None), "status_code", None)
                errors.append(f"{host}: {f'HTTP {status}' if status else type(e).__name__}")
                if meter:
                    meter.record("rss", host, False, status, 0, errors[-1])
                continue
            for e in parsed.entries[:60]:
                link, title = e.get("link", ""), re.sub(r"<[^>]+>", "", e.get("title", "")).strip()
                if not link.startswith("https://") or len(link) > 600 or not title:
                    continue
                if db.scalar(select(Promo.id).where(Promo.url == link)):
                    continue
                cat, programs, pct = classify(title)
                ts = e.get("published_parsed")
                db.add(Promo(url=link, title=title[:400], feed=host, category=cat, programs=programs, bonus_pct=pct,
                             published_at=datetime.fromtimestamp(timegm(ts), UTC) if ts else None))
                db.flush()
                added += 1
            if meter:
                meter.record("rss", host, True, 200, 0)
    db.commit()
    return added, errors
