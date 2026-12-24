#!/usr/bin/env python3
"""Specification topics and statements for WPH (Edexcel IAL Physics) questions and chapters.

    python3 pipeline/tags/wph_topics.py chapters [--write]     # chapters table: WPH book chapters
    python3 pipeline/tags/wph_topics.py questions [--write]    # every WPH row (past papers and 精选)

syllabus.json (pipeline/tags/syllabus_wph.py) has eleven content topics (1.3 Mechanics ...
5.6 Astrophysics and Cosmology), 171 numbered statements ("1.3.9") and the practical-skill
sections of units 3 and 6. A question's `topic` is the content topic and its `subtopic`
the statement, as 9702 stores section and subsection.

As physics_topics.py does for 9702, a topic is described by the student-book chapters
that teach it (CHAPTER_TOPICS, by hand from the books' contents pages) together with its
statements (counted five times), and a question goes to the topic with the highest
TF-IDF cosine similarity, among the topics of its unit (UNIT_TOPICS; units 3 and 6, the
practical papers, among the content of units 1-2 and 4-5). The statement is then the best
match inside that topic; each statement's description is its own wording three times plus
the book sections (the numbered "1A.3 Adding forces" sections of the chapters) that match
it best. Multiple-choice questions are scored on the question alone, others on the
question and its mark scheme.

Practice questions (tags 精选) whose source puts them in a topic keep that topic
(BOOK_TOPICS: the Hodder chapter, the Student Book 1 chapter, the Kinematics and Forces sets); only the statement is
chosen. Rows whose topic_source is 'model' (checked by the tagger) are left alone.
"""
import argparse, collections, glob, json, math, os, re, sqlite3, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from lib import paths  # noqa: E402

CHAPTER_TOPICS = {
    "edx_ial_phy1": {2: "1.3", 3: "1.3", 4: "1.3", 5: "1.4", 6: "1.4", 7: "2.3", 8: "2.3", 9: "2.3",
                     10: "2.3", 11: "2.4", 12: "2.4"},
    "edx_ial_phy2": {1: "4.3", 2: "4.3", 3: "4.4", 4: "4.4", 5: "4.4", 6: "4.5", 7: "4.5", 8: "4.5",
                     9: "5.3", 10: "5.4", 11: "5.5", 12: "5.6", 13: "5.6"},
}
UNIT_TOPICS = {"1": ["1.3", "1.4"], "2": ["2.3", "2.4"], "3": ["1.3", "1.4", "2.3", "2.4"],
               "4": ["4.3", "4.4", "4.5"], "5": ["5.3", "5.4", "5.5", "5.6"],
               "6": ["4.3", "4.4", "4.5", "5.3", "5.4", "5.5", "5.6"]}
AS_TOPICS = ["1.3", "1.4", "2.3", "2.4"]
# 精选 sets: series -> topic, or for Hodder (hb1) chapter -> topic
BOOK_TOPICS = {
    "hb1": {3: "1.3", 4: "1.3", 5: "1.3", 6: "1.3", 7: "2.4", 8: "2.4", 9: "2.4", 10: "2.4", 11: "2.4",
            12: "1.4", 13: "1.4", 14: "2.3", 15: "2.3", 16: "2.3", 17: "2.3"},
    "kpmt": "1.3", "ktop": "1.3", "kmcq": "1.3", "frc": "1.3",
}
BOOK_TOPICS["sb1"] = CHAPTER_TOPICS["edx_ial_phy1"]      # Student Book 1 Exam practice, by chapter
BOOK_TOPICS["sb2"] = CHAPTER_TOPICS["edx_ial_phy2"]      # Student Book 2 Exam practice, by chapter
SECTION = re.compile(r"^#{1,2} (?:\d{1,2}[A-D] )?\d{1,2} [A-Z][A-Z'’\-]+\b.*$", re.M)
STOP = set("the a an of to and in is are be by for on at as with that this which what from "
           "it its or not their they was were has have will can each than then when where how "
           "into these there also any all two one more most such may must use used using able "
           "understand know equation equations".split())


def tokens(text):
    w = [x for x in re.findall(r"[a-z][a-z\-]+", (text or "").lower()) if x not in STOP and len(x) > 2]
    return w + [a + " " + b for a, b in zip(w, w[1:])]


class Tfidf:
    def __init__(self, docs):
        self.n = len(docs)
        self.df = collections.Counter()
        for d in docs.values():
            self.df.update(set(d))
        self.vec = {k: self.unit(d) for k, d in docs.items()}

    def unit(self, counts):
        w = {k: (1 + math.log(v)) * math.log(self.n / self.df[k])
             for k, v in counts.items() if 0 < self.df.get(k, 0) < self.n}
        norm = math.sqrt(sum(x * x for x in w.values())) or 1.0
        return {k: x / norm for k, x in w.items()}

    def rank(self, counts, keys):
        q = self.unit(counts)
        return sorted(((sum(x * self.vec[k].get(t, 0) for t, x in q.items()), k) for k in keys
                       if k in self.vec), reverse=True)


def chapter_files():
    for book, table in CHAPTER_TOPICS.items():
        for f in sorted(glob.glob(os.path.join(paths.BOOKS, book, f"{book}_ch*.md"))):
            no = int(re.search(r"_ch(\d+)", f).group(1))
            if no in table:
                yield book, no, table[no], open(f, encoding="utf-8").read()


class Classifier:
    def __init__(self):
        spec = json.load(open(paths.SYLLABUS, encoding="utf-8"))["WPH"]["topics"]
        self.spec = spec
        self.group_name = {t["component"]: t["component_name"] for t in spec.values()}
        stmts = {c: t for c, t in spec.items() if "statement" in t}
        # topics: chapters + statements x5
        docs = collections.defaultdict(collections.Counter)
        sections = []                               # (topic, text) of each numbered book section
        for _book, _no, topic, text in chapter_files():
            docs[topic].update(tokens(text))
            cuts = [m.start() for m in SECTION.finditer(text)] + [len(text)]
            sections += [(topic, text[a:b]) for a, b in zip(cuts, cuts[1:])]
        for c, t in stmts.items():
            for k, v in collections.Counter(tokens(" ".join(t["outcomes"]))).items():
                docs[t["component"]][k] += 5 * v
        self.topics = Tfidf(docs)
        # statements: own wording x3 + the book sections closest to them
        sdocs = {c: collections.Counter({k: 3 * v for k, v in collections.Counter(
            tokens(" ".join(t["outcomes"]))).items()}) for c, t in stmts.items()}
        plain = Tfidf(sdocs)
        for topic, text in sections:
            cand = [c for c in stmts if stmts[c]["component"] == topic]
            best = plain.rank(collections.Counter(tokens(text)), cand)
            if best and best[0][0] > 0:
                sdocs[best[0][1]].update(tokens(text))
        self.stmts = Tfidf(sdocs)
        self.by_topic = collections.defaultdict(list)
        for c, t in stmts.items():
            self.by_topic[t["component"]].append(c)

    def classify(self, text, ms=None, unit=None, topic=None, mcq=False):
        body = (text or "") + ("" if mcq else " " + (ms or ""))
        counts = collections.Counter(tokens(body))
        ranked = [(s, t) for s, t in self.topics.rank(counts, [topic] if topic else
                                                      UNIT_TOPICS.get(str(unit), AS_TOPICS))]
        if not ranked:
            return {}
        top = ranked[0][1]
        st = self.stmts.rank(counts, self.by_topic[top])
        sub = st[0][1] if st and st[0][0] > 0 else None
        return {"topic": top, "topic_name": self.group_name[top],
                "topic_all": [c for _s, c in st[:3]],
                "topic_margin": round(ranked[0][0] - ranked[1][0], 4) if len(ranked) > 1 else None,
                "subtopic": sub, "subtopic_name": self.spec[sub]["name"] if sub else None}


_clf = None


def classifier():
    global _clf
    _clf = _clf or Classifier()
    return _clf


def tag_questions(qs, cache=None):
    """{id: topic fields} for wph_papers.py rows: q has id, text, unit, mcq, ms_text."""
    clf, out = classifier(), {}
    for q in qs:
        o = (cache or {}).get(q["id"])
        text = (o or {}).get("latex") or q.get("text") or ""
        r = clf.classify(text, q.get("ms_text"), q.get("unit"), mcq=q.get("mcq"))
        if r:
            r["source"] = "syllabus"
            out[q["id"]] = r
    return out


def do_chapters(write):
    con = sqlite3.connect(paths.DB)
    clf = classifier()
    upd = []
    for book, table in CHAPTER_TOPICS.items():
        for cid, no, path in con.execute("SELECT id, chapter_no, path FROM chapters WHERE book = ?", (book,)):
            topic = table.get(no)
            if not topic:
                continue
            text = open(os.path.join(paths.DATA, path), encoding="utf-8").read()
            r = clf.classify(text, topic=topic)
            upd.append((topic, clf.group_name[topic], r["subtopic"], r["subtopic_name"],
                        json.dumps(r["topic_all"]), cid))
            print(f"  {cid:24} {topic} {clf.group_name[topic][:30]:30} 主考点 {r['subtopic']}")
    print(f"{len(upd)} 章有主题(Working as a physicist、Maths skills、Preparing for your exams 不对应主题)")
    if write:
        con.executemany("UPDATE chapters SET topic=?, topic_name=?, subtopic=?, subtopic_name=?, topic_all=? "
                        "WHERE id=?", upd)
        con.commit()
        print("已写入 chapters 表")


def do_questions(write):
    con = sqlite3.connect(paths.DB)
    con.row_factory = sqlite3.Row
    clf = classifier()
    rows = con.execute("SELECT id, series, component, question_latex, question_text, ms_text, qtype, tags, "
                       "topic FROM questions WHERE syllabus = 'WPH' AND COALESCE(topic_source, '') != 'model'"
                       ).fetchall()
    upd, by = [], collections.Counter()
    for r in rows:
        fixed = BOOK_TOPICS.get(r["series"])
        if isinstance(fixed, dict):
            fixed = fixed.get(int(r["component"]))
        tags = json.loads(r["tags"] or "[]")
        if "精选" in tags and not fixed:
            unit = None                                       # a practice set with no known topic
        else:
            unit = r["component"]
        res = clf.classify(r["question_latex"] or r["question_text"], r["ms_text"], unit, topic=fixed,
                           mcq=r["qtype"] == "mcq")
        if not res:
            continue
        by[res["topic"]] += 1
        upd.append((res["topic"], res["topic_name"], json.dumps(res["topic_all"]), res["topic_margin"],
                    "book" if fixed else "syllabus", res["subtopic"], res["subtopic_name"], r["id"]))
    print(f"WPH {len(rows)} 题;按主题:" + ",".join(f"{k} {v}" for k, v in sorted(by.items())))
    if write:
        con.executemany("UPDATE questions SET topic=?, topic_name=?, topic_all=?, topic_margin=?, topic_source=?, "
                        "subtopic=?, subtopic_name=? WHERE id=?", upd)
        con.executemany("UPDATE q_fts SET topic_name=? WHERE id=?", [(u[1], u[-1]) for u in upd])
        con.commit()
        print("已写入")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["chapters", "questions"])
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    do_chapters(a.write) if a.cmd == "chapters" else do_questions(a.write)


if __name__ == "__main__":
    main()
