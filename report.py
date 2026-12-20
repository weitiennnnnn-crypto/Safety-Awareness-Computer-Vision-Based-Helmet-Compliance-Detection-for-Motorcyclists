import os
from datetime import datetime

from openpyxl import Workbook

import database


def export_excel(records, path):
    """Writes an Excel file with Summary, Records and Events sheets."""
    workbook = Workbook()
    summary = database.summarize(records)

    summary_sheet = workbook.active
    summary_sheet.title = "Summary"
    summary_sheet.append(["Generated", datetime.now().strftime("%d %b %Y %H:%M")])
    summary_sheet.append(["Total uploads", summary["uploads"]])
    summary_sheet.append(["Total motorcyclists", summary["motorcyclists"]])
    summary_sheet.append(["Compliant", summary["compliant"]])
    summary_sheet.append(["Non-compliant", summary["non_compliant"]])
    summary_sheet.append(["Overall compliance (%)", summary["rate"]])
    summary_sheet.append(["High-risk uploads", summary["high_risk"]])

    records_sheet = workbook.create_sheet("Records")
    records_sheet.append(["File name", "Uploaded", "Media", "Motorcyclists", "Compliant",
                          "Non-compliant", "Rate (%)", "Risk"])
    events_sheet = workbook.create_sheet("Events")
    events_sheet.append(["File name", "Event", "Start (s)", "End (s)", "Motorcyclists",
                         "Helmet", "No helmet", "Rate (%)", "Risk"])

    for record in records:
        counts = database.record_counts(record)
        records_sheet.append([record["file_name"], record["uploaded_at"].strftime("%d %b %Y %H:%M"),
                              record["media_type"], counts["total"], counts["compliant"], counts["non_compliant"],
                              counts["rate"], record["risk_level"]])
        for event in database.event_rows(record):
            events_sheet.append([record["file_name"], f"E{event['no']:02d}", event["start"], event["end"],
                                 event["total"], event["helmet"], event["no_helmet"], event["rate"], event["risk"]])

    for sheet in workbook.worksheets:
        sheet.column_dimensions["A"].width = 26
    workbook.save(path)
    database.log_activity("export", os.path.basename(path))
