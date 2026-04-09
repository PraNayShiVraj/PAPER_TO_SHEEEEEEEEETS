# sheets_exporter.py
import json
from google.oauth2 import service_account
from googleapiclient.discovery import build

SCOPES = [
    'https://www.googleapis.com/auth/spreadsheets',
    'https://www.googleapis.com/auth/drive'
]
CREDENTIALS_FILE = 'google_credentials.json'


def _get_services():
    creds = service_account.Credentials.from_service_account_file(
        CREDENTIALS_FILE, scopes=SCOPES
    )
    sheets_service = build('sheets', 'v4', credentials=creds)
    drive_service = build('drive', 'v3', credentials=creds)
    return sheets_service, drive_service


def export_table_to_sheets(rows, form_name):
    """
    rows: list of dicts with keys: Full_name, Age, Contact_Number, Gender, responses
    form_name: used to name the spreadsheet as '<form_name>_sheets'
    Returns: the URL of the created Google Sheet
    """
    sheets_service, drive_service = _get_services()
    spreadsheet_title = f"{form_name}_sheets"

    # ── Collect all unique question keys across all rows ──────────────────
    all_question_keys = []
    seen = set()
    for row in rows:
        responses = row.get('responses') or {}
        if isinstance(responses, str):
            responses = json.loads(responses)
        for key in responses.keys():
            if key not in seen:
                seen.add(key)
                all_question_keys.append(key)

    # ── Build header row ───────────────────────────────────────────────────
    identity_cols = ['Full Name', 'Age', 'Contact Number', 'Gender']
    # Map question keys → display labels (Q1, Q2, ...)
    question_labels = [f"Q{i+1}" for i in range(len(all_question_keys))]
    headers = identity_cols + question_labels

    # ── Build data rows ────────────────────────────────────────────────────
    sheet_rows = [headers]
    for row in rows:
        responses = row.get('responses') or {}
        if isinstance(responses, str):
            responses = json.loads(responses)

        identity = [
            row.get('Full_name', ''),
            row.get('Age', ''),
            row.get('Contact_Number', ''),
            row.get('Gender', ''),
        ]
        response_values = [
            str(responses.get(key, '')) for key in all_question_keys
        ]
        sheet_rows.append(identity + response_values)

    # ── Create the spreadsheet ─────────────────────────────────────────────
    spreadsheet = sheets_service.spreadsheets().create(body={
        'properties': {'title': spreadsheet_title},
        'sheets': [{'properties': {'title': 'Responses'}}]
    }).execute()

    spreadsheet_id = spreadsheet['spreadsheetId']
    spreadsheet_url = spreadsheet['spreadsheetUrl']

    # ── Write data ─────────────────────────────────────────────────────────
    sheets_service.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id,
        range='Responses!A1',
        valueInputOption='RAW',
        body={'values': sheet_rows}
    ).execute()

    # ── Bold + freeze the header row ───────────────────────────────────────
    sheet_id = spreadsheet['sheets'][0]['properties']['sheetId']
    sheets_service.spreadsheets().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={'requests': [
            {
                'repeatCell': {
                    'range': {'sheetId': sheet_id, 'startRowIndex': 0, 'endRowIndex': 1},
                    'cell': {'userEnteredFormat': {'textFormat': {'bold': True}}},
                    'fields': 'userEnteredFormat.textFormat.bold'
                }
            },
            {
                'updateSheetProperties': {
                    'properties': {'sheetId': sheet_id, 'gridProperties': {'frozenRowCount': 1}},
                    'fields': 'gridProperties.frozenRowCount'
                }
            }
        ]}
    ).execute()

    # ── Make it accessible (optional: anyone with link can view) ───────────
    drive_service.permissions().create(
        fileId=spreadsheet_id,
        body={'type': 'anyone', 'role': 'reader'}
    ).execute()

    return spreadsheet_url, spreadsheet_title