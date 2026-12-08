from collections import Counter
from datetime import timedelta

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import func, or_, select

from app.models import (ApplicationSettings, AuditLog, Candidate, Claim, Election, Role, User,
                        VerificationEvent, Voter, db, now)
from app.routes.auth import ORGANIZATION_TYPES, new_password, timezone, username
from app.security import Rejected, audit, field, organization, requires, writing
from app.services.biometrics import engine
from app.services.elections import STATES, active_elections, ballot_count, eligible_count
from app.services.images import uploaded_image

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.get("/")
@requires("workspace")
def dashboard():
    org = organization()
    elections = db.session.scalars(select(Election).where(Election.organization_id == org.id).order_by(Election.id.desc())).all()
    voters = db.session.scalars(select(Voter).where(Voter.organization_id == org.id, Voter.active.is_(True))).all()
    events = db.session.execute(select(VerificationEvent.method, func.count()).join(Election).where(
        Election.organization_id == org.id, VerificationEvent.success.is_(True)
    ).group_by(VerificationEvent.method)).all()
    verified = db.session.scalar(select(func.count(func.distinct(VerificationEvent.voter_id))).join(Election).where(
        Election.organization_id == org.id, VerificationEvent.success.is_(True)
    ))
    active = [item for item in elections if item.state == "open"]
    upcoming = sorted([item for item in elections if item.state == "scheduled"], key=lambda item: item.starts_at)
    history = [item for item in elections if item.state in {"closed", "published", "archived"}]
    ordered = active + upcoming + [item for item in elections if item not in active + upcoming]
    focused = active[0] if active else upcoming[0] if upcoming else ordered[0] if ordered else None
    totals = {item.id: (ballot_count(item), eligible_count(item)) for item in elections}
    focus_votes, focus_eligible = totals.get(focused.id, (0, 0)) if focused else (0, 0)
    pending = db.session.scalar(select(func.count()).select_from(Claim).join(Election).where(
        Election.organization_id == org.id, Claim.manual_requested.is_(True),
        Claim.resolved.is_(False), Claim.expires_at > now()
    ))
    candidate_total = db.session.scalar(select(func.count()).select_from(Candidate).join(Election).where(
        Election.organization_id == org.id, Candidate.active.is_(True)
    ))
    activity = db.session.scalars(select(AuditLog).where(AuditLog.organization_id == org.id)
                                  .order_by(AuditLog.id.desc()).limit(5)).all() if current_user.can("audit") else []
    registration = Counter(voter.created_at.date() for voter in voters)
    dates = [(now() - timedelta(days=value)).date() for value in range(13, -1, -1)]
    charts = {
        "participation": {"labels": [item.title for item in ordered[:6]], "values": [totals[item.id][0] for item in ordered[:6]]},
        "registration": {"labels": [day.strftime("%b %d") for day in dates], "values": [registration[day] for day in dates]},
        "history": {"labels": [item.title for item in history[:6]],
                    "values": [round(100 * totals[item.id][0] / (totals[item.id][1] or 1), 1) for item in history[:6]]},
        "verification": {"labels": ["Face match", "Officer verification"],
                         "values": [dict(events).get(method, 0) for method in ("face", "manual")]},
    }
    return render_template("dashboard.html", elections=ordered[:5], states=STATES, active=active, focused=focused,
                           completed=len(history), scheduled=len(upcoming), registered=len(voters),
                           verified=verified, enrolled=sum(voter.enrolled for voter in voters), pending=pending,
                           candidates=candidate_total, ballots=sum(item[0] for item in totals.values()),
                           focus_votes=focus_votes, focus_eligible=focus_eligible,
                           turnout=round(100 * focus_votes / (focus_eligible or 1), 1),
                           totals=totals, activity=activity, charts=charts, model_ready=engine().ready())


@bp.get("/audit")
@requires("audit")
def audit_log():
    query = field("q", 100, source=request.args)
    statement = select(AuditLog).where(AuditLog.organization_id == current_user.organization_id)
    if query:
        statement = statement.where(or_(AuditLog.action.icontains(query, autoescape=True), AuditLog.resource.icontains(query, autoescape=True)))
    page = db.paginate(statement.order_by(AuditLog.id.desc()), per_page=25, max_per_page=25)
    return render_template("audit.html", page=page, query=query)


@bp.route("/settings", methods=["GET", "POST"])
@requires("manage")
def settings():
    org = organization()
    preferences = db.session.get(ApplicationSettings, org.id)
    if request.method == "GET":
        return render_template("settings.html", kinds=ORGANIZATION_TYPES)
    name = field("organization", 100, required=True)
    kind = field("kind", 48, required=True)
    zone = timezone(field("timezone", 64, required=True))
    theme = field("theme", 10, required=True)
    if kind not in ORGANIZATION_TYPES or theme not in {"dark", "light"}:
        raise Rejected("Choose a supported organization type and theme.")
    try:
        threshold = float(request.form.get("threshold", ""))
        retention = int(request.form.get("retention_days", ""))
        authorization = int(request.form.get("authorization_minutes", ""))
    except ValueError as error:
        raise Rejected("Enter valid verification and retention settings.") from error
    if not (0.2 <= threshold <= 0.95 and 1 <= retention <= 365 and 1 <= authorization <= 15):
        raise Rejected("Threshold must be 0.20–0.95, retention 1–365 days and authorization 1–15 minutes.")
    manual = field("manual_policy", 500, required=True)
    rules = field("default_rules", 1000)
    footer = field("report_footer", 160, required=True)
    image = uploaded_image(request.files.get("logo"))
    with writing():
        db.session.refresh(preferences)
        policy = (threshold, retention, authorization, manual)
        previous = (preferences.threshold, preferences.retention_days, preferences.authorization_minutes, preferences.manual_policy)
        if policy != previous and active_elections(org.id):
            raise Rejected("Close open elections before changing verification policy.", 409)
        if retention < preferences.retention_days:
            from app.models import BiometricTemplate, VoterConsent
            for record, consent in db.session.execute(select(BiometricTemplate, VoterConsent).join(
                VoterConsent, BiometricTemplate.consent_id == VoterConsent.id
            ).join(Voter, Voter.id == BiometricTemplate.voter_id).where(Voter.organization_id == org.id)):
                record.expires_at = min(record.expires_at, consent.granted_at + timedelta(days=retention))
        org.name, org.kind, org.timezone = name, kind, zone
        if image:
            org.logo = image
        preferences.threshold, preferences.retention_days, preferences.authorization_minutes, preferences.manual_policy = policy
        preferences.default_rules, preferences.theme, preferences.report_footer = rules, theme, footer
        audit("Workspace settings updated", "organization", org.id)
    flash("Settings saved.", "success")
    return redirect(url_for("admin.settings"))


@bp.route("/users", methods=["GET", "POST"])
@requires("manage")
def users():
    if request.method == "GET":
        people = db.session.scalars(select(User).where(User.organization_id == current_user.organization_id).order_by(User.username)).all()
        return render_template("users.html", people=people)
    login_name, password = username(), new_password()
    role = field("role", 30, required=True)
    with writing():
        if not db.session.get(Role, role):
            raise Rejected("Choose an available role.")
        if db.session.scalar(select(User.id).where(User.username == login_name)):
            raise Rejected("That username is already in use.", 409)
        user = User(username=login_name, organization_id=current_user.organization_id, role_name=role)
        user.set_password(password)
        db.session.add(user)
        db.session.flush()
        audit(f"Account created with {role} role", "account", user.id)
    flash("Account created.", "success")
    return redirect(url_for("admin.users"))


@bp.post("/users/<int:user_id>/status")
@requires("manage")
def user_status(user_id):
    with writing():
        user = db.get_or_404(User, user_id)
        if user.id == current_user.id or user.organization_id != current_user.organization_id:
            raise Rejected("You cannot change the status of this account.", 403)
        user.active = not user.active
        user.auth_version += 1
        audit("Account enabled" if user.active else "Account disabled", "account", user.id)
    flash("Account status updated.", "success")
    return redirect(url_for("admin.users"))
