"""Entrega por Telegram e e-mail, com fila, agrupamento e novas tentativas."""
import html
import logging
import smtplib
from collections import defaultdict
from datetime import datetime, timedelta
from email.message import EmailMessage
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Delivery, Notification, now

log = logging.getLogger("viajar.notify")
MAX_ATTEMPTS = 5


class DeliveryError(Exception):
    """Mensagem segura para guardar: nunca inclui URL, porque a do Telegram contém o token."""


def send_telegram(text: str, transport=None, chat_id: str | None = None, rich: bool = False) -> None:
    """`rich` interpreta HTML: quem chama precisa escapar o texto."""
    s = get_settings()
    chat_id = chat_id or s.telegram_chat_id
    if not (s.telegram_bot_token and chat_id):
        raise DeliveryError("Telegram não configurado.")
    url = f"{s.telegram_base_url}/bot{s.telegram_bot_token.get_secret_value()}/sendMessage"
    try:
        with httpx.Client(timeout=20, transport=transport) as c:
            r = c.post(url, json={"chat_id": chat_id, "text": text[:4096],
                                  "link_preview_options": {"is_disabled": True},
                                  **({"parse_mode": "HTML"} if rich else {})})
    except httpx.HTTPError as e:
        raise DeliveryError(f"Falha de rede com o Telegram ({type(e).__name__}).") from None
    if r.status_code != 200:
        hint = {401: "token inválido", 400: "chat_id inválido ou conversa não iniciada com o bot",
                403: "o bot foi bloqueado"}.get(r.status_code, "erro")
        raise DeliveryError(f"Telegram respondeu HTTP {r.status_code}: {hint}.")


def send_email(subject: str, text: str) -> None:
    s = get_settings()
    if not s.email_ready:
        raise DeliveryError("E-mail não configurado.")
    m = EmailMessage()
    m["Subject"] = " ".join(subject.split())[:180]
    m["From"], m["To"] = s.smtp_from, s.alert_email_to
    m.set_content(text)
    body = html.escape(text).replace("\n", "<br>")
    m.add_alternative(f'<div style="font:15px/1.55 Verdana,sans-serif;color:#14213a">{body}</div>', subtype="html")
    cls = smtplib.SMTP_SSL if s.smtp_security == "ssl" else smtplib.SMTP
    try:
        with cls(s.smtp_host, s.smtp_port, timeout=25) as srv:
            if s.smtp_security == "starttls":
                srv.starttls()
            if s.smtp_user and s.smtp_password:
                srv.login(s.smtp_user, s.smtp_password.get_secret_value())
            srv.send_message(m)
    except (smtplib.SMTPException, OSError) as e:
        raise DeliveryError(f"Falha no servidor de e-mail ({type(e).__name__}).") from None


def send_after(frequency: str) -> datetime:
    at = now()
    if frequency == "hourly":
        return at.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    if frequency == "daily":
        local = at.astimezone(ZoneInfo(get_settings().timezone))
        nine = local.replace(hour=9, minute=0, second=0, microsecond=0)
        return nine if nine > local else nine + timedelta(days=1)
    return at


def enqueue(db: Session, n: Notification, channels: list[str], frequency: str) -> None:
    for ch in channels:
        if ch in ("telegram", "email"):
            db.add(Delivery(notification_id=n.id, channel=ch, send_after=send_after(frequency)))


def render(n: Notification) -> str:
    return f"{n.title}\n{n.body}" + (f"\n{n.link}" if n.link else "")


def deliver_due(db: Session) -> dict[str, int]:
    """Envia o que venceu. Vários alertas do mesmo canal seguem juntos, até 8 por mensagem."""
    rows = db.execute(select(Delivery, Notification).join(Notification).where(
        Delivery.status == "pending", Delivery.send_after <= now()).order_by(Notification.created_at)
        .limit(200)).all()
    s = get_settings()
    ready = {"telegram": s.telegram_ready, "email": s.email_ready}
    groups = defaultdict(list)
    for d, n in rows:
        if ready[d.channel]:
            groups[d.channel].append((d, n))
        else:
            d.status, d.error = "failed", "Canal não configurado no servidor."
    out = {"sent": 0, "failed": 0}
    for channel, items in groups.items():
        for i in range(0, len(items), 8):
            for batch in _fit(items[i:i + 8]):
                _send(channel, batch, out)
                db.commit()
    db.commit()
    return out


def _fit(items: list) -> list[list]:
    """Divide para respeitar os 4.096 caracteres do Telegram sem cortar alerta no meio."""
    out, size = [[]], 0
    for it in items:
        n = len(render(it[1])) + 2
        if out[-1] and size + n > 4000:
            out.append([])
            size = 0
        out[-1].append(it)
        size += n
    return out


def _send(channel: str, batch: list, out: dict) -> None:
    text = "\n\n".join(render(n) for _, n in batch)
    try:
        if channel == "telegram":
            send_telegram(text)
        else:
            send_email(batch[0][1].title if len(batch) == 1 else f"{len(batch)} alertas de viagem", text)
    except DeliveryError as e:
        log.warning("entrega falhou em %s: %s", channel, e)
        for d, _ in batch:
            d.attempts += 1
            d.error = str(e)
            if d.attempts >= MAX_ATTEMPTS:
                d.status = "failed"
            else:
                d.send_after = now() + timedelta(minutes=5 * 2 ** d.attempts)
        out["failed"] += len(batch)
        return
    for d, _ in batch:
        d.status, d.sent_at, d.error = "sent", now(), None
    out["sent"] += len(batch)
