import contextlib
import copy
import datetime as dt
import importlib.util
import io
import json
import os
from pathlib import Path
import re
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
        for compact in (False, True):
            for render in (g.sheets.activity, g.sheets.domains):
                ET.fromstring(render(result, compact))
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

    def test_domain_sheet_marks_sites_that_do_not_answer(self):
        result = g.analyse(fixture())
        result.update(live=1, site_checks=[
            {"name": "up.uz", "url": "https://up.uz", "status": 200, "state": "responding"},
            {"name": "down.uz", "url": "https://down.uz", "status": None, "state": "unreachable"}])
        svg = g.sheets.domains(result, False)
        self.assertIn("1 of 2 domains answering", svg)
        self.assertEqual(svg.count("line-through"), 1)

    def test_streak_label_uses_singular_for_one_day(self):
        result = g.analyse(fixture(counts=(0, 3, 0, 0, 0)))
        self.assertIn(">1 day<", g.sheets.activity(result, False))

    def test_text_stays_inside_every_fixed_sheet(self):
        for item in g.CONFIG["projects"]:
            for size, limit in ((46, 308), (44, 348)):
                self.assertLessEqual(g.sheets.width(item["title"], size, "display"), limit, item["title"])
            for size, limit in ((15, 330), (16, 348)):
                self.assertLessEqual(g.sheets.width(item["kind"], size, "sans"), limit, item["title"])
            for line in g.sheets.wrap_items(item["stack"], 10, "mono", 308):
                self.assertLessEqual(g.sheets.width(line, 10, "mono"), 308, line)
                self.assertFalse(line.startswith("·") or line.endswith("·"), line)

    def test_committed_sheets_match_the_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(g, "ASSETS", Path(tmp)):
                g.render_static()
            drawn = {p.relative_to(tmp).as_posix(): p.read_text(encoding="utf-8") for p in Path(tmp).rglob("*.svg")}
        committed = {p.relative_to(ROOT / "assets").as_posix(): p.read_text(encoding="utf-8")
                     for p in (ROOT / "assets").rglob("*.svg")}
        self.assertEqual(sorted(drawn), sorted(committed))
        stale = [name for name in drawn if drawn[name] != committed[name]]
        self.assertEqual(stale, [], "run: python scripts/generate.py --static")

    def test_readme_images_exist_and_come_from_this_repository(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        raw = "https://raw.githubusercontent.com/ismoillooff/ismoillooff/"
        live, fixed = raw + "profile-metrics/assets/", raw + "main/"
        images = re.findall(r'(?:src|srcset)="([^"]+)"', readme)
        self.assertTrue(images)
        for image in images:
            if image.startswith(live):
                self.assertIn(image[len(live):], {"activity.svg", "activity-compact.svg", "domains.svg", "domains-compact.svg"})
            else:
                self.assertTrue(image.startswith(fixed), image)
                self.assertTrue((ROOT / image[len(fixed):]).is_file(), image)

    def test_failed_api_never_rewrites_existing_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            assets = Path(tmp) / "assets"
            assets.mkdir()
            sentinel = assets / "stats.json"
            sentinel.write_text("last-success", encoding="utf-8")
            with patch.object(g, "LIVE", assets), patch.object(g, "fetch", side_effect=RuntimeError("API down")):
                with self.assertRaises(RuntimeError):
                    g.main()
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "last-success")

    def test_generated_snapshot_contains_no_uncurated_private_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            checks = [{"name": "demo", "url": "https://example.com", "status": 200, "state": "responding"}]
            with patch.object(g, "LIVE", Path(tmp)), patch.object(g, "fetch", return_value=fixture()), \
                 patch.object(g, "check_sites", return_value=checks), \
                 contextlib.redirect_stdout(io.StringIO()):
                g.main()
            summary = json.loads((Path(tmp) / "stats.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["live"], 1)
            self.assertIn(">example.com<", (Path(tmp) / "domains.svg").read_text(encoding="utf-8"))
            self.assertEqual(summary["updated_at"], "2026-12-02T08:15:00+00:00")
            for file in Path(tmp).rglob("*"):
                if file.is_file():
                    content = file.read_text(encoding="utf-8")
                    self.assertNotIn("confidential-fixture", content)
                    if file.suffix == ".svg":
                        ET.fromstring(content)


if __name__ == "__main__":
    unittest.main()
