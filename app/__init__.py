from pathlib import Path
from zoneinfo import ZoneInfo

from flask import Flask, g, redirect, render_template, request, url_for
from flask_login import LoginManager
from flask_migrate import Migrate
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import event
from sqlalchemy.exc import OperationalError

from app.config import ROOT, settings
from app.models import ApplicationSettings, User, db
from app.security import Rejected, organization

login = LoginManager()
migrate = Migrate()
csrf = CSRFProtect()


def sqlite_connection(connection, _):
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA busy_timeout=10000")
    cursor.execute("PRAGMA secure_delete=ON")
    cursor.close()


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(settings(test_config))
    db.init_app(app)
    with app.app_context():
        event.listen(db.engine, "connect", sqlite_connection)
    migrate.init_app(app, db, directory=str(ROOT / "migrations"))
    csrf.init_app(app)
    login.init_app(app)
    login.login_view = "auth.sign_in"
    login.session_protection = "strong"
    from app.routes import admin, auth, elections, registry, reports, terminal
    for module in (auth, admin, elections, registry, reports, terminal):
        app.register_blueprint(module.bp)
    app.register_blueprint(elections.media)
    from app.services.biometrics import OpenCVEngine
    app.extensions["nexora_vision"] = OpenCVEngine(Path(app.config["MODEL_DIR"]))

    @app.before_request
    def installation():
        if request.endpoint in {"static", "auth.setup", "auth.health"} or not request.endpoint:
            return
        if not organization():
            return redirect(url_for("auth.setup"))

    @app.after_request
    def response_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Permissions-Policy"] = "camera=(self), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; "
            "frame-ancestors 'none'; form-action 'self'; style-src 'self'; script-src 'self'"
        )
        if app.config["SESSION_COOKIE_SECURE"]:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.context_processor
    def common():
        try:
            org = organization()
        except OperationalError:
            db.session.rollback()
            org = None
        return {"organization": org, "preferences": db.session.get(ApplicationSettings, org.id) if org else None}

    @app.template_filter("when")
    def when(value, pattern="%d %b %Y, %H:%M"):
        if not value:
            return "—"
        if "zone" not in g:
            org = organization()
            g.zone = ZoneInfo(org.timezone if org else "UTC")
        return value.replace(tzinfo=ZoneInfo("UTC")).astimezone(g.zone).strftime(pattern)

    @app.errorhandler(Rejected)
    def rejected(error):
        if request.is_json or request.path.endswith("/camera"):
            return {"message": str(error)}, error.status
        return render_template("error.html", code=error.status, message=str(error)), error.status

    @app.errorhandler(OperationalError)
    def database_error(error):
        if "locked" not in str(error.orig).lower():
            return server_error(error)
        db.session.rollback()
        return rejected(Rejected("The database is busy. Try again in a moment.", 503))

    @app.errorhandler(500)
    def server_error(error):
        db.session.rollback()
        return render_template("error.html", code=500, message="An unexpected error occurred. Please try again."), 500

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(413)
    def standard_error(error):
        return rejected(Rejected(error.description, error.code))

    from app.services.biometrics import prune_expired
    app.cli.command("prune-biometrics")(prune_expired)
    return app


@login.user_loader
def load_user(identifier):
    user_id, _, version = identifier.partition(":")
    if not user_id.isdecimal():
        return None
    user = db.session.get(User, int(user_id))
    return user if user and user.is_active and str(user.auth_version) == version else None
