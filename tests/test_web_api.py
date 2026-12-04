import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from web.api import app

WEB_INDEX = Path(__file__).parents[1] / "web" / "index.html"


class WebApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = app.test_client()

    @patch("web.api._search_recommended", return_value=[])
    def test_search_passes_repo_updated_days_to_search(self, search) -> None:
        response = self.client.get("/api/search?updated_days=3&repo_updated_days=7")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(search.call_args.args[0].updated_days, 3)
        self.assertEqual(search.call_args.args[0].repo_updated_days, 7)

    @patch("web.api._search_recommended", return_value=[])
    def test_search_passes_exclude_repo_to_search(self, search) -> None:
        response = self.client.get("/api/search?exclude_repo=django/django&exclude_repo=pandas-dev/pandas")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(search.call_args.args[0].exclude_repo, ["django/django", "pandas-dev/pandas"])

    @patch("web.api._search_recommended", return_value=[])
    def test_search_without_stars_max_uses_none(self, search) -> None:
        response = self.client.get("/api/search?stars_min=100")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(search.call_args.args[0].stars_min, 100)
        self.assertIsNone(search.call_args.args[0].stars_max)

    @patch("web.api._search_recommended", return_value=[])
    def test_search_passes_preset_file_attribute_to_search(self, search) -> None:
        response = self.client.get("/api/search")

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(search.call_args.args[0].preset_file)

    @patch(
        "web.api._search_recommended",
        side_effect=RuntimeError("secret internal detail"),
    )
    def test_unexpected_search_error_returns_json_without_leaking_details(self, search) -> None:
        response = self.client.get("/api/search")

        self.assertEqual(response.status_code, 500)
        payload = response.get_json()
        self.assertIn("error", payload)
        self.assertNotIn("secret internal detail", str(payload))

    @patch("web.api._search_recommended", return_value=[])
    def test_search_rejects_non_integer_repo_updated_days(self, search) -> None:
        response = self.client.get("/api/search?repo_updated_days=recent")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.get_json(),
            {"error": "Invalid repo_updated_days: must be an integer"},
        )
        search.assert_not_called()


class WebUiTests(unittest.TestCase):
    def test_search_form_wires_local_repo_activity_filter(self) -> None:
        html = WEB_INDEX.read_text(encoding="utf-8")

        self.assertIn('data-i18n="search-repo-days"', html)
        self.assertIn('id="search-repo-updated-days"', html)
        self.assertIn("const repoUpdatedDays = document.getElementById('search-repo-updated-days').value;", html)
        self.assertIn("url.searchParams.set('repo_updated_days', options.repoUpdatedDays || '');", html)


if __name__ == "__main__":
    unittest.main()