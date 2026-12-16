# SPDX-FileCopyrightText: 2026 Thomas Vincent <thomasvincent@gmail.com>
# SPDX-License-Identifier: MIT

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import build


class TestGallery(unittest.TestCase):
    def test_featured_examples_reference_listed_projects_and_full_revisions(self):
        site = json.loads((build.CONTENT / "sitemap.json").read_text())
        repos = [p["repo"] for s in site["sections"] for t in s["topics"] for p in t["pages"] if "repo" in p]
        self.assertGreaterEqual(len(site["featured"]), 3)
        self.assertEqual(len({e["repo"] for e in site["featured"]}), len(site["featured"]))
        for example in site["featured"]:
            self.assertEqual(repos.count(example["repo"]), 1)
            self.assertRegex(example["revision"], r"^[0-9a-f]{40}$")
            self.assertRegex(example["guide"], r"^(?:docs/)?[a-zA-Z0-9_-]+\.md#[a-z0-9-]+$")

    def test_build_links_examples_and_reports_current_distribution_separately(self):
        site = json.loads((build.CONTENT / "sitemap.json").read_text())
        entries = site["featured"]
        site["sections"] = [{"slug": "tools", "name": "Tools", "blurb": "Tools", "topics": [{
            "slug": "demo", "name": "Demo", "blurb": "Demo", "pages": [{"repo": e["repo"]} for e in entries],
        }]}]
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            out = cache / "site"
            (cache / "_user.json").write_text(json.dumps({"avatar_url": "", "created_at": "2020-01-01"}))
            for item in entries:
                repo = item["repo"]
                url = f'https://github.com/{site["owner"]}/{repo}'
                release = {"url": url + "/releases", "tag": "v2.1", "date": "2026-01-01",
                           "prerelease": repo == "MacGTD"}
                (cache / f"{repo}.json").write_text(json.dumps({
                    "name": repo, "html_url": url, "description": "Sample",
                    "release": None if repo == "foundry" else release,
                }))
                (cache / f"{repo}.html").write_text("<p>Example</p>")
            with patch.object(build, "CACHE", cache), patch.object(build, "OUT", out):
                build.build(site)

            home = (out / "index.html").read_text()
            topic = (out / "tools/demo/index.html").read_text()
            search = json.loads((out / "search.json").read_text())
            for item in entries:
                base = f'https://github.com/{site["owner"]}/{item["repo"]}'
                self.assertIn(f'{base}/blob/{item["revision"]}/{item["guide"]}', home)
                self.assertIn(f'{base}/commit/{item["revision"]}/checks', home)
                self.assertIn(f'/tools/demo/{item["repo"].lower()}/', home)
            self.assertIn(f"{len(entries)} public projects", home)
            self.assertIn("bash tests/test_natural_language_parser.sh</code>", home)
            for repo, text in (("MacGTD", "Pre-release"), ("plugin_doctor", "v2.1"), ("foundry", "Code available")):
                leaf = (out / f"tools/demo/{repo.lower()}/index.html").read_text()
                self.assertIn(text, home)
                self.assertIn(text, topic)
                self.assertIn(text, leaf)
                self.assertIn(text, next(p["d"] for p in search if p["t"] == repo))

    def test_card_escapes_release_tags(self):
        meta = {"name": "demo", "release": {"tag": "v1<rc>", "prerelease": True}}
        card = build.project_card({"meta": meta, "name": "Demo", "url": "/demo/", "summary": "Sample"})
        self.assertIn("Pre-release v1&lt;rc&gt;", card)
        self.assertNotIn("<rc>", card)

    def test_forks_and_archives_take_precedence_over_release_status(self):
        meta = {"name": "demo", "release": {"prerelease": True, "tag": "v1.0-rc"}}
        self.assertEqual(build.status_of(dict(meta, fork=True)), ("Fork", "muted"))
        self.assertEqual(build.status_of(dict(meta, archived=True)), ("Archived", "muted"))
