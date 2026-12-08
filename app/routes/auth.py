import io
import re
from datetime import timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from flask import Blueprint, flash, redirect, render_template, request, send_file, session, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import select, text
from werkzeug.security import check_password_hash, generate_password_hash

from app.models import ApplicationSettings, LoginThrottle, Organization, Permission, Role, User, db, now
from app.security import ROLE_PERMISSIONS, Rejected, audit, digest, field, organization, writing
from app.services.demo import seed_demo
from app.services.images import uploaded_image

bp = Blueprint("auth", __name__)
ORGANIZATION_TYPES = ("College", "University", "Student association", "Private club", "Educational demonstration", "Custom organization")
DUMMY_HASH = generate_password_hash("No use as an account credential")


def timezone(value):
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise Rejected("Enter an IANA time zone such as Asia/Kolkata or UTC.") from error
    return value


def username():
    value = field("username", 64, required=True).lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{2,63}", value):
        raise Rejected("Use 3–64 letters, digits, periods, hyphens or underscores for the username.")
    return value


def new_password():
    value = request.form.get("password", "")
    if not 12 <= len(value) <= 128 or value != request.form.get("confirm_password"):
        raise Rejected("Enter matching passwords of 12–128 characters.")
    return value


def sign_in_user(user):
    session.clear()
    login_user(user, fresh=True)
    session.permanent = True


@bp.get("/")
def index():
    if current_user.is_authenticated and current_user.can("workspace"):
        return redirect(url_for("admin.dashboard"))
    return redirect(url_for("auth.sign_in"))


@bp.get("/health")
def health():
    db.session.execute(text("SELECT 1"))
    return {"product": "NEXORA Vote", "status": "ready"}


@bp.get("/organization/logo")
def logo():
    org = organization()
    if not org.logo:
        return "", 404
    return send_file(io.BytesIO(org.logo), mimetype="image/jpeg")


@bp.route("/setup", methods=["GET", "POST"])
def setup():
    if organization():
        return redirect(url_for("auth.index"))
    if request.method == "GET":
        return render_template("setup.html", kinds=ORGANIZATION_TYPES)
    name = field("organization", 100, required=True)
    kind = field("kind", 48, required=True)
    if kind not in ORGANIZATION_TYPES:
        raise Rejected("Select a supported organization type.")
    zone = timezone(field("timezone", 64, required=True))
    rules = field("default_rules", 1000)
    login_name, password = username(), new_password()
    logo_image = uploaded_image(request.files.get("logo"))
    demo = request.form.get("demo") == "yes"
    with writing():
        if organization():
            raise Rejected("This installation has already been initialized.", 409)
        org = Organization(name="Northlight College" if demo else name, kind="College" if demo else kind,
                           timezone=zone, demo=demo, logo=logo_image)
        db.session.add(org)
        db.session.flush()
        permissions = {name: Permission(name=name) for name in sorted(set().union(*ROLE_PERMISSIONS.values()))}
        db.session.add_all(permissions.values())
        db.session.add_all(Role(name=role, permissions=[permissions[p] for p in sorted(names)])
                           for role, names in ROLE_PERMISSIONS.items())
        db.session.add(ApplicationSettings(organization_id=org.id, default_rules=rules))
        db.session.flush()
        user = User(username=login_name, organization_id=org.id, role_name="administrator")
        user.set_password(password)
        db.session.add(user)
        db.session.flush()
        if demo:
            seed_demo(org, user)
        sign_in_user(user)
        audit("Installation initialized", "organization", org.id, org_id=org.id)
    flash("Your workspace is ready.", "success")
    return redirect(url_for("admin.dashboard"))


@bp.route("/login", methods=["GET", "POST"])
def sign_in():
    if current_user.is_authenticated:
        return redirect(url_for("admin.dashboard" if current_user.can("workspace") else "terminal.index"))
    if request.method == "GET":
        return render_template("login.html")
    name = (request.form.get("username") or "")[:64].strip().lower()
    password = (request.form.get("password") or "")[:129]
    keys = [(digest(f"address:{request.remote_addr}"), 25), (digest(f"account:{name}"), 5)]
    with writing():
        counters = [db.session.get(LoginThrottle, key) for key, _ in keys]
        for counter, (_, maximum) in zip(counters, keys):
            if counter and counter.expires_at > now() and counter.failures >= maximum:
                raise Rejected("Too many sign-in attempts. Wait 15 minutes and try again.", 429)
        user = db.session.scalar(select(User).where(User.username == name))
        valid = check_password_hash(user.password_hash if user else DUMMY_HASH, password)
        success = bool(valid and user and user.active)
        if success:
            if counters[1]:
                db.session.delete(counters[1])
            sign_in_user(user)
            audit("Staff signed in" if user.can("workspace") else "Participant account signed in",
                  "account", user.id, org_id=user.organization_id)
        else:
            for counter, (key, _) in zip(counters, keys):
                if not counter:
                    db.session.add(LoginThrottle(key=key, failures=1, expires_at=now() + timedelta(minutes=15)))
                elif counter.expires_at <= now():
                    counter.failures = 1
                    counter.expires_at = now() + timedelta(minutes=15)
                else:
                    counter.failures += 1
    if not success:
        return render_template("login.html", error="The username or password was incorrect."), 401
    return redirect(url_for("admin.dashboard" if user.can("workspace") else "terminal.index"))


@bp.post("/logout")
@login_required
def sign_out():
    logout_user()
    session.clear()
    return redirect(url_for("auth.sign_in"))


@bp.route("/password", methods=["GET", "POST"])
@login_required
def password():
    if request.method == "GET":
        return render_template("password.html")
    replacement = new_password()
    with writing():
        if not current_user.check_password((request.form.get("current_password") or "")[:129]):
            raise Rejected("The current password was incorrect.", 403)
        current_user.set_password(replacement)
        current_user.auth_version += 1
        sign_in_user(current_user._get_current_object())
        audit("Password changed", "account", current_user.id)
    flash("Password updated. Your previous sessions have expired.", "success")
    return redirect(url_for("auth.index"))
