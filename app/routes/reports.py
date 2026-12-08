from flask import Blueprint, Response, abort, current_app, render_template, send_file
from flask_login import current_user
from sqlalchemy import select

from app.models import ApplicationSettings, Election, db, now
from app.routes.elections import item_for_staff
from app.security import organization, requires
from app.services.elections import ballot_count, eligible_count
from app.services.reporting import csv_text, pdf_report, report_rows, results

bp = Blueprint("reports", __name__, url_prefix="/admin/reports")
TITLES = {
    "summary": "Election summary", "turnout": "Turnout and administration", "results": "Published results",
    "registration": "Voter registration report", "verification": "Verification statistics",
}


@bp.get("/")
@requires("reports")
def index():
    elections = db.session.scalars(select(Election).where(Election.organization_id == current_user.organization_id)
                                   .order_by(Election.id.desc())).all()
    return render_template("reports.html", elections=elections, titles=TITLES)


@bp.get("/<int:election_id>/results")
@requires("reports")
def published(election_id):
    election = item_for_staff(election_id)
    if election.state not in {"published", "archived"} or not election.publication:
        abort(404)
    eligible = eligible_count(election)
    ballots = ballot_count(election)
    return render_template("results.html", election=election, eligible=eligible, ballots=ballots,
                           turnout=round(100 * ballots / (eligible or 1), 1), positions=results(election))


@bp.get("/export/<kind>/<int:election_id>/<format>")
@requires("reports")
def export(kind, election_id, format):
    if kind not in TITLES or format not in {"csv", "pdf", "html"}:
        abort(404)
    org = organization()
    election = None if kind == "registration" else item_for_staff(election_id)
    if kind == "results" and (election.state not in {"published", "archived"} or not election.publication):
        abort(404)
    if kind == "registration" and not current_user.can("manage"):
        abort(403)
    date = current_app.jinja_env.filters["when"]
    headers, rows = report_rows(kind, election, org, date)
    metadata = [("Organization", org.name), ("Generated", f"{date(now())} ({org.timezone})")]
    if election:
        metadata.extend([("Election", election.title), ("Starts", date(election.starts_at)), ("Ends", date(election.ends_at))])
    title = TITLES[kind]
    footer = db.session.get(ApplicationSettings, org.id).report_footer
    if format == "csv":
        return Response(csv_text([*metadata, (), headers, *rows]), mimetype="text/csv",
                        headers={"Content-Disposition": f"attachment; filename=nexora-{kind}.csv"})
    if format == "pdf":
        context = [f"{label}  {value}" for label, value in metadata[1:]]
        return send_file(pdf_report(title, org, context, headers, rows, footer),
                         mimetype="application/pdf", download_name=f"nexora-{kind}.pdf", as_attachment=True)
    return render_template("print.html", title=title, metadata=metadata, headers=headers, rows=rows, footer=footer)
