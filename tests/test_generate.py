import contextlib
import copy
import datetime as dt
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, MagicMock
import urllib.error
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("generate", ROOT / "scripts" / "generate.py")
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)


def repo(name, private=False, fork=False, commits=5, size=100, language="Python"):
    return {"name": name, "isPrivate": private, "isFork": fork,
            "description": None, "pushedAt": "2026-12-01T12:00:00Z",
            "createdAt": "2026-10-01T12:00:00Z",
            "languages": {"edges": [] if not size else [
                {"size": size, "node": {"name": language, "color": "#123456"}}]},
            "repositoryTopics": {"nodes": [{"topic": {"name": "crm"}}]},
            "defaultBranchRef": {"target": {"history": {"totalCount": commits}}}}


def fixture(repos=None, counts=(2, 3, 0, 4, 0)):
    repos = repos if repos is not None else [repo("demo"), repo("confidential-fixture", True)]
    first = dt.date(2026, 11, 28)
    return {"login": "ismoillooff", "createdAt": "2026-10-01T12:00:00Z",
            "fetched_at": "2026-12-02T08:15:00+00:00", "repos": repos,
            "inventory": {"total": len(repos), "public": sum(not r["isPrivate"] for r in repos),
                          "private": sum(r["isPrivate"] for r in repos)},
            "calendar": {"totalContributions": sum(counts), "weeks": [{"contributionDays": [
                {"date": (first + dt.timedelta(days=i)).isoformat(), "contributionCount": c}
                for i, c in enumerate(counts)]}]}}


class AnalyticsTests(unittest.TestCase):
    def test_new_public_private_empty_and_fork_repositories(self):
        data = fixture([repo("demo"), repo("secret", True)])
        before = g.analyse(data)
        empty = repo("brand-new", commits=0, size=0)
        empty["defaultBranchRef"] = None
        empty["pushedAt"] = None
        data = fixture(data["repos"] + [empty, repo("forked", fork=True, commits=999)])
        after = g.analyse(data)
        self.assertEqual((after["repos"], after["public"], after["private"]), (4, 3, 1))
        self.assertEqual(after["products"], before["products"] + 1)
        self.assertEqual(after["commits"], 10)

    def test_family_language_bytes_not_double_counted(self):
        data = fixture([repo("EduTester", size=100), repo("EduTester-V2", size=200),
                        repo("standalone", size=200, language="TypeScript")])
        result = g.analyse(data)
        self.assertEqual(result["products"], 2)
        self.assertEqual([r["pct"] for r in result["languages"]], [50, 50])
        self.assertEqual(result["focus"][0]["count"], 2)

    def test_streak_uses_calendar_and_preserves_fetch_timestamp(self):
        result = g.analyse(fixture())
        self.assertEqual((result["longest"], result["current"], result["active_days"]), (2, 1, 3))
        self.assertEqual(result["updated_at"], "2026-12-02T08:15:00+00:00")
        self.assertIn("08:15 UTC", result["updated_label"])

    def test_no_activity_and_empty_repository_inventory_render(self):
        result = g.analyse(fixture([], counts=(0, 0, 0, 0, 0)))
        result.update(live=0, site_checks=[])
        for theme in g.THEMES.values():
            for render in (g.hero, g.stats_card, g.languages_card, g.focus_card, g.activity_card, g.footer):
                ET.fromstring(render(theme, result))
        self.assertEqual((result["longest"], result["current"], result["language_count"]), (0, 0, 0))

    def test_partial_duplicate_and_wrong_owner_fail(self):
        for kind in ("partial", "duplicate", "wrong-owner"):
            data = fixture()
            if kind == "partial":
                data["inventory"]["total"] += 1
            elif kind == "duplicate":
                data["repos"][1]["name"] = data["repos"][0]["name"]
            else:
                data["login"] = "another-owner"
            with self.subTest(kind=kind), self.assertRaises(RuntimeError):
                g.analyse(data)

    def test_fetch_visits_every_page_and_bounds_contribution_dates(self):
        repos = [repo(f"repo-{i}", private=i % 2 == 0) for i in range(121)]
        calendar = fixture()["calendar"]
        calls = []

        def api(token, query, variables=None):
            self.assertEqual(token, "test-fixture")
            calls.append((query, variables))
            if query == g.CONTRIB_QUERY:
                self.assertLess(variables["from"], variables["to"])
                return {"viewer": {"contributionsCollection": {"contributionCalendar": calendar}}}
            offset = int(variables["cursor"] or 0)
            page = repos[offset:offset + 50]
            return {"viewer": {"login": "ismoillooff", "createdAt": "2026-10-01T12:00:00Z",
                               "public": {"totalCount": 60}, "private": {"totalCount": 61},
                               "repositories": {"totalCount": 121, "nodes": page,
                                                "pageInfo": {"hasNextPage": offset + 50 < 121,
                                                             "endCursor": str(offset + 50)}}}}

        with patch.dict(os.environ, {"METRICS_TOKEN": "  test-fixture\n"}, clear=True), patch.object(g, "graphql", side_effect=api):
            data = g.fetch()
        self.assertEqual(len(data["repos"]), 121)
        self.assertEqual(len(calls), 4)

    def test_does_not_use_single_repository_github_token(self):
        with patch.dict(os.environ, {"GITHUB_TOKEN": "test-fixture"}, clear=True), self.assertRaises(SystemExit):
            g.fetch()

    def test_malformed_secret_is_rejected_without_logging_its_value(self):
        with patch.dict(os.environ, {"METRICS_TOKEN": "secret\nsecond-line"}, clear=True):
            with self.assertRaises(RuntimeError) as caught:
                g.fetch()
        self.assertNotIn("second-line", str(caught.exception))

    def test_bot_landing_page_is_never_probed(self):
        with patch.object(g.urllib.request, "urlopen") as request:
            self.assertIsNone(g.probe_site({"name": "bot", "url": "https://t.me/example"}))
            request.assert_not_called()

    def test_http_results_and_timeout_are_distinct(self):
        site = {"name": "demo", "url": "https://example.com"}
        response = MagicMock()
        response.__enter__.return_value.status = 200
        with patch.object(g.urllib.request, "urlopen", return_value=response):
            self.assertEqual(g.probe_site(site)["state"], "responding")
        error = urllib.error.HTTPError(site["url"], 403, "forbidden", {}, None)
        with patch.object(g.urllib.request, "urlopen", side_effect=error):
            self.assertEqual(g.probe_site(site)["status"], 403)
        with patch.object(g.urllib.request, "urlopen", side_effect=TimeoutError):
            self.assertEqual(g.probe_site(site)["state"], "unreachable")

    def test_status_badges_cover_every_state(self):
        cases = [({"state": "responding", "status": 200}, "online"),
                 ({"state": "http_error", "status": 503}, "HTTP 503"),
                 ({"state": "unreachable", "status": None}, "offline")]
        for extra, label in cases:
            site = {"name": "Demo & Co", "url": "https://example.com", **extra}
            with self.subTest(label=label):
                svg = g.status_badge(site, "Dec 8, 09:00 UTC")
                root = ET.fromstring(svg)
                self.assertIn(f">{label}<", svg)
                self.assertIn("example.com", svg)
                self.assertGreater(float(root.get("width")), 40)
        self.assertNotIn('class="pulse"', g.status_badge({"name": "d", "url": "https://example.com",
                                                          "state": "unreachable", "status": None}, "now"))

    def test_token_expiry_warning_only_near_expiry(self):
        now = dt.datetime(2026, 12, 20, tzinfo=dt.timezone.utc)
        self.assertIsNone(g.token_expiry_warning(None, now))
        self.assertIsNone(g.token_expiry_warning("not a date", now))
        self.assertIsNone(g.token_expiry_warning("2027-03-01 00:00:00 UTC", now))
        soon = g.token_expiry_warning("2027-01-01 00:00:00 UTC", now)
        self.assertTrue(soon.startswith("::warning title=Renew METRICS_TOKEN::"))
        self.assertIn("Jan 1, 2027 (12 days left)", soon)
        self.assertNotIn(",", soon.split("::")[1])  # annotation properties are comma-separated
        self.assertIn("Jan 1, 2027", g.token_expiry_warning("2027-01-01 09:00:00 +0500", now))
        self.assertIn("has expired", g.token_expiry_warning("2026-12-19 00:00:00 UTC", now))

    def test_streak_labels_use_singular_for_one_day(self):
        result = g.analyse(fixture())
        result.update(live=0, site_checks=[])
        svg = g.stats_card(g.THEMES["dark"], result)
        self.assertIn("current: 1 day<", svg)
        self.assertIn(">2 days<", svg)

    def test_failed_api_never_rewrites_existing_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            assets = Path(tmp) / "assets"
            assets.mkdir()
            sentinel = assets / "stats.json"
            sentinel.write_text("last-success", encoding="utf-8")
            with patch.object(g, "ASSETS", assets), patch.object(g, "fetch", side_effect=RuntimeError("API down")):
                with self.assertRaises(RuntimeError):
                    g.main()
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "last-success")

    def test_generated_snapshot_contains_no_uncurated_private_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            checks = [{"name": "demo", "url": "https://example.com", "status": 200, "state": "responding"}]
            with patch.object(g, "ASSETS", Path(tmp)), patch.object(g, "fetch", return_value=fixture()), \
                 patch.object(g, "check_sites", return_value=checks), contextlib.redirect_stdout(io.StringIO()):
                g.main()
            summary = json.loads((Path(tmp) / "stats.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["live"], 1)
            self.assertIn(">online<", (Path(tmp) / "status" / "demo.svg").read_text(encoding="utf-8"))
            self.assertEqual(summary["updated_at"], "2026-12-02T08:15:00+00:00")
            for file in Path(tmp).rglob("*"):
                if file.is_file():
                    content = file.read_text(encoding="utf-8")
                    self.assertNotIn("confidential-fixture", content)
                    if file.suffix == ".svg":
                        ET.fromstring(content)


if __name__ == "__main__":
    unittest.main()
