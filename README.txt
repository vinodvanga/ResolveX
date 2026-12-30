NORTHSTAR MOTOR - LOCAL INSURANCE PORTAL

1. Extract this ZIP to a local folder (not inside the ZIP).
2. Install Python 3.10 or newer if it is not already installed. No pip packages required.
3. Windows: double-click START_WINDOWS.bat. Mac/Linux: run sh START_MAC_LINUX.sh.
4. Open http://127.0.0.1:8765 if the browser does not open automatically.
5. Choose New Business, MTA, Claims or Renewal. Complete the form and upload at least one supporting document (attachments are mandatory for every workflow).
6. Data is saved under data/insurance_submissions.xlsx (4 worksheets).
7. Uploaded documents are stored under data/uploads/<form_type>/<reference>/.
8. Use the landing-page Download current Excel workbook button to get the latest copy.
9. To change the storage location, set the AUTO_DATA_DIR environment variable before starting the server.
10. Stop the local server with Ctrl+C. Back up the data folder regularly.

IMPORTANT
- Northstar Motor is a fictional placeholder logo and brand. Replace in www/index.html for your company.
- Sample customer information is fictional. Replace it before actual use.
- This is a single-user, local prototype. Do not expose port 8765 to a network or public internet.
- There is no login, encryption at rest, antivirus scanning, insurer integration, or real premium calculation.
- Uploaded files are saved as-is. Open only trusted documents.
- Keep the Excel workbook closed when saving new submissions.
- Form submissions are also retained as JSONL source records for rebuilding the workbook.
Agent implementations are organized under Agents/<Agent_Name>/; the Evidence & Requirements Agent is under Agents/Evidence_Requirements/.
The Evidence & Requirements Agent uses EasyOCR (open-source) for images and scanned PDF pages, plus PyMuPDF for PDF text/pages. Install dependencies with: python -m pip install -r requirements.txt
The Renewal workflow lists policies derived from local submission records. Search supports policy numbers and submission references; selecting a policy prefills the existing-policy fields.
At least one supporting document is required for New Business, MTA, Claims and Renewal submissions.
