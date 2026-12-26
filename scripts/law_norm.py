#!/usr/bin/env python3
"""The current text of a German federal norm, from gesetze-im-internet.de. For Germany only.

  python3 scripts/law_norm.py "§ 4 KSchG"
  python3 scripts/law_norm.py "626 BGB" --absatz 2
  python3 scripts/law_norm.py "§ 102 BetrVG" --absatz 1 --satz 3
  python3 scripts/law_norm.py "Art. 12 GG"
  python3 scripts/law_norm.py --list            # the statutes that the script knows

Output: the heading, the address, the date of the request, then the norm in its Absätze
and numbered Sätze. The count of the Sätze is a guess: compare it with the page before
you cite a Satz number.

A table in a norm (for example § 147 SGB III) comes out as digits in one line: read it on the page.

The request goes through scripts/robots.py, as each request of the system: it asks the
robots.txt of the site and sends the one client name.

Exit codes: 0 found, 1 norm not found (404 or no text), 2 bad input, a refusal or a network error.
Standard library only.
"""
import argparse
import datetime as dt
import html
import os
import re
import sys
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import robots  # noqa: E402

BASE = "https://www.gesetze-im-internet.de"

# The short name of a statute (upper case) -> its folder on gesetze-im-internet.de
STATUTES = {
    "BGB": "bgb",
    "KSCHG": "kschg",
    "BETRVG": "betrvg",
    "AGG": "agg",
    "ARBZG": "arbzg",
    "MILOG": "milog",
    "BURLG": "burlg",
    "EFZG": "entgfg",
    "ENTGFG": "entgfg",
    "MUSCHG": "muschg_2018",
    "BEEG": "beeg",
    "SGB IX": "sgb_9_2018",
    "SGB III": "sgb_3",
    "SGB IV": "sgb_4",
    "SGB II": "sgb_2",
    "SGB V": "sgb_5",
    "SGB VI": "sgb_6",
    "SGB X": "sgb_10",
    "TZBFG": "tzbfg",
    "NACHWG": "nachwg",
    "AÜG": "a_g",
    "AUEG": "a_g",
    "ARBGG": "arbgg",
    "TVG": "tvg",
    "HGB": "hgb",
    "GG": "gg",
    "GEWO": "gewo",
    "ZPO": "zpo",
    "PFLEGEZG": "pflegezg",
    "FPFZG": "fpfzg",
    "ARBPLSCHG": "arbplschg",
    "HAG": "hag",
    "ENTGTRANSPG": "entgtranspg",
    "ARBSCHG": "arbschg",
    "BDSG": "bdsg_2018",
    "HINSCHG": "hinschg",
    "ESTG": "estg",
    "BBIG": "bbig_2005",
    "GVG": "gvg",
}

ROMAN = {"1": "I", "2": "II", "3": "III", "4": "IV", "5": "V", "6": "VI",
         "9": "IX", "10": "X"}

# Short forms that end with a full stop and do not end a sentence.
NO_SPLIT = ["Abs", "Nr", "Art", "Buchst", "bzw", "vgl", "z. B", "d. h", "u. a",
            "S", "ff", "f", "Ziff", "lit", "ggf", "sog", "usw", "etc", "Halbs",
            "i. S", "i. V", "v. H", "Kap"]


def parse_ref(ref: str):
    """'§ 4 Abs. 1 KSchG' / '626 BGB' / 'Art. 12 GG' / '§ 167 SGB IX' -> (kind, number, statute)."""
    s = ref.strip()
    kind = "art" if re.match(r"^\s*Art(\.|ikel)?\s", s, re.I) else "par"
    s = re.sub(r"^\s*(§§?|Art(\.|ikel)?)\s*", "", s, flags=re.I)
    m = re.match(r"^(\d+[a-z]?)\b(.*)$", s, re.I)
    if not m:
        raise ValueError(f"cannot read a norm number in: {ref!r}")
    number, rest = m.group(1).lower(), m.group(2)
    # Drop 'Abs. 2', 'Satz 1', 'Nr. 3' before the statute name.
    rest = re.sub(r"\b(Abs\.?|Absatz|Satz|S\.|Nr\.?|Halbs\.?)\s*\d+[a-z]?", "", rest, flags=re.I).strip()
    statute = re.sub(r"\s+", " ", rest).upper()
    statute = re.sub(r"^SGB\s*(\d+)$", lambda x: "SGB " + ROMAN.get(x.group(1), x.group(1)), statute)
    if statute not in STATUTES:
        raise ValueError(f"unknown statute {statute!r}. Known: {', '.join(sorted(STATUTES))}")
    return kind, number, statute


def url_for(kind, number, statute):
    slug = STATUTES[statute]
    page = f"art_{number}" if kind == "art" else f"__{number}"
    return f"{BASE}/{slug}/{page}.html"


class NormParser(HTMLParser):
    """The h1 heading of the page and the text of each div.jurAbsatz."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.heading, self.paras = [], []
        self._in_h1 = False
        self._depth = 0          # div depth inside the current jurAbsatz
        self._buf = None

    def handle_starttag(self, tag, attrs):
        cls = dict(attrs).get("class", "") or ""
        if tag == "h1":
            self._in_h1 = True
        if tag == "br" and self._in_h1:
            self.heading.append(" | ")
        if tag == "div":
            if self._buf is not None:
                self._depth += 1
            elif "jurAbsatz" in cls.split():
                self._buf, self._depth = [], 1
        if self._buf is not None and tag in ("dt", "dd", "li", "br", "p"):
            self._buf.append(" ")

    def handle_endtag(self, tag):
        if self._buf is not None and tag in ("dt", "dd", "li", "p", "dl"):
            self._buf.append(" ")
        if tag == "h1":
            self._in_h1 = False
        if tag == "div" and self._buf is not None:
            self._depth -= 1
            if self._depth == 0:
                text = re.sub(r"\s+", " ", "".join(self._buf)).strip()
                if text:
                    self.paras.append(text)
                self._buf = None

    def handle_data(self, data):
        if self._in_h1:
            self.heading.append(data)
        if self._buf is not None:
            self._buf.append(data)


def split_sentences(text: str):
    """The Sätze of a text, as a guess. A short form of the law and a number with a full stop do not end a Satz."""
    protected = text
    for ab in NO_SPLIT:
        protected = re.sub(rf"(?<![\w]){re.escape(ab)}\.", ab.replace(".", "\x00") + "\x00", protected)
    protected = re.sub(r"(\d)\.(?=\s)", "\\1\x00", protected)  # '1. Januar', list numbers
    parts = re.split(r"(?<=[.;:!?])\s+(?=[A-ZÄÖÜ§(])", protected)
    # Only a full stop ends a Satz in the count of the law: a part that ends with ';' or ':' is joined again.
    out, cur = [], ""
    for p in parts:
        cur = f"{cur} {p}".strip() if cur else p
        if cur.endswith("."):
            out.append(cur)
            cur = ""
    if cur:
        out.append(cur)
    return [s.replace("\x00", ".") for s in out]


def fetch(url):
    """The page as text. The site sends ISO 8859-1."""
    return robots.fetch(url).decode("iso-8859-1")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ref", nargs="?", help='for example "§ 4 KSchG", "Art. 12 GG"')
    ap.add_argument("--absatz", help="print only this Absatz, for example 2 or 1a")
    ap.add_argument("--satz", type=int, help="print only this Satz (needs --absatz, or the norm has one Absatz)")
    ap.add_argument("--list", action="store_true", help="list the statutes that the script knows")
    a = ap.parse_args(argv)

    if a.list:
        for k in sorted(STATUTES):
            print(f"{k:12} {BASE}/{STATUTES[k]}/")
        return 0
    if not a.ref:
        ap.print_usage()
        return 2
    try:
        kind, number, statute = parse_ref(a.ref)
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    url = url_for(kind, number, statute)
    try:
        page = fetch(url)
    except (robots.Forbidden, robots.Blocked) as error:
        print(f"ERROR: refused: {error}. Try no other address and no other tool for this site in this run.", file=sys.stderr)
        return 2
    except OSError as error:
        if str(error) == "status 404":
            print(f"NOT FOUND: {url} (no norm has this number, or the name of the statute in the address is wrong)")
            return 1
        print(f"ERROR: network: {error}", file=sys.stderr)
        return 2

    p = NormParser()
    p.feed(page)
    heading = html.unescape(re.sub(r"\s+", " ", "".join(p.heading))).strip()
    if not p.paras:
        print(f"NOT FOUND: {url} has no norm text (the norm is repealed, or the layout of the page changed)")
        print(f"Heading: {heading}")
        return 1

    print(heading)
    print(f"Source: {url}")
    print(f"Read on: {dt.date.today().isoformat()} (not the official text: gesetze-im-internet.de)")
    print("The count of the Sätze is a guess: compare it with the page before you cite.\n")

    paras = p.paras
    for i, para in enumerate(paras, 1):
        m = re.match(r"^\((\d+[a-z]?)\)\s*", para)
        label = m.group(1) if m else (str(i) if len(paras) > 1 else "–")
        body = para[m.end():] if m else para
        if a.absatz is not None and label != str(a.absatz) and not (label == "–" and a.absatz == "1"):
            continue
        sents = split_sentences(body)
        if a.satz is not None:
            if a.absatz is None and len(paras) > 1:
                print("ERROR: --satz needs --absatz for a norm with several Absätze", file=sys.stderr)
                return 2
            if not 1 <= a.satz <= len(sents):
                print(f"NOT FOUND: Absatz {label} has {len(sents)} Sätze (a guess)")
                return 1
            prefix = f"Abs. {label} " if label != "–" else ""
            print(f"{prefix}Satz {a.satz}: {sents[a.satz - 1]}")
            return 0
        print(f"Abs. {label}" if label != "–" else "(one Absatz)")
        for j, s in enumerate(sents, 1):
            print(f"  Satz {j}: {s}")
        print()
    if a.absatz is not None and not any(
            re.match(rf"^\({re.escape(a.absatz)}\)", x) for x in paras) and not (len(paras) == 1 and a.absatz == "1"):
        print(f"NOT FOUND: no Absatz {a.absatz} in {url}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
