"""Acesso ao painel: uma senha, um cookie assinado."""
import hmac

from fastapi import HTTPException, Request
from itsdangerous import BadSignature, URLSafeTimedSerializer

from .config import get_settings

COOKIE = "viajar_session"
MAX_AGE = 60 * 60 * 24 * 30


def _signer() -> URLSafeTimedSerializer:
    s = get_settings()
    # A senha entra na chave: trocá-la derruba as sessões antigas.
    key = s.session_secret.get_secret_value() + s.app_password.get_secret_value()
    return URLSafeTimedSerializer(key, salt="viajar")


def enabled() -> bool:
    return get_settings().app_password is not None


def check_startup() -> None:
    s = get_settings()
    if s.app_password is None:
        if not s.is_dev:
            raise RuntimeError("Defina APP_PASSWORD e SESSION_SECRET. Sem senha, só com ENVIRONMENT=development.")
        return
    if len(s.app_password.get_secret_value()) < 10:
        raise RuntimeError("APP_PASSWORD precisa ter pelo menos 10 caracteres.")
    if s.session_secret is None or len(s.session_secret.get_secret_value()) < 32:
        raise RuntimeError("SESSION_SECRET precisa ter pelo menos 32 caracteres (openssl rand -hex 32).")


def password_ok(given: str) -> bool:
    return hmac.compare_digest(given.encode(), get_settings().app_password.get_secret_value().encode())


def make_token() -> str:
    return _signer().dumps("ok")


def is_logged(request: Request) -> bool:
    if not enabled():
        return True
    try:
        return _signer().loads(request.cookies.get(COOKIE, ""), max_age=MAX_AGE) == "ok"
    except BadSignature:
        return False


def require(request: Request) -> None:
    if not is_logged(request):
        raise HTTPException(401, "Entre com a senha para continuar.")
    # Escritas só em JSON: um formulário de outro site não consegue enviar isso.
    if request.method not in ("GET", "HEAD") and "application/json" not in request.headers.get("content-type", ""):
        raise HTTPException(415, "Envie application/json.")
