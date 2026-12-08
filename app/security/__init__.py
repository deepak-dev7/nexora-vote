from contextlib import contextmanager
from functools import wraps
from hashlib import sha256

from flask import abort, current_app, request
from flask_login import current_user
from sqlalchemy import select

from app.models import AuditLog, Organization, db

ROLE_PERMISSIONS = {
    "administrator": {"workspace", "manage", "verify", "reports", "audit"},
    "officer": {"workspace", "verify"},
    "auditor": {"workspace", "reports", "audit"},
    "voter": set(),
}


class Rejected(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def requires(permission):
    def decorate(view):
        @wraps(view)
        def protected(*args, **kwargs):
            if not current_user.is_authenticated:
                return current_app.login_manager.unauthorized()
            if not current_user.can(permission):
                abort(403)
            return view(*args, **kwargs)
        return protected
    return decorate


@contextmanager
def writing():
    # Begin before validation so SQLite serializes competing check-and-write actions.
    db.session.connection().exec_driver_sql("BEGIN IMMEDIATE")
    try:
        yield
        db.session.commit()
    except BaseException:
        db.session.rollback()
        raise


def organization():
    return db.session.scalar(select(Organization).limit(1))


def digest(value):
    return sha256(value.encode("utf-8")).hexdigest()


def audit(action, resource, resource_id=None, *, org_id=None):
    actor = current_user if current_user.is_authenticated else None
    db.session.add(AuditLog(
        organization_id=org_id or actor.organization_id,
        actor_id=actor.id if actor else None,
        action=action, resource=resource,
        resource_id=str(resource_id) if resource_id is not None else None,
    ))


def field(name, limit, *, required=False, source=None):
    source = request.form if source is None else source
    value = (source.get(name) or "").strip()
    if (required and not value) or len(value) > limit or "\x00" in value:
        label = name.replace("_", " ").capitalize()
        raise Rejected(f"{label} must contain {'1–' if required else 'at most '}{limit} characters.")
    return value
