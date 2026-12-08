import io

from flask import Blueprint, abort, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user
from sqlalchemy import or_, select

from app.models import ApplicationSettings, Candidate, Election, ElectionEligibility, ElectionPosition, Voter, db
from app.security import Rejected, audit, field, organization, requires, writing
from app.services.elections import STATES, ballot_count, draft, eligible_count, local_date, transition
from app.services.images import uploaded_image
from app.services.voting import authorization, claimed

bp = Blueprint("elections", __name__, url_prefix="/admin/elections")
media = Blueprint("media", __name__)


def item_for_staff(election_id):
    election = db.get_or_404(Election, election_id)
    if election.organization_id != current_user.organization_id:
        abort(404)
    return election


def candidate_for(election, candidate_id):
    candidate = db.get_or_404(Candidate, candidate_id)
    if candidate.election_id != election.id:
        abort(404)
    return candidate


def finish(election, message):
    flash(message, "success")
    return redirect(url_for("elections.detail", election_id=election.id))


def election_fields():
    org = organization()
    starts_at = local_date(field("starts_at", 32), org.timezone)
    ends_at = local_date(field("ends_at", 32), org.timezone)
    if starts_at and ends_at and starts_at >= ends_at:
        raise Rejected("The end time must follow the start time.")
    return {
        "title": field("title", 120, required=True), "description": field("description", 1000),
        "rules": field("rules", 1000), "eligible_group": field("eligible_group", 100),
        "starts_at": starts_at, "ends_at": ends_at,
    }


@bp.get("/")
@requires("workspace")
def index():
    q = field("q", 100, source=request.args)
    status = request.args.get("status", "")
    statement = select(Election).where(Election.organization_id == current_user.organization_id)
    if q:
        statement = statement.where(or_(Election.title.icontains(q, autoescape=True), Election.description.icontains(q, autoescape=True)))
    items = db.session.scalars(statement.order_by(Election.id.desc())).all()
    items = [item for item in items if not status or item.state == status]
    return render_template("elections.html", items=items, states=STATES, query=q, status=status,
                           totals={item.id: (ballot_count(item), eligible_count(item)) for item in items})


@bp.route("/new", methods=["GET", "POST"])
@requires("manage")
def new():
    if request.method == "GET":
        return render_template("election_form.html", election=None)
    fields = election_fields()
    position = field("position", 100, required=True)
    with writing():
        election = Election(organization_id=current_user.organization_id, **fields)
        election.positions.append(ElectionPosition(title=position))
        db.session.add(election)
        db.session.flush()
        audit("Election created", "election", election.id)
    return finish(election, "Draft election created.")


@bp.get("/<int:election_id>")
@requires("workspace")
def detail(election_id):
    election = item_for_staff(election_id)
    candidates = db.session.scalars(select(Candidate).where(Candidate.election_id == election.id).order_by(Candidate.name)).all()
    eligible = set(db.session.scalars(select(ElectionEligibility.voter_id).where(ElectionEligibility.election_id == election.id)))
    voters = db.session.scalars(select(Voter).where(
        Voter.organization_id == election.organization_id, Voter.active.is_(True)
    ).order_by(Voter.name)).all() if current_user.can("manage") and election.status == "draft" else []
    return render_template("election_detail.html", election=election, states=STATES, candidates=candidates,
                           eligible=eligible, voters=voters, eligible_count=eligible_count(election), ballot_count=ballot_count(election))


@bp.route("/<int:election_id>/edit", methods=["GET", "POST"])
@requires("manage")
def edit(election_id):
    if request.method == "GET":
        election = item_for_staff(election_id)
        draft(election)
        return render_template("election_form.html", election=election)
    fields = election_fields()
    with writing():
        election = item_for_staff(election_id)
        draft(election)
        for name, value in fields.items():
            setattr(election, name, value)
        audit("Election configuration updated", "election", election.id)
    return finish(election, "Draft settings updated.")


@bp.post("/<int:election_id>/eligibility")
@requires("manage")
def eligibility(election_id):
    values = request.form.getlist("voter_ids")
    if any(not value.isascii() or not value.isdecimal() or len(value) > 10 for value in values):
        raise Rejected("Select valid voter registrations.")
    with writing():
        election = item_for_staff(election_id)
        draft(election)
        chosen = set(int(value) for value in values)
        allowed = set(db.session.scalars(select(Voter.id).where(Voter.organization_id == election.organization_id, Voter.active.is_(True))))
        if not chosen.issubset(allowed):
            raise Rejected("Select only active participants in this organization.")
        existing = {row.voter_id: row for row in db.session.scalars(select(ElectionEligibility).where(
            ElectionEligibility.election_id == election.id
        ))}
        for voter_id in existing.keys() - chosen:
            db.session.delete(existing[voter_id])
        for voter_id in chosen - existing.keys():
            db.session.add(ElectionEligibility(election_id=election.id, voter_id=voter_id))
        audit("Election eligibility updated", "election", election.id)
    return finish(election, "Eligible participants updated.")


@bp.post("/<int:election_id>/positions")
@requires("manage")
def position(election_id):
    title = field("title", 100, required=True)
    with writing():
        election = item_for_staff(election_id)
        draft(election)
        if len(election.positions) >= 20 or any(item.title.casefold() == title.casefold() for item in election.positions):
            raise Rejected("Enter a unique position title. An election supports up to 20 positions.")
        election.positions.append(ElectionPosition(title=title))
        audit("Ballot position added", "election", election.id)
    return finish(election, "Ballot position added.")


@bp.route("/<int:election_id>/candidate", methods=["GET", "POST"], defaults={"candidate_id": None})
@bp.route("/<int:election_id>/candidate/<int:candidate_id>", methods=["GET", "POST"])
@requires("manage")
def candidate(election_id, candidate_id):
    if request.method == "GET":
        election = item_for_staff(election_id)
        candidate = candidate_for(election, candidate_id) if candidate_id else None
        if not candidate:
            draft(election)
        return render_template("candidate_form.html", election=election, candidate=candidate)
    name = field("name", 100, required=True)
    biography = field("biography", 1000)
    statement = field("statement", 1000)
    position_id = request.form.get("position_id", type=int)
    photo = uploaded_image(request.files.get("photo"))
    with writing():
        election = item_for_staff(election_id)
        draft(election)
        if position_id not in {position.id for position in election.positions}:
            raise Rejected("Choose an available election position.")
        candidate = candidate_for(election, candidate_id) if candidate_id else Candidate(election_id=election.id)
        candidate.name, candidate.position_id = name, position_id
        candidate.biography, candidate.statement = biography, statement
        if photo:
            candidate.photo = photo
        if request.form.get("archive") == "yes":
            candidate.active = False
        db.session.add(candidate)
        db.session.flush()
        audit("Candidate updated" if candidate_id else "Candidate added", "candidate", candidate.id)
    return finish(election, "Candidate record saved.")


@bp.post("/<int:election_id>/transition")
@requires("manage")
def lifecycle(election_id):
    if request.form.get("confirm") != "yes":
        raise Rejected("Confirm the lifecycle change.")
    with writing():
        election = item_for_staff(election_id)
        transition(election, request.form.get("action"), current_user.id)
    return finish(election, "Election lifecycle updated.")


@media.get("/candidate-image/<int:candidate_id>")
def image(candidate_id):
    candidate = db.get_or_404(Candidate, candidate_id)
    election = db.session.get(Election, candidate.election_id)
    staff = current_user.is_authenticated and current_user.can("workspace") and current_user.organization_id == election.organization_id
    if not staff:
        claim = claimed(required=False)
        if not claim or claim.election_id != candidate.election_id or not candidate.active:
            abort(404)
        authorization(claim)
    if not candidate.photo:
        abort(404)
    return send_file(io.BytesIO(candidate.photo), mimetype="image/jpeg")
