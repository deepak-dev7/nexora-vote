from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from flask_login import current_user
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import ApplicationSettings, Claim, Election, VerificationEvent, Voter, VotingAuthorization, db, now
from app.security import Rejected, audit, field, organization, requires, writing
from app.services.biometrics import active_consent, decode_frame, engine, similarity, unprotect
from app.services.elections import active_elections, candidate_options
from app.services.voting import authorization, begin_claim, check_eligibility, claimed, confirmation, record_check, selections, submit

bp = Blueprint("terminal", __name__)


@bp.route("/terminal", methods=["GET", "POST"])
def index():
    org = organization()
    if request.method == "GET":
        return render_template("terminal.html", elections=active_elections(org.id))
    with writing():
        election = db.session.get(Election, request.form.get("election_id", type=int))
        if not election or election.organization_id != org.id:
            raise Rejected("Choose an available election.", 404)
        identifier = field("identifier", 48, required=True).upper()
        voter = db.session.scalar(select(Voter).where(Voter.organization_id == org.id, Voter.identifier == identifier))
        begin_claim(election, voter)
    return redirect(url_for("terminal.identity"))


@bp.get("/terminal/verify")
def identity():
    claim = claimed()
    check_eligibility(claim.election, claim.voter)
    if claim.resolved and db.session.scalar(select(VotingAuthorization.id).where(
        VotingAuthorization.claim_id == claim.id, VotingAuthorization.expires_at > now(), VotingAuthorization.consumed.is_(False)
    )):
        return redirect(url_for("terminal.ballot"))
    return render_template("camera.html", claim=claim, enrolling=False, ready=engine().ready())


@bp.post("/terminal/camera")
def camera():
    payload = request.get_json()
    if not isinstance(payload, dict):
        raise Rejected("Capture one JPEG frame.")
    with writing():
        claim = claimed()
        check_eligibility(claim.election, claim.voter)
        if claim.resolved or claim.face_attempts >= 5:
            raise Rejected("Face verification is unavailable for this request. Ask an election officer.", 409)
        voter = claim.voter
        consent = active_consent(voter.id)
        record = voter.template
        if not consent or not voter.enrolled or record.consent_id != consent.id:
            raise Rejected("No active face template. Select officer verification.", 422)
        claim.face_attempts += 1
        claim_id, consent_id, sealed = claim.id, consent.id, record.ciphertext
        stored = unprotect(record)
    feature = engine().embedding(decode_frame(payload.get("frame")))
    with writing():
        db.session.expire_all()
        claim = claimed()
        current_record = claim.voter.template
        if claim.id != claim_id or not current_record or current_record.ciphertext != sealed or current_record.consent_id != consent_id or not claim.voter.enrolled:
            raise Rejected("Identity or enrollment changed. Start verification again.", 409)
        prefs = db.session.get(ApplicationSettings, claim.election.organization_id)
        matched = similarity(stored, feature) >= prefs.threshold
        record_check(claim, "face", matched, "Model comparison accepted" if matched else "Model comparison below threshold")
    if not matched:
        return {"message": "The face did not match. Retry or request officer verification."}, 422
    return {"message": "Identity verified.", "next": url_for("terminal.ballot")}


@bp.post("/terminal/manual")
def manual():
    with writing():
        claim = claimed()
        check_eligibility(claim.election, claim.voter)
        if claim.resolved:
            raise Rejected("This identity check is already complete.", 409)
        claim.manual_requested = True
    return redirect(url_for("terminal.identity"))


@bp.route("/admin/verification", methods=["GET", "POST"])
@requires("verify")
def officer():
    if request.method == "GET":
        claims = db.session.scalars(select(Claim).join(Election).where(
            Election.organization_id == current_user.organization_id, Claim.manual_requested.is_(True),
            Claim.expires_at > now(), Claim.resolved.is_(False)
        ).order_by(Claim.id.desc()).limit(50)).all()
        recent = db.session.scalars(select(VerificationEvent).join(Election).where(
            Election.organization_id == current_user.organization_id, VerificationEvent.method == "face",
            VerificationEvent.success.is_(False)
        ).order_by(VerificationEvent.id.desc()).limit(10)).all()
        return render_template("verification.html", claims=claims, recent=recent)
    code = field("code", 16, required=True).upper()
    outcome = field("outcome", 16, required=True)
    if outcome not in {"approved", "declined"} or request.form.get("confirm") != "yes":
        raise Rejected("Confirm that you followed the organization’s verification procedure.")
    with writing():
        claim = db.session.scalar(select(Claim).join(Election).where(
            Claim.id == request.form.get("claim_id", type=int), Claim.code == code,
            Claim.manual_requested.is_(True), Election.organization_id == current_user.organization_id
        ))
        if not claim:
            raise Rejected("No pending request matched that code.", 404)
        approved = outcome == "approved"
        record_check(claim, "manual", approved, "Membership confirmed" if approved else "Membership could not be confirmed", current_user.id)
        if not approved:
            claim.resolved = True
        audit(f"Officer verification {outcome}", "election", claim.election_id)
    flash("Verification outcome recorded.", "success")
    return redirect(url_for("terminal.officer"))


@bp.get("/terminal/ballot")
def ballot():
    claim = claimed()
    authorization(claim)
    return render_template("ballot.html", election=claim.election, options=candidate_options(claim.election))


@bp.post("/terminal/review")
def review():
    claim = claimed()
    authorization(claim)
    choices = selections(claim.election, request.form)
    return render_template("review.html", election=claim.election, choices=choices, signature=confirmation(claim, choices))


@bp.post("/terminal/submit")
def cast():
    if request.form.get("confirm") != "yes":
        raise Rejected("Confirm your ballot before submitting.")
    try:
        with writing():
            claim = claimed()
            choices = selections(claim.election, request.form)
            submit(claim, choices, field("signature", 64, required=True))
    except IntegrityError as error:
        raise Rejected("The ballot transaction could not be completed. Check whether you’ve already voted.", 409) from error
    session.pop("claim_secret", None)
    session["voted"] = True
    return redirect(url_for("terminal.complete"))


@bp.get("/terminal/complete")
def complete():
    if not session.get("voted"):
        return redirect(url_for("terminal.index"))
    return render_template("complete.html")


@bp.post("/terminal/cancel")
def cancel():
    with writing():
        claim = claimed(required=False)
        if claim:
            claim.expires_at = now()
            claim.resolved = True
    session.pop("claim_secret", None)
    session.pop("voted", None)
    return redirect(url_for("terminal.index"))
