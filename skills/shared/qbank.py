#!/usr/bin/env python3
"""Question and mark scheme text from the question bank (Maimai-l/AL-questionbank), without the PDFs.

    python3 qbank.py paper 9231_w21_13            every question of a paper, with its mark scheme
    python3 qbank.py show 9618_s24_11_q02 [...]   single questions
    python3 qbank.py find --syllabus 9618 [--topic 8] [--text "ALTER TABLE"] [--limit 30]
    python3 qbank.py stats
    python3 qbank.py chapter [--syllabus 9702] [--topic 17]    list textbook chapters
    python3 qbank.py chapter 9702 2 [3 ...] [--save DIR]      chapter text (markdown)
    python3 qbank.py sources [--text "terminal velocity"]     source material; --text searches its pages
    python3 qbank.py source edx_ial_phy1 [--kind exam_practice]   sections of one source, with pages
    python3 qbank.py pages edx_ial_phy1 32-33 [--pdf] [--section "1A Exam"] [--save DIR]
    add --json for machine-readable output, --no-ms to leave the mark scheme out,
    --explain to add the worked explanation (9618 only)

The bank (caie.db, about 65 MB) is downloaded once from GitHub into --cache
(default ~/.cache/qbank). It holds 9709, 9231, 9618 and 9702 papers 2021-2026
(the admissions tests were archived in 2026-11), and Edexcel IAL Physics (syllabus WPH):
the specification's topics (1.3 Mechanics ... 5.6) and statements (subtopic 1.3.9), and
the Unit 1-3 papers WPH11, WPH12 and WPH13 January 2019 - June 2026 (470, 445 and 104
questions, ids WPH_j23_11_q05, series j/s/o = January/June/October, WPH_o25_11a_* the 1A
paper, WPH_j22_13u_* the unused paper; component = unit) with their schemes and
multiple-choice answers. WPH topics are set by rule; the statement
(subtopic) is approximate. Practice material tagged 精选 (find --tag):
the Edexcel IAL Student Book 1 Exam practice (109 questions, WPH_sb1_ch03_q05, component =
chapter; 33 carry the scheme of the past paper they come from, named in topic_note),
330 more Edexcel physics questions (220 end-of-chapter questions of Hodder's
Edexcel A Level Physics 1, ids WPH_hb1_ch03_q11, no mark scheme; 94 kinematics questions,
WPH_kpmt_*/WPH_ktop_* without schemes and 56 multiple choice WPH_kmcq_* with answers;
16 force questions WPH_frc_*),
145 9709 paper 4 questions from a mechanics workbook (9709_mwb_ch05_q03, 139 with the
scheme of their source paper), and the 108 exam-style questions of the Cambridge 9702
Physics Workbook (Sang & Jones; 9702_pwb_ch05_q02, chP1/chP2 for the practical-skills
chapters, component 2 or 4 by level, topic from the chapter; no answers). Figures in their
text are images under imgWPH/fig/, img9709/fig/ and img9702/fig/. Question and scheme text was checked against the original papers
(not yet for 9702: its text is OCR or, where q_quality is partial, the PDF text layer);
diagrams are described in the text only, so look at the PDF when a question has one
(has_diagram = 1). Mark scheme text is the scheme as printed, split by question.

Textbook chapters (books 9709_p1, 9709_p23, 9709_p4, 9709_p5, 9231, 9618, 9702, and
edx_ial_phy1 and edx_ial_phy2: Edexcel International A Level Physics Books 1 and 2,
syllabus WPH) are
markdown files on the same branch. `chapter` downloads only the chapters asked for into
the cache and prints them, with figure links pointing at GitHub; --save DIR writes the
chapter and its figures to DIR instead (the 9702 chapters are text only). Each CAIE chapter
is mapped to a syllabus topic: list with --topic to find the chapter for a weak topic
(the WPH chapters too, by the Edexcel specification's topics).
--refresh downloads again what the command uses (the bank changes as it is checked).

Source material (data/sources/, index.json) can be read page by page without caie.db:
the scanned Edexcel IAL Physics Student Book 1 (edx_ial_phy1, 228 pages, with the
owner's handwritten notes; page numbers are the printed ones, --pdf for PDF pages),
the Cambridge 9702 Physics Workbook (cie_phy_wb, 289 pages: exercises and exam-style
questions per chapter), two Save My Exams revision notes (sme_density_upthrust_viscous_drag,
sme_work_energy_power) and the practice PDFs. `pages` prints each page's text (OCR,
formulas in LaTeX) and the address of its page image; --save DIR writes the page
images and a markdown file. `source` lists chapters, sections, end-of-chapter exam
practice, checkpoints and worked examples with their pages. The books have no answers.
"""
import argparse, json, os, re, sqlite3, sys, urllib.error, urllib.parse, urllib.request

BASE = "https://raw.githubusercontent.com/Maimai-l/AL-questionbank/data/"
URL = BASE + "caie.db"


def download(path, tries=8, url=URL):
    """Download url to path, resuming a cut-off transfer with a Range request."""
    part = path + ".part"
    for k in range(tries):
        have = os.path.getsize(part) if os.path.exists(part) else 0
        req = urllib.request.Request(url, headers={"Range": f"bytes={have}-"} if have else {})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                total = have + int(r.headers.get("Content-Length") or 0)
                if have and r.status != 206:          # server ignored the range: start over
                    have, total = 0, int(r.headers.get("Content-Length") or 0)
                with open(part, "ab" if have else "wb") as f:
                    while True:
                        chunk = r.read(1 << 20)
                        if not chunk:
                            break
                        f.write(chunk)
            if os.path.getsize(part) >= total > 0:
                os.replace(part, path)
                return
        except urllib.error.HTTPError as e:
            if e.code == 416 and have:                # already complete
                os.replace(part, path)
                return
            if e.code in (403, 404):
                sys.exit(f"下载失败(HTTP {e.code}):网络设置里要允许 raw.githubusercontent.com")
        except OSError as e:
            if k == tries - 1:
                sys.exit(f"下载失败({e}):网络设置里要允许 raw.githubusercontent.com")
    sys.exit("下载多次中断,再运行一次会接着下载")


def connect(cache, refresh=False):
    path = os.path.join(os.path.expanduser(cache), "caie.db")
    if refresh and os.path.exists(path):
        os.remove(path)
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        print(f"下载题库 {URL}(约 65 MB,只下载一次)", file=sys.stderr)
        download(path)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    return con


def row(r, a):
    d = {"id": r["id"], "marks": r["marks"], "topic": r["topic_name"], "has_diagram": r["has_diagram"],
         "question": r["question_latex"] or r["question_text"]}
    if not a.no_ms:
        d["mark_scheme"] = r["ms_latex"] or r["ms_text"]
    if a.explain and r["explanation"]:
        d["explanation"] = json.loads(r["explanation"])
    if r["answer"]:
        d["answer"] = r["answer"]
    return d


def emit(rows, a):
    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return
    for d in rows:
        head = f"=== {d['id']}  [{d['marks'] or '?'} 分]  {d['topic'] or ''}"
        print(head + ("  (有图,看原卷)" if d["has_diagram"] else ""))
        print(d["question"] or "(无题干文本)")
        if "answer" in d:
            print(f"\n--- 答案: {d['answer']}")
        if "mark_scheme" in d:
            print("\n--- mark scheme\n" + (d["mark_scheme"] or "(无)"))
        if "explanation" in d:
            print("\n--- 详解\n" + json.dumps(d["explanation"], ensure_ascii=False, indent=1))
        print()


IMG = re.compile(r'(<img [^>]*src=")(imgs/[^"]+)(")|(!\[[^\]]*\]\()(imgs/[^)\s]+)(\))')


def fetch(rel, cache, refresh=False):
    """A file of the data branch, cached under cache/ at the same relative path."""
    path = os.path.join(os.path.expanduser(cache), *rel.split("/"))
    if refresh and os.path.exists(path):
        os.remove(path)
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        download(path, url=BASE + urllib.parse.quote(rel))
    return path


def topic_match(r, t):
    codes = [r["topic"], r["subtopic"]] + json.loads(r["topic_all"] or "[]")
    return any(c and (c == t or c.startswith(t + ".")) for c in codes)


def chapters(con, a):
    if not con.execute("SELECT name FROM sqlite_master WHERE name = 'chapters'").fetchone():
        sys.exit("这份题库没有 chapters 表;加 --refresh 重新下载")
    rows = con.execute("SELECT * FROM chapters ORDER BY book, chapter_no").fetchall()
    book, nums = (a.ids[0], a.ids[1:]) if a.ids else (None, [])
    rows = [r for r in rows if (not book or r["book"] == book)
            and (not a.syllabus or r["syllabus"] == a.syllabus)
            and (not a.topic or topic_match(r, a.topic))]
    if book and not rows:
        sys.exit("没有这本教材。教材:" + " ".join(
            r[0] for r in con.execute("SELECT DISTINCT book FROM chapters ORDER BY book")))
    if not nums:                                     # a list
        if a.json:
            print(json.dumps([{k: r[k] for k in ("book", "chapter_no", "title", "topic", "topic_name",
                                                 "subtopic", "words", "path")} for r in rows],
                             ensure_ascii=False, indent=1))
            return
        for r in rows:
            topic = " ".join(x for x in (r["topic"] or r["subtopic"], r["topic_name"]) if x)
            print(f"{r['book']:9} {r['chapter_no']:>3}  {r['title'][:46]:46}  {r['words']:>6} 词  {topic}")
        print(f"{len(rows)} 章。取正文:python3 qbank.py chapter <教材> <章号>")
        return
    want = {int(n) for n in nums}
    rows = [r for r in rows if r["chapter_no"] in want]
    if len(rows) < len(want):
        sys.exit(f"{book} 没有第 {' '.join(str(n) for n in sorted(want - {r['chapter_no'] for r in rows}))} 章")
    for r in rows:
        text = open(fetch(r["path"], a.cache, a.refresh), encoding="utf-8").read()
        folder = r["path"].rsplit("/", 1)[0]
        if a.save:
            os.makedirs(a.save, exist_ok=True)
            imgs = sorted({m.group(2) or m.group(5) for m in IMG.finditer(text)})
            for i in imgs:
                dst = os.path.join(a.save, *i.split("/"))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with open(fetch(f"{folder}/{i}", a.cache), "rb") as f, open(dst, "wb") as g:
                    g.write(f.read())
            out = os.path.join(a.save, os.path.basename(r["path"]))
            with open(out, "w", encoding="utf-8") as f:
                f.write(text)
            print(f"{out}  ({len(imgs)} 张图)")
            continue
        text = IMG.sub(lambda m: (m.group(1) + BASE + folder + "/" + m.group(2) + m.group(3)) if m.group(1)
                       else (m.group(4) + BASE + folder + "/" + m.group(5) + m.group(6)), text)
        if a.json:
            print(json.dumps({"book": r["book"], "chapter_no": r["chapter_no"], "title": r["title"],
                              "topic": r["topic"], "text": text}, ensure_ascii=False))
        else:
            print(f"=== {r['book']} 第 {r['chapter_no']} 章  {r['title']}  (考纲 {r['topic'] or r['subtopic'] or '-'})\n")
            print(text)



# ---- source material: notes, student books and question sheets, page by page ----

SRC_INDEX = "sources/index.json"
KINDS = {"notes": "笔记", "book": "教材", "questions": "练习题"}
SECTION_KINDS = {"chapter": "章", "section": "节", "exam_practice": "章末练习", "checkpoint": "节末练习",
                 "worked_example": "例题", "thinking_bigger": "拓展阅读", "question": "题"}
LINK = re.compile(r'(<img [^>]*src=")([^"]+)(")|(!\[[^\]]*\]\()([^)\s]+)(\))')


def load_sources(get):
    return json.load(open(get(SRC_INDEX), encoding="utf-8"))["sources"]


def find_source(get, sid):
    for e in load_sources(get):
        if e["id"] == sid:
            return e
    sys.exit(f"没有 {sid}。材料:" + " ".join(e["id"] for e in load_sources(get)))


def page_label(p):
    return f"p.{p['printed']} (PDF {p['pdf']})" if p["printed"] and p["printed"] != str(p["pdf"]) \
        else f"p.{p['pdf']}"


def where(e, no):
    """The narrowest section holding PDF page no."""
    hits = [s for s in e["sections"] if s["from"] <= no <= s["to"] and s["kind"] not in ("checkpoint", "worked_example")]
    hits.sort(key=lambda s: (s["to"] - s["from"], s["kind"] == "chapter"))
    return hits[0]["title"] if hits else ""


def pick_pages(e, pages, specs, use_pdf, section):
    """Page dicts for '32-33', '40', 'iii' (printed numbers unless use_pdf) and sections matching section."""
    want = []
    by_pdf = {p["pdf"]: p for p in pages}
    printed = {} if use_pdf else {p["printed"]: p for p in pages if p["printed"]}
    for spec in specs:
        for tok in str(spec).replace("，", ",").split(","):
            tok = tok.strip()
            if not tok:
                continue
            m = re.fullmatch(r"(\d+)\s*[-–]\s*(\d+)", tok)
            nums = range(int(m.group(1)), int(m.group(2)) + 1) if m else [tok]
            for n in nums:
                key = str(n)
                p = printed.get(key) if printed else None
                if p is None and (use_pdf or not printed or e.get("printed_offset") in (None, 0)):
                    p = by_pdf.get(int(key)) if key.isdigit() else None
                if p is None:
                    sys.exit(f"{e['id']} 没有第 {key} 页" + ("" if use_pdf else
                             "(书内页码;要按 PDF 页码取请加 --pdf)"))
                want.append(p)
    if section:
        key = section.lower()
        secs = [s for s in e["sections"] if key in f"{s['title']} {s['kind']} {SECTION_KINDS[s['kind']]}".lower()]
        if not secs:
            sys.exit(f"{e['id']} 没有名称含「{section}」的分节;python3 qbank.py source {e['id']} 列出分节")
        for s in secs:
            want += [by_pdf[n] for n in range(s["from"], s["to"] + 1)]
    seen, out = set(), []
    for p in want:
        if p["pdf"] not in seen:
            seen.add(p["pdf"]); out.append(p)
    return out


def sources_cmd(get, a):
    """List the source material, or search its page text with --text."""
    rows = [e for e in load_sources(get) if (not a.syllabus or e["exam"] == a.syllabus)]
    if a.text:
        key, hits = a.text.lower(), []
        for e in rows:
            for p in json.load(open(get(e["pages_json"]), encoding="utf-8"))["pages"]:
                i = p["text"].lower().find(key)
                if i >= 0:
                    snip = " ".join(p["text"][max(0, i - 60): i + 80].split())
                    hits.append({"id": e["id"], "pdf": p["pdf"], "printed": p["printed"],
                                 "section": where(e, p["pdf"]), "text": snip})
        if a.json:
            print(json.dumps(hits[:a.limit], ensure_ascii=False, indent=1)); return
        for h in hits[:a.limit]:
            print(f"{h['id']:34} {page_label(h):18} {h['section'][:30]:30}  …{h['text']}…")
        print(f"{len(hits)} 页含「{a.text}」" + (f",只列前 {a.limit} 页(--limit)" if len(hits) > a.limit else ""))
        return
    if a.json:
        print(json.dumps([{k: e[k] for k in ("id", "exam", "kind", "title", "pages", "file")} for e in rows],
                         ensure_ascii=False, indent=1)); return
    for e in rows:
        print(f"{e['id']:34} {e['exam']:4} {KINDS.get(e['kind'], e['kind']):4} {e['pages']:>4} 页  {e['title']}")
    print(f"{len(rows)} 份。分节:python3 qbank.py source <材料>;取页:python3 qbank.py pages <材料> 32-33")


def source_cmd(get, a):
    """The sections of one source, with their pages."""
    e = find_source(get, a.ids[0])
    secs = [s for s in e["sections"] if not a.kind or s["kind"] == a.kind]
    if a.json:
        print(json.dumps(dict(e, sections=secs), ensure_ascii=False, indent=1)); return
    print(f"=== {e['id']}  {e['title']}  {e['pages']} 页")
    if e.get("printed_offset"):
        print(f"页码为书内页码(PDF 页码 = 书内页码 + {e['printed_offset']});--pdf 改用 PDF 页码")
    for s in secs:
        a_, z = (s["printed_from"] or s["from"]), (s["printed_to"] or s["to"])
        pg = f"p.{a_}" if a_ == z else f"p.{a_}-{z}"
        indent = "" if s["kind"] in ("chapter", "question") or e["kind"] != "book" else "  "
        if s["kind"] in ("checkpoint", "worked_example"):
            indent = "    "
        extra = f"  {s['qid']}  [{s['marks'] or '?'} 分]" if s.get("qid") else ""
        print(f"{indent}{SECTION_KINDS[s['kind']]:5} {pg:12} {s['title']}{extra}")
    if e.get("no_text"):
        print(f"没有文字的页(PDF 页码):{compact(e['no_text'])};看页图")


def compact(nums):
    out, i = [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        out.append(str(nums[i]) if i == j else f"{nums[i]}-{nums[j]}")
        i = j + 1
    return ",".join(out)


def pages_cmd(get, a, link):
    """Text and page image of the pages asked for. link(rel) is the address a reader can open."""
    if not a.ids:
        sys.exit("用法:pages <材料> 32-33 [--pdf] [--section 'Exam practice'] [--save DIR]")
    e = find_source(get, a.ids[0])
    pages = json.load(open(get(e["pages_json"]), encoding="utf-8"))["pages"]
    got = pick_pages(e, pages, a.ids[1:], a.pdf, a.section)
    if not got:
        sys.exit("要给页码或 --section。分节:python3 qbank.py source " + e["id"])
    if a.save:
        os.makedirs(os.path.join(a.save, "imgs"), exist_ok=True)

        def keep(rel):
            if "://" in rel:
                return rel
            dst = os.path.join(a.save, "imgs", rel.rsplit("/", 1)[-1])
            with open(get(rel), "rb") as f, open(dst, "wb") as g:
                g.write(f.read())
            return "imgs/" + os.path.basename(dst)
        md = []
        for p in got:
            img = f"{e['id']}_p{p['pdf']:04d}.jpg"
            with open(get(p["image"]), "rb") as f, open(os.path.join(a.save, img), "wb") as g:
                g.write(f.read())
            md.append(f"## {page_label(p)}  {where(e, p['pdf'])}\n\n![page]({img})\n\n"
                      + relink(p["text"], keep))
        name = f"{e['id']}_p{got[0]['pdf']:04d}-{got[-1]['pdf']:04d}.md"
        with open(os.path.join(a.save, name), "w", encoding="utf-8") as f:
            f.write(f"# {e['title']}\n\n" + "\n\n".join(md) + "\n")
        print(f"{os.path.join(a.save, name)}  ({len(got)} 页，页图 {e['id']}_pNNNN.jpg)")
        return
    out = [{"id": e["id"], "pdf": p["pdf"], "printed": p["printed"], "section": where(e, p["pdf"]),
            "image": link(p["image"]), "text": relink(p["text"], link)} for p in got]
    if a.json:
        print(json.dumps(out, ensure_ascii=False, indent=1)); return
    for d in out:
        print(f"=== {d['id']}  {page_label(d)}  {d['section']}\n页图: {d['image']}\n")
        print((d["text"] or "(这一页没有文字，看页图)") + "\n")


def relink(text, fn):
    def sub(m):
        if m.group(1):
            return m.group(1) + fn(m.group(2)) + m.group(3)
        return m.group(4) + fn(m.group(5)) + m.group(6)
    return LINK.sub(sub, text)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["paper", "show", "find", "stats", "chapter", "sources", "source", "pages"])
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--syllabus")
    ap.add_argument("--topic", help="topic code, e.g. 8 or 1.2")
    ap.add_argument("--text")
    ap.add_argument("--limit", type=int, default=30)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-ms", action="store_true")
    ap.add_argument("--explain", action="store_true")
    ap.add_argument("--cache", default="~/.cache/qbank")
    ap.add_argument("--save", metavar="DIR", help="chapter: write the chapter and its figures to DIR")
    ap.add_argument("--refresh", action="store_true", help="download the bank (and chapters) again")
    ap.add_argument("--pdf", action="store_true", help="pages: PDF page numbers instead of the printed ones")
    ap.add_argument("--section", help="pages: every page of the sections whose name contains this")
    ap.add_argument("--kind", choices=list(SECTION_KINDS), help="source: only this kind of section")
    a = ap.parse_args()
    if a.cmd in ("sources", "source", "pages"):
        got = set()

        def get(rel):                      # each file once per run with --refresh, then from the cache
            path = fetch(rel, a.cache, a.refresh and rel not in got)
            got.add(rel)
            return path
        if a.cmd == "source" and not a.ids:
            sys.exit("用法:source <材料>;材料列表:python3 qbank.py sources")
        if a.cmd == "sources":
            sources_cmd(get, a)
        elif a.cmd == "source":
            source_cmd(get, a)
        else:
            pages_cmd(get, a, lambda r: r if "://" in r else BASE + urllib.parse.quote(r))
        return
    con = connect(a.cache, a.refresh)
    if a.cmd == "chapter":
        chapters(con, a)
        return
    if a.cmd == "stats":
        for r in con.execute("SELECT syllabus, COUNT(*) n, COUNT(DISTINCT qp_pdf) p, MIN(year) y0, MAX(year) y1 "
                             "FROM questions GROUP BY syllabus"):
            print(f"{r['syllabus']:5} {r['n']:5} 题  {r['p']:4} 份卷  {r['y0']}-{r['y1']}")
        return
    if a.cmd == "paper":
        rows = []
        for p in a.ids:
            rows += con.execute("SELECT * FROM questions WHERE id LIKE ? ORDER BY q", (p.rstrip("_") + "_q%",)).fetchall()
    elif a.cmd == "show":
        rows = [r for i in a.ids for r in con.execute("SELECT * FROM questions WHERE id = ?", (i,))]
    else:
        sql, args = "SELECT * FROM questions WHERE 1", []
        if a.syllabus:
            sql += " AND syllabus = ?"; args.append(a.syllabus)
        if a.topic:
            sql += " AND (topic = ? OR subtopic = ? OR subtopic LIKE ?)"; args += [a.topic, a.topic, a.topic + ".%"]
        if a.text:
            sql += " AND (COALESCE(question_latex, question_text) LIKE ? OR COALESCE(ms_latex, ms_text) LIKE ?)"
            args += [f"%{a.text}%"] * 2
        rows = con.execute(sql + " ORDER BY id LIMIT ?", args + [a.limit]).fetchall()
        if not a.json:
            for r in rows:
                first = (r["question_latex"] or r["question_text"] or "").strip().splitlines()[:1]
                print(f"{r['id']:22} {r['marks'] or '?':>3} 分  {(first[0] if first else '')[:90]}")
            print(f"{len(rows)} 题")
            return
    if not rows:
        sys.exit("没有找到。题号写法:9618_s24_11_q02;卷写法:9618_s24_11")
    emit([row(r, a) for r in rows], a)


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:          # output piped into head
        sys.stderr.close()
