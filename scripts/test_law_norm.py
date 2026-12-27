#!/usr/bin/env python3
"""Tests of scripts/law_norm.py. They make no request.

Run: python3 scripts/test_law_norm.py
"""
import contextlib
import io
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import law_norm as norm  # noqa: E402


class ParseRef(unittest.TestCase):
    def test_forms(self):
        self.assertEqual(norm.parse_ref("§ 4 KSchG"), ("par", "4", "KSCHG"))
        self.assertEqual(norm.parse_ref("626 BGB"), ("par", "626", "BGB"))
        self.assertEqual(norm.parse_ref("§ 1 Abs. 2 Satz 1 KSchG"), ("par", "1", "KSCHG"))
        self.assertEqual(norm.parse_ref("Art. 12 GG"), ("art", "12", "GG"))
        self.assertEqual(norm.parse_ref("§ 61b ArbGG"), ("par", "61b", "ARBGG"))
        self.assertEqual(norm.parse_ref("§ 168 SGB 9"), ("par", "168", "SGB IX"))

    def test_unknown_statute(self):
        with self.assertRaises(ValueError):
            norm.parse_ref("§ 1 XYZG")

    def test_url(self):
        self.assertEqual(norm.url_for("par", "61b", "ARBGG"), "https://www.gesetze-im-internet.de/arbgg/__61b.html")
        self.assertEqual(norm.url_for("art", "12", "GG"), "https://www.gesetze-im-internet.de/gg/art_12.html")


class Parse(unittest.TestCase):
    def test_absaetze_and_lists(self):
        p = norm.NormParser()
        p.feed('<h1>KSchG<br/>§ 17</h1><div class="jurAbsatz">(1) Er entlässt <dl><dt>1.</dt><dd>mehr als 5 Arbeitnehmer</dd></dl>innerhalb von 30 Tagen.</div>'
               '<div class="jurAbsatz">(2) Zweiter Absatz.</div>')
        self.assertEqual(len(p.paras), 2)
        self.assertIn("Arbeitnehmer innerhalb", p.paras[0])


class Sentences(unittest.TestCase):
    def test_abbreviations_do_not_split(self):
        s = norm.split_sentences("Nach § 2 Abs. 1 Nr. 3 gilt dies. Satz zwei folgt.")
        self.assertEqual(len(s), 2)

    def test_numbered_list_is_one_sentence(self):
        s = norm.split_sentences("Wenn das Arbeitsverhältnis 1. zwei Jahre, 2. fünf Jahre bestanden hat.")
        self.assertEqual(len(s), 1)

    def test_semicolon_stays_in_sentence(self):
        s = norm.split_sentences("Die Kündigung bedarf der Schriftform; die elektronische Form ist ausgeschlossen.")
        self.assertEqual(len(s), 1)


class Command(unittest.TestCase):
    """The command with a planted page: no request leaves the computer."""

    PAGE = ('<h1>Mustergesetz<br/>§ 4 Frist</h1><div class="jurAbsatz">(1) Die Klage ist binnen drei Wochen zu erheben. '
            'Dies gilt nicht im Fall des Abs. 2.</div><div class="jurAbsatz">(2) Zweiter Absatz.</div>')

    def run_main(self, fetch, *argv):
        old, norm.fetch = norm.fetch, fetch
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                return norm.main(list(argv)), out.getvalue()
        finally:
            norm.fetch = old

    def raises(self, error):
        def fetch(url):
            raise error
        return fetch

    def test_one_satz_of_one_absatz(self):
        code, text = self.run_main(lambda url: self.PAGE, "§ 4 KSchG", "--absatz", "1", "--satz", "2")
        self.assertEqual((code, text.strip().splitlines()[-1]), (0, "Abs. 1 Satz 2: Dies gilt nicht im Fall des Abs. 2."))

    def test_the_output_names_the_source(self):
        code, text = self.run_main(lambda url: self.PAGE, "§ 4 KSchG")
        self.assertEqual(code, 0)
        self.assertIn("Source: https://www.gesetze-im-internet.de/kschg/__4.html", text)
        self.assertIn("Abs. 2", text)

    def test_an_absatz_with_no_number_in_brackets_is_found_by_its_place(self):
        page = ('<h1>Mustergesetz<br/>§ 4 Frist</h1><div class="jurAbsatz">Erster Absatz.</div>'
                '<div class="jurAbsatz">Zweiter Absatz.</div>')
        code, text = self.run_main(lambda url: page, "§ 4 KSchG", "--absatz", "2")
        self.assertEqual(code, 0, text)
        self.assertIn("Zweiter Absatz.", text)
        self.assertNotIn("NOT FOUND", text)
        self.assertEqual(self.run_main(lambda url: page, "§ 4 KSchG", "--absatz", "3")[0], 1)

    def test_an_absatz_that_is_not_there(self):
        self.assertEqual(self.run_main(lambda url: self.PAGE, "§ 4 KSchG", "--absatz", "7")[0], 1)

    def test_a_missing_norm_and_a_refusal_have_their_own_exit_codes(self):
        self.assertEqual(self.run_main(self.raises(OSError("status 404")), "§ 4 KSchG")[0], 1)
        self.assertEqual(self.run_main(self.raises(OSError("status 500")), "§ 4 KSchG")[0], 2)
        for error in (norm.robots.Forbidden("no"), norm.robots.Blocked("no")):
            code, text = self.run_main(self.raises(error), "§ 4 KSchG")
            self.assertEqual(code, 2)
            self.assertIn("refused", text)

    def test_the_request_goes_through_the_one_reader(self):
        seen = []
        old, norm.robots.fetch = norm.robots.fetch, lambda url: seen.append(url) or self.PAGE.encode("iso-8859-1")
        try:
            self.assertIn("Mustergesetz", norm.fetch("https://www.gesetze-im-internet.de/kschg/__4.html"))
        finally:
            norm.robots.fetch = old
        self.assertEqual(seen, ["https://www.gesetze-im-internet.de/kschg/__4.html"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
