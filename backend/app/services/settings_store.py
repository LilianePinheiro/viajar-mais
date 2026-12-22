"""Preferências editáveis no painel: pesos do ranking e premissas de custo."""
from sqlalchemy.orm import Session

from ..models import AppSetting

DEFAULT_WEIGHTS = {"price": 20, "savings": 25, "cpm": 10, "taxes": 5, "duration": 10, "stops": 10,
                   "flexibility": 5, "positioning": 5, "reliability": 10}
DEFAULT_ASSUMPTIONS = {
    "hotel_night_brl": 250.0,       # pernoite no aeroporto de conexão, por quarto
    "bag_brl": 150.0,               # mala despachada em bilhete separado, por pessoa e sentido
    "ground_km_brl": 0.9,           # deslocamento por terra, por pessoa e km
    "min_connection_min": 240,      # conexão mínima aceita entre bilhetes separados
    "include_bag": True,
    "priority_bonus": 4.0,          # pontos extras no ranking para saídas do Rio e de São Paulo
}


def _get(db: Session, key: str, default: dict) -> dict:
    row = db.get(AppSetting, key)
    return default | {k: v for k, v in (row.value if row else {}).items() if k in default}


def weights(db: Session) -> dict:
    return _get(db, "weights", DEFAULT_WEIGHTS)


def assumptions(db: Session) -> dict:
    return _get(db, "assumptions", DEFAULT_ASSUMPTIONS)


def save(db: Session, key: str, value: dict) -> None:
    db.merge(AppSetting(key=key, value=value))
    db.commit()
