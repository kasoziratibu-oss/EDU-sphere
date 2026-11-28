from io import BytesIO
import re
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, Table, TableStyle
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import simpleSplit
import pandas as pd

from school_app.services.school_logos import school_logo_path


def _currency(value):
    return f"UGX {float(value or 0):,.0f}"


def _school_details(school):
    first_line = [
        getattr(school, "address", None),
        f"P.O. Box {school.po_box}" if getattr(school, "po_box", None) else None,
        getattr(school, "district", None),
        getattr(school, "phone", None),
        getattr(school, "email", None),
    ]
    second_line = [
        f"Registration No. {school.registration_number}"
        if getattr(school, "registration_number", None) else None,
        f"UNEB Centre No. {school.uneb_center_number}"
        if getattr(school, "uneb_center_number", None) else None,
    ]
    return (
        "  |  ".join(value for value in first_line if value),
        "  |  ".join(value for value in second_line if value),
    )


def _draw_school_header(c, school, title, height):
    width, page_height = A4
    c.setFillColor(colors.HexColor("#153B66"))
    c.rect(0, page_height - height, width, height, fill=1, stroke=0)
    logo = school_logo_path(school)
    if logo:
        c.drawImage(
            str(logo), 14 * mm, page_height - height + 5 * mm,
            width=24 * mm, height=24 * mm, preserveAspectRatio=True,
            anchor="c", mask="auto",
        )
    text_x = 43 * mm if logo else 18 * mm
    text_width = width - text_x - 14 * mm
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 16)
    school_name = simpleSplit(school.name, "Helvetica-Bold", 16, text_width)
    c.drawString(text_x, page_height - 13 * mm, school_name[0] if school_name else school.name)
    c.setFont("Helvetica", 7.5)
    first_line, second_line = _school_details(school)
    y = page_height - 20 * mm
    for line in simpleSplit(first_line, "Helvetica", 7.5, text_width)[:2]:
        c.drawString(text_x, y, line)
        y -= 3.5 * mm
    if second_line:
        for line in simpleSplit(second_line, "Helvetica", 7.5, text_width)[:1]:
            c.drawString(text_x, y, line)
            y -= 3.5 * mm
    c.setFont("Helvetica-Bold", 9.5)
    c.drawCentredString(width / 2, page_height - height + 4 * mm, title.upper())


def receipt_pdf(school, student, payment, balance, year_name=None, term_name=None):
    buffer = BytesIO(); c = canvas.Canvas(buffer, pagesize=A4)
    w, h = A4
    _draw_school_header(c, school, "Official School Fees Receipt", 48 * mm)
    y = h - 67 * mm
    fields = [("Receipt number", payment.receipt_no), ("Date", payment.created_at.strftime("%d %b %Y %H:%M")),
              ("Student", student.full_name), ("Admission number", student.admission_no),
              ("Term / academic year", f"{term_name or payment.term_id} / {year_name or payment.year_id}"),
              ("Payment method", payment.method), ("Reference", payment.reference or "—")]
    for label, value in fields:
        c.setFillColor(colors.HexColor("#667085")); c.setFont("Helvetica-Bold", 9); c.drawString(20*mm, y, label.upper())
        c.setFillColor(colors.HexColor("#172B4D")); c.setFont("Helvetica", 10); c.drawString(82*mm, y, str(value)[:80])
        y -= 11*mm
    c.setFillColor(colors.HexColor("#EAF2FB")); c.roundRect(20*mm, y-25*mm, 170*mm, 32*mm, 4*mm, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#153B66")); c.setFont("Helvetica-Bold", 11); c.drawString(27*mm, y-5*mm, "AMOUNT RECEIVED")
    c.setFont("Helvetica-Bold", 19); c.drawString(27*mm, y-17*mm, _currency(payment.amount))
    c.setFont("Helvetica", 9); c.drawRightString(182*mm, y-17*mm, f"Balance after this payment: {_currency(balance)}")
    c.setFillColor(colors.HexColor("#667085")); c.setFont("Helvetica", 9)
    c.drawString(20*mm, 34*mm, "Thank you. Please retain this receipt for your records.")
    c.drawString(20*mm, 25*mm, "Received by: __________________________")
    c.drawRightString(190*mm, 25*mm, "Authorised stamp")
    c.save(); buffer.seek(0); return buffer.getvalue()


def report_card_pdf(
    school,
    student,
    year_name,
    term_name,
    rows,
    report_type="End of Term Progress Report",
    comments="",
    photo_path=None,
    *,
    class_name=None,
    class_level=None,
    class_position=None,
    class_size=None,
    fee_balance=None,
):
    report = {
        "student": student,
        "year_name": year_name,
        "term_name": term_name,
        "rows": rows,
        "report_type": report_type,
        "comments": comments,
        "photo_path": photo_path,
        "class_name": class_name,
        "class_level": class_level,
        "class_position": class_position,
        "class_size": class_size,
        "fee_balance": fee_balance,
    }
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    _draw_report_page(c, school, report)
    c.save()
    buffer.seek(0)
    return buffer.getvalue()


def report_cards_pdf(school, reports):
    if not reports:
        raise ValueError("Select at least one student to generate bulk reports.")
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    for index, report in enumerate(reports):
        _draw_report_page(c, school, report)
        if index < len(reports) - 1:
            c.showPage()
    c.save()
    buffer.seek(0)
    return buffer.getvalue()


def _draw_report_page(c, school, report):
    w, h = A4
    student = report["student"]
    rows = report["rows"]
    report_type = report.get("report_type", "End of Term Progress Report")
    class_name = report.get("class_name") or "—"
    class_level = (report.get("class_level") or "").casefold()
    class_match = re.search(r"\bS\.?\s*([1-6])\b", class_name, re.IGNORECASE)
    class_number = int(class_match.group(1)) if class_match else None
    is_lower_secondary = "lower secondary" in class_level or (class_number is not None and class_number <= 4)
    is_upper_secondary = "upper secondary" in class_level or (class_number is not None and class_number >= 5)

    _draw_school_header(c, school, report_type, 43 * mm)
    y = h - 54 * mm
    c.setFillColor(colors.HexColor("#172B4D"))
    c.setFont("Helvetica-Bold", 9)
    c.drawString(18 * mm, y, f"STUDENT: {student.full_name}")
    c.drawString(112 * mm, y, f"ADMISSION NO: {student.admission_no}")
    y -= 7 * mm
    c.setFont("Helvetica", 9)
    c.drawString(18 * mm, y, f"CLASS: {class_name}")
    c.drawString(112 * mm, y, f"GENDER: {getattr(student, 'gender', None) or '—'}")
    y -= 7 * mm
    c.drawString(18 * mm, y, f"ACADEMIC YEAR: {report.get('year_name') or '—'}")
    c.drawString(112 * mm, y, f"TERM: {report.get('term_name') or '—'}")
    y -= 7 * mm
    position = report.get("class_position")
    class_size = report.get("class_size")
    if is_lower_secondary and position and class_size:
        c.setFont("Helvetica-Bold", 9)
        c.drawString(18 * mm, y, f"CLASS POSITION (AVG.): {position} OF {class_size}")
        y -= 5 * mm
    photo_path = report.get("photo_path")
    if photo_path:
        c.drawImage(
            str(photo_path), w - 39 * mm, h - 76 * mm,
            width=20 * mm, height=26 * mm, preserveAspectRatio=True,
            anchor="c", mask="auto",
        )
    y -= 3 * mm

    paragraph_style = ParagraphStyle(
        "report_cell", fontName="Helvetica", fontSize=7.5, leading=9,
    )
    header_style = ParagraphStyle(
        "report_header", fontName="Helvetica-Bold", fontSize=7, leading=8,
        textColor=colors.white, alignment=1,
    )
    if is_lower_secondary or is_upper_secondary:
        score_key = (
            "Midterm" if "midterm" in report_type.casefold()
            else "BOT" if "beginning" in report_type.casefold()
            else "EOT"
        )
        score_label = {"BOT": "BOT SCORE", "Midterm": "MIDTERM SCORE", "EOT": "EOT SCORE"}[score_key]
        data = [[
            Paragraph("SUBJECT", header_style),
            Paragraph(escape(score_label), header_style),
            Paragraph("ACHIEVEMENT" if is_lower_secondary else "GRADE", header_style),
            Paragraph("TEACHER INITIALS", header_style),
        ]]
        for row in rows:
            grade_text = str(row.get("grade", "—"))
            if is_lower_secondary and row.get("grade_descriptor"):
                grade_text += f" — {row['grade_descriptor']}"
            subject_text = str(row.get("subject", ""))
            if row.get("category") and row["category"] != "Other":
                subject_text += f" ({row['category']})"
            data.append([
                Paragraph(escape(subject_text), paragraph_style),
                _fmt(row.get(score_key)),
                Paragraph(escape(grade_text), paragraph_style),
                str(row.get("teacher_initials") or "—"),
            ])
        widths = [76 * mm, 28 * mm, 48 * mm, 22 * mm]
    else:
        data = [[
            Paragraph("SUBJECT", header_style),
            Paragraph("BOT", header_style),
            Paragraph("MIDTERM", header_style),
            Paragraph("EOT", header_style),
            Paragraph("FINAL", header_style),
            Paragraph("GRADE", header_style),
        ]]
        for row in rows:
            subject_text = str(row.get("subject", ""))
            if row.get("category") and row["category"] != "Other":
                subject_text += f" ({row['category']})"
            data.append([
                Paragraph(escape(subject_text), paragraph_style),
                _fmt(row.get("BOT")),
                _fmt(row.get("Midterm")),
                _fmt(row.get("EOT")),
                _fmt(row.get("final")),
                str(row.get("grade", "—")),
            ])
        widths = [58 * mm, 20 * mm, 27 * mm, 20 * mm, 27 * mm, 22 * mm]
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#153B66")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("GRID", (0, 0), (-1, -1), .35, colors.HexColor("#D7DFE8")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F5F8FC")]),
        ("ALIGN", (1, 1), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    _, table_height = table.wrapOn(c, w - 36 * mm, h)
    table.drawOn(c, 18 * mm, y - table_height)
    y -= table_height + 7 * mm
    if not rows:
        c.setFillColor(colors.HexColor("#667085"))
        c.setFont("Helvetica-Oblique", 8)
        c.drawString(18 * mm, y, "No confirmed marks are recorded for this reporting period.")
        y -= 6 * mm

    selected_scores = [
        row.get(
            "Midterm" if "midterm" in report_type.casefold()
            else "BOT" if "beginning" in report_type.casefold()
            else "EOT" if is_lower_secondary or is_upper_secondary
            else "final"
        )
        for row in rows
    ]
    available = [float(score) for score in selected_scores if score is not None]
    summary_parts = []
    if available:
        summary_parts.append(f"Average: {sum(available) / len(available):.1f}%")
    if report.get("fee_balance") is not None:
        summary_parts.append(f"Fee balance: {_currency(report['fee_balance'])}")
    if summary_parts:
        c.setFillColor(colors.HexColor("#153B66"))
        c.setFont("Helvetica-Bold", 9)
        c.drawString(18 * mm, y, "  |  ".join(summary_parts))
        y -= 7 * mm
    if is_upper_secondary:
        c.setFont("Helvetica", 7.5)
        c.setFillColor(colors.HexColor("#667085"))
        c.drawString(18 * mm, y, "UACE points are not calculated; this report shows individual-paper marks.")
        y -= 6 * mm

    subject_comments = [
        row for row in rows if str(row.get("teacher_comment") or "").strip()
    ][:3]
    if subject_comments and y > 36 * mm:
        c.setFillColor(colors.HexColor("#172B4D"))
        c.setFont("Helvetica-Bold", 8)
        c.drawString(18 * mm, y, "SUBJECT TEACHER COMMENTS")
        y -= 5 * mm
        c.setFont("Helvetica", 7.5)
        for row in subject_comments:
            text = f"{row.get('subject', 'Subject')}: {str(row['teacher_comment']).strip()}"
            for line in simpleSplit(text, "Helvetica", 7.5, w - 36 * mm)[:2]:
                if y < 31 * mm:
                    break
                c.drawString(18 * mm, y, line)
                y -= 4 * mm
            y -= 1 * mm

    if y > 37 * mm:
        c.setFillColor(colors.HexColor("#172B4D"))
        c.setFont("Helvetica-Bold", 8.5)
        c.drawString(18 * mm, y, "CLASS TEACHER'S COMMENT")
        y -= 5 * mm
        c.setFont("Helvetica", 8)
        for line in simpleSplit(report.get("comments") or "", "Helvetica", 8, w - 36 * mm)[:3]:
            c.drawString(18 * mm, y, line)
            y -= 4.5 * mm

    c.setStrokeColor(colors.HexColor("#667085"))
    c.line(18 * mm, 25 * mm, 83 * mm, 25 * mm)
    c.line(124 * mm, 25 * mm, 190 * mm, 25 * mm)
    c.setFillColor(colors.HexColor("#667085"))
    c.setFont("Helvetica", 7)
    c.drawCentredString(50 * mm, 21 * mm, "CLASS TEACHER")
    c.drawCentredString(157 * mm, 21 * mm, "HEADTEACHER / SCHOOL STAMP")
    c.drawCentredString(w / 2, 13 * mm, "This report card must be stamped by the school to be valid.")


def _fmt(value):
    return "—" if value is None else f"{float(value):.1f}"


def dataframe_excel_bytes(df: pd.DataFrame, sheet_name="Data"):
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name=sheet_name[:31])
        ws = writer.book[sheet_name[:31]]
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for column_cells in ws.columns:
            max_length = max(len(str(cell.value or "")) for cell in column_cells[:200])
            ws.column_dimensions[column_cells[0].column_letter].width = min(max(max_length + 2, 12), 40)
    buffer.seek(0); return buffer.getvalue()
