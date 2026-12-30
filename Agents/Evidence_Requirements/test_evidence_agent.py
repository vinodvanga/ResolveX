import tempfile
import unittest
from pathlib import Path

try:
    from .evidence_agent import (
        _conflicts, _normalize_date, _normalize_registration, _required_fields, analyze_application,
    )
except ImportError:
    from evidence_agent import (
        _conflicts, _normalize_date, _normalize_registration, _required_fields, analyze_application,
    )


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class EvidenceAgentTests(unittest.TestCase):
    def test_registration_normalization(self):
        self.assertEqual(_normalize_registration("TS 09 AB-1234"), "ts09ab1234")

    def test_conflict_includes_source_document(self):
        conflicts = _conflicts(
            {"Vehicle registration": "TS09AB1234"},
            [("rc.txt", "Vehicle Registration: TS09CD5678")],
        )
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0]["source_document"], "rc.txt")
        self.assertEqual(conflicts[0]["field"], "Vehicle registration")

    def test_title_text_is_not_a_registration_conflict(self):
        conflicts = _conflicts(
            {"Registration number": "TS09AB1234"},
            [("rc.pdf", "SAMPLE VEHICLE REGISTRATION CERTIFICATE\nRegistration number\nTS09AB1234")],
        )
        self.assertEqual(conflicts, [])

    def test_file_name_alone_does_not_satisfy_document_requirement(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)
            (folder / "passport identity aadhaar.txt").write_text("no relevant content", encoding="utf-8")
            result = analyze_application("New Business", {}, folder, PROJECT_ROOT)
        self.assertIn("Identity proof", result["missing_documents"])

    def test_address_matches_document_with_extra_city_and_pin(self):
        conflicts = _conflicts(
            {"Address": "402, lakeview residency, kondapur", "City": "hyderabad", "PIN code": "500084"},
            [("dl.pdf", "Name\nAarav Mehta\nAddress\nFlat 402, Lakeview Residency, Kondapur, Hyderabad, Telangana \u2013 500084\nDate of issue")],
        )
        self.assertEqual(conflicts, [])

    def test_address_conflict_reports_source_values(self):
        conflicts = _conflicts(
            {"Address": "402, lakeview residency, kondapur", "City": "hyderabad", "PIN code": "500084"},
            [("dl.pdf", "Address: Flat 77, Green Park, Madhapur, Hyderabad 500081")],
        )
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0]["field"], "Address")
        self.assertEqual(conflicts[0]["source_document"], "dl.pdf")
        self.assertIn("Green Park", conflicts[0]["document_value"])

    def test_address_label_in_instruction_text_is_ignored(self):
        conflicts = _conflicts(
            {"Address": "402, lakeview residency, kondapur"},
            [("note.pdf", "Validate: licence number, address, issue date, expiry date and permitted class.")],
        )
        self.assertEqual(conflicts, [])

    def test_id_number_match_ignores_spaces_and_dashes(self):
        conflicts = _conflicts(
            {"ID proof number": "POCDL2026000123"},
            [("dl.pdf", "Licence number\nPOC-DL-2026-000123\nName")],
        )
        self.assertEqual(conflicts, [])

    def test_id_number_conflict_when_no_document_matches(self):
        conflicts = _conflicts(
            {"ID proof number": "POC-DL-2026-999999"},
            [("dl.pdf", "Licence number\nPOC-DL-2026-000123\nName")],
        )
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0]["field"], "ID proof number")
        self.assertEqual(conflicts[0]["document_value"], "POC-DL-2026-000123")

    def test_id_number_not_flagged_when_documents_show_no_id_number(self):
        conflicts = _conflicts({"ID proof number": "ABCDE1234F"}, [("rc.pdf", "Registration number\nTS09AB1234")])
        self.assertEqual(conflicts, [])

    def test_vin_match_is_case_and_space_insensitive(self):
        conflicts = _conflicts(
            {"VIN": "ma3ejkd1s00a12345"},
            [("rc.pdf", "Chassis number (VIN)\nMA3EJKD1S00A12345\nEngine number")],
        )
        self.assertEqual(conflicts, [])

    def test_vin_conflict_reports_source_values(self):
        conflicts = _conflicts(
            {"VIN": "MA3EJKD1S00A99999"},
            [("rc.pdf", "Chassis number (VIN)\nMA3EJKD1S00A12345\nEngine number")],
        )
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0]["field"], "VIN")
        self.assertEqual(conflicts[0]["document_value"], "MA3EJKD1S00A12345")
        self.assertEqual(conflicts[0]["source_document"], "rc.pdf")

    def test_vin_not_flagged_when_document_has_no_vin(self):
        conflicts = _conflicts({"VIN": "MA3EJKD1S00A12345"}, [("dl.pdf", "Licence number\nPOC-DL-2026-000123")])
        self.assertEqual(conflicts, [])

    def test_normalize_date_reads_numeric_and_month_name_formats(self):
        for text in ("1990-08-14", "14-08-1990", "14/08/1990", "14-Aug-1990",
                     "14 August 1990", "Aug 14, 1990", "14th Aug 1990"):
            self.assertEqual(_normalize_date(text), "1990-08-14", text)
        self.assertEqual(_normalize_date("31-02-1990"), "")
        self.assertEqual(_normalize_date("not a date"), "")

    def test_wrong_date_of_birth_is_a_conflict_with_month_name_document_date(self):
        conflicts = _conflicts({"Date of birth": "1991-08-14"}, [("dl.pdf", "Date of birth\n14-Aug-1990")])
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0]["field"], "Date of birth")
        self.assertEqual(conflicts[0]["document_value"], "14-Aug-1990")
        self.assertEqual(conflicts[0]["source_document"], "dl.pdf")

    def test_matching_date_of_birth_in_month_name_format_is_not_a_conflict(self):
        conflicts = _conflicts({"Date of birth": "1990-08-14"}, [("dl.pdf", "Date of birth\n14-Aug-1990")])
        self.assertEqual(conflicts, [])

    def test_unreadable_date_of_birth_is_reported_as_unverified(self):
        unverified = []
        conflicts = _conflicts({"Date of birth": "1990-08-14"}, [("dl.pdf", "Date of birth: 14/Aug")], unverified)
        self.assertEqual(conflicts, [])
        self.assertEqual(len(unverified), 1)
        self.assertIn("dl.pdf", unverified[0])

    def test_date_label_in_instruction_text_is_ignored(self):
        unverified = []
        conflicts = _conflicts(
            {"Date of birth": "1990-08-14"},
            [("note.pdf", "Compare name, date of birth and address against the RC.")],
            unverified,
        )
        self.assertEqual(conflicts, [])
        self.assertEqual(unverified, [])

    def test_name_is_compared_from_name_and_owner_name_labels(self):
        documents = [("dl.pdf", "Name\nAarav Mehta"), ("rc.pdf", "Owner name\nAarav Mehta")]
        self.assertEqual(_conflicts({"Full name": "Aarav Mehta"}, documents), [])
        conflicts = _conflicts({"Full name": "Rohan Verma"}, documents)
        self.assertEqual(sorted(item["source_document"] for item in conflicts), ["dl.pdf", "rc.pdf"])

    def test_blank_name_value_does_not_read_the_next_label(self):
        conflicts = _conflicts({"Full name": "Aarav Mehta"}, [("dl.pdf", "Name\nDate of birth\n14-Aug-1990")])
        self.assertEqual(conflicts, [])

    def _new_business_result(self, extra_files=None):
        fields = {label: "x" for label in _required_fields("New Business", PROJECT_ROOT)}
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)
            (folder / "identity.txt").write_text("identity aadhaar", encoding="utf-8")
            (folder / "address.txt").write_text("address proof aadhaar", encoding="utf-8")
            (folder / "rc.txt").write_text("registration vehicle rc", encoding="utf-8")
            for name, content in (extra_files or {}).items():
                (folder / name).write_text(content, encoding="utf-8")
            return analyze_application("New Business", fields, folder, PROJECT_ROOT)

    def test_status_is_ready_when_nothing_needs_review(self):
        result = self._new_business_result()
        self.assertEqual(result["manual_review"], [])
        self.assertEqual(result["status"], "ready")

    def test_unsupported_file_prevents_ready_status(self):
        result = self._new_business_result({"photo.xlsx": "data"})
        self.assertEqual(result["manual_review"], ["photo.xlsx"])
        self.assertEqual(result["status"], "needs_review")

    def test_unreadable_date_prevents_ready_status(self):
        fields = {label: "x" for label in _required_fields("New Business", PROJECT_ROOT)}
        fields["Date of birth"] = "1990-08-14"
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)
            (folder / "identity.txt").write_text("identity aadhaar\nDate of birth: 14/Aug", encoding="utf-8")
            (folder / "address.txt").write_text("address proof aadhaar", encoding="utf-8")
            (folder / "rc.txt").write_text("registration vehicle rc", encoding="utf-8")
            result = analyze_application("New Business", fields, folder, PROJECT_ROOT)
        self.assertEqual(result["status"], "needs_review")
        self.assertTrue(any("could not read Date of birth" in item for item in result["manual_review"]))
        self.assertTrue(any("Manual verification needed" in item for item in result["additional_evidence_required"]))

    def test_optional_blank_field_is_not_missing_information(self):
        required = {
            "Full name",
            "Date of birth",
            "Email",
            "Mobile number",
            "Address",
            "City",
            "PIN code",
            "ID proof number",
            "Registration number",
            "VIN",
            "Manufacturer",
            "Model",
            "Manufacturing year",
            "Fuel type",
            "IDV (INR)",
            "Policy type",
            "Policy start date",
        }
        fields = {label: "value" for label in required}
        fields["Previous insurer"] = ""

        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)
            (folder / "identity.txt").write_text("identity aadhaar", encoding="utf-8")
            (folder / "address.txt").write_text("address proof aadhaar", encoding="utf-8")
            (folder / "rc.txt").write_text("registration vehicle rc", encoding="utf-8")
            result = analyze_application("New Business", fields, folder, PROJECT_ROOT)

        self.assertNotIn("Previous insurer", result["missing_information"])

    def test_pin_code_id_proof_number_and_vin_are_required(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            result = analyze_application("New Business", {"Full name": "A"}, Path(temp_dir), PROJECT_ROOT)

        self.assertIn("PIN code", result["missing_information"])
        self.assertIn("ID proof number", result["missing_information"])
        self.assertIn("VIN", result["missing_information"])


if __name__ == "__main__":
    unittest.main()
