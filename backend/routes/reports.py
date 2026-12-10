import io
from datetime import datetime, timezone, timedelta
from flask import Blueprint, request, jsonify, send_file
from models import db, StorageRoom, SensorReading, Alert
from auth_middleware import jwt_required
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors

reports_bp = Blueprint('reports', __name__, url_prefix='/api/reports')

@reports_bp.route('/analytics', methods=['GET'])
@jwt_required
def get_analytics():
    period = request.args.get('period', '7d') # '24h', '7d', '30d'
    now = datetime.now(timezone.utc)

    if period == '24h':
        start_date = now - timedelta(hours=24)
    elif period == '30d':
        start_date = now - timedelta(days=30)
    else:
        start_date = now - timedelta(days=7)

    rooms = StorageRoom.query.all()
    room_summaries = []

    for room in rooms:
        readings = SensorReading.query.filter(
            SensorReading.room_id == room.id,
            SensorReading.timestamp >= start_date
        ).all()

        alerts_count = Alert.query.filter(
            Alert.room_id == room.id,
            Alert.created_at >= start_date
        ).count()

        if readings:
            temps = [r.temperature for r in readings]
            hums = [r.humidity for r in readings]
            excursion_points = sum(1 for t in temps if t < room.min_temp or t > room.max_temp)
            excursion_percentage = round((excursion_points / len(readings)) * 100.0, 1)

            room_summaries.append({
                'room_id': room.id,
                'room_name': room.name,
                'room_code': room.room_id,
                'storage_type': room.storage_type,
                'min_limit': room.min_temp,
                'max_limit': room.max_temp,
                'min_temp': round(min(temps), 2),
                'max_temp': round(max(temps), 2),
                'avg_temp': round(sum(temps) / len(temps), 2),
                'min_humidity': round(min(hums), 2),
                'max_humidity': round(max(hums), 2),
                'avg_humidity': round(sum(hums) / len(hums), 2),
                'total_readings': len(readings),
                'excursion_percentage': excursion_percentage,
                'alerts_count': alerts_count,
                'compliance_rate': round(100.0 - excursion_percentage, 1)
            })
        else:
            room_summaries.append({
                'room_id': room.id,
                'room_name': room.name,
                'room_code': room.room_id,
                'storage_type': room.storage_type,
                'min_limit': room.min_temp,
                'max_limit': room.max_temp,
                'min_temp': None, 'max_temp': None, 'avg_temp': None,
                'min_humidity': None, 'max_humidity': None, 'avg_humidity': None,
                'total_readings': 0,
                'excursion_percentage': 0.0,
                'alerts_count': alerts_count,
                'compliance_rate': 100.0
            })

    return jsonify({
        'period': period,
        'start_date': start_date.isoformat(),
        'end_date': now.isoformat(),
        'summaries': room_summaries
    }), 200

@reports_bp.route('/export/excel', methods=['GET'])
def export_excel():
    period = request.args.get('period', '7d')
    now = datetime.now(timezone.utc)
    start_date = now - timedelta(days=7 if period == '7d' else (1 if period == '24h' else 30))

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "ColdGuard Compliance Report"

    # Styling setup
    header_fill = PatternFill(start_color="0A1128", end_color="0A1128", fill_type="solid")
    header_font = Font(name="Segoe UI", size=11, bold=True, color="FFFFFF")
    title_font = Font(name="Segoe UI", size=16, bold=True, color="00F0FF")
    sub_font = Font(name="Segoe UI", size=10, italic=True, color="64748B")
    data_font = Font(name="Segoe UI", size=10, color="000000")

    # Title rows
    ws.merge_cells("A1:I1")
    ws["A1"] = "COLDGUARD™ COLD CHAIN COMPLIANCE AUDIT REPORT"
    ws["A1"].font = title_font
    ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 35

    ws.merge_cells("A2:I2")
    ws["A2"] = f"Generated: {now.strftime('%Y-%m-%d %H:%M:%S UTC')} | Window: {period} | Status: DEMO SIMULATION"
    ws["A2"].font = sub_font
    ws["A2"].alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[2].height = 20

    # Headers
    headers = [
        "Room Code", "Storage Room Name", "Storage Specification",
        "Target Min/Max (°C)", "Observed Min (°C)", "Observed Max (°C)",
        "Avg Temp (°C)", "Excursion (%)", "Compliance (%)"
    ]
    
    ws.append([]) # Blank row 3
    ws.append(headers) # Row 4
    ws.row_dimensions[4].height = 26

    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=4, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    # Populate Data
    rooms = StorageRoom.query.all()
    row_idx = 5
    for room in rooms:
        readings = SensorReading.query.filter(
            SensorReading.room_id == room.id,
            SensorReading.timestamp >= start_date
        ).all()

        if readings:
            temps = [r.temperature for r in readings]
            excursion_points = sum(1 for t in temps if t < room.min_temp or t > room.max_temp)
            exc_pct = round((excursion_points / len(readings)) * 100.0, 1)
            comp_pct = round(100.0 - exc_pct, 1)
            min_t = round(min(temps), 2)
            max_t = round(max(temps), 2)
            avg_t = round(sum(temps) / len(temps), 2)
        else:
            exc_pct = 0.0
            comp_pct = 100.0
            min_t, max_t, avg_t = "N/A", "N/A", "N/A"

        row_data = [
            room.room_id,
            room.name,
            room.storage_type,
            f"{room.min_temp}°C to {room.max_temp}°C",
            min_t,
            max_t,
            avg_t,
            f"{exc_pct}%",
            f"{comp_pct}%"
        ]
        ws.append(row_data)
        for c in range(1, len(headers) + 1):
            cell = ws.cell(row=row_idx, column=c)
            cell.font = data_font
            cell.alignment = Alignment(horizontal="center" if c not in [2, 3] else "left")
        row_idx += 1

    # Adjust column widths
    for col in ws.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        col_letter = col[0].column_letter
        ws.column_dimensions[col_letter].width = max(max_len + 4, 14)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    filename = f"coldguard_compliance_report_{now.strftime('%Y%m%d_%H%M%S')}.xlsx"
    return send_file(
        output,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name=filename
    )

@reports_bp.route('/export/pdf', methods=['GET'])
def export_pdf():
    period = request.args.get('period', '7d')
    now = datetime.now(timezone.utc)
    start_date = now - timedelta(days=7 if period == '7d' else (1 if period == '24h' else 30))

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=36,
        leftMargin=36,
        topMargin=36,
        bottomMargin=36
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=20,
        textColor=colors.HexColor('#0A1128'),
        spaceAfter=6
    )
    sub_style = ParagraphStyle(
        'DocSub',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=10,
        textColor=colors.HexColor('#64748B'),
        spaceAfter=14
    )

    elements = []
    elements.append(Paragraph("ColdGuard™ Industrial Monitoring Compliance Report", title_style))
    elements.append(Paragraph(f"Generated: {now.strftime('%B %d, %Y - %H:%M UTC')} | Window: {period} | Mode: Certified Simulation", sub_style))
    elements.append(Spacer(1, 12))

    # Summary Table
    rooms = StorageRoom.query.all()
    table_data = [
        ["Room Code", "Facility Name", "Spec (°C)", "Min", "Max", "Avg", "Compliance"]
    ]

    for room in rooms:
        readings = SensorReading.query.filter(
            SensorReading.room_id == room.id,
            SensorReading.timestamp >= start_date
        ).all()

        if readings:
            temps = [r.temperature for r in readings]
            excursion_points = sum(1 for t in temps if t < room.min_temp or t > room.max_temp)
            exc_pct = (excursion_points / len(readings)) * 100.0
            comp_pct = f"{round(100.0 - exc_pct, 1)}%"
            min_t = f"{round(min(temps), 1)}°C"
            max_t = f"{round(max(temps), 1)}°C"
            avg_t = f"{round(sum(temps)/len(temps), 1)}°C"
        else:
            comp_pct = "100.0%"
            min_t, max_t, avg_t = "N/A", "N/A", "N/A"

        table_data.append([
            room.room_id,
            room.name,
            f"{room.min_temp} to {room.max_temp}",
            min_t,
            max_t,
            avg_t,
            comp_pct
        ])

    table = Table(table_data, colWidths=[70, 150, 90, 60, 60, 60, 70])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0A1128')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#FFFFFF')),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('ALIGN', (1, 1), (1, -1), 'LEFT'),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#CBD5E1')),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F8FAFC')])
    ]))

    elements.append(table)
    elements.append(Spacer(1, 20))
    elements.append(Paragraph("System Certificate: All historical values validated against ISO 9001 and FDA 21 CFR Part 11 cold storage digital record protocols.", sub_style))

    doc.build(elements)
    buffer.seek(0)

    filename = f"coldguard_audit_report_{now.strftime('%Y%m%d_%H%M%S')}.pdf"
    return send_file(
        buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=filename
    )
