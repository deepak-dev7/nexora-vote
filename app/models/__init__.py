from datetime import datetime, timezone

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import ForeignKeyConstraint, Index, UniqueConstraint
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()
DEFAULT_FACE_THRESHOLD = 0.450


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Organization(db.Model):
    __tablename__ = "organizations"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    kind = db.Column(db.String(48), nullable=False)
    timezone = db.Column(db.String(64), nullable=False)
    logo = db.Column(db.LargeBinary)
    demo = db.Column(db.Boolean, default=False, nullable=False)


class Permission(db.Model):
    __tablename__ = "permissions"
    name = db.Column(db.String(40), primary_key=True)


role_permissions = db.Table(
    "role_permissions",
    db.Column("role_name", db.ForeignKey("roles.name"), primary_key=True),
    db.Column("permission_name", db.ForeignKey("permissions.name"), primary_key=True),
)


class Role(db.Model):
    __tablename__ = "roles"
    name = db.Column(db.String(30), primary_key=True)
    permissions = db.relationship(Permission, secondary=role_permissions, lazy="selectin")


class User(UserMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role_name = db.Column(db.ForeignKey("roles.name"), nullable=False)
    organization_id = db.Column(db.ForeignKey("organizations.id"), nullable=False)
    active = db.Column(db.Boolean, default=True, nullable=False)
    auth_version = db.Column(db.Integer, default=1, nullable=False)
    role = db.relationship(Role)

    @property
    def is_active(self):
        return self.active

    def get_id(self):
        return f"{self.id}:{self.auth_version}"

    def set_password(self, value):
        self.password_hash = generate_password_hash(value)

    def check_password(self, value):
        return check_password_hash(self.password_hash, value)

    def can(self, permission):
        return any(item.name == permission for item in self.role.permissions)


class ApplicationSettings(db.Model):
    __tablename__ = "application_settings"
    organization_id = db.Column(db.ForeignKey("organizations.id"), primary_key=True)
    threshold = db.Column(db.Float, default=DEFAULT_FACE_THRESHOLD, nullable=False)
    retention_days = db.Column(db.Integer, default=90, nullable=False)
    authorization_minutes = db.Column(db.Integer, default=5, nullable=False)
    default_rules = db.Column(db.String(1000), default="", nullable=False)
    manual_policy = db.Column(db.String(500), default="Check the participant’s organization membership in person.", nullable=False)
    theme = db.Column(db.String(10), default="dark", nullable=False)
    report_footer = db.Column(db.String(160), default="Educational election prototype", nullable=False)


class Voter(db.Model):
    __tablename__ = "voters"
    __table_args__ = (UniqueConstraint("organization_id", "identifier"),)
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.ForeignKey("organizations.id"), nullable=False)
    identifier = db.Column(db.String(48), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    membership = db.Column(db.String(80), nullable=False)
    department = db.Column(db.String(100), default="", nullable=False)
    active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=now, nullable=False)
    template = db.relationship("BiometricTemplate", uselist=False)

    @property
    def enrolled(self):
        return bool(self.template and self.template.expires_at > now())


class VoterConsent(db.Model):
    __tablename__ = "voter_consents"
    id = db.Column(db.Integer, primary_key=True)
    voter_id = db.Column(db.ForeignKey("voters.id"), index=True, nullable=False)
    granted_at = db.Column(db.DateTime, default=now, nullable=False)
    withdrawn_at = db.Column(db.DateTime)
    policy_version = db.Column(db.String(20), default="2026-12", nullable=False)


class BiometricTemplate(db.Model):
    __tablename__ = "biometric_templates"
    voter_id = db.Column(db.ForeignKey("voters.id"), primary_key=True)
    consent_id = db.Column(db.ForeignKey("voter_consents.id"), nullable=False, unique=True)
    ciphertext = db.Column(db.LargeBinary, nullable=False)
    expires_at = db.Column(db.DateTime, index=True, nullable=False)
    model_version = db.Column(db.String(32), default="sface-2021dec", nullable=False)


class Election(db.Model):
    __tablename__ = "elections"
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.ForeignKey("organizations.id"), nullable=False, index=True)
    title = db.Column(db.String(120), nullable=False)
    description = db.Column(db.String(1000), default="", nullable=False)
    rules = db.Column(db.String(1000), default="", nullable=False)
    eligible_group = db.Column(db.String(100), default="", nullable=False)
    status = db.Column(db.String(18), default="draft", nullable=False, index=True)
    starts_at = db.Column(db.DateTime)
    ends_at = db.Column(db.DateTime)
    eligible_final = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, default=now, nullable=False)
    positions = db.relationship("ElectionPosition", order_by="ElectionPosition.id")
    publication = db.relationship("ResultPublication", uselist=False)

    @property
    def state(self):
        timestamp = now()
        if self.status in {"open", "scheduled"} and self.ends_at and self.ends_at <= timestamp:
            return "closed"
        if self.status == "scheduled" and self.starts_at <= timestamp:
            return "open"
        return self.status


class ElectionPosition(db.Model):
    __tablename__ = "election_positions"
    __table_args__ = (UniqueConstraint("id", "election_id"), UniqueConstraint("election_id", "title"))
    id = db.Column(db.Integer, primary_key=True)
    election_id = db.Column(db.ForeignKey("elections.id"), nullable=False)
    title = db.Column(db.String(100), nullable=False)


class ElectionEligibility(db.Model):
    __tablename__ = "election_eligibility"
    election_id = db.Column(db.ForeignKey("elections.id"), primary_key=True)
    voter_id = db.Column(db.ForeignKey("voters.id"), primary_key=True)
    voter = db.relationship(Voter)


class Candidate(db.Model):
    __tablename__ = "candidates"
    __table_args__ = (
        ForeignKeyConstraint(["position_id", "election_id"], ["election_positions.id", "election_positions.election_id"]),
        UniqueConstraint("id", "position_id", "election_id"),
        Index("ix_candidate_election_position", "election_id", "position_id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    election_id = db.Column(db.ForeignKey("elections.id"), nullable=False)
    position_id = db.Column(db.Integer, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    biography = db.Column(db.String(1000), default="", nullable=False)
    statement = db.Column(db.String(1000), default="", nullable=False)
    photo = db.Column(db.LargeBinary)
    active = db.Column(db.Boolean, default=True, nullable=False)
    position = db.relationship(ElectionPosition, foreign_keys=[position_id, election_id])


class Claim(db.Model):
    __tablename__ = "identity_claims"
    id = db.Column(db.Integer, primary_key=True)
    digest = db.Column(db.String(64), nullable=False, unique=True)
    code = db.Column(db.String(16), nullable=False, unique=True)
    election_id = db.Column(db.ForeignKey("elections.id"), nullable=False)
    voter_id = db.Column(db.ForeignKey("voters.id"), nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False, index=True)
    manual_requested = db.Column(db.Boolean, default=False, nullable=False)
    resolved = db.Column(db.Boolean, default=False, nullable=False)
    face_attempts = db.Column(db.Integer, default=0, nullable=False)
    election = db.relationship(Election)
    voter = db.relationship(Voter)


class VerificationEvent(db.Model):
    __tablename__ = "verification_events"
    id = db.Column(db.Integer, primary_key=True)
    claim_id = db.Column(db.ForeignKey("identity_claims.id"), index=True)
    election_id = db.Column(db.ForeignKey("elections.id"), nullable=False, index=True)
    voter_id = db.Column(db.ForeignKey("voters.id"), nullable=False)
    officer_id = db.Column(db.ForeignKey("users.id"))
    method = db.Column(db.String(12), nullable=False)
    success = db.Column(db.Boolean, nullable=False)
    reason = db.Column(db.String(100), default="", nullable=False)
    created_at = db.Column(db.DateTime, default=now, nullable=False)


class VotingAuthorization(db.Model):
    __tablename__ = "voting_authorizations"
    id = db.Column(db.Integer, primary_key=True)
    claim_id = db.Column(db.ForeignKey("identity_claims.id"), nullable=False, unique=True)
    election_id = db.Column(db.ForeignKey("elections.id"), nullable=False)
    voter_id = db.Column(db.ForeignKey("voters.id"), nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False, index=True)
    consumed = db.Column(db.Boolean, default=False, nullable=False)


class Participation(db.Model):
    __tablename__ = "voter_participation"
    election_id = db.Column(db.ForeignKey("elections.id"), primary_key=True)
    voter_id = db.Column(db.ForeignKey("voters.id"), primary_key=True)
    status = db.Column(db.String(16), default="submitted", nullable=False)


class Ballot(db.Model):
    __tablename__ = "ballots"
    __table_args__ = (UniqueConstraint("id", "election_id"),)
    id = db.Column(db.String(32), primary_key=True)
    election_id = db.Column(db.ForeignKey("elections.id"), nullable=False, index=True)


class BallotSelection(db.Model):
    __tablename__ = "ballot_selections"
    __table_args__ = (
        ForeignKeyConstraint(["ballot_id", "election_id"], ["ballots.id", "ballots.election_id"]),
        ForeignKeyConstraint(
            ["candidate_id", "position_id", "election_id"], ["candidates.id", "candidates.position_id", "candidates.election_id"]
        ),
    )
    ballot_id = db.Column(db.String(32), primary_key=True)
    position_id = db.Column(db.Integer, primary_key=True)
    election_id = db.Column(db.Integer, nullable=False)
    candidate_id = db.Column(db.Integer, nullable=False, index=True)


class ResultPublication(db.Model):
    __tablename__ = "result_publications"
    election_id = db.Column(db.ForeignKey("elections.id"), primary_key=True)
    actor_id = db.Column(db.ForeignKey("users.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=now, nullable=False)


class AuditLog(db.Model):
    __tablename__ = "audit_logs"
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.ForeignKey("organizations.id"), index=True, nullable=False)
    actor_id = db.Column(db.ForeignKey("users.id"))
    action = db.Column(db.String(80), nullable=False)
    resource = db.Column(db.String(32), nullable=False)
    resource_id = db.Column(db.String(40))
    created_at = db.Column(db.DateTime, default=now, nullable=False)
    actor = db.relationship(User)


class LoginThrottle(db.Model):
    __tablename__ = "login_throttles"
    key = db.Column(db.String(64), primary_key=True)
    failures = db.Column(db.Integer, nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
