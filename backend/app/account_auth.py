import base64
import hashlib
import hmac
import logging
import os
import re
import secrets
import smtplib
import ssl
import time
from collections import OrderedDict
from email.message import EmailMessage
from functools import lru_cache
from threading import Lock
from typing import Annotated, Literal
from urllib.parse import urlencode, urlsplit

import httpx
import jwt
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .deployment import railway_origin
from .store import (FederatedAttempt, FederatedIdentity, Login, PasswordReset, Profile, User, current,
                    hash_token, passwords, session, sign_in)

router = APIRouter(prefix="/auth")
DB = Annotated[Session, Depends(session)]
Provider = Literal["google", "apple"]
logger = logging.getLogger(__name__)
RESET_SECONDS = 1800
LOGIN_SECONDS = 600
reset_attempts = OrderedDict()
reset_lock = Lock()
PROVIDERS = {
    "google": ("https://accounts.google.com/o/oauth2/v2/auth", "https://oauth2.googleapis.com/token",
               "https://www.googleapis.com/oauth2/v3/certs", "https://accounts.google.com"),
    "apple": ("https://appleid.apple.com/auth/authorize", "https://appleid.apple.com/auth/token",
              "https://appleid.apple.com/auth/keys", "https://appleid.apple.com"),
}
EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


def app_origin():
    value = (os.getenv("PUBLIC_APP_URL") or railway_origin()).rstrip("/")
    parsed = urlsplit(value)
    if parsed.scheme == "https" and parsed.hostname and not parsed.path and not parsed.query and not parsed.fragment and not parsed.username:
        return value
    if (parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost"}
            and not parsed.path and not parsed.query and not parsed.fragment and not parsed.username):
        return value
    return ""


def client_id(provider):
    return os.getenv("GOOGLE_CLIENT_ID" if provider == "google" else "APPLE_SERVICES_ID", "")


def provider_ready(provider):
    if not app_origin() or not client_id(provider):
        return False
    if provider == "google":
        return bool(os.getenv("GOOGLE_CLIENT_SECRET"))
    return app_origin().startswith("https://") and all(os.getenv(key) for key in (
        "APPLE_TEAM_ID", "APPLE_KEY_ID", "APPLE_PRIVATE_KEY",
    ))


def reset_ready():
    return bool(app_origin() and os.getenv("SMTP_HOST") and os.getenv("SMTP_FROM"))


@router.get("/options")
def auth_options():
    return {"password_reset": reset_ready(), **{provider: provider_ready(provider) for provider in PROVIDERS}}


class ResetRequest(BaseModel):
    email: str = Field(max_length=254, pattern=EMAIL)


class ResetFinish(BaseModel):
    token: str = Field(min_length=40, max_length=90)
    password: str = Field(min_length=10, max_length=128)


def send_link(email, token):
    link = app_origin() + "/#reset=" + token
    message = EmailMessage()
    message["From"] = os.environ["SMTP_FROM"]
    message["To"] = email
    message["Subject"] = "Reset your Awaz-e-Sehat password"
    message.set_content(f"Open this link within 30 minutes to reset your password:\n\n{link}\n\n"
                        "If you did not request a reset, you can ignore this email.")
    try:
        implicit = os.getenv("SMTP_SSL", "").lower() == "true"
        port = int(os.getenv("SMTP_PORT", "465" if implicit else "587"))
        client = smtplib.SMTP_SSL if implicit else smtplib.SMTP
        context = ssl.create_default_context()
        kwargs = {"context": context} if implicit else {}
        with client(os.environ["SMTP_HOST"], port, timeout=10, **kwargs) as mail:
            if not implicit:
                mail.starttls(context=context)
            if os.getenv("SMTP_USERNAME"):
                mail.login(os.environ["SMTP_USERNAME"], os.environ.get("SMTP_PASSWORD", ""))
            mail.send_message(message)
    except (OSError, ValueError, smtplib.SMTPException) as error:
        logger.warning("password_reset_delivery_failed error_type=%s", type(error).__name__)


@router.post("/password/request")
def request_reset(body: ResetRequest, tasks: BackgroundTasks, request: Request, db: DB):
    if not reset_ready():
        raise HTTPException(503, "Password reset email is unavailable on this installation.")
    now = int(time.time())
    address = request.client.host if request.client else "local"
    with reset_lock:
        recent = [stamp for stamp in reset_attempts.pop(address, []) if stamp > now-900]
        reset_attempts[address] = recent
        if len(reset_attempts) > 4096:
            reset_attempts.popitem(last=False)
        if len(recent) >= 10:
            return {"message": "If an account matches that email, a reset link will be sent."}
        recent.append(now)
    user = db.scalar(select(User).where(User.email == body.email.casefold(), User.synthetic.is_(False)))
    if user and not db.scalar(select(PasswordReset.id).where(PasswordReset.user_id == user.id,
                                      PasswordReset.expires > now + RESET_SECONDS - 60).limit(1)):
        raw = secrets.token_urlsafe(32)
        db.execute(delete(PasswordReset).where(PasswordReset.user_id == user.id))
        db.add(PasswordReset(id=hash_token(raw), user_id=user.id, expires=now+RESET_SECONDS))
        db.commit()
        tasks.add_task(send_link, user.email, raw)
    return {"message": "If an account matches that email, a reset link will be sent."}


@router.post("/password/finish")
def finish_reset(body: ResetFinish, db: DB):
    key = hash_token(body.token)
    row = db.get(PasswordReset, key)
    if not row or row.expires <= int(time.time()):
        raise HTTPException(400, "This reset link is invalid or expired. Request a new link.")
    user = db.get(User, row.user_id)
    new_password = passwords.hash(body.password)
    removed = db.execute(delete(PasswordReset).where(PasswordReset.id == key, PasswordReset.expires > int(time.time())))
    if not removed.rowcount or not user or user.synthetic:
        raise HTTPException(400, "This reset link is invalid or expired. Request a new link.")
    user.password = new_password
    db.execute(delete(PasswordReset).where(PasswordReset.user_id == user.id))
    db.execute(delete(Login).where(Login.user_id == user.id))
    db.commit()
    return {"ok": True}


def redirect_uri(provider):
    return app_origin() + "/api/v1/auth/social/" + provider + "/callback"


@router.get("/social/{provider}/start")
def social_start(provider: Provider, request: Request, db: DB, link: bool = False):
    if not provider_ready(provider):
        raise HTTPException(503, "This sign-in provider is not configured.")
    user = current(db, request) if link else None
    if link and (not user or user.synthetic or user.role != "patient"):
        raise HTTPException(403, "Sign in to your patient account before linking a provider.")
    state, browser, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(4))
    now = int(time.time())
    db.execute(delete(FederatedAttempt).where(FederatedAttempt.expires <= now))
    db.add(FederatedAttempt(id=hash_token(state), provider=provider, browser=hash_token(browser), nonce=nonce,
                           verifier=verifier, user_id=user.id if user else None,
                           linking_session=hash_token(request.cookies["sehat_session"]) if user else None,
                           expires=now+LOGIN_SECONDS))
    db.commit()
    options = {"client_id":client_id(provider), "redirect_uri":redirect_uri(provider),
               "response_type":"code", "nonce":nonce, "state":state}
    if provider == "google":
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        options.update(scope="openid email profile", code_challenge=challenge, code_challenge_method="S256")
    else:
        options.update(scope="email", response_mode="form_post")
    result = RedirectResponse(PROVIDERS[provider][0] + "?" + urlencode(options))
    result.set_cookie("sehat_social_"+provider, browser, max_age=LOGIN_SECONDS, httponly=True,
                      secure=app_origin().startswith("https://"), samesite="none" if provider=="apple" else "lax",
                      path="/api/v1/auth/social/"+provider)
    return result


def client_secret(provider):
    if provider == "google":
        return os.environ["GOOGLE_CLIENT_SECRET"]
    now = int(time.time())
    return jwt.encode({"iss":os.environ["APPLE_TEAM_ID"], "sub":client_id(provider),
                       "aud":PROVIDERS[provider][3], "iat":now, "exp":now+300},
                      os.environ["APPLE_PRIVATE_KEY"].replace("\\n", "\n"), "ES256",
                      headers={"kid":os.environ["APPLE_KEY_ID"]})


@lru_cache(maxsize=2)
def signing_keys(provider):
    return jwt.PyJWKClient(PROVIDERS[provider][2], timeout=8)


def exchange(provider, code, nonce, verifier):
    fields = {"client_id":client_id(provider), "client_secret":client_secret(provider),
              "redirect_uri":redirect_uri(provider), "grant_type":"authorization_code", "code":code}
    if provider == "google":
        fields["code_verifier"] = verifier
    response = httpx.post(PROVIDERS[provider][1], data=fields, timeout=8)
    response.raise_for_status()
    token = response.json()["id_token"]
    key = signing_keys(provider).get_signing_key_from_jwt(token).key
    issuer = [PROVIDERS[provider][3], "accounts.google.com"] if provider == "google" else PROVIDERS[provider][3]
    claims = jwt.decode(token, key, algorithms=["RS256"], audience=client_id(provider), issuer=issuer,
                        options={"require":["sub","exp","iat","nonce"]}, leeway=30)
    if not isinstance(claims["nonce"], str) or not hmac.compare_digest(claims["nonce"], nonce):
        raise ValueError("Nonce mismatch")
    if claims.get("azp", client_id(provider)) != client_id(provider):
        raise ValueError("Authorized party mismatch")
    return claims


def resolve_identity(db, provider, claims, linked_user):
    subject = claims["sub"]
    if not isinstance(subject, str) or not 0 < len(subject) <= 255:
        raise ValueError("Invalid subject")
    identity = db.get(FederatedIdentity, (provider, subject))
    if identity:
        if linked_user and linked_user != identity.user_id:
            raise ValueError("Identity already linked")
        user = db.get(User, identity.user_id)
        if not user or user.synthetic or user.role != "patient":
            raise ValueError("Invalid patient account")
        return user
    if linked_user:
        user = db.get(User, linked_user)
        if not user or user.synthetic or user.role != "patient":
            raise ValueError("Invalid patient account")
    else:
        email = claims.get("email")
        if (not isinstance(email, str) or len(email) > 254 or not re.fullmatch(EMAIL, email)
                or str(claims.get("email_verified")).lower() != "true"):
            raise ValueError("Verified email required")
        email = email.casefold()
        if email.endswith("@demo.sehatpulse.test") or db.scalar(select(User.id).where(User.email == email)):
            raise HTTPException(409, "Sign in with your password and link the provider in your profile settings.")
        name = str(claims.get("name") or email.split("@", 1)[0]).strip()[:100] or "Patient"
        user = User(name=name, email=email, password=passwords.hash(secrets.token_urlsafe(48)))
        db.add(user)
        db.flush()
        db.add(Profile(owner=user.id, name=name, details={"relationship":"Self"}))
    db.add(FederatedIdentity(provider=provider, subject=subject, user_id=user.id))
    db.commit()
    return user


@router.api_route("/social/{provider}/callback", methods=["GET", "POST"])
async def social_callback(provider: Provider, request: Request, db: DB):
    from starlette.concurrency import run_in_threadpool

    payload = await request.form() if request.method == "POST" else request.query_params
    state, code = payload.get("state"), payload.get("code")
    cookie_name = "sehat_social_"+provider
    browser = request.cookies.get(cookie_name)
    error_code = "social"
    if provider_ready(provider) and all(isinstance(item, str) and item for item in (state, code, browser)):
        key = hash_token(state)
        attempt = db.get(FederatedAttempt, key)
        if attempt and attempt.provider == provider and attempt.expires > time.time() and hmac.compare_digest(attempt.browser, hash_token(browser)):
            nonce, verifier, linked_user, linking_session = attempt.nonce, attempt.verifier, attempt.user_id, attempt.linking_session
            consumed = db.execute(delete(FederatedAttempt).where(FederatedAttempt.id == key,
                                                                 FederatedAttempt.expires > int(time.time()))).rowcount
            db.commit()
            if consumed:
                try:
                    claims = await run_in_threadpool(exchange, provider, code, nonce, verifier)
                    if linked_user:
                        login = db.get(Login, linking_session) if linking_session else None
                        if not login or login.user_id != linked_user or login.expires <= time.time():
                            raise ValueError("Linking session expired")
                    user = await run_in_threadpool(resolve_identity, db, provider, claims, linked_user)
                    redirect = "/?view=settings&auth_result=linked" if linked_user else "/"
                    result = RedirectResponse(redirect, status_code=303)
                    await run_in_threadpool(sign_in, db, user, result)
                    result.delete_cookie(cookie_name, path="/api/v1/auth/social/"+provider)
                    return result
                except HTTPException:
                    db.rollback()
                    error_code = "link"
                except (ValueError, KeyError, OSError, httpx.HTTPError, jwt.PyJWTError, IntegrityError) as error:
                    db.rollback()
                    logger.warning("social_sign_in_failed provider=%s error_type=%s", provider, type(error).__name__)
    result = RedirectResponse("/?auth_error="+error_code, status_code=303)
    result.delete_cookie(cookie_name, path="/api/v1/auth/social/"+provider)
    return result
