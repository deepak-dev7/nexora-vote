from datetime import timedelta
from hmac import compare_digest, new as hmac_new
from secrets import token_hex, token_urlsafe
from uuid import uuid4

from flask import current_app, session
from sqlalchemy import select

from app.models import (ApplicationSettings, Ballot, BallotSelection, Claim, ElectionEligibility,
                        Participation, VerificationEvent, VotingAuthorization, db, now)
from app.security import Rejected, digest
from app.services.elections import candidate_options


def check_eligibility(election, voter):
    if election.state != "open":
        raise Rejected("This election is outside its voting window.", 409)
    if not voter or not voter.active or voter.organization_id != election.organization_id or not db.session.get(
        ElectionEligibility, (election.id, voter.id)
    ):
        raise Rejected("This participant is ineligible for the selected election.", 403)
    if db.session.get(Participation, (election.id, voter.id)):
        raise Rejected("A ballot has already been submitted for this participant.", 409)


def begin_claim(election, voter):
    check_eligibility(election, voter)
    previous = claimed(required=False)
    if previous:
        previous.resolved = True
        previous.expires_at = now()
    secret = token_urlsafe(32)
    claim = Claim(digest=digest(secret), code=token_hex(5).upper(), election_id=election.id,
                  voter_id=voter.id, expires_at=now() + timedelta(minutes=15))
    db.session.add(claim)
    session.pop("voted", None)
    session["claim_secret"] = secret
    return claim


def claimed(*, required=True):
    secret = session.get("claim_secret")
    claim = db.session.scalar(select(Claim).where(Claim.digest == digest(secret))) if secret else None
    if claim and claim.expires_at > now():
        return claim
    if required:
        raise Rejected("The identity session expired. Begin again at the voting terminal.", 403)
    return None


def authorization(claim):
    check_eligibility(claim.election, claim.voter)
    grant = db.session.scalar(select(VotingAuthorization).where(VotingAuthorization.claim_id == claim.id))
    if not grant or grant.consumed or grant.expires_at <= now():
        raise Rejected("An active voting authorization is required. Verify your identity again.", 403)
    return grant


def record_check(claim, method, success, reason, officer_id=None):
    check_eligibility(claim.election, claim.voter)
    if claim.resolved or claim.expires_at <= now():
        raise Rejected("This verification request is already resolved or expired.", 409)
    db.session.add(VerificationEvent(claim_id=claim.id, voter_id=claim.voter_id,
                                     election_id=claim.election_id, officer_id=officer_id,
                                     method=method, success=success, reason=reason))
    if success:
        preferences = db.session.get(ApplicationSettings, claim.election.organization_id)
        claim.resolved = True
        claim.expires_at = now() + timedelta(minutes=preferences.authorization_minutes)
        db.session.add(VotingAuthorization(claim_id=claim.id, voter_id=claim.voter_id,
                                           election_id=claim.election_id, expires_at=claim.expires_at))


def selections(election, form):
    choices = {}
    for position, candidates in candidate_options(election).items():
        value = form.get(f"position_{position}", "")
        found = next((item for item in candidates if str(item.id) == value), None)
        if not found:
            raise Rejected("Select one candidate for every position before continuing.")
        choices[position] = found
    if not choices:
        raise Rejected("This election has no configured ballot.", 409)
    return choices


def confirmation(claim, choices):
    values = ",".join(f"{position}={candidate.id}" for position, candidate in sorted(choices.items()))
    payload = f"review:{claim.digest}:{values}".encode()
    secret = current_app.secret_key
    return hmac_new(secret.encode() if isinstance(secret, str) else secret, payload, "sha256").hexdigest()


def submit(claim, choices, signature):
    grant = authorization(claim)
    if not compare_digest(confirmation(claim, choices), signature.encode("ascii", "ignore").decode("ascii")):
        raise Rejected("Review and confirm the exact ballot before submitting.", 403)
    db.session.add(Participation(election_id=claim.election_id, voter_id=claim.voter_id))
    ballot = Ballot(id=uuid4().hex, election_id=claim.election_id)
    db.session.add(ballot)
    db.session.flush()
    for position, candidate in choices.items():
        db.session.add(BallotSelection(ballot_id=ballot.id, election_id=claim.election_id,
                                        position_id=position, candidate_id=candidate.id))
    grant.consumed = True
    db.session.flush()
