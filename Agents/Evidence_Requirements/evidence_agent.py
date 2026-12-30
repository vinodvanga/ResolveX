#!/usr/bin/env python3
"""Evidence & Requirements Agent for the local insurance portal."""
import json
import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import unescape


OCR_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}
OCR_PDF_EXTENSIONS = {".pdf"}
OCR_READER = None


def _ocr_reader():
    global OCR_READER
    if OCR_READER is None:
        import easyocr
        OCR_READER = easyocr.Reader(["en"], gpu=False, verbose=False)
    return OCR_READER


def _ocr_image(source, ocr_errors, label):
    try:
        import numpy as np
        import PIL.Image
        if isinstance(source, PIL.Image.Image):
            image = source
        else:
            image = PIL.Image.open(source)
        return "\n".join(_ocr_reader().readtext(np.asarray(image.convert("RGB")), detail=0))
    except Exception as exc:
        ocr_errors.append(f"{label}: OCR failed ({exc})")
        return ""


WORKFLOW_REQUIREMENTS = {
    "New Business": {
        "documents": [
            ("Identity proof", ("id", "identity", "passport", "pan", "aadhaar")),
            ("Address proof", ("address", "utility", "aadhaar")),
            ("Vehicle registration certificate", ("rc", "registration", "vehicle")),
        ],
        "regulatory": ["KYC/identity verification", "Applicable motor insurance disclosures"],
    },
    "MTA": {
        "documents": [
            ("Supporting change evidence", ("address", "rc", "registration", "vehicle", "id", "aadhaar", "endorsement")),
        ],
        "regulatory": ["Evidence supporting the requested endorsement", "Applicable KYC checks"],
    },
    "Claims": {
        "documents": [
            ("Policy and identity evidence", ("policy", "id", "identity", "aadhaar", "pan")),
            ("Vehicle registration certificate", ("rc", "registration", "vehicle")),
            ("Incident evidence", ("fir", "police", "accident", "incident", "estimate", "photo", "claim")),
        ],
        "regulatory": ["Claim notification and incident evidence", "Applicable FIR/theft or incident requirements"],
    },
    "Renewal": {
        "documents": [
            ("Previous policy", ("policy", "renewal")),
            ("Vehicle registration certificate", ("rc", "registration", "vehicle")),
            ("Identity/KYC proof", ("id", "identity", "kyc", "aadhaar", "pan", "passport")),
        ],
        "regulatory": ["KYC/identity verification", "Applicable renewal disclosures"],
    },
}


def _record_for_reference(data_dir, reference):
    for source in data_dir.glob("*.jsonl"):
        for line in source.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get("reference") == reference:
                workflow = "MTA" if source.stem.lower() == "mta" else source.stem.replace("_", " ").title()
                record["_workflow"] = workflow
                return record
    return None


def _extract_text(path, ocr_errors=None):
    ocr_errors = ocr_errors if ocr_errors is not None else []
    suffix = path.suffix.lower()
    if suffix in (".txt", ".csv", ".json", ".log", ".md"):
        try:
            return path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            return ""
    if suffix == ".docx":
        try:
            with zipfile.ZipFile(path) as archive:
                xml = archive.read("word/document.xml").decode("utf-8")
            xml = re.sub(r"</w:p>", "\n", xml)
            xml = re.sub(r"<[^>]+>", "", xml)
            return unescape(xml)
        except (KeyError, OSError, zipfile.BadZipFile):
            return ""
    if suffix in OCR_IMAGE_EXTENSIONS:
        return _ocr_image(path, ocr_errors, path.name)
    if suffix in OCR_PDF_EXTENSIONS:
        try:
            import pymupdf
            document = pymupdf.open(path)
            parts = []
            for page_number, page in enumerate(document, 1):
                text = page.get_text("text").strip()
                if text:
                    parts.append(text)
                    continue
                pixmap = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
                from PIL import Image
                import io
                image = Image.open(io.BytesIO(pixmap.tobytes("png")))
                ocr_text = _ocr_image(image, ocr_errors, f"{path.name} page {page_number}")
                if ocr_text:
                    parts.append(ocr_text)
            document.close()
            return "\n".join(parts)
        except Exception as exc:
            ocr_errors.append(f"{path.name}: PDF processing failed ({exc})")
            return ""
    return ""


def _normalize(value):
    return re.sub(r"\W+", " ", str(value).lower()).strip()


def _normalize_registration(value):
    return re.sub(r"[^a-z0-9]", "", str(value).lower())


def _required_fields(kind, root):
    schema_path = Path(root) / "www" / "schema.json"
    if not schema_path.is_file():
        return None
    try:
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        sections = schema.get(kind, [])
        return [
            field[0]
            for _section_name, fields in sections
            for field in fields
            if len(field) > 3 and field[3]
        ]
    except (OSError, json.JSONDecodeError, TypeError):
        return None


MONTH_NUMBERS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8,
    "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}


def _normalize_date(value):
    """Return YYYY-MM-DD for numeric (day first) and month-name dates, or '' when unreadable."""
    import datetime
    text = str(value)
    parts = None
    match = re.search(r"\b(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\b", text)
    if match:
        parts = (int(match.group(1)), int(match.group(2)), int(match.group(3)))
    if parts is None:
        match = re.search(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})\b", text)
        if match:
            parts = (int(match.group(3)), int(match.group(2)), int(match.group(1)))
    if parts is None:
        match = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?[\s\-/.,]*([A-Za-z]{3,9})\.?[\s\-/.,]*(\d{4})\b", text)
        if match and match.group(2).lower() in MONTH_NUMBERS:
            parts = (int(match.group(3)), MONTH_NUMBERS[match.group(2).lower()], int(match.group(1)))
    if parts is None:
        match = re.search(r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b", text)
        if match and match.group(1).lower() in MONTH_NUMBERS:
            parts = (int(match.group(3)), MONTH_NUMBERS[match.group(1).lower()], int(match.group(2)))
    if parts is None:
        return ""
    try:
        return datetime.date(*parts).isoformat()
    except ValueError:
        return ""


def _date_values(text, labels):
    """Return (raw value, ISO date or '') for each date label occurrence that is followed by a number."""
    values = []
    for label in labels:
        for match in re.finditer(rf"\b{re.escape(label)}\b[ \t]*[:\-]?\s*([^\n;]{{1,40}})", text, re.IGNORECASE):
            raw = match.group(1).strip()
            if raw and re.search(r"\d", raw):
                values.append((raw, _normalize_date(raw)))
    return values


NAME_LINE_LABELS = (
    "full name", "policyholder name", "registered owner name", "owner name",
    "registered owner", "holder name", "name",
)
NOT_A_NAME = re.compile(
    r"\b(date|number|no|address|birth|blood|group|issue|issuing|valid|validity|class|authority|"
    r"relationship|field|sample|details|particulars|owner|name)\b",
    re.IGNORECASE,
)


def _name_values(text):
    """Return names that follow a name label at the start of a line, on the same or the next line."""
    values = []
    labels = "|".join(re.escape(label) for label in NAME_LINE_LABELS)
    pattern = rf"^[ \t]*(?:{labels})[ \t]*[:\-]?[ \t]*(?:\n[ \t]*)?([^\n,;:]{{2,60}})[ \t]*$"
    for match in re.finditer(pattern, text, re.IGNORECASE | re.MULTILINE):
        value = match.group(1).strip()
        if re.fullmatch(r"[A-Za-z][A-Za-z .'\-]*", value) and not NOT_A_NAME.search(value):
            values.append(value)
    return values


def _labeled_values(text):
    labels = (
        "full name", "policyholder name", "date of birth", "dob",
        "registration number", "vehicle registration", "vin",
    )
    values = {}
    for label in labels:
        match = re.search(
            rf"\b{re.escape(label)}\b\s*[:\-]?\s*([^\n,;]{{1,80}})",
            text,
            re.IGNORECASE,
        )
        if match:
            values[label] = match.group(1).strip()
    return values


ADDRESS_FILLER_WORDS = {
    "flat", "no", "door", "house", "plot", "apt", "apartment", "road", "rd",
    "street", "st", "near", "opp", "the", "and", "of", "india",
}
ID_NUMBER_LABELS = (
    "driving licence number", "driving license number", "licence number", "license number",
    "aadhaar number", "aadhar number", "pan number", "passport number",
    "voter id number", "id proof number", "id number",
)


def _address_tokens(value):
    tokens = re.findall(r"[a-z0-9]+", str(value).lower())
    return [token for token in tokens if token not in ADDRESS_FILLER_WORDS]


def _address_values(text):
    """Return address-like values that follow an 'Address' label, one per occurrence."""
    values = []
    for match in re.finditer(r"\baddress\b[ \t]*[:\-]?\s*([^\n]{8,200})", text, re.IGNORECASE):
        value = match.group(1).strip()
        if not re.match(r"[A-Za-z0-9]", value) or re.match(r"proof\b", value, re.IGNORECASE):
            continue
        if re.search(r"\d", value):
            values.append(value)
    return values


def _address_matches(expected, actual):
    expected_tokens = _address_tokens(expected)
    actual_tokens = set(_address_tokens(actual))
    has_pin = any(re.fullmatch(r"\d{6}", token) for token in actual_tokens)
    # Ignore the application PIN when the document address does not show any PIN.
    expected_tokens = [t for t in expected_tokens if has_pin or not re.fullmatch(r"\d{6}", t)]
    if not expected_tokens:
        return True
    missing = [token for token in expected_tokens if token not in actual_tokens]
    if any(re.search(r"\d", token) for token in missing):
        return False
    return (len(expected_tokens) - len(missing)) / len(expected_tokens) >= 0.75


def _id_number_values(text):
    values = []
    for label in ID_NUMBER_LABELS:
        for match in re.finditer(
            rf"\b{re.escape(label)}\b[ \t]*[:\-]?\s*([A-Za-z0-9][A-Za-z0-9 \-/]{{3,30}})",
            text,
            re.IGNORECASE,
        ):
            value = match.group(1).strip()
            if re.search(r"\d", value):
                values.append(value)
    return values


VIN_LABELS = ("vin", "chassis number", "chassis no", "chassis")


def _vin_values(text):
    """Return 17-character VINs found shortly after a VIN or chassis label."""
    values = []
    for label in VIN_LABELS:
        for match in re.finditer(rf"\b{re.escape(label)}\b", text, re.IGNORECASE):
            window = text[match.end():match.end() + 80]
            found = re.search(r"(?<![A-Za-z0-9])[A-HJ-NPR-Za-hj-npr-z0-9]{17}(?![A-Za-z0-9])", window)
            if found and re.search(r"\d", found.group(0)):
                values.append(found.group(0))
    return values


def _conflicts(fields, document_texts, unverified=None):
    conflicts = []
    checks = [
        ("Full name", ("full name", "policyholder name"), "name"),
        ("Policyholder name", ("full name", "policyholder name"), "name"),
        ("Date of birth", ("date of birth", "dob"), "date"),
        ("Registration number", ("registration number", "vehicle registration"), "text"),
        ("Vehicle registration", ("registration number", "vehicle registration"), "text"),
    ]
    seen = set()
    for field, doc_labels, kind in checks:
        expected = fields.get(field)
        if not expected:
            continue
        for document_name, text in document_texts:
            if kind == "date":
                expected_date = _normalize_date(expected)
                candidates = _date_values(text, doc_labels)
                if not candidates or not expected_date:
                    continue
                readable = [item for item in candidates if item[1]]
                if not readable:
                    if unverified is not None:
                        unverified.append(f"{document_name}: could not read {field} ('{candidates[0][0]}')")
                    continue
                raw_date, document_date = readable[0]
                if document_date != expected_date:
                    conflict_key = (field, str(expected), raw_date, document_name)
                    if conflict_key not in seen:
                        conflicts.append({
                            "field": field,
                            "application_value": str(expected),
                            "document_value": raw_date,
                            "source_document": document_name,
                        })
                        seen.add(conflict_key)
                continue
            labeled = _labeled_values(text)
            extracted = [labeled[label] for label in doc_labels if labeled.get(label)]
            if kind == "name":
                extracted += [name for name in _name_values(text) if name not in extracted]
            for actual in extracted:
                if kind == "text" and not re.search(r"\d", actual):
                    # Registration numbers contain digits. Skip labels found in titles,
                    # such as 'SAMPLE VEHICLE REGISTRATION CERTIFICATE'.
                    continue
                if kind == "name":
                    mismatch = _normalize(expected) != _normalize(actual)
                else:
                    mismatch = _normalize_registration(expected) != _normalize_registration(actual)
                if mismatch:
                    conflict_key = (field, str(expected), actual, document_name)
                    if conflict_key not in seen:
                        conflicts.append({
                            "field": field,
                            "application_value": str(expected),
                            "document_value": actual,
                            "source_document": document_name,
                        })
                        seen.add(conflict_key)
                    break
    address_expected = ", ".join(
        str(fields[key]).strip() for key in ("Address", "City", "PIN code")
        if fields.get(key) and str(fields[key]).strip()
    ) if fields.get("Address") else ""
    if address_expected:
        for document_name, text in document_texts:
            for actual in _address_values(text):
                if not _address_matches(address_expected, actual):
                    conflicts.append({
                        "field": "Address",
                        "application_value": address_expected,
                        "document_value": actual,
                        "source_document": document_name,
                    })
                break

    vin_expected = fields.get("VIN")
    if vin_expected and str(vin_expected).strip():
        wanted_vin = _normalize_registration(vin_expected)
        for document_name, text in document_texts:
            found_vins = _vin_values(text)
            if found_vins and not any(_normalize_registration(v) == wanted_vin for v in found_vins):
                conflicts.append({
                    "field": "VIN",
                    "application_value": str(vin_expected),
                    "document_value": found_vins[0],
                    "source_document": document_name,
                })

    id_expected = fields.get("ID proof number")
    if id_expected and str(id_expected).strip():
        wanted = _normalize_registration(id_expected)
        found = [
            (document_name, value)
            for document_name, text in document_texts
            for value in _id_number_values(text)
        ]
        if found and not any(_normalize_registration(value) == wanted for _name, value in found):
            document_name, value = found[0]
            conflicts.append({
                "field": "ID proof number",
                "application_value": str(id_expected),
                "document_value": value,
                "source_document": document_name,
            })
    return conflicts


def analyze_application(kind, fields, folder, root, reference=None):
    root = Path(root)
    folder = Path(folder)
    rules = WORKFLOW_REQUIREMENTS.get(kind)
    if not rules:
        return {"error": "No Evidence & Requirements rules for this workflow"}

    documents = [path for path in folder.iterdir()] if folder.is_dir() else []
    ocr_errors = []
    document_texts = []
    for path in documents:
        text = _extract_text(path, ocr_errors)
        if text:
            document_texts.append((path.name, text))
    texts = [text for _name, text in document_texts]

    def evidence_found(keywords):
        for keyword in keywords:
            pattern = rf"(?:^|[^a-z0-9]){re.escape(keyword)}(?:$|[^a-z0-9])"
            if any(re.search(pattern, text.lower()) for text in texts):
                return True
        return False

    missing_documents = []
    for requirement, keywords in rules["documents"]:
        if not evidence_found(keywords):
            missing_documents.append(requirement)

    required = _required_fields(kind, root)
    if required is None:
        required = []
    missing_information = [
        label for label in required
        if label not in fields
        or fields[label] is None
        or (isinstance(fields[label], str) and not fields[label].strip())
    ]
    supported_extensions = {
        ".txt", ".csv", ".json", ".log", ".md", ".docx",
        ".pdf", *OCR_IMAGE_EXTENSIONS,
    }
    unsupported = sorted(path.name for path in documents if path.suffix.lower() not in supported_extensions)
    manual_review = sorted(set(unsupported + ocr_errors))

    unverified = []
    conflicts = _conflicts(fields, document_texts, unverified)
    review_items = sorted(set(manual_review + unverified))
    result = {
        "reference": reference,
        "workflow": kind,
        "status": "ready" if not missing_documents and not missing_information and not conflicts and not review_items else "needs_review",
        "missing_documents": missing_documents,
        "missing_information": missing_information,
        "conflicting_information": conflicts,
        "additional_evidence_required": [],
        "product_requirements": [f"Supporting evidence: {name}" for name, _ in rules["documents"]],
        "regulatory_requirements": rules["regulatory"],
        "manual_review": review_items,
    }
    if manual_review:
        result["additional_evidence_required"].append(
            "Text extraction or OCR review for: " + ", ".join(manual_review)
        )
    if unverified:
        result["additional_evidence_required"].append(
            "Manual verification needed: " + "; ".join(unverified)
        )
    return result


def analyze_reference(reference, data_dir, root):
    data_dir = Path(data_dir)
    root = Path(root)
    record = _record_for_reference(data_dir, reference)
    if not record:
        return {"error": "Submission reference not found"}

    kind = record.get("_workflow")
    folder_value = record.get("documents_folder", "")
    folder = (root / folder_value).resolve()
    try:
        folder.relative_to(root.resolve())
    except ValueError:
        folder = root / "_invalid"
    return analyze_application(kind, record.get("fields", {}), folder, root, reference)
