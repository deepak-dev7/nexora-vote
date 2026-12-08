import io
import re
import socket
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from pypdf import PdfReader
from sqlalchemy import func, inspect, select, text
from sqlalchemy.exc import IntegrityError

from app import create_app
from app.models import (AuditLog, Ballot, BallotSelection, Candidate, Claim, Election, ElectionPosition,
                        Participation, User, Voter, VotingAuthorization, db, now)
from tests.conftest import PASSWORD, csrf, send, setup
from run import local_server


def total(model):
    return db.session.scalar(select(func.count()).select_from(model))


def create_draft(app, staff, candidate_name="Avery Chen"):
    for identifier in ("DEMO-001", "DEMO-002"):
        response = send(staff, "/admin/voters/new", {
            "identifier": identifier, "name": "Participant " + identifier, "membership": "TEST-" + identifier,
        })
        assert response.status_code == 302, response.get_data(as_text=True)
    response = send(staff, "/admin/elections/new", {"title": "Fictional test election", "position": "President"})
    assert response.status_code == 302, response.get_data(as_text=True)
    with app.app_context():
        registration = db.session.scalar(select(Voter).where(Voter.identifier == "DEMO-001"))
        election_id = db.session.scalar(select(Election.id))
        position_id = db.session.scalar(select(ElectionPosition.id))
        voter_id = registration.id
    root = f"/admin/elections/{election_id}"
    assert staff.post(f"{root}/candidate", data={
        "csrf_token": csrf(staff), "name": candidate_name, "position_id": str(position_id),
    }).status_code == 302
    assert staff.post(f"{root}/eligibility", data={"csrf_token": csrf(staff), "voter_ids": [str(voter_id)]}).status_code == 302
    with app.app_context():
        candidate_id = db.session.scalar(select(Candidate.id))
    return election_id, position_id, candidate_id


def transition(staff, election_id, action):
    return send(staff, f"/admin/elections/{election_id}/transition", {"action": action, "confirm": "yes"})


def request_identity(voter, election_id, identifier="DEMO-001"):
    return send(voter, "/terminal", {"identifier": identifier, "election_id": election_id}, source="/terminal")


def approve(app, staff, voter, election_id):
    assert request_identity(voter, election_id).status_code == 302
    assert send(voter, "/terminal/manual", source="/terminal/verify").status_code == 302
    with app.app_context():
        claim = db.session.scalar(select(Claim).order_by(Claim.id.desc()))
        code, claim_id = claim.code, claim.id
    response = send(staff, "/admin/verification", {
        "claim_id": claim_id, "code": code, "outcome": "approved", "confirm": "yes",
    })
    assert response.status_code == 302, response.get_data(as_text=True)


def prepare_ballot(voter, position, candidate):
    token = csrf(voter, "/terminal/ballot")
    selection = {f"position_{position}": str(candidate)}
    result = voter.post("/terminal/review", data={"csrf_token": token, **selection})
    assert result.status_code == 200, result.get_data(as_text=True)
    signature = re.search(r'name="signature" value="([a-f0-9]+)"', result.get_data(as_text=True)).group(1)
    return {"csrf_token": token, "confirm": "yes", "signature": signature, **selection}


def test_start_migrate_setup_and_restart(app, staff):
    assert staff.get("/health").json["status"] == "ready"
    assert b"Operations overview" in staff.get("/admin/").data
    assert staff.get("/setup").headers["Location"] == "/"
    with app.app_context():
        assert db.session.scalar(text("PRAGMA foreign_keys")) == 1
        assert db.session.scalar(text("SELECT version_num FROM alembic_version"))
        assert "biometric_templates" in inspect(db.engine).get_table_names()
        operator = db.session.scalar(select(User))
        assert operator.password_hash != PASSWORD
        assert operator.check_password(PASSWORD)
    reopened = create_app({**app.config, "TESTING": True})
    with reopened.app_context():
        assert db.session.scalar(select(User.username)) == "admin"
    assert not reopened.debug


def test_launcher_uses_a_free_port_when_requested_port_is_occupied(app):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as occupied:
        occupied.bind(("127.0.0.1", 0))
        occupied.listen(1)
        port = occupied.getsockname()[1]
        server = local_server(app, port)
        try:
            assert server.effective_host == "127.0.0.1"
            assert int(server.effective_port) != port
        finally:
            server.task_dispatcher.shutdown()
            server.close()


def test_login_csrf_invalid_password_rate_limit_and_revocation(app, staff):
    assert staff.post("/logout").status_code == 400
    other = app.test_client()
    assert other.get("/admin/").status_code == 302
    assert send(other, "/login", {"username": "admin", "password": "bad"}, source="/login").status_code == 401
    assert send(other, "/login", {"username": "admin", "password": PASSWORD}, source="/login").status_code == 302
    replacement = PASSWORD + " changed"
    assert send(staff, "/password", {
        "password": replacement, "confirm_password": replacement, "current_password": PASSWORD,
    }).status_code == 302
    assert other.get("/admin/").status_code == 302
    for _ in range(5):
        assert send(other, "/login", {"username": "admin", "password": "bad"}, source="/login").status_code == 401
    assert send(other, "/login", {"username": "admin", "password": replacement}, source="/login").status_code == 429


@pytest.mark.parametrize("role, status", [("officer", 200), ("auditor", 403), ("voter", 403)])
def test_role_enforcement(app, staff, role, status):
    response = send(staff, "/admin/users", {
        "username": role, "role": role, "password": PASSWORD, "confirm_password": PASSWORD,
    })
    assert response.status_code == 302
    user = app.test_client()
    assert send(user, "/login", {"username": role, "password": PASSWORD}, source="/login").status_code == 302
    assert user.get("/admin/verification").status_code == status
    assert user.get("/admin/settings").status_code == 403
    assert user.get("/admin/reports/").status_code == (200 if role == "auditor" else 403)


def test_full_workflow_results_exports_and_ballot_privacy(app, staff):
    election, position, candidate = create_draft(app, staff)
    voter = app.test_client()
    report = f"/admin/reports/{election}/results"
    assert staff.get(report).status_code == 404
    assert request_identity(voter, election).status_code == 409
    assert transition(staff, election, "open").status_code == 302
    assert staff.get(report).status_code == 404
    assert staff.get(f"/admin/reports/export/results/{election}/csv").status_code == 404
    assert request_identity(voter, election, "DEMO-002").status_code == 403
    assert request_identity(voter, election, "DEMO-999").status_code == 403
    assert request_identity(voter, election).status_code == 302
    assert voter.get("/terminal/ballot").status_code == 403
    approve(app, staff, voter, election)
    assert b"Voter registry" not in voter.get("/terminal/ballot").data
    data = prepare_ballot(voter, position, candidate)
    assert voter.post("/terminal/submit", data={**data, "signature": "f" * 64}).status_code == 403
    assert voter.post("/terminal/submit", data=data).status_code == 302
    assert b"Ballot submitted" in voter.get("/terminal/complete").data
    assert request_identity(voter, election).status_code == 409
    assert transition(staff, election, "close").status_code == 302
    assert staff.get(report).status_code == 404
    assert request_identity(voter, election).status_code == 409
    assert transition(staff, election, "publish").status_code == 302
    assert b"100.0%" in staff.get(report).data
    csv = staff.get(f"/admin/reports/export/results/{election}/csv").get_data(as_text=True)
    assert "Avery Chen,1,100.0%" in csv and "DEMO-001" not in csv
    pdf = staff.get(f"/admin/reports/export/results/{election}/pdf")
    pages = PdfReader(io.BytesIO(pdf.data)).pages
    contents = "".join(page.extract_text() for page in pages)
    assert all(item in contents for item in ("Avery Chen", "Fictional test election", "Valid ballots", "100.0%", "Fictional College"))
    assert staff.get(f"/admin/reports/export/results/{election}/html").status_code == 200
    with app.app_context():
        assert {column["name"] for column in inspect(db.engine).get_columns("ballots")} == {"id", "election_id"}
        assert total(Ballot) == total(BallotSelection) == total(Participation) == 1
        assert not any("Avery Chen" in event.action for event in db.session.scalars(select(AuditLog)))


def test_parallel_independent_claims_and_replay(app, staff):
    election, position, candidate = create_draft(app, staff)
    assert transition(staff, election, "open").status_code == 302
    clients = [app.test_client(), app.test_client()]
    for client in clients:
        approve(app, staff, client, election)
    data = [prepare_ballot(client, position, candidate) for client in clients]
    start = Barrier(2)

    def cast(index):
        start.wait(timeout=5)
        return clients[index].post("/terminal/submit", data=data[index]).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(cast, range(2)))
    assert sorted(statuses) == [302, 409]
    assert clients[statuses.index(302)].post("/terminal/submit", data=data[statuses.index(302)]).status_code == 403
    with app.app_context():
        assert total(Ballot) == total(BallotSelection) == total(Participation) == 1
        assert db.session.scalar(select(func.count()).select_from(VotingAuthorization).where(VotingAuthorization.consumed.is_(True))) == 1


def test_rollback_on_ballot_selection_failure(app, staff):
    election, position, candidate = create_draft(app, staff)
    assert transition(staff, election, "open").status_code == 302
    voter = app.test_client()
    approve(app, staff, voter, election)
    data = prepare_ballot(voter, position, candidate)
    with app.app_context(), db.engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TRIGGER qa_reject BEFORE INSERT ON ballot_selections BEGIN SELECT RAISE(ABORT, 'QA rollback'); END"
        )
    assert voter.post("/terminal/submit", data=data).status_code == 409
    with app.app_context():
        assert total(Ballot) == total(BallotSelection) == total(Participation) == 0
        assert db.session.scalar(select(VotingAuthorization.consumed)) is False
        with db.engine.begin() as connection:
            connection.exec_driver_sql("DROP TRIGGER qa_reject")
    assert voter.post("/terminal/submit", data=data).status_code == 302


def test_candidate_foreign_key_and_draft_freeze(app, staff):
    election, position, candidate = create_draft(app, staff)
    with app.app_context():
        with pytest.raises(IntegrityError), db.engine.begin() as connection:
            connection.execute(text("INSERT INTO candidates (election_id, position_id, name, biography, statement, active)"
                                     " VALUES (:election, :bad_position, 'Mismatch', '', '', 1)"),
                               {"election": election, "bad_position": position + 10})
    assert transition(staff, election, "open").status_code == 302
    path = f"/admin/elections/{election}/candidate/{candidate}"
    assert send(staff, path, {"name": "Changed candidate", "position_id": position}).status_code == 409
    assert send(staff, f"/admin/elections/{election}/edit", {"title": "Changed election"}).status_code == 409


def test_demo_opt_in_export_csv_and_offline_dependencies(app):
    client = app.test_client()
    assert setup(client, demo=True).status_code == 302
    response = client.get("/admin/")
    assert response.status_code == 200
    assert b"Student Council Election" in response.data
    assert b'https://' not in response.data
    for path in ("/static/css/site.css", "/static/css/utilities.css", "/static/vendor/chart.umd.js",
                 "/static/vendor/lucide.min.js", "/static/vendor/inter.woff2"):
        assert client.get(path).status_code == 200
    with app.app_context():
        assert total(Voter) == 30
        assert total(Election) == 3
        assert total(Ballot) == 38
    voters = client.get("/admin/reports/export/registration/0/csv").get_data(as_text=True)
    assert "DEMO-030" in voters and "Fictional Participant 30" in voters


def test_scheduled_window_can_be_revised_then_opens_and_closes(app, staff):
    election, _, _ = create_draft(app, staff)
    with app.app_context():
        record = db.session.get(Election, election)
        record.starts_at = now() + timedelta(hours=1)
        record.ends_at = now() + timedelta(hours=3)
        db.session.commit()
    voter = app.test_client()
    assert transition(staff, election, "open").status_code == 400
    assert transition(staff, election, "schedule").status_code == 302
    assert request_identity(voter, election).status_code == 409
    assert transition(staff, election, "draft").status_code == 302
    assert transition(staff, election, "schedule").status_code == 302
    with app.app_context():
        db.session.get(Election, election).starts_at = now() - timedelta(minutes=1)
        db.session.commit()
    assert request_identity(voter, election).status_code == 302
    assert transition(staff, election, "draft").status_code == 409
    with app.app_context():
        db.session.get(Election, election).ends_at = now() - timedelta(seconds=1)
        db.session.commit()
    assert request_identity(voter, election).status_code == 409
    assert transition(staff, election, "publish").status_code == 302
    assert b"0.0%" in staff.get(f"/admin/reports/{election}/results").data


def test_approval_protects_claim_code_and_authorization_expires(app, staff):
    election, position, candidate = create_draft(app, staff)
    assert transition(staff, election, "open").status_code == 302
    voter = app.test_client()
    assert request_identity(voter, election).status_code == 302
    assert send(voter, "/terminal/manual", source="/terminal/verify").status_code == 302
    with app.app_context():
        claim_id = db.session.scalar(select(Claim.id))
    assert send(staff, "/admin/verification", {"claim_id": claim_id, "code": "WRONG",
                "outcome": "approved", "confirm": "yes"}).status_code == 404
    approve(app, staff, voter, election)
    data = prepare_ballot(voter, position, candidate)
    with app.app_context():
        db.session.scalar(select(VotingAuthorization)).expires_at = now() - timedelta(seconds=1)
        db.session.commit()
    assert voter.post("/terminal/submit", data=data).status_code == 403
