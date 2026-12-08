"""Generate a simple, detailed execution and UI interaction guide PDF (docs/user_guide.pdf)."""

from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

OUTPUT_PATH = Path(__file__).resolve().parent.parent / "docs" / "user_guide.pdf"

NAVY = colors.HexColor("#0F172A")
BLUE = colors.HexColor("#1D4ED8")
SLATE = colors.HexColor("#475569")
LIGHT_BG = colors.HexColor("#F8FAFC")
BLUE_BG = colors.HexColor("#EFF6FF")
CODE_BG = colors.HexColor("#F1F5F9")
BORDER = colors.HexColor("#CBD5E1")


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "banner_kicker": ParagraphStyle(
            "banner_kicker",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#93C5FD"),
        ),
        "banner_title": ParagraphStyle(
            "banner_title",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=15,
            leading=18,
            textColor=colors.white,
        ),
        "banner_sub": ParagraphStyle(
            "banner_sub",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#E2E8F0"),
        ),
        "h2": ParagraphStyle(
            "h2",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=11,
            leading=14,
            textColor=NAVY,
            spaceBefore=8,
            spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "body",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.8,
            leading=12,
            textColor=NAVY,
        ),
        "bullet": ParagraphStyle(
            "bullet",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.6,
            leading=11.8,
            leftIndent=12,
            firstLineIndent=-8,
            textColor=NAVY,
            spaceAfter=2,
        ),
        "code": ParagraphStyle(
            "code",
            parent=base["Normal"],
            fontName="Courier",
            fontSize=7.8,
            leading=10.5,
            textColor=NAVY,
        ),
        "th": ParagraphStyle(
            "th",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.2,
            leading=10.5,
            textColor=colors.white,
        ),
        "td": ParagraphStyle(
            "td",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.2,
            leading=10.8,
            textColor=NAVY,
        ),
    }


def _banner(s: dict[str, ParagraphStyle], kicker: str, title: str, subtitle: str) -> Table:
    tbl = Table(
        [
            [Paragraph(kicker, s["banner_kicker"])],
            [Paragraph(title, s["banner_title"])],
            [Paragraph(subtitle, s["banner_sub"])],
        ],
        colWidths=[7.3 * inch],
    )
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), NAVY),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                ("TOPPADDING", (0, 0), (0, 0), 8),
                ("TOPPADDING", (0, 1), (0, 1), 2),
                ("TOPPADDING", (0, 2), (0, 2), 2),
                ("BOTTOMPADDING", (0, 2), (0, 2), 8),
                ("BOTTOMPADDING", (0, 0), (0, 1), 0),
            ]
        )
    )
    return tbl


def _code_box(s: dict[str, ParagraphStyle], lines: list[str]) -> Table:
    text = "<br/>".join(lines)
    tbl = Table([[Paragraph(text, s["code"])]], colWidths=[7.3 * inch])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), CODE_BG),
                ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
                ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return tbl


def build_pdf(output_path: Path = OUTPUT_PATH) -> Path:
    """Build docs/user_guide.pdf."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=letter,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.5 * inch,
        bottomMargin=0.5 * inch,
        title="Simpo.ai Field Dispatch Router - Execution & UI Guide",
        author="Simpo.ai FDE Project",
    )
    s = _styles()
    story = []

    # ---------------- PAGE 1: HOW TO EXECUTE ----------------
    story.append(
        _banner(
            s,
            "SIMPO.AI · FIELD DISPATCH ROUTER  |  USER & EXECUTION GUIDE",
            "How to Execute & Test the Project",
            "Step-by-step setup, server startup, automated testing, and sample webhook commands (Windows PowerShell)",
        )
    )
    story.append(Spacer(1, 8))

    story.append(Paragraph("1. Start the Application (Clean Startup)", s["h2"]))
    story.append(
        Paragraph(
            "Open PowerShell in the project folder (<b>d:\\Education\\simpo</b>). "
            "The virtual environment (<b>.venv</b>) is already configured. Run:",
            s["body"],
        )
    )
    story.append(Spacer(1, 4))
    story.append(
        _code_box(
            s,
            [
                ".\\.venv\\Scripts\\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000",
            ],
        )
    )
    story.append(Spacer(1, 5))
    for line in [
        "• On startup, SQLite automatically creates <b>dispatch_router.db</b>, applies <i>sql/schema.sql</i>, and seeds 10 technicians + 12 mock Austin ZIP centroids.",
        "• Open the live dashboard in your browser: <b>http://127.0.0.1:8000</b>",
        "• Open interactive Swagger API docs: <b>http://127.0.0.1:8000/docs</b>",
        "• To reset the database to zero jobs/requests, stop the server (Ctrl+C), delete <i>dispatch_router.db*</i>, and start it again.",
    ]:
        story.append(Paragraph(line, s["bullet"]))

    story.append(Paragraph("2. Run the Automated Test Suite", s["h2"]))
    story.append(
        _code_box(
            s,
            [
                ".\\.venv\\Scripts\\python.exe -m pytest -v",
            ],
        )
    )
    story.append(Spacer(1, 4))
    story.append(
        Paragraph(
            "Runs 13 isolated tests covering proximity ranking, tie-breakers, skill/shift mismatches, "
            "overlapping slots, duplicate merging, invalid JSON rejection, concurrent races, manual assignment, and SQL reconciliation.",
            s["body"],
        )
    )

    story.append(Paragraph("3. Send Sample Requests to See Live UI Updates", s["h2"]))
    story.append(
        Paragraph(
            "With the server running in Terminal 1, open Terminal 2 and send the sample JSON payloads:",
            s["body"],
        )
    )
    story.append(Spacer(1, 4))
    story.append(
        _code_box(
            s,
            [
                "# Case A: Normal assignment (auto-assigns Tech #2 Carlos Mendez)",
                "curl.exe -s -X POST http://127.0.0.1:8000/api/webhooks/repair-requests -H \"Content-Type: application/json\" --data-binary \"@sample_inputs/normal_request.json\"",
                "",
                "# Case B: No matching technician (creates UNASSIGNED job + Manager Alert)",
                "curl.exe -s -X POST http://127.0.0.1:8000/api/webhooks/repair-requests -H \"Content-Type: application/json\" --data-binary \"@sample_inputs/no_match_request.json\"",
                "",
                "# Case D: Duplicate request (resend normal_request.json -> MERGED_DUPLICATE)",
                "curl.exe -s -X POST http://127.0.0.1:8000/api/webhooks/repair-requests -H \"Content-Type: application/json\" --data-binary \"@sample_inputs/normal_request.json\"",
                "",
                "# Case E: Invalid request (returns 422 -> logged as REJECTED)",
                "curl.exe -s -X POST http://127.0.0.1:8000/api/webhooks/repair-requests -H \"Content-Type: application/json\" --data-binary \"@sample_inputs/invalid_request.json\"",
            ],
        )
    )

    # ---------------- PAGE 2: HOW TO INTERACT WITH THE UI ----------------
    story.append(PageBreak())
    story.append(
        _banner(
            s,
            "SIMPO.AI · FIELD DISPATCH ROUTER  |  UI INTERACTION GUIDE",
            "How to Interact with the Dashboard UI",
            "Visual walkthrough of every panel, button, tab, and manual dispatch control at http://127.0.0.1:8000",
        )
    )
    story.append(Spacer(1, 8))

    ui_sections = [
        [
            Paragraph("UI Section", s["th"]),
            Paragraph("What It Shows & How to Interact", s["th"]),
        ],
        [
            Paragraph("<b>1. Top Bar</b>", s["td"]),
            Paragraph(
                "• <b>API Healthy · 10 Techs</b> badge confirms SQLite connectivity (<i>GET /health</i>).<br/>"
                "• Click <b>Refresh Data</b> at any time after sending webhooks to pull the latest SQL state.<br/>"
                "• Click <b>API Docs</b> to open Swagger UI (<i>/docs</i>) for testing endpoints directly in browser.",
                s["td"],
            ),
        ],
        [
            Paragraph("<b>2. KPI &amp; Reconciliation</b>", s["td"]),
            Paragraph(
                "• Five live cards: <b>Total Incoming</b>, <b>Assigned</b> (Auto vs. Manual), <b>Unassigned</b> (Open alerts), <b>Rejected</b>, and <b>Merged Duplicates</b>.<br/>"
                "• <b>SQL Outcome Reconciliation Proof</b> displays the live equation and <b>RECONCILED</b> badge.<br/>"
                "• <b>Pilot Metric</b> compares measured avg time-to-assignment against the 5-min target (and assumed 4-hr baseline).",
                s["td"],
            ),
        ],
        [
            Paragraph("<b>3. Manager Exception Queue</b>", s["td"]),
            Paragraph(
                "• Displays every <b>UNASSIGNED</b> job with an amber card, <b>OPEN ALERT</b> badge, and exact <b>Failure Reason</b>.<br/>"
                "• <b>To manually assign:</b> open the <i>Select technician...</i> dropdown (busy technicians are disabled with <i>[CONFLICT: busy slot]</i>), "
                "optionally type an override note, and click <b>Assign Technician</b>.<br/>"
                "• The job moves to Assigned, the alert closes, and reconciliation updates automatically.",
                s["td"],
            ),
        ],
        [
            Paragraph("<b>4. Jobs &amp; Request Audit Log</b>", s["td"]),
            Paragraph(
                "• Use the three tabs to switch views:<br/>"
                "  - <b>Assigned Jobs:</b> Shows technician, method (<i>AUTO</i>/<i>MANUAL</i>), mock km distance, and decision reason.<br/>"
                "  - <b>All Jobs:</b> Shows both assigned and unassigned jobs.<br/>"
                "  - <b>Webhook Audit Log:</b> Shows every raw HTTP receipt, including <i>REJECTED</i> and <i>MERGED_DUPLICATE</i> events.",
                s["td"],
            ),
        ],
        [
            Paragraph("<b>5. Technician Roster</b>", s["td"]),
            Paragraph(
                "• Lists all 10 seeded Austin technicians with home ZIP, current <b>Workload</b> count, skill tags, "
                "recurring weekly shift hours, and currently booked appointment slots.",
                s["td"],
            ),
        ],
    ]

    ui_tbl = Table(ui_sections, colWidths=[1.8 * inch, 5.5 * inch])
    ui_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), BLUE),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
                ("GRID", (0, 0), (-1, -1), 0.6, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(ui_tbl)
    story.append(Spacer(1, 10))

    tip_box = Table(
        [
            [
                Paragraph(
                    "<b>Quick Tip — Testing via Swagger UI (/docs) Without Terminal:</b><br/>"
                    "Click <b>API Docs</b> in the top-right of the dashboard, expand <b>POST /api/webhooks/repair-requests</b>, "
                    "click <b>Try it out</b>, paste any JSON from <i>sample_inputs/</i>, and click <b>Execute</b>. "
                    "Then return to the dashboard tab and click <b>Refresh Data</b>.",
                    s["td"],
                )
            ]
        ],
        colWidths=[7.3 * inch],
    )
    tip_box.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), BLUE_BG),
                ("BOX", (0, 0), (-1, -1), 0.8, BLUE),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    story.append(tip_box)

    doc.build(story)
    return output_path


if __name__ == "__main__":
    out = build_pdf()
    print(f"Generated {out}")
