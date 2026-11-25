"""
BookingStudio ·
server/bookingstudio/api/auth.py

/api/v1/auth:

first-run setup, login (with the emailed code when two-factor is on), logout, the current
person, password changes and "Forgot your password?".

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import logging
from typing import Annotated, Any
from zoneinfo import available_timezones

from fastapi import APIRouter, Cookie, Request, Response
from pydantic import EmailStr, Field

from .. import audit, mail, people, store, twofactor
from ..config import Settings
from ..db import transaction
from ..deps import Account, Db, OwnerPrincipal, SignedIn
from ..errors import ProblemError
from ..schemas import Strict, normalise_email

log = logging.getLogger("bookingstudio")

router = APIRouter(prefix="/auth", tags=["Login"])
Password = Annotated[str, Field(min_length=1, max_length=200)]
SessionCookie = Annotated[str | None, Cookie(alias=people.SESSION_COOKIE)]
TrustCookie = Annotated[str | None, Cookie(alias=twofactor.TRUST_COOKIE)]


class Setup(Strict):
    name: Annotated[str, Field(min_length=1, max_length=200)]
    email: EmailStr
    password: Password
    organisation: Annotated[str, Field(max_length=200)] = ""
    time_zone: Annotated[str, Field(max_length=64)] = "UTC"


class Login(Strict):
    email: EmailStr
    password: Password


class CodeIn(Strict):
    challenge: Annotated[str, Field(min_length=10, max_length=200)]
    code: Annotated[str, Field(min_length=4, max_length=12)]
    remember: bool = False


class ChallengeIn(Strict):
    challenge: Annotated[str, Field(min_length=10, max_length=200)]


class PasswordChange(Strict):
    current_password: Password
    new_password: Password


class PasswordOnly(Strict):
    password: Password


class Requirement(Strict):
    required: bool


def check_zone(name: str) -> str:
    if name not in available_timezones():
        raise ProblemError(422, "bad-time-zone", "Unknown time zone", f"{name!r} isn't an IANA time zone.")
    return name


def cookie_path(request: Request) -> str:
    settings: Settings = request.app.state.settings
    return settings.base_path or "/"


def _set_cookie(response: Response, request: Request, token: str) -> None:
    settings: Settings = request.app.state.settings
    response.set_cookie(
        people.SESSION_COOKIE,
        token,
        max_age=int(people.SESSION_LIFETIME.total_seconds()),
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
        path=cookie_path(request),
    )


def _set_trust(response: Response, request: Request, token: str) -> None:
    settings: Settings = request.app.state.settings
    response.set_cookie(
        twofactor.TRUST_COOKIE,
        token,
        max_age=int(twofactor.TRUST_LIFETIME.total_seconds()),
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
        path=cookie_path(request),
    )


def me_for(conn: Db, user_id: str, csrf_token: str) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    user = people.public_user(row)
    user["two_factor_detail"] = twofactor.summary(conn, user_id)
    return {"user": user, "csrf_token": csrf_token, "organisation": store.organisation(conn)}


def start_signed_in(conn: Db, request: Request, response: Response, user_id: str) -> dict[str, Any]:
    with transaction(conn):
        token = people.start_session(conn, user_id)
    _set_cookie(response, request, token)
    session = people.load_session(conn, token)
    assert session is not None
    return me_for(conn, user_id, session.csrf_token)


@router.get("/status", summary="Is setup needed, and who is logged in?")
def status(conn: Db, request: Request, account: Account, bs_session: SessionCookie = None) -> dict[str, Any]:
    """Public. The web app calls this first to choose between the setup, login and main screens."""
    from ..studio import public_config

    session = people.load_session(conn, bs_session) if bs_session else None
    settings: Settings = request.app.state.settings
    return {
        "setup_required": people.user_count(conn) == 0 and not settings.hosted,
        "hosted": settings.hosted,
        "account": account,
        "password_reset": mail.configured(conn),
        "studio": public_config(conn),
        "organisation": {"name": store.organisation(conn)["name"]},
        "user": me_for(conn, session.user_id, session.csrf_token) if session else None,
    }


@router.post("/setup", summary="Create the owner's login (first run)")
def setup(body: Setup, request: Request, response: Response, conn: Db) -> dict[str, Any]:
    """Only works while the account has no logins at all, and never on hosted installs (their
    owners are made by StudioHub or `bookingstudio account create`)."""
    settings: Settings = request.app.state.settings
    if settings.hosted:
        raise ProblemError(403, "hosted", "Sign in through Studio Apps", None)
    email = normalise_email(body.email)
    problem = people.password_problem(body.password, email)
    if problem:
        raise ProblemError(422, "weak-password", "Choose a stronger password", problem)
    zone = check_zone(body.time_zone)
    with transaction(conn):
        if people.user_count(conn):
            raise ProblemError(409, "already-set-up", "Already set up", "This install already has an owner.")
        user_id = people.create_user(
            conn, email=email, name=body.name, password=body.password, role="owner", time_zone=zone
        )
        org = store.organisation(conn)
        org.update(name=body.organisation.strip() or body.name, time_zone=zone)
        store.put(conn, "organisation", org)
        audit.record(conn, user_id, "account.set_up", user_id)
    return start_signed_in(conn, request, response, user_id)


def _throttle_keys(request: Request, account: str, email: str) -> tuple[str, str]:
    return (f"email:{account}:{email}", f"ip:{request.client.host if request.client else '-'}")


@router.post("/login", summary="Log in")
def login(
    body: Login,
    request: Request,
    response: Response,
    conn: Db,
    account: Account,
    bs_trusted: TrustCookie = None,
) -> dict[str, Any]:
    """With two-factor login on (or required by the owner), a right password gets
    `{"two_factor": {"challenge", "sent_to"}}` and a code by email instead of a session: send
    both to /auth/login/code."""
    throttle: people.LoginThrottle = request.app.state.login_throttle
    email = normalise_email(body.email)
    keys = _throttle_keys(request, account, email)
    if throttle.blocked(*keys):
        raise ProblemError(429, "too-many-attempts", "Too many attempts", "Wait 15 minutes and try again.")
    user = people.authenticate_password(conn, email, body.password)
    if user is None:
        throttle.failed(*keys)
        with transaction(conn):
            audit.record(conn, "anonymous", "login.failed", None, email=email)
        raise ProblemError(401, "bad-login", "Wrong email or password", None)
    if twofactor.required_for(conn, user["id"]):
        with transaction(conn):
            skip = twofactor.trusted(conn, user["id"], bs_trusted)
        if not skip:
            try:
                challenge = twofactor.start(request.app.state.settings, conn, user)
            except ProblemError:
                raise ProblemError(
                    503,
                    "code-not-sent",
                    "Your login code couldn't be sent",
                    "Two-factor login is on, but the email didn't go. Try again shortly, or ask the owner"
                    " to check Settings → Email (or run bookingstudio two-factor-off).",
                ) from None
            return {"two_factor": {"challenge": challenge, "sent_to": twofactor.mask(user["email"])}}
    throttle.succeeded(keys[0])
    with transaction(conn):
        audit.record(conn, user["id"], "login.success", user["id"])
    return start_signed_in(conn, request, response, user["id"])


@router.post("/login/code", summary="Log in: the emailed code")
def login_code(body: CodeIn, request: Request, response: Response, conn: Db) -> dict[str, Any]:
    throttle: people.LoginThrottle = request.app.state.login_throttle
    ip_key = f"ip:{request.client.host if request.client else '-'}"
    if throttle.blocked(ip_key):
        raise ProblemError(429, "too-many-attempts", "Too many attempts", "Wait 15 minutes and try again.")
    with transaction(conn):
        user_id = twofactor.check(conn, body.challenge, body.code)
    if user_id is None:
        throttle.failed(ip_key)
        raise ProblemError(401, "wrong-code", "That code isn't right", "Check the latest email and try again.")
    with transaction(conn):
        trust = twofactor.trust(conn, user_id) if body.remember else None
        audit.record(conn, user_id, "login.success", user_id, two_factor=True)
    result = start_signed_in(conn, request, response, user_id)
    if trust:
        _set_trust(response, request, trust)
    return result


@router.post("/login/resend", status_code=204, summary="Log in: send another code")
def login_resend(body: ChallengeIn, request: Request, conn: Db) -> None:
    twofactor.resend(request.app.state.settings, conn, body.challenge)


@router.post("/logout", status_code=204, summary="Log out")
def logout(request: Request, response: Response, conn: Db, bs_session: SessionCookie = None) -> None:
    if bs_session:
        with transaction(conn):
            people.end_session(conn, bs_session)
    response.delete_cookie(people.SESSION_COOKIE, path=cookie_path(request))


@router.get("/me", summary="The logged-in person")
def me(conn: Db, person: SignedIn) -> dict[str, Any]:
    assert person.csrf_token is not None
    return me_for(conn, person.id, person.csrf_token)


@router.post("/password", status_code=204, summary="Change your password")
def change_password(body: PasswordChange, conn: Db, person: SignedIn, bs_session: SessionCookie = None) -> None:
    """Also logs out every other session, and forgets devices that skip the login code."""
    row = conn.execute("SELECT email, password_hash, signs_in_with FROM users WHERE id = ?", (person.id,)).fetchone()
    if row["signs_in_with"] == "studio":
        raise ProblemError(409, "studio-password", "Your password is kept by Studio Apps", "Change it there.")
    if not people.check_password(body.current_password, row["password_hash"]):
        raise ProblemError(422, "bad-password", "Current password is wrong", None)
    problem = people.password_problem(body.new_password, row["email"])
    if problem:
        raise ProblemError(422, "weak-password", "Choose a stronger password", problem)
    with transaction(conn):
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (people.hash_password(body.new_password), person.id),
        )
        people.end_other_sessions(conn, person.id, bs_session)
        twofactor.forget_devices(conn, person.id)
        audit.record(conn, person.id, "password.changed", person.id)


# ---------------------------------------------------------------------------
# Two-factor login


@router.post("/two-factor/start", summary="Turn on two-factor login: send a code")
def two_factor_start(request: Request, conn: Db, person: SignedIn) -> dict[str, Any]:
    user = conn.execute("SELECT * FROM users WHERE id = ?", (person.id,)).fetchone()
    challenge = twofactor.start(request.app.state.settings, conn, user, "enable")
    return {"challenge": challenge, "sent_to": twofactor.mask(user["email"])}


@router.post("/two-factor/confirm", summary="Turn on two-factor login: the code")
def two_factor_confirm(body: CodeIn, conn: Db, person: SignedIn) -> dict[str, Any]:
    with transaction(conn):
        user_id = twofactor.check(conn, body.challenge, body.code, "enable")
        if user_id != person.id:
            raise ProblemError(422, "wrong-code", "That code isn't right", "Check the latest email and try again.")
        conn.execute("UPDATE users SET two_factor = 1 WHERE id = ?", (person.id,))
        audit.record(conn, person.id, "two_factor.on", person.id)
    return twofactor.summary(conn, person.id)


@router.post("/two-factor/off", summary="Turn off two-factor login")
def two_factor_off(body: PasswordOnly, conn: Db, person: SignedIn) -> dict[str, Any]:
    row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (person.id,)).fetchone()
    if not people.check_password(body.password, row["password_hash"]):
        raise ProblemError(422, "bad-password", "That password is wrong", None)
    if twofactor.required_by_owner(conn):
        raise ProblemError(409, "required", "Required by the owner", "The owner requires two-factor login.")
    with transaction(conn):
        conn.execute("UPDATE users SET two_factor = 0 WHERE id = ?", (person.id,))
        twofactor.forget_devices(conn, person.id)
        audit.record(conn, person.id, "two_factor.off", person.id)
    return twofactor.summary(conn, person.id)


@router.put("/two-factor/requirement", summary="Require two-factor login for everyone")
def set_requirement(body: Requirement, conn: Db, person: OwnerPrincipal) -> dict[str, Any]:
    if body.required and not mail.configured(conn):
        raise ProblemError(409, "email-not-set-up", "Set up email first", "Codes are sent by email.")
    with transaction(conn):
        store.put(conn, twofactor.REQUIRE_KEY, body.required)
        audit.record(conn, person.actor, "two_factor.required" if body.required else "two_factor.optional")
    return {"required": body.required}


# ---------------------------------------------------------------------------
# Forgot your password?


class ResetRequest(Strict):
    email: EmailStr


class ResetFinish(Strict):
    token: Annotated[str, Field(min_length=20, max_length=200)]
    new_password: Annotated[str, Field(max_length=200)]


@router.post("/password-reset", status_code=202, summary="Email a link to set a new password")
def request_reset(body: ResetRequest, request: Request, conn: Db, account: Account) -> dict[str, Any]:
    """Public. Always answers the same way, whether or not there's a login for the address, so
    it can't be used to find out who has one."""
    settings: Settings = request.app.state.settings
    if not mail.configured(conn):
        raise ProblemError(
            409,
            "email-not-set-up",
            "Password resets need email",
            "Ask the owner to set up email in Settings, or to run bookingstudio reset-password on the server.",
        )
    email = normalise_email(str(body.email))
    row = conn.execute(
        "SELECT id, name FROM users WHERE email = ? AND active = 1 AND signs_in_with = 'password'", (email,)
    ).fetchone()
    if row is not None:
        try:
            with transaction(conn):
                token = people.start_reset(conn, row["id"])
            if token:
                link = f"{settings.public_url(account)}/reset-password?token={token}"
                mail.send(
                    conn,
                    settings,
                    email,
                    "BookingStudio: set a new password",
                    f"Hello {row['name']},\n\nSomeone (probably you) asked to reset the BookingStudio password"
                    f" for {email}.\n\nTo choose a new one, open this link within the hour:\n\n{link}\n\n"
                    "It works once. If this wasn't you, ignore this message: your password stays as it is.\n",
                )
        except ProblemError:
            log.warning("A password reset email couldn't be sent", exc_info=True)
    return {"sent": True}


@router.get("/password-reset/{token}", summary="Check a reset link before choosing a password")
def check_reset(token: str, conn: Db) -> dict[str, Any]:
    row = people.reset_user(conn, token)
    if row is None:
        raise ProblemError(410, "reset-expired", "This link has expired or been used", "Ask for a new one.")
    return {"email": row["email"]}


@router.post("/password-reset/finish", status_code=204, summary="Set a new password from a reset link")
def finish_reset(body: ResetFinish, conn: Db) -> None:
    row = people.reset_user(conn, body.token)
    if row is None:
        raise ProblemError(410, "reset-expired", "This link has expired or been used", "Ask for a new one.")
    problem = people.password_problem(body.new_password, row["email"])
    if problem:
        raise ProblemError(422, "weak-password", "Choose a stronger password", problem)
    with transaction(conn):
        people.finish_reset(conn, body.token, row["id"], body.new_password)
        twofactor.forget_devices(conn, row["id"])
        audit.record(conn, row["id"], "password.reset", row["id"])


# ---------------------------------------------------------------------------
# Sign in with Studio (StudioHub)

StudioCookie = Annotated[str | None, Cookie(alias="bs_studio")]


def _callback(request: Request, account: str) -> str:
    settings: Settings = request.app.state.settings
    return f"{settings.public_url(account)}/api/v1/auth/studio/callback"


@router.get("/studio/start", summary="Sign in with Studio: go to StudioHub", include_in_schema=False)
def studio_start(request: Request, conn: Db, account: Account) -> Response:
    from fastapi.responses import RedirectResponse

    from .. import studio

    settings: Settings = request.app.state.settings
    target, cookie = studio.start(conn, settings, _callback(request, account), request.app.state.http_transport)
    response = RedirectResponse(target, status_code=303)
    response.set_cookie(
        studio.STATE_COOKIE, cookie, max_age=studio.STATE_LIFETIME, httponly=True, secure=settings.secure_cookies,
        samesite="lax", path=cookie_path(request),
    )  # fmt: skip
    return response


@router.get("/studio/callback", summary="Sign in with Studio: back from StudioHub", include_in_schema=False)
def studio_callback(
    request: Request, conn: Db, account: Account, code: str = "", state: str = "", bs_studio: StudioCookie = None
) -> Response:
    from urllib.parse import quote

    from fastapi.responses import RedirectResponse

    from .. import studio

    settings: Settings = request.app.state.settings
    home = settings.public_url(account)
    try:
        who = studio.finish(
            conn, settings, code, state, bs_studio, _callback(request, account), request.app.state.http_transport
        )
        with transaction(conn):
            row = conn.execute("SELECT * FROM users WHERE email = ?", (who["email"],)).fetchone()
            if row is None:
                org = store.organisation(conn)
                user_id = people.create_user(
                    conn, email=who["email"], name=who["name"], password=None, role=who["role"],
                    time_zone=org["time_zone"], signs_in_with="studio",
                )  # fmt: skip
                audit.record(conn, user_id, "user.added", user_id, via="studio", role=who["role"])
            else:
                if not row["active"]:
                    raise ProblemError(403, "switched-off", "Your BookingStudio login is switched off", None)
                user_id = row["id"]
                others = conn.execute(
                    "SELECT COUNT(*) FROM users WHERE role = 'owner' AND active = 1 AND id != ?", (user_id,)
                ).fetchone()[0]
                if row["role"] != who["role"] and (who["role"] == "owner" or others > 0):
                    conn.execute("UPDATE users SET role = ? WHERE id = ?", (who["role"], user_id))
                    audit.record(conn, user_id, "user.changed", user_id, role=who["role"], via="studio")
            audit.record(conn, user_id, "login.success", user_id, via="studio")
            token = people.start_session(conn, user_id)
    except ProblemError as problem:
        return RedirectResponse(f"{home}/?studio_error={quote(problem.title)}", status_code=303)
    response = RedirectResponse(f"{home}/", status_code=303)
    _set_cookie(response, request, token)
    response.delete_cookie(studio.STATE_COOKIE, path=cookie_path(request))
    return response
