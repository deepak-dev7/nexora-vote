from datetime import timedelta
from uuid import uuid4

from app.models import (AuditLog, Ballot, BallotSelection, Candidate, Election, ElectionEligibility,
                        ElectionPosition, Participation, ResultPublication, VerificationEvent, Voter, db, now)


def seed_demo(org, admin):
    timestamp = now()
    voters = [
        Voter(organization_id=org.id, identifier=f"DEMO-{i:03}", name=f"Fictional Participant {i:02}",
              membership=f"NL-{8100 + i}", department=("Design", "Engineering", "Student affairs")[i % 3],
              created_at=timestamp - timedelta(days=(30 - i) // 2))
        for i in range(1, 31)
    ]
    db.session.add_all(voters)
    db.session.flush()
    scenarios = [
        ("Student Council Election", "Student Council President",
         "Elect the next student council president for Northlight College.",
         ("Avery Chen", "Jordan Ellis", "Riley Das"), "open", -2, 4, 16),
        ("Campus Sustainability Referendum", "Campus composting proposal",
         "Choose whether the fictional campus should adopt a composting program.",
         ("Adopt the proposal", "Keep current policy"), "scheduled", 6, 9, 0),
        ("Campus Activities Committee", "Activities Committee Chair",
         "A completed simulated election with published records.",
         ("Blair Kumar", "Morgan Lee"), "published", -13, -7, 22),
    ]
    for title, position_title, description, names, status, start, end, submitted in scenarios:
        election = Election(organization_id=org.id, title=title, description=description,
                            eligible_group="Fictional student members", status=status,
                            created_at=timestamp - timedelta(days=20),
                            starts_at=timestamp + timedelta(days=start), ends_at=timestamp + timedelta(days=end),
                            eligible_final=len(voters) if status == "published" else None,
                            rules="Choose one candidate for each position. One completed ballot per participant.")
        db.session.add(election)
        db.session.flush()
        position = ElectionPosition(election_id=election.id, title=position_title)
        db.session.add(position)
        db.session.flush()
        candidates = [Candidate(election_id=election.id, position_id=position.id, name=name,
                                biography="Fictional ballot option for this educational demonstration.")
                      for name in names]
        db.session.add_all(candidates)
        db.session.add_all(ElectionEligibility(election_id=election.id, voter_id=voter.id) for voter in voters)
        db.session.flush()
        for index, voter in enumerate(voters[30 - submitted:]):
            ballot = Ballot(id=uuid4().hex, election_id=election.id)
            db.session.add(ballot)
            db.session.add(Participation(election_id=election.id, voter_id=voter.id))
            db.session.add(VerificationEvent(election_id=election.id, voter_id=voter.id, officer_id=admin.id,
                                             method="manual", success=True, reason="Fictional demonstration",
                                             created_at=timestamp + timedelta(days=start, hours=(index % 3) * 18)))
            db.session.flush()
            db.session.add(BallotSelection(ballot_id=ballot.id, election_id=election.id, position_id=position.id,
                                           candidate_id=candidates[(index // 2) % len(candidates)].id))
        db.session.add(AuditLog(organization_id=org.id, actor_id=admin.id, resource="election",
                                   resource_id=str(election.id), action=f"Fictional election {status}",
                                   created_at=timestamp - timedelta(minutes=15 + len(title))))
        if status == "published":
            db.session.add(ResultPublication(election_id=election.id, actor_id=admin.id,
                                             created_at=timestamp + timedelta(days=end + 1)))
