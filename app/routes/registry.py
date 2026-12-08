import csv
import io

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import or_, select

from app.models import ApplicationSettings, Election, ElectionEligibility, Voter, VoterConsent, db
from app.security import Rejected, audit, field, requires, writing
from app.services.biometrics import active_consent, decode_frame, engine, enroll, representative, withdraw

bp = Blueprint("registry", __name__, url_prefix="/admin/voters")


def voter_for_staff(voter_id):
    voter = db.get_or_404(Voter, voter_id)
    if voter.organization_id != current_user.organization_id:
        abort(404)
    return voter


def voter_fields(source=None):
    return {
        "identifier": field("identifier", 48, required=True, source=source).upper(),
        "name": field("name", 100, required=True, source=source),
        "membership": field("membership", 80, required=True, source=source),
        "department": field("department", 100, source=source),
    }


def check_duplicate(identifier, exclude=None):
    existing = db.session.scalar(select(Voter.id).where(
        Voter.identifier == identifier, Voter.organization_id == current_user.organization_id, Voter.id != exclude
    ))
    if existing:
        raise Rejected(f"Voter identifier {identifier} is already registered.", 409)


@bp.get("/")
@requires("workspace")
def index():
    if not (current_user.can("manage") or current_user.can("verify")):
        abort(403)
    q = field("q", 100, source=request.args)
    status = request.args.get("status", "all")
    statement = select(Voter).where(Voter.organization_id == current_user.organization_id)
    if q:
        statement = statement.where(or_(Voter.name.icontains(q, autoescape=True), Voter.identifier.icontains(q, autoescape=True)))
    if status in {"active", "archived"}:
        statement = statement.where(Voter.active.is_(status == "active"))
    page = db.paginate(statement.order_by(Voter.id.desc()), per_page=20, max_per_page=20)
    return render_template("voters.html", page=page, query=q, status=status)


@bp.route("/new", methods=["GET", "POST"])
@requires("manage")
def new():
    if request.method == "GET":
        return render_template("voter_form.html", voter=None)
    values = voter_fields()
    with writing():
        check_duplicate(values["identifier"])
        voter = Voter(organization_id=current_user.organization_id, **values)
        db.session.add(voter)
        db.session.flush()
        audit("Participant registered", "voter", voter.id)
    flash("Participant registered.", "success")
    return redirect(url_for("registry.detail", voter_id=voter.id))


@bp.post("/import")
@requires("manage")
def import_csv():
    upload = request.files.get("csv")
    try:
        data = upload.read(300_001) if upload else b""
        if not data or len(data) > 300_000:
            raise Rejected("Choose a UTF-8 CSV file up to 300 KB.")
        reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""))
        if not {"identifier", "name", "membership"}.issubset(reader.fieldnames or ()):
            raise Rejected("CSV headers must include identifier, name and membership.")
        rows = [voter_fields(row) for row in reader]
    except (UnicodeError, csv.Error) as error:
        raise Rejected("The CSV is unreadable.") from error
    if not 1 <= len(rows) <= 1000 or len({row["identifier"] for row in rows}) != len(rows):
        raise Rejected("Provide 1–1000 rows with unique voter identifiers.")
    with writing():
        for row in rows:
            check_duplicate(row["identifier"])
            db.session.add(Voter(organization_id=current_user.organization_id, **row))
        audit(f"Imported {len(rows)} participant records", "voter")
    flash(f"Imported {len(rows)} participant records.", "success")
    return redirect(url_for("registry.index"))


@bp.route("/<int:voter_id>", methods=["GET", "POST"])
@requires("workspace")
def detail(voter_id):
    if not (current_user.can("manage") or current_user.can("verify")):
        abort(403)
    if request.method == "GET":
        voter = voter_for_staff(voter_id)
        return render_template("voter_form.html", voter=voter, consent=active_consent(voter.id))
    if not current_user.can("manage"):
        abort(403)
    values = voter_fields()
    with writing():
        voter = voter_for_staff(voter_id)
        check_duplicate(values["identifier"], voter.id)
        for key, value in values.items():
            setattr(voter, key, value)
        audit("Participant details updated", "voter", voter.id)
    flash("Participant details saved.", "success")
    return redirect(url_for("registry.detail", voter_id=voter_id))


@bp.post("/<int:voter_id>/archive")
@requires("manage")
def archive(voter_id):
    with writing():
        voter = voter_for_staff(voter_id)
        guard = db.session.scalar(select(Election.id).join(ElectionEligibility).where(
            ElectionEligibility.voter_id == voter_id, Election.status.in_(("scheduled", "open"))
        ).limit(1))
        if guard:
            raise Rejected("Finalize open or scheduled elections for this participant before archiving.", 409)
        voter.active = False
        withdraw(voter)
        audit("Participant archived", "voter", voter.id)
    flash("Participant archived.", "success")
    return redirect(url_for("registry.index"))


@bp.route("/<int:voter_id>/enroll", methods=["GET", "POST"])
@requires("verify")
def enrollment(voter_id):
    voter = voter_for_staff(voter_id)
    if not voter.active:
        raise Rejected("This registration is archived.", 409)
    if request.method == "GET":
        return render_template("camera.html", voter=voter, enrolling=True, ready=engine().ready(), consent=active_consent(voter_id))
    if request.form.get("consent") != "yes":
        raise Rejected("The participant must explicitly agree to biometric enrollment.", 403)
    with writing():
        db.session.refresh(voter)
        if not voter.active:
            raise Rejected("This registration is archived.", 409)
        if not active_consent(voter_id):
            db.session.add(VoterConsent(voter_id=voter_id))
            audit("Biometric consent recorded", "voter", voter_id)
    return redirect(url_for("registry.enrollment", voter_id=voter_id))


@bp.post("/<int:voter_id>/camera")
@requires("verify")
def camera(voter_id):
    voter = voter_for_staff(voter_id)
    consent = active_consent(voter_id)
    if not voter.active or not consent:
        raise Rejected("Explicit consent is required before processing camera frames.", 403)
    consent_id = consent.id
    values = request.get_json() or {}
    if isinstance(values, dict) and "sample" in values:
        engine().embedding(decode_frame(values["sample"]))
        return {"message": "Face detected and sample quality accepted."}
    feature = representative(values.get("frames") if isinstance(values, dict) else None)
    with writing():
        db.session.refresh(voter)
        consent = active_consent(voter_id)
        if not consent or consent.id != consent_id:
            raise Rejected("Consent changed. Reopen the enrollment screen.", 409)
        enroll(voter, consent, feature, db.session.get(ApplicationSettings, voter.organization_id))
    return {"message": "Biometric enrollment complete.", "next": url_for("registry.detail", voter_id=voter_id)}


@bp.post("/<int:voter_id>/withdraw")
@requires("verify")
def remove_template(voter_id):
    with writing():
        withdraw(voter_for_staff(voter_id))
    flash("Biometric consent withdrawn and template removed.", "success")
    return redirect(url_for("registry.detail", voter_id=voter_id))
