"""Generate the two-page Pilot Pack PDF (docs/pilot_pack.pdf) using ReportLab."""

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

OUTPUT_PATH = Path(__file__).resolve().parent.parent / "docs" / "pilot_pack.pdf"

NAVY = colors.HexColor("#0F172A")
BLUE = colors.HexColor("#1D4ED8")
SLATE = colors.HexColor("#475569")
LIGHT_BG = colors.HexColor("#F8FAFC")
BLUE_BG = colors.HexColor("#EFF6FF")
AMBER_BG = colors.HexColor("#FFFBEB")
AMBER_BD = colors.HexColor("#F59E0B")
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
            fontSize=10.5,
            leading=13,
            textColor=NAVY,
            spaceBefore=6,
            spaceAfter=3,
        ),
        "body": ParagraphStyle(
            "body",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            leading=11.5,
            textColor=NAVY,
        ),
        "bullet": ParagraphStyle(
            "bullet",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.4,
            leading=11.2,
            leftIndent=10,
            firstLineIndent=-7,
            textColor=NAVY,
        ),
        "small_muted": ParagraphStyle(
            "small_muted",
            parent=base["Normal"],
            fontName="Helvetica-Oblique",
            fontSize=7.8,
            leading=10.2,
            textColor=SLATE,
        ),
        "th": ParagraphStyle(
            "th",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            textColor=colors.white,
        ),
        "td": ParagraphStyle(
            "td",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8,
            leading=10.5,
            textColor=NAVY,
        ),
        "metric_label": ParagraphStyle(
            "metric_label",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=7.5,
            leading=9.5,
            textColor=SLATE,
        ),
        "metric_val": ParagraphStyle(
            "metric_val",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=11,
            leading=13.5,
            textColor=NAVY,
        ),
    }


def _header_banner(s: dict[str, ParagraphStyle], page_label: str, title: str, subtitle: str) -> Table:
    content = [
        [Paragraph(f"SIMPO.AI · FIELD DISPATCH ROUTER  |  {page_label}", s["banner_kicker"])],
        [Paragraph(title, s["banner_title"])],
        [Paragraph(subtitle, s["banner_sub"])],
    ]
    tbl = Table(content, colWidths=[7.3 * inch])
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


def build_pdf(output_path: Path = OUTPUT_PATH) -> Path:
    """Create the exact two-page Pilot Pack PDF."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=letter,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.5 * inch,
        bottomMargin=0.5 * inch,
        title="Simpo.ai Field Dispatch Router - Pilot Pack",
        author="Simpo.ai FDE Candidate",
    )
    s = _styles()
    story = []

    # ---------------- PAGE 1: WORKFLOW & PILOT METRIC ----------------
    story.append(
        _header_banner(
            s,
            "PILOT PACK · PAGE 1 OF 2",
            "Workflow Design & 30-Day Pilot Metric",
            "Automated Field Dispatch for Appliance Repair (~50 daily requests, 10 technicians)",
        )
    )
    story.append(Spacer(1, 8))

    # Existing vs Automated Comparison Table
    story.append(Paragraph("1. Existing Manual Workflow vs. Proposed Automated Workflow", s["h2"]))
    wf_data = [
        [
            Paragraph("Existing Manual Workflow (Current State)", s["th"]),
            Paragraph("Proposed Automated Workflow (Simpo.ai Router)", s["th"]),
        ],
        [
            Paragraph(
                "1. Intake requests (~50/day) arrive in an unvalidated inbox.<br/>"
                "2. Manager checks spreadsheets for technician skills &amp; shifts.<br/>"
                "3. Manager checks calendars manually to avoid time conflicts.<br/>"
                "4. Manager estimates ZIP proximity and calls/texts technician.<br/>"
                "<b>Risk:</b> Multi-hour delays, double-booking errors, unlogged duplicates.",
                s["td"],
            ),
            Paragraph(
                "1. Webhook <b>POST /api/webhooks/repair-requests</b> validates JSON &amp; logs receipt.<br/>"
                "2. SQLite <b>BEGIN IMMEDIATE</b> lock prevents concurrent double-booking.<br/>"
                "3. Filters 10 technicians by skill, weekly shift window, and zero overlap.<br/>"
                "4. Ranks by mock Haversine ZIP distance, active workload, lowest ID.<br/>"
                "<b>Result:</b> Sub-second assignment in SQL or immediate manager alert.",
                s["td"],
            ),
        ],
    ]
    wf_table = Table(wf_data, colWidths=[3.65 * inch, 3.65 * inch])
    wf_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, 0), SLATE),
                ("BACKGROUND", (1, 0), (1, 0), BLUE),
                ("BACKGROUND", (0, 1), (-1, 1), LIGHT_BG),
                ("GRID", (0, 0), (-1, -1), 0.6, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(wf_table)
    story.append(Spacer(1, 7))

    # Main Exception-Handling Flow
    story.append(Paragraph("2. Main Exception-Handling Flow &amp; Input Reconciliation", s["h2"]))
    ex_data = [
        [
            Paragraph("Scenario", s["th"]),
            Paragraph("Router Behaviour &amp; SQL Locking", s["th"]),
            Paragraph("Final SQL Outcome", s["th"]),
        ],
        [
            Paragraph("<b>Normal Match</b>", s["td"]),
            Paragraph("Eligible tech ranked by distance -&gt; workload -&gt; lowest ID; assigned atomically.", s["td"]),
            Paragraph("<b>ASSIGNED</b>", s["td"]),
        ],
        [
            Paragraph("<b>No Match / Busy</b>", s["td"]),
            Paragraph("Zero skilled/available/free techs; saves diagnostic reason &amp; creates open manager alert.", s["td"]),
            Paragraph("<b>UNASSIGNED</b>", s["td"]),
        ],
        [
            Paragraph("<b>Competing Requests</b>", s["td"]),
            Paragraph("SQLite <i>BEGIN IMMEDIATE</i> serializes writers; 1st wins slot, 2nd falls back or queues.", s["td"]),
            Paragraph("<b>ASSIGNED</b> / <b>UNASSIGNED</b>", s["td"]),
        ],
        [
            Paragraph("<b>Duplicate Webhook</b>", s["td"]),
            Paragraph("Existing <i>external_request_id</i> detected; no new job created; linked to original job ID.", s["td"]),
            Paragraph("<b>MERGED_DUPLICATE</b>", s["td"]),
        ],
        [
            Paragraph("<b>Malformed / Invalid</b>", s["td"]),
            Paragraph("Returns HTTP 422 with field error; payload &amp; rejection reason still recorded in SQL.", s["td"]),
            Paragraph("<b>REJECTED</b>", s["td"]),
        ],
    ]
    ex_table = Table(ex_data, colWidths=[1.45 * inch, 4.3 * inch, 1.55 * inch])
    ex_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 4.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
            ]
        )
    )
    story.append(ex_table)
    story.append(Spacer(1, 4))
    story.append(
        Paragraph(
            "Reconciliation invariant verified on every request: "
            "<b>Total Incoming Requests = Assigned + Unassigned + Rejected + Merged Duplicates</b>.",
            s["small_muted"],
        )
    )
    story.append(Spacer(1, 7))

    # Pilot Metric
    story.append(Paragraph("3. Pilot Metric, Assumed Baseline, 30-Day Target &amp; Measurement Plan", s["h2"]))
    metric_cards = [
        [
            Paragraph(
                "<b>PRIMARY PILOT METRIC</b><br/>Avg time from request receipt to assignment",
                s["metric_label"],
            ),
            Paragraph(
                "<b>ASSUMED BASELINE*</b><br/><font size='12' color='#0F172A'><b>4 hours (240 min)</b></font>",
                s["metric_label"],
            ),
            Paragraph(
                "<b>30-DAY PILOT TARGET</b><br/><font size='12' color='#1D4ED8'><b>5 minutes (blended)</b></font>",
                s["metric_label"],
            ),
        ]
    ]
    m_table = Table(metric_cards, colWidths=[2.6 * inch, 2.35 * inch, 2.35 * inch])
    m_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), BLUE_BG),
                ("BOX", (0, 0), (-1, -1), 0.8, BLUE),
                ("LINEBEFORE", (1, 0), (1, 0), 0.6, BORDER),
                ("LINEBEFORE", (2, 0), (2, 0), 0.6, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
                ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    story.append(m_table)
    story.append(Spacer(1, 4))
    story.append(
        Paragraph(
            "*Baseline disclosure: The 4-hour baseline is an assumed benchmark from the assignment specification "
            "(not measured historical business data) and will be calibrated during Week 1 shadow logging if prior timestamps exist.",
            s["small_muted"],
        )
    )
    story.append(Spacer(1, 5))
    story.append(Paragraph("<b>How the Metric Will Be Measured in Production &amp; SQLite:</b>", s["body"]))
    for line in [
        "• <b>Receipt Timestamp (T0):</b> Recorded immediately in <i>request_events.received_at</i> (UTC) when the webhook arrives.",
        "• <b>Assignment Timestamp (T1):</b> Recorded in <i>jobs.assigned_at</i> upon auto-dispatch OR when a manager manually resolves an exception.",
        "• <b>SQL Calculation (GET /api/metrics):</b> <i>AVG((julianday(jobs.assigned_at) - julianday(request_events.received_at)) * 86400.0)</i> across all assigned jobs.",
        "• <b>Secondary Guardrails:</b> Track auto-assignment rate (target &gt; 80%), zero overlapping bookings, and 100% SQL input reconciliation.",
    ]:
        story.append(Paragraph(line, s["bullet"]))

    # ---------------- PAGE 2: FRONTLINE STAFF GUIDE ----------------
    story.append(PageBreak())
    story.append(
        _header_banner(
            s,
            "PILOT PACK · PAGE 2 OF 2",
            "Frontline Staff &amp; Dispatch Manager Guide",
            "Daily operating procedure for handling exception alerts, manual overrides, and escalations",
        )
    )
    story.append(Spacer(1, 8))

    story.append(Paragraph("1. How to Recognise an Unassigned Job", s["h2"]))
    for line in [
        "• Check the top KPI row on the dashboard: an amber count in <b>Unassigned Jobs</b> and <b>Open alerts</b> indicates pending items.",
        "• Scroll to the <b>Manager Exception Queue</b> panel. Each job requiring intervention has an amber left border and an <b>OPEN ALERT</b> badge.",
        "• In SQL/API terms, these correspond to <i>jobs.status = 'UNASSIGNED'</i> joined with <i>manager_alerts.status = 'OPEN'</i>.",
    ]:
        story.append(Paragraph(line, s["bullet"]))

    story.append(Paragraph("2. How to Read the Failure Reason", s["h2"]))
    reason_data = [
        [Paragraph("Failure Reason Pattern", s["th"]), Paragraph("What It Means", s["th"])],
        [
            Paragraph("<i>No active technician possesses required skill '...'</i>", s["td"]),
            Paragraph("None of the 10 active technicians hold the requested skill tag.", s["td"]),
        ],
        [
            Paragraph("<i>X technician(s) have skill '...', but 0 are scheduled...</i>", s["td"]),
            Paragraph("Skilled techs exist, but requested day/hours fall outside their recurring shifts.", s["td"]),
        ],
        [
            Paragraph("<i>X skilled and scheduled... Y already have overlapping jobs</i>", s["td"]),
            Paragraph("All qualified, on-shift technicians are already booked in that time window.", s["td"]),
        ],
        [
            Paragraph("<i>Customer ZIP '...' is not in the zip_centroids lookup table</i>", s["td"]),
            Paragraph("ZIP code is outside the configured service territory; distance cannot be computed.", s["td"]),
        ],
    ]
    r_table = Table(reason_data, colWidths=[3.25 * inch, 4.05 * inch])
    r_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 4.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
            ]
        )
    )
    story.append(r_table)

    story.append(Paragraph("3. What the Manager Should Check Before Assigning", s["h2"]))
    for line in [
        "• <b>Time Conflicts:</b> Inspect the dropdown options; technicians marked <i>[CONFLICT: busy slot]</i> are disabled to prevent double-booking.",
        "• <b>Proximity &amp; Workload:</b> Review each candidate's synthetic ZIP distance (km) and current active job count shown in the dropdown.",
        "• <b>Override Feasibility:</b> If the gap is off-shift or cross-skill, confirm by phone/radio that the technician accepts overtime or the appliance type.",
    ]:
        story.append(Paragraph(line, s["bullet"]))

    story.append(Paragraph("4. How to Manually Assign a Technician", s["h2"]))
    for line in [
        "1. Open the <b>Manager Exception Queue</b> card for the unassigned job.",
        "2. Select an available technician (without a time conflict) from the <b>Select technician</b> dropdown.",
        "3. Enter a short audit note (e.g., <i>\"Confirmed Sunday overtime with Tech #5\"</i>) in the optional note field.",
        "4. Click <b>Assign Technician</b>. The API executes <i>POST /api/manager/jobs/{job_id}/assign</i> inside a SQLite transaction, marks the job <b>ASSIGNED (MANUAL)</b>, resolves the alert, and updates reconciliation counts.",
    ]:
        story.append(Paragraph(line, s["bullet"]))

    story.append(Paragraph("5. How to Handle Duplicate Requests", s["h2"]))
    for line in [
        "• <b>Do not create a second manual job.</b> When an intake system retries the same <i>external_request_id</i>, the router automatically merges it as <b>MERGED_DUPLICATE</b> linked to the original <i>job_id</i>.",
        "• Check the <b>Webhook Audit Log</b> tab on the dashboard to confirm the linked original job ID and tell the customer their existing appointment remains active.",
    ]:
        story.append(Paragraph(line, s["bullet"]))

    story.append(Paragraph("6. When to Escalate", s["h2"]))
    esc_box = Table(
        [
            [
                Paragraph(
                    "<b>Escalate immediately to the Operations Lead / Engineering Support if:</b><br/>"
                    "• Any <b>UNASSIGNED</b> job stays open longer than <b>15 minutes</b> (risks breaching the 5-minute blended pilot target).<br/>"
                    "• Three or more requests fail in the same week for the same skill or weekend slot (shift roster update required).<br/>"
                    "• Customer ZIP is outside the Austin service area and needs a subcontractor dispatch.<br/>"
                    "• Multiple consecutive <b>REJECTED</b> events appear in the Webhook Audit Log (upstream partner payload schema error).",
                    s["td"],
                )
            ]
        ],
        colWidths=[7.3 * inch],
    )
    esc_box.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), AMBER_BG),
                ("BOX", (0, 0), (-1, -1), 0.9, AMBER_BD),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    story.append(esc_box)

    doc.build(story)
    return output_path


if __name__ == "__main__":
    generated = build_pdf()
    print(f"Generated {generated}")
