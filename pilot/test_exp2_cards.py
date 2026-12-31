"""Tests of exp2_cards.py on made-up cards. Nothing is downloaded."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import exp2_cards
from repro import Stop, sha256


class Cards(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.pilot, self.asked = Path(place.name), []
        self.folder = self.pilot / "data/exp2/hf_snapshot"
        self.folder.mkdir(parents=True)
        self.online = {"new/a": b"card a", "p/b": b"card b"}
        records = [{"repository": "p/a", "current_name": "new/a", "revision": "1" * 40, "card": {"file": "a.md", "sha256": sha256(b"card a")}},
                   {"repository": "p/b", "current_name": "p/b", "revision": "2" * 40, "card": {"file": "b.md", "sha256": sha256(b"card b")}},
                   {"repository": "p/c", "current_name": "p/c", "revision": "3" * 40, "card": None}]
        (self.folder / "hf_metadata.json").write_text(json.dumps({"repositories": records}))

    def fetch(self, url):
        self.asked.append(url)
        body = self.online.get(url.split("huggingface.co/")[1].split("/raw/")[0])
        return (body, None) if body is not None else (None, "HTTP 404")

    def start(self, command):
        shown = io.StringIO()
        with mock.patch.object(exp2_cards.hub, "fetch", self.fetch), mock.patch.object(exp2_cards.time, "sleep"), contextlib.redirect_stdout(shown):
            try:
                exp2_cards.main([command, "--pilot", str(self.pilot)])
            except Stop as problem:
                return shown.getvalue() + f"STOPPED {problem}"
        return shown.getvalue()

    def test_fetches_the_recorded_cards_once(self):
        self.assertIn("2 missing", self.start("check"))
        self.assertEqual(self.asked, [])
        self.assertNotIn("STOPPED", self.start("fetch"))
        self.assertEqual(self.asked[0], "https://huggingface.co/new/a/raw/" + "1" * 40 + "/README.md")
        self.start("fetch")
        self.assertEqual(len(self.asked), 2)
        self.assertEqual((self.folder / "cards/b.md").read_bytes(), b"card b")

    def test_a_changed_or_removed_card_is_never_stored(self):
        self.online = {"new/a": b"another text"}
        shown = self.start("fetch")
        self.assertIn("p/a: not the recorded text", shown)
        self.assertIn("p/b: HTTP 404", shown)
        self.assertIn("STOPPED", shown)
        self.assertEqual(list((self.folder / "cards").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
