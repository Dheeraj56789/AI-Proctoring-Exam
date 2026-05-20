import json
from datetime import datetime
from typing import List
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
import os

# ─── REPORTING MODULE ────────────────────────────────────────────────────────
# This module compiles visual data collected during an interview session into:
# 1. A structured JSON report (easy to parse or ingest into secondary analytic systems).
# 2. A professionally formatted, printable PDF audit report generated dynamically
#    using ReportLab.

def build_json_report(session, gaze_events, alerts) -> dict:
    """
    Assembles all raw session metrics, gaze directions, and visual alerts into a dictionary format
    designed for JSON serialization and download.
    """
    # Calculate total session duration by subtracting start_time from end_time.
    duration = ""
    if session.end_time and session.start_time:
        diff = (session.end_time - session.start_time).total_seconds()
        h = int(diff // 3600)
        m = int((diff % 3600) // 60)
        s = int(diff % 60)
        duration = f"{h:02d}:{m:02d}:{s:02d}"

    # Standardize and format alert metadata logs.
    events_data = []
    for a in alerts:
        events_data.append({
            "time": a.timestamp.strftime("%H:%M:%S") if a.timestamp else "",
            "type": a.alert_type,
            "severity": a.severity,
            "description": a.description,
            "screenshot": a.screenshot_path,
        })

    # Standardize high-frequency gaze directions logs.
    gaze_log = []
    for g in gaze_events:
        gaze_log.append({
            "timestamp": g.timestamp.isoformat() if g.timestamp else "",
            "direction": g.gaze_direction,
            "confidence": g.confidence,
            "flagged": g.flagged,
        })

    # Pack metrics into a top-level dictionary.
    return {
        "session_id": f"INT-{session.id:04d}",
        "candidate": session.candidate_name,
        "start_time": session.start_time.isoformat() if session.start_time else None,
        "end_time": session.end_time.isoformat() if session.end_time else None,
        "duration": duration,
        "risk_score": session.risk_score,
        "verdict": session.verdict,
        "events": events_data,
        "gaze_log": gaze_log,
    }


def build_pdf_report(session, gaze_events, alerts, output_path: str):
    """
    Generates a beautifully typeset, professional A4 PDF assessment report dynamically.
    Uses ReportLab's PLATYPUS framework (Page Layout and Typography Using Scripts) to flow 
    elements sequentially.
    
    Parameters:
    - session: The database Session model instance.
    - gaze_events: List of historical gaze events.
    - alerts: List of visual proctoring violations.
    - output_path (str): File destination where the PDF binary should be compiled.
    """
    # Initialize the PDF template. Standard A4 size, with a 2cm margin on all sides.
    doc = SimpleDocTemplate(output_path, pagesize=A4, topMargin=2 * cm, bottomMargin=2 * cm)
    
    # Retrieve the default styles registry.
    styles = getSampleStyleSheet()
    
    # The 'story' list holds the sequential flowing elements (Paragraphs, Tables, Spacers, Images).
    story = []

    # ── 1. REPORT HEADER & VERDICT ───────────────────────────────────────────
    # We define a custom title style. Using a harmonious brand primary purple (#4c1d95).
    title_style = ParagraphStyle(
        "Title", 
        fontSize=18, 
        spaceAfter=12, 
        textColor=colors.HexColor("#4c1d95"), 
        fontName="Helvetica-Bold"
    )
    story.append(Paragraph("AI Interview Proctoring Report", title_style))

    # Standard body subheadings.
    sub_style = ParagraphStyle("Sub", fontSize=11, spaceAfter=6, textColor=colors.HexColor("#475569"))
    story.append(Paragraph(f"Candidate: <b>{session.candidate_name}</b>", sub_style))
    story.append(Paragraph(f"Session ID: INT-{session.id:04d}", sub_style))
    story.append(Paragraph(f"Start Time: {session.start_time.strftime('%Y-%m-%d %H:%M:%S') if session.start_time else 'N/A'}", sub_style))
    story.append(Paragraph(f"End Time: {session.end_time.strftime('%Y-%m-%d %H:%M:%S') if session.end_time else 'Ongoing'}", sub_style))

    # Determine dynamic HTML-font color depending on risk severity.
    # Green = Trusted, Orange = Suspicious, Red = High Risk
    verdict_color = "#16a34a" if session.verdict == "TRUSTED" else ("#d97706" if session.verdict == "SUSPICIOUS" else "#dc2626")
    story.append(Paragraph(f"Risk Score: <b>{session.risk_score:.1f}%</b>", sub_style))
    story.append(Paragraph(f"Verdict: <font color='{verdict_color}'><b>{session.verdict}</b></font>", sub_style))
    
    # Vertical separation
    story.append(Spacer(1, 0.5 * cm))

    # ── 2. SUMMARY STATISTICS TABLE ──────────────────────────────────────────
    # Section Heading
    h2_style = ParagraphStyle("H2", fontSize=13, spaceAfter=6, fontName="Helvetica-Bold", textColor=colors.HexColor("#4c1d95"))
    story.append(Paragraph("Summary Statistics", h2_style))

    # Count specific violation events.
    gaze_off_count = sum(1 for a in alerts if a.alert_type == "GAZE_OFF")
    multi_face_count = sum(1 for a in alerts if a.alert_type == "MULTIPLE_FACES")
    no_face_count = sum(1 for a in alerts if a.alert_type == "NO_FACE")

    # Define layout table contents.
    stats_data = [
        ["Metric", "Value"],
        ["Total Alerts", str(len(alerts))],
        ["Gaze Off Events", str(gaze_off_count)],
        ["Multiple Faces Detected", str(multi_face_count)],
        ["No Face Detected", str(no_face_count)],
        ["Total Gaze Records", str(len(gaze_events))],
    ]
    
    # Create Table element. ColWidths totals 16cm (fitting perfectly on A4 print width).
    stats_table = Table(stats_data, colWidths=[10 * cm, 6 * cm])
    
    # Configure Table Styles: Background coloring, text alignments, padding, grid meshes.
    stats_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4c1d95")), # Primary purple header
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#f3e8ff"), colors.white]), # Alternating rows
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e9d5ff")), # Light purple borders
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(stats_table)
    story.append(Spacer(1, 0.5 * cm))

    # ── 3. ALERT TIMELINE TABLE ──────────────────────────────────────────────
    if alerts:
        story.append(Paragraph("Alert Timeline", h2_style))
        
        # Table Header
        alert_data = [["Time", "Type", "Severity", "Description"]]
        
        # Populate table rows. Truncate long descriptions to prevent text clipping.
        for a in alerts:
            t = a.timestamp.strftime("%H:%M:%S") if a.timestamp else ""
            alert_data.append([t, a.alert_type or "", a.severity or "", (a.description or "")[:60]])

        # Create alert timeline table structure.
        alert_table = Table(alert_data, colWidths=[3 * cm, 4.5 * cm, 3 * cm, 8 * cm])
        
        # Custom background color mappings depending on alert severity level.
        # Red = High, Yellow = Medium, Green = Low
        sev_colors = {"HIGH": colors.HexColor("#fee2e2"), "MEDIUM": colors.HexColor("#fef9c3"), "LOW": colors.HexColor("#dcfce7")}
        
        style_cmds = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4c1d95")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e9d5ff")),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("PADDING", (0, 0), (-1, -1), 5),
        ]
        
        # Iteratively apply custom colored background commands to rows depending on alert severity.
        for i, a in enumerate(alerts, 1):
            bg = sev_colors.get(a.severity, colors.white)
            style_cmds.append(("BACKGROUND", (0, i), (-1, i), bg))
            
        alert_table.setStyle(TableStyle(style_cmds))
        story.append(alert_table)
        story.append(Spacer(1, 0.5 * cm))

    # ── 4. SUSPICIOUS MOMENT SCREENSHOTS ─────────────────────────────────────
    # Extract existing screenshot images from the database alerts.
    screenshot_paths = [a.screenshot_path for a in alerts if a.screenshot_path and os.path.exists(a.screenshot_path)]
    
    if screenshot_paths:
        story.append(Paragraph("Suspicious Moment Screenshots", h2_style))
        
        # Render up to the first 6 screenshots to avoid creating an excessively long PDF.
        for sp in screenshot_paths[:6]:
            try:
                # Load the screenshot image and scale it cleanly to fit standard page columns.
                img = Image(sp, width=8 * cm, height=5 * cm)
                story.append(img)
                story.append(Spacer(1, 0.3 * cm))
            except Exception:
                # Silently bypass corrupted image reading to allow report building to finish
                pass

    # Compile the final document (generates the output PDF binary file)
    doc.build(story)
    return output_path

