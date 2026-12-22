from datetime import date, timedelta
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, HttpUrl, model_validator

from ..connectors.base import Query
from ..data import geo
from ..data.programs import PROGRAMS
from ..services import store

Cabin = Literal["economy", "premium", "business", "first"]
AnyCabin = Literal["any", "economy", "premium", "business", "first"]
Trip = Literal["oneway", "round"]
Mode = Literal["cash", "award", "both"]


def _places(v: list[str]) -> list[str]:
    v = [x.strip().upper() for x in v if x.strip()]
    bad = [x for x in v if not geo.expand([x])]
    if bad:
        raise ValueError(f"Aeroporto ou cidade desconhecida: {', '.join(bad)}")
    return list(dict.fromkeys(v))


def _programs(v: list[str]) -> list[str]:
    bad = [x for x in v if x not in PROGRAMS]
    if bad:
        raise ValueError(f"Programa desconhecido: {', '.join(bad)}")
    return v


Places = Annotated[list[str], Field(max_length=20), AfterValidator(_places)]
Programs = Annotated[list[str], Field(max_length=20), AfterValidator(_programs)]


class SearchIn(BaseModel):
    origins: Places = []
    destinations: Places = []
    date_from: date | None = None
    date_to: date | None = None
    return_from: date | None = None
    return_to: date | None = None
    trip_type: Trip = "round"
    cabin: Cabin = "economy"
    passengers: int = Field(1, ge=1, le=9)
    max_stops: int | None = Field(None, ge=0, le=3)
    min_nights: int | None = Field(None, ge=0, le=90)
    max_nights: int | None = Field(None, ge=0, le=90)
    mode: Mode = "both"
    force: bool = False

    @model_validator(mode="after")
    def _check(self):
        today = store.local_today()
        self.date_from = max(self.date_from or today + timedelta(days=1), today)
        self.date_to = self.date_to or self.date_from + timedelta(days=90)
        if self.date_to < self.date_from:
            raise ValueError("A data final é anterior à inicial.")
        if (self.date_to - self.date_from).days > 366:
            raise ValueError("A janela máxima é de 12 meses.")
        if self.min_nights is not None and self.max_nights is not None and self.min_nights > self.max_nights:
            raise ValueError("O mínimo de noites é maior que o máximo.")
        if self.return_to and self.return_to < self.date_from:
            raise ValueError("A volta é anterior à ida.")
        return self

    def query(self) -> Query:
        # Sem origem: todas as principais saídas brasileiras, com Rio e São Paulo à frente.
        origins = geo.expand(self.origins) or geo.PRIORITY + geo.BR_HUBS
        rt = self.trip_type == "round"
        return Query(tuple(origins), tuple(geo.expand(self.destinations)), self.date_from, self.date_to,
                     self.return_from if rt else None, self.return_to if rt else None, self.trip_type, self.cabin,
                     self.passengers, self.max_stops, self.min_nights if rt else None, self.max_nights if rt else None)


class CalendarIn(SearchIn):
    kind: Literal["cash", "award"] = "cash"
    program: str | None = None


class Leg(BaseModel):
    origin: str
    destination: str
    date: date

    @model_validator(mode="after")
    def _check(self):
        self.origin, self.destination = _places([self.origin])[0], _places([self.destination])[0]
        if self.date < store.local_today():
            raise ValueError("Um dos trechos está no passado.")
        return self


class MultiIn(BaseModel):
    legs: list[Leg] = Field(min_length=2, max_length=6)
    cabin: Cabin = "economy"
    passengers: int = Field(1, ge=1, le=9)

    @model_validator(mode="after")
    def _order(self):
        dates = [x.date for x in self.legs]
        if dates != sorted(dates):
            raise ValueError("Os trechos precisam estar em ordem de data.")
        return self


class ConfirmIn(BaseModel):
    passengers: int = Field(1, ge=1, le=9)


class CalcIn(BaseModel):
    program: str | None = None
    miles: int = Field(gt=0, le=10_000_000)
    taxes_brl: float = Field(ge=0)
    cash_brl: float = Field(gt=0)
    opportunity_brl: float | None = Field(None, ge=0)


class WatchIn(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    name: str = Field(min_length=1, max_length=120)
    origins: Places = Field(min_length=1)
    destinations: Places = []
    mode: Mode = "cash"
    trip_type: Trip = "round"
    cabin: Cabin = "economy"
    window_days: int = Field(180, ge=7, le=365)
    interval_minutes: int = Field(720, ge=60, le=10080)
    active: bool = True


class RuleIn(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    name: str = Field(min_length=1, max_length=120)
    type: Literal["fare", "price_drop", "award", "transfer_bonus", "miles_promo"]
    scope: Literal["any", "international", "national"] = "any"
    origins: Places = []
    destinations: Places = []
    programs: Programs = []
    trip_type: Literal["any", "oneway", "round"] = "any"
    cabin: AnyCabin = "any"
    max_price_brl: float | None = Field(None, gt=0)
    max_miles: int | None = Field(None, gt=0)
    min_savings_pct: float | None = Field(None, ge=1, le=95)
    channels: list[Literal["panel", "telegram", "email"]] = ["panel"]
    frequency: Literal["immediate", "hourly", "daily"] = "immediate"
    cooldown_hours: int = Field(72, ge=1, le=720)
    active: bool = True

    @model_validator(mode="after")
    def _threshold(self):
        if self.type == "fare" and self.max_price_brl is None and self.min_savings_pct is None:
            raise ValueError("Defina um preço máximo ou uma economia mínima.")
        if self.type == "award" and self.max_miles is None and self.min_savings_pct is None:
            raise ValueError("Defina um máximo de milhas ou uma economia mínima.")
        return self


class BonusIn(BaseModel):
    from_program: str
    to_program: str
    bonus_pct: float = Field(gt=0, le=300)
    valid_until: date | None = None
    source_url: HttpUrl | None = None
    note: str | None = Field(None, max_length=500)

    @model_validator(mode="after")
    def _check(self):
        _programs([self.from_program, self.to_program])
        if self.from_program == self.to_program:
            raise ValueError("Origem e destino são o mesmo programa.")
        return self


class MilePriceIn(BaseModel):
    opportunity_brl: float | None = Field(None, ge=0, le=1000)
    acquisition_brl: float | None = Field(None, ge=0, le=1000)
    reference: str | None = Field(None, max_length=500)


class WeightsIn(BaseModel):
    price: float = Field(ge=0, le=100)
    savings: float = Field(ge=0, le=100)
    cpm: float = Field(ge=0, le=100)
    taxes: float = Field(ge=0, le=100)
    duration: float = Field(ge=0, le=100)
    stops: float = Field(ge=0, le=100)
    flexibility: float = Field(ge=0, le=100)
    positioning: float = Field(ge=0, le=100)
    reliability: float = Field(ge=0, le=100)

    @model_validator(mode="after")
    def _some(self):
        if not any(self.model_dump().values()):
            raise ValueError("Pelo menos um critério precisa ter peso.")
        return self


class AssumptionsIn(BaseModel):
    hotel_night_brl: float = Field(ge=0, le=10000)
    bag_brl: float = Field(ge=0, le=5000)
    ground_km_brl: float = Field(ge=0, le=50)
    min_connection_min: int = Field(ge=60, le=1440)
    include_bag: bool
    priority_bonus: float = Field(ge=0, le=20)
