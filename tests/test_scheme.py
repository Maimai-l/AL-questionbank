"""Mark schemes: how lib/scheme.py reads the maths ones (award codes at the line ends), and that
the manager, the marking panel and the exports all show their answers, codes and guidance apart.

    python3 -m unittest tests.test_scheme

The last class reads the bank in data/ and is skipped without it.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from support import HAVE_DATA  # noqa: E402
from app import marking  # noqa: E402
from lib import scheme  # noqa: E402
from manager import bank  # noqa: E402

MATHS = """3(a)  $y = 2x$
$\\frac{\\mathrm{d}y}{\\mathrm{d}x} = 2$  *M1 A1
Guidance: Differentiates.
Guidance: OE
$x = 1$  DM1  |  3
3(b)  Alternative method
$k = 4$  B2, 1, 0
Guidance: SC B1 for $k = -4$.  |  2
"""
PHYSICS = """3(a)  (for vaporisation):  |  B1
involves greater change in volume
or
involves greater separation
Allow 'gap' for 'separation'.
more work is done  |  M1
3(b)  $E = 5$  |  A1  |  Unit needed.
Do not accept $4$.
"""


class Read(unittest.TestCase):
    def test_award_rows(self):
        rows = scheme.award_rows(MATHS)
        self.assertEqual([(r["part"], r["code"]) for r in rows if r["code"]],
                         [("3(a)", "*M1 A1"), ("", "DM1"), ("", "B2, 1, 0")])
        self.assertIn("$y = 2x$\n", rows[0]["answer"])
        self.assertEqual(rows[0]["guide"], "Differentiates.\nOE")
        self.assertEqual(rows[-1]["guide"], "SC B1 for $k = -4$.")
        self.assertEqual(bank.scheme_rows(MATHS), rows)

    def test_codes(self):
        self.assertEqual(scheme.codes("(M1 A1FT)"), ["M1", "A1FT"])
        self.assertEqual(scheme.codes("B2, 1, 0"), ["B2,1,0"])
        self.assertEqual(scheme.values("depM1 **M1 B1†"), ["1", "1", "1"])

    def test_misplaced_codes(self):
        self.assertEqual(scheme.misplaced_codes(MATHS), [])
        for line in ("B1 Relates to $x$.", "$x = 1$ (M1 A1) Finds $x$.", "$x = 1$ [A1]", "M1 — Finds $x$."):
            self.assertEqual(scheme.misplaced_codes(line), [line])
        self.assertEqual(scheme.short_parts("1(a)  $x = 1$  B1  |  2\n1(b)  $x = 2$  B1  |  1\n"),
                         [("1(a)", 1, 2)])

    def test_continuation(self):
        """A line under a row without guidance runs on its answer; a remark is guidance."""
        rows = bank.scheme_rows(PHYSICS)
        self.assertEqual(rows[0]["answer"].splitlines()[-1], "involves greater separation")
        self.assertEqual(rows[0]["guide"], "Allow 'gap' for 'separation'.")
        self.assertEqual(rows[1]["answer"], "more work is done")
        self.assertEqual(rows[2]["guide"], "Unit needed.\nDo not accept $4$.")
        items = marking.code_items(PHYSICS)
        self.assertEqual([i["code"] for i in items], ["B1", "M1", "A1"])
        self.assertIn("greater separation", items[0]["answer"])
        self.assertEqual(items[1]["answer"], "more work is done")

    def test_marking_items(self):
        items = marking.code_items(MATHS)
        self.assertEqual([i["kind"] for i in items], ["M", "A", "DM", "B"])
        self.assertEqual(items[2]["depends"], 0)
        self.assertEqual(items[3]["partial"], [1, 0])

    def test_part_marked_by_score(self):
        """An attempt saved as a score, before the part had codes to tick, keeps its score."""
        part = [{"label": "a", "marks": 3, "kind": "codes", "items": marking.code_items(MATHS)[:3]}]
        self.assertEqual(marking.lost(part, {"a": {"score": 3}}), [])
        self.assertEqual([x["lost"] for x in marking.lost(part, {"a": {"score": 1}})], [2])
        self.assertEqual(len(marking.lost(part, {"a": {"ticks": [1, None, None], "score": 1}})), 2)


@unittest.skipUnless(HAVE_DATA, "needs data/ (python3 sync.py pull)")
class Bank(unittest.TestCase):
    def test_every_maths_scheme(self):
        """Every 9709 and 9231 scheme has its codes at the line ends, and enough of them for the
        marks, so that every part can be ticked code by code."""
        from lib import db
        wrong, by_score = [], []
        for r in db.connect().execute("SELECT * FROM questions WHERE syllabus IN ('9709', '9231') "
                                      "AND COALESCE(ms_latex, ms_text) IS NOT NULL"):
            ms = r["ms_latex"] or r["ms_text"]
            if not scheme.is_award_lines(ms) or scheme.misplaced_codes(ms) or scheme.short_parts(ms):
                wrong.append(r["id"])
            by_score += [r["id"] + p["label"] for p in marking.parts(r) if p["kind"] != "codes"]
        self.assertEqual(wrong, [])
        self.assertEqual(by_score, [])


if __name__ == "__main__":
    unittest.main()
