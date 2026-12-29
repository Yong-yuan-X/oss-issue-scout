import os
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from oss_issue_scout.github_api import _get_token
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
    def test_search_rejects_non_integer_repo_updated_days(self, search) -> None:
        response = self.client.get("/api/search?repo_updated_days=recent")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.get_json(),
            {"error": "Invalid repo_updated_days: must be an integer"},
        )
        search.assert_not_called()

    def test_concurrent_searches_keep_their_own_tokens(self) -> None:
        barrier = threading.Barrier(2, timeout=5)
        seen = {}

        def fake_search(args):
            barrier.wait()
            seen[args.query] = _get_token()
            # neither request may finish (and clean up) until both have read their token
            barrier.wait()
            return []

        def request(name: str) -> None:
            app.test_client().get(
                f"/api/search?query={name}",
                headers={"Authorization": f"Bearer token-{name}"},
            )

        with (
            patch.dict(os.environ, {"GITHUB_TOKEN": "server-token"}),
            patch("web.api._search_recommended", side_effect=fake_search),
        ):
            threads = [threading.Thread(target=request, args=(name,)) for name in ("a", "b")]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            self.assertEqual(os.environ["GITHUB_TOKEN"], "server-token")

        self.assertEqual(seen, {"a": "token-a", "b": "token-b"})


class WebUiTests(unittest.TestCase):
    def test_search_form_wires_local_repo_activity_filter(self) -> None:
        html = WEB_INDEX.read_text(encoding="utf-8")

        self.assertIn('data-i18n="search-repo-days"', html)
        self.assertIn('id="search-repo-updated-days"', html)
        self.assertIn("const repoUpdatedDays = document.getElementById('search-repo-updated-days').value;", html)
        self.assertIn("url.searchParams.set('repo_updated_days', options.repoUpdatedDays || '');", html)


if __name__ == "__main__":
    unittest.main()