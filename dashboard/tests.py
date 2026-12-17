from django.test import SimpleTestCase

from .views import clean_records


class UsageDataTests(SimpleTestCase):
    def test_exact_duplicate_is_removed_and_conflicting_row_is_quarantined(self):
        records = clean_records()

        self.assertEqual(len(records), 240)
        excluded = [row for row in records if row["excluded"]]
        self.assertEqual(len(excluded), 1)
        self.assertIn("Payments-API", excluded[0]["issues"][-1])

    def test_api_reports_missing_service_day_and_excludes_ambiguous_row_from_totals(self):
        response = self.client.get("/api/usage/")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["missing_records"], [{"date": "2026-10-19", "service": "web-gateway"}])
        self.assertEqual(data["totals"]["data_issues"], 5)
        gateway = next(item for item in data["summary"] if item["service"] == "web-gateway")
        self.assertEqual(gateway["requests"], sum(row["requests"] for row in clean_records()
                                                   if row["service"] == "web-gateway" and not row["excluded"]))

    def test_service_filter_normalizes_case_and_keeps_conflict_visible(self):
        response = self.client.get("/api/usage/?service=Payments-API")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data["summary"]), 1)
        self.assertEqual(data["summary"][0]["service"], "payments-api")
        self.assertEqual(len([row for row in data["rows"] if row["excluded"]]), 1)

    def test_invalid_date_returns_a_client_error(self):
        for invalid in ("not-a-date", "20261001"):
            with self.subTest(value=invalid):
                response = self.client.get(f"/api/usage/?start={invalid}")
                self.assertEqual(response.status_code, 400)
