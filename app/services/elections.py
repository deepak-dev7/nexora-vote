from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from app.models import Ballot, Candidate, Election, ElectionEligibility, ResultPublication, Voter, db, now
from app.security import Rejected, audit

STATES = {"draft": "Draft", "scheduled": "Scheduled", "open": "Open", "closed": "Closed",
          "published": "Results published", "archived": "Archived"}


def local_date(value, zone):
    if not value:
        return None
    try:
        date = datetime.strptime(value, "%Y-%m-%dT%H:%M")
        aware = date.replace(tzinfo=ZoneInfo(zone))
        utc = aware.astimezone(ZoneInfo("UTC"))
        if utc.astimezone(ZoneInfo(zone)).replace(tzinfo=None) != date:
            raise ValueError
        if aware.utcoffset() != aware.replace(fold=1).utcoffset():
            raise ValueError
        return utc.replace(tzinfo=None)
    except ValueError as error:
        raise Rejected("Choose a valid, unambiguous date and time in your organization’s time zone.") from error


def eligible_count(election):
    if election.eligible_final is not None:
        return election.eligible_final
    return db.session.scalar(select(func.count()).select_from(ElectionEligibility).join(Voter).where(
        ElectionEligibility.election_id == election.id, Voter.active.is_(True)
    ))


def ballot_count(election):
    return db.session.scalar(select(func.count()).select_from(Ballot).where(Ballot.election_id == election.id))


def candidate_options(election):
    candidates = db.session.scalars(select(Candidate).where(
        Candidate.election_id == election.id, Candidate.active.is_(True)
    )).all()
    ordered = sorted(candidates, key=lambda candidate: (candidate.name.casefold(), candidate.id))
    return {position.id: [item for item in ordered if item.position_id == position.id] for position in election.positions}


def transition(election, action, actor_id):
    state = election.state
    if action == "draft" and state == "scheduled":
        election.status = "draft"
    elif action in {"schedule", "open"} and state == "draft":
        options = candidate_options(election)
        if not options or any(not candidates for candidates in options.values()):
            raise Rejected("Add at least one active candidate for every ballot position.")
        if not eligible_count(election):
            raise Rejected("Add at least one active eligible participant.")
        if election.ends_at and election.ends_at <= now():
            raise Rejected("The election end time has passed.")
        if action == "schedule":
            if not election.starts_at or election.starts_at <= now():
                raise Rejected("Set a future start time before scheduling.")
            election.status = "scheduled"
        else:
            if election.starts_at and election.starts_at > now():
                raise Rejected("The scheduled start time has not arrived.")
            election.status = "open"
            election.starts_at = election.starts_at or now()
    elif action == "close" and state in {"open", "closed"} and election.status in {"open", "scheduled"}:
        election.eligible_final = eligible_count(election)
        election.status = "closed"
        if not election.ends_at or election.ends_at > now():
            election.ends_at = now()
    elif action == "publish" and state == "closed":
        election.eligible_final = eligible_count(election)
        election.status = "published"
        db.session.add(ResultPublication(election_id=election.id, actor_id=actor_id))
    elif action == "archive" and state in {"draft", "closed", "published"}:
        election.eligible_final = eligible_count(election)
        election.status = "archived"
    else:
        raise Rejected("That lifecycle transition is unavailable from this state.", 409)
    names = {"draft": "returned to draft", "schedule": "scheduled", "open": "opened",
             "close": "closed", "publish": "results published", "archive": "archived"}
    audit(f"Election {names[action]}", "election", election.id)


def draft(election):
    if election.status != "draft":
        raise Rejected("Ballot configuration is locked after the draft stage.", 409)


def active_elections(org_id):
    return [election for election in db.session.scalars(select(Election).where(
        Election.organization_id == org_id, Election.status.in_(("open", "scheduled"))
    ).order_by(Election.id.desc())) if election.state == "open"]
