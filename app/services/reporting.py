import csv
import io
from collections import defaultdict
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Image, LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle
from sqlalchemy import func, select

from app.models import BallotSelection, VerificationEvent, Voter, db
from app.services.elections import STATES, ballot_count, candidate_options, eligible_count


def results(election):
    votes = dict(db.session.execute(select(BallotSelection.candidate_id, func.count()).where(
        BallotSelection.election_id == election.id
    ).group_by(BallotSelection.candidate_id)).all())
    total = ballot_count(election)
    positions = []
    options = candidate_options(election)
    for position in election.positions:
        candidates = options[position.id]
        top = max((votes.get(candidate.id, 0) for candidate in candidates), default=0)
        ties = top > 0 and sum(votes.get(candidate.id) == top for candidate in candidates) > 1
        rows = [(item.name, votes.get(item.id, 0), round(100 * votes.get(item.id, 0) / (total or 1), 1))
                for item in candidates]
        positions.append((position.title, rows, ties))
    return positions


def report_rows(kind, election, organization, format_date):
    if kind == "registration":
        voters = db.session.scalars(select(Voter).where(Voter.organization_id == organization.id).order_by(Voter.identifier))
        return ("Voter ID", "Participant", "Department", "Status", "Registered"), [
            (voter.identifier, voter.name, voter.department, "Active" if voter.active else "Archived",
             format_date(voter.created_at)) for voter in voters
        ]
    if kind == "verification":
        counts = defaultdict(int)
        statement = select(VerificationEvent.method, VerificationEvent.success, func.count()).where(
            VerificationEvent.election_id == election.id
        ).group_by(VerificationEvent.method, VerificationEvent.success)
        for method, accepted, count in db.session.execute(statement):
            counts[method, accepted] = count
        return ("Method", "Accepted", "Unsuccessful"), [
            (title, counts[method, True], counts[method, False])
            for method, title in (("face", "Face match"), ("manual", "Officer verification"))
        ]
    eligible, ballots = eligible_count(election), ballot_count(election)
    base = [("Eligible voters", eligible), ("Valid ballots", ballots),
            ("Turnout", f"{100 * ballots / (eligible or 1):.1f}%")]
    if kind == "results":
        rows = [("Election summary", label, value, "") for label, value in base]
        for position, candidates, tied in results(election):
            rows.extend((position, name, votes, f"{percentage:.1f}%") for name, votes, percentage in candidates)
            if tied:
                rows.append((position, "Tie for first place", "", ""))
        return ("Section", "Metric / candidate", "Total", "Vote share"), rows
    return ("Metric", "Value"), [("Status", STATES[election.state]), *base,
                                ("Ballot positions", len(election.positions))]


def csv_text(values):
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    for row in values:
        writer.writerow(["'" + value if isinstance(value, str) and
                         (value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")))
                         else value for value in row])
    return "\ufeff" + out.getvalue()


def pdf_report(title, organization, context, headers, rows, footer):
    output = io.BytesIO()
    document = SimpleDocTemplate(output, title=title, author=organization.name, leftMargin=45, rightMargin=45,
                                 topMargin=48, bottomMargin=50)
    style = getSampleStyleSheet()
    body = ParagraphStyle("Cell", parent=style["BodyText"], textColor=colors.HexColor("#151b2b"),
                          fontSize=9, leading=13, alignment=TA_LEFT, spaceAfter=0)
    header = ParagraphStyle("HeadingCell", parent=body, textColor=colors.white, fontName="Helvetica-Bold")
    elements = []
    if organization.logo:
        logo = Image(io.BytesIO(organization.logo))
        ratio = min(65 / logo.imageWidth, 50 / logo.imageHeight)
        logo.drawWidth, logo.drawHeight, logo.hAlign = logo.imageWidth * ratio, logo.imageHeight * ratio, "LEFT"
        elements.append(logo)
    elements.extend([Paragraph(escape(organization.name), style["Heading3"]),
                     Paragraph(escape(title), style["Title"])])
    elements.extend(Paragraph(escape(line), style["BodyText"]) for line in context)
    elements.append(Spacer(1, 16))
    table_rows = [[Paragraph(escape(str(value)), header) for value in headers]]
    table_rows.extend([Paragraph(escape(str(value)), body) for value in row] for row in rows)
    table = LongTable(table_rows, colWidths=[document.width / len(headers)] * len(headers), repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#182439")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#edf7f5"), colors.white]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    elements.append(table)

    def page_footer(canvas, doc):
        canvas.setFillColor(colors.HexColor("#3e4e61"))
        canvas.setFont("Helvetica", 8)
        canvas.drawString(45, 31, footer[:100])
        canvas.drawRightString(doc.pagesize[0] - 45, 31, str(doc.page))

    document.build(elements, onFirstPage=page_footer, onLaterPages=page_footer)
    output.seek(0)
    return output
