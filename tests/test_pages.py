"""The data manager's pages in a browser (Playwright, Chromium): each page's main path,
clicked through as a person would, with no script error, no failed request and no error
message on the way.

    pip install playwright && playwright install chromium     (once)
    python3 -m unittest tests.test_pages

Skipped when Playwright or data/ is missing. QB_CHROMIUM names a Chromium to use in
place of Playwright's own. Like test_manager.py, it writes only to temporary folders
(support.py).
"""
import asyncio
import os
import sys
import re
import socket
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from support import HAVE_DATA, questions  # noqa: E402

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:
    sync_playwright = None

READY = sync_playwright is not None and HAVE_DATA
SERVER = BROWSER = PW = None


def _serve():
    """The server on a thread of its own, on a free port, without the automatic flows."""
    from aiohttp import web
    from manager import server
    app = server.make_app()
    del app.cleanup_ctx[app.cleanup_ctx.index(server.watch_bank)]
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    loop = asyncio.new_event_loop()
    runner = web.AppRunner(app)
    loop.run_until_complete(runner.setup())
    loop.run_until_complete(web.TCPSite(runner, "127.0.0.1", port).start())
    threading.Thread(target=loop.run_forever, daemon=True).start()

    def stop():
        asyncio.run_coroutine_threadsafe(runner.cleanup(), loop).result(30)
        loop.call_soon_threadsafe(loop.stop)
    return f"http://127.0.0.1:{port}", stop


def setUpModule():
    global SERVER, BROWSER, PW
    if not READY:
        return
    SERVER = _serve()
    PW = sync_playwright().start()
    exe = os.environ.get("QB_CHROMIUM")
    try:
        # the full Chromium: the headless shell launched by default has no PDF viewer, so a tab
        # that opens a PDF (test_find_a_paper) never finishes loading
        BROWSER = PW.chromium.launch(executable_path=exe) if exe else PW.chromium.launch(channel="chromium")
    except Exception:
        if not os.path.exists("/opt/pw-browsers/chromium"):
            raise
        BROWSER = PW.chromium.launch(executable_path="/opt/pw-browsers/chromium")


def tearDownModule():
    if BROWSER:
        BROWSER.close()
    if PW:
        PW.stop()
    if SERVER:
        SERVER[1]()


def make_set(name, items):
    from manager import sets
    return sets.create(name, items)["id"]


@unittest.skipUnless(READY, "needs Playwright and data/")
class Page(unittest.TestCase):
    """A fresh page per test; every script error, failed request and error toast is kept
    and the test fails on any of them."""
    def setUp(self):
        self.base = SERVER[0]
        self.ctx = BROWSER.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
        self.page = self.ctx.new_page()
        self.problems = []
        p = self.page
        p.on("pageerror", lambda e: self.problems.append(f"script: {e}"))
        p.on("console", lambda m: m.type == "error" and not m.text.startswith("Failed to load resource")
             and self.problems.append(f"console: {m.text}"))
        p.on("response", lambda r: r.status >= 400 and r.url not in self.allowed
             and self.problems.append(f"{r.status} {r.request.method} {r.url[len(self.base):]}"))
        self.allowed = set()
        p.set_default_timeout(30000)
        expect.set_options(timeout=30000)

    def tearDown(self):
        try:
            errors = self.page.locator(".toast--error").all_inner_texts()
        except Exception:
            errors = []
        self.ctx.close()
        problems = self.problems + [f"toast: {t}" for t in errors]
        self.assertEqual(problems, [])

    def go(self, hash_):
        self.page.goto(f"{self.base}/#/{hash_}")
        expect(self.page.locator("#boot")).to_have_count(0)      # the loader has finished
        self.page.mouse.move(1430, 890)                          # off the sidebar

    def button(self, name, **kw):
        return self.page.get_by_role("button", name=name, exact=True, **kw)

    def toast_ok(self):
        expect(self.page.locator(".toast--success").last).to_be_visible()


class QueryPage(Page):
    def test_pick_and_add(self):
        """Narrow the table, open a question, pick two, add them to a new set, then search."""
        p = self.page
        self.go("query")
        rows = p.locator("table tbody tr[data-k]")
        expect(rows.first).to_be_visible()
        head = p.locator(".headline")
        one = head.inner_text()
        p.locator(".dm-cond label.check", has_text="Paper 3").click()   # Paper 1 and 3
        expect(head).not_to_have_text(one)
        total = head.inner_text()
        rows.nth(0).click()
        expect(p.locator(".detail .qimg").first).to_be_visible()
        rows.nth(1).click(modifiers=["Shift"])
        expect(p.locator(".selbar b")).to_have_text("2")
        self.button("加入题组").click()
        dlg = p.get_by_role("dialog")
        dlg.get_by_label("名称").fill("测试 查询页")
        dlg.get_by_role("button", name="加入题组").click()
        self.toast_ok()
        from manager import sets
        self.assertEqual([len(s["items"]) for s in sets.all_sets() if s["name"] == "测试 查询页"], [2])
        p.get_by_label("搜索题目").fill("integration")
        expect(head).not_to_have_text(total)
        p.locator(".dm-cond .select").first.click()
        p.get_by_role("option", name="9618 Computer Science").click()
        expect(head).not_to_have_text(total)
        expect(rows.first).to_be_visible()



class QueryByTag(Page):
    def test_tag_facet(self):
        """WPH: the 标签 facet lists 精选 with its count; ticking it keeps those questions, and
        one of them opens in the panel without a mark scheme."""
        from lib import db
        con = db.connect()
        cond, args = db.tag_clause(con, "精选")
        n = con.execute(f"SELECT COUNT(*) FROM questions WHERE syllabus = 'WPH' AND {cond}", args).fetchone()[0]
        p = self.page
        self.go("query")
        rows = p.locator("table tbody tr[data-k]")
        expect(rows.first).to_be_visible()
        expect(p.locator(".dm-cond .sec", has_text="标签")).to_have_count(1)      # 9709: the paper 4 chapter tags
        p.locator(".dm-cond .select").first.click()
        p.get_by_role("option", name="WPH Edexcel Physics · 精选").click()
        tag = p.locator(".dm-cond label.check", has_text="精选")
        expect(tag).to_be_visible()
        tag.click()
        expect(p.locator(".headline")).to_have_text(f"{n} 题")
        qid = con.execute("SELECT id FROM questions WHERE syllabus = 'WPH' AND "
                          "question_latex LIKE '%<img src=\"imgWPH/fig/%' ORDER BY id LIMIT 1").fetchone()[0]
        p.locator(f"table tbody tr[data-k='{qid}']").click()
        expect(p.locator(".detail .qimg").first).to_be_visible()
        p.get_by_role("tab", name="题干文字").click()                # its figures show in the text
        fig = p.locator(".detail img.dm-fig").first
        expect(fig).to_be_visible()
        self.assertGreater(fig.evaluate("i => i.naturalWidth"), 0)
        p.get_by_role("tab", name="答案与解析").click()
        expect(p.locator(".detail .noms")).to_contain_text("本题没有评分细则")


    def test_question_sheet_order(self):
        """Ticking the tag of a PMT topic file lists its questions in the file's order."""
        p = self.page
        self.go("query")
        p.locator(".dm-cond .select").first.click()
        p.get_by_role("option", name="WPH Edexcel Physics · 精选").click()
        p.locator(".dm-cond label.check", has_text="Questions by Topic: Photons").click()
        expect(p.locator(".headline")).to_have_text("5 题")
        self.assertEqual(p.locator("table tbody tr[data-k]").evaluate_all("x => x.map(r => r.dataset.k)"), PHOTONS)


PHOTONS = ["WPH_s19_12_q14", "WPH_o19_12_q11", "WPH_s19_12_q16", "WPH_j20_12_q14", "WPH_j20_12_q06"]


class PracticePage(unittest.TestCase):
    """data/practice.html (the offline page, built by build_site.py) opened from disk."""

    @unittest.skipUnless(READY, "needs Playwright and data/")
    def test_question_sheet_order(self):
        """Choosing the tag of a PMT topic file turns shuffling off and goes in the file's order."""
        from lib import paths
        if not os.path.exists(os.path.join(paths.DATA, "data.js")):
            self.skipTest("data.js missing: python3 pipeline/export/build_site.py")
        ctx = BROWSER.new_context()
        p = ctx.new_page()
        p.goto("file://" + os.path.join(paths.DATA, "practice.html"))
        p.select_option("#fTag", "PMT IAL Questions by Topic: Photons")
        expect(p.locator("#fShuffle")).not_to_be_checked()
        self.assertEqual(p.evaluate("LIST.map(q => q.id)"), PHOTONS)
        ctx.close()

    @unittest.skipUnless(READY, "needs Playwright and data/")
    def test_tag_and_no_scheme(self):
        """标签 = 精选 lists the textbook exercises (只看有答案的 is cleared for them), and a
        question without a mark scheme says so instead of showing one."""
        from lib import paths
        page_file = os.path.join(paths.DATA, "practice.html")
        if not os.path.exists(os.path.join(paths.DATA, "data.js")):
            self.skipTest("data.js missing: python3 pipeline/export/build_site.py")
        ctx = BROWSER.new_context()
        p = ctx.new_page()
        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.goto("file://" + page_file)
        expect(p.locator("#fTag option", has_text="精选")).to_have_count(1)
        p.select_option("#fTag", "精选")
        expect(p.locator("#fMs")).not_to_be_checked()
        expect(p.locator("#count")).to_contain_text("/")
        card = p.locator(".card[data-id^='WPH_']")
        expect(card).to_be_visible()
        expect(card.locator(".noms")).to_contain_text("本题没有评分细则")
        expect(card.locator("details.msbox")).to_have_count(0)
        # a figure the OCR kept in the text shows in 文字版
        from lib import db
        qid = db.connect().execute("SELECT id FROM questions WHERE syllabus = 'WPH' AND "
                                   "question_latex LIKE '%<img src=\"imgWPH/fig/%' LIMIT 1").fetchone()[0]
        p.fill("#fText", qid)
        card = p.locator(f".card[data-id='{qid}']")
        expect(card).to_be_visible()
        card.locator(".viewsw button[data-mode=txt]").click()
        fig = card.locator(".pane-txt img.figimg").first
        expect(fig).to_be_visible()
        self.assertGreater(fig.evaluate("i => i.naturalWidth"), 0)
        ctx.close()
        self.assertEqual(errors, [])

    @unittest.skipUnless(READY, "needs Playwright and data/")
    def test_scheme_table(self):
        """A maths mark scheme shows as a table: codes, answers and guidance in columns."""
        from lib import paths
        if not os.path.exists(os.path.join(paths.DATA, "data.js")):
            self.skipTest("data.js missing: python3 pipeline/export/build_site.py")
        ctx = BROWSER.new_context()
        p = ctx.new_page()
        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.goto("file://" + os.path.join(paths.DATA, "practice.html"))
        p.fill("#fText", "9231_w21_21_q04")
        card = p.locator(".card[data-id='9231_w21_21_q04']")
        card.locator("details.msbox summary").click()
        expect(card.locator(".mst .mscode").first).to_have_text("M1 A1")
        expect(card.locator(".mst .mspart")).to_have_text(["4(a)", "4(b)"])
        expect(card.locator(".mst .msguide").first).to_contain_text("Compares with sum")
        ctx.close()
        self.assertEqual(errors, [])

    @unittest.skipUnless(READY, "needs Playwright and data/")
    def test_practice_collection_mcq(self):
        """WPH + 标签 WPH Kinematics lists the Kinematics practice questions; a kmcq question
        checks the letter picked against the key."""
        from lib import db, paths
        r = db.connect().execute("SELECT id, answer FROM questions WHERE series = 'kmcq' "
                                 "AND answer IS NOT NULL ORDER BY q LIMIT 1").fetchone()
        if not r or not os.path.exists(os.path.join(paths.DATA, "data.js")):
            self.skipTest("no kmcq questions, or data.js missing")
        ctx = BROWSER.new_context()
        p = ctx.new_page()
        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.goto("file://" + os.path.join(paths.DATA, "practice.html"))
        p.select_option("#fSyl", "WPH")
        p.select_option("#fTag", "WPH Kinematics")
        expect(p.locator("#fComp option", has_text="Kinematics 选择题")).to_have_count(1)
        p.fill("#fText", r["id"])
        card = p.locator(f".card[data-id='{r['id']}']")
        expect(card).to_be_visible()
        wrong = next(x for x in "ABCD" if x != r["answer"])
        card.locator(f".mcq button[data-pick='{wrong}']").click()
        expect(card.locator(".mcqmsg")).to_contain_text(f"正确答案是 {r['answer']}")
        card.locator(f".mcq button[data-pick='{r['answer']}']").click()
        expect(card.locator(".mcqmsg")).to_contain_text("对了")
        ctx.close()
        self.assertEqual(errors, [])


class QueryByPaper(Page):
    def test_find_a_paper(self):
        """按试卷: typing 32 24 leaves the 2024 Paper 3 variant 2 papers; the one picked shows
        its questions and opens its question paper and mark scheme; 加入题组 adds it whole."""
        from manager import bank, sets
        p = self.page
        self.go("query")
        expect(p.locator(".dm-cond input[type=checkbox]:checked")).to_have_count(0)
        p.locator(".selbar").get_by_text("按试卷", exact=True).click()
        p.get_by_label("查找试卷").fill("32 24")
        rows = p.locator("table tbody tr[data-k]")
        expect(rows).to_have_count(3)
        p.locator("table tbody tr[data-k='9709/32/O/N/24']").click()
        n = sum(r["code"] == "9709/32/O/N/24" for r in bank.rows("9709"))
        expect(p.locator(".pp-qs li")).to_have_count(n)
        for label in ("打开原卷", "打开评分细则"):
            with self.ctx.expect_page() as tab:
                self.button(label).click()
            tab.value.wait_for_load_state()
            self.assertIn("/paper/", tab.value.url)
            tab.value.close()
        self.button("加入题组").click()
        dlg = p.get_by_role("dialog")
        expect(dlg.get_by_label("名称")).to_have_value("9709/32/O/N/24")
        dlg.get_by_role("button", name="加入题组").click()
        self.toast_ok()
        made = [x for x in sets.all_sets() if x["name"] == "9709/32/O/N/24"]
        self.assertEqual([len(x["items"]) for x in made], [n])


class SearchPage(Page):
    def test_defaults(self):
        """One exam to start with (9709 the first time); papers, seasons and variants set no
        limit; nothing listed until something is searched for."""
        p = self.page
        self.go("search")
        left = p.locator(".sp-left")
        expect(left.locator(".select").first).to_contain_text("9709")
        expect(left.locator("input[type=checkbox]:checked")).to_have_count(0)
        expect(left.locator(".sec", has_text="试卷").first).to_contain_text("不限")
        expect(p.locator(".hit")).to_have_count(0)

    def test_paper_without_keywords(self):
        """Paper 3, O/N, variant 2 and 2024 pick one paper sat: its questions are listed with no
        keywords; 清除 lifts a condition."""
        from manager import bank
        p = self.page
        self.go("search")
        left, head = p.locator(".sp-left"), p.locator(".sp-main .headline")
        left.locator("label.check", has_text="Paper 3").click()
        left.locator("label.check", has_text="O/N").click()
        expect(p.locator(".hit").first).to_be_visible()
        left.locator(".sec", has_text="变体").locator("label.check", has_text="2").click()
        for name in ("起始年份", "结束年份"):
            left.get_by_label(name).click()
            p.get_by_role("option", name="2024").click()
        n = sum(r["code"] == "9709/32/O/N/24" for r in bank.rows("9709"))
        expect(head).to_have_text(f"{n} 题")
        left.locator(".sec", has_text="考季").get_by_role("button", name="清除").click()
        expect(left.locator(".sec", has_text="考季")).to_contain_text("不限")

    def test_search_narrow_and_add(self):
        """Keywords, then the conditions on the left, a result opened, picked and added to a
        set; the search is kept among the recent ones; another exam is remembered."""
        p = self.page
        self.go("search")
        p.locator(".sp-box input").fill("integration")
        p.locator(".sp-box input").press("Enter")
        hits, head = p.locator(".hit"), p.locator(".sp-main .headline")
        expect(hits.first).to_be_visible()
        n = head.inner_text()
        p.locator(".sp-left label.check", has_text="Paper 3").click()
        expect(head).not_to_have_text(n)
        p.locator(".sp-left .mpick .select").click()
        p.keyboard.type("3.5")
        p.locator(".sp-left .mpick .menu-item").first.click()
        p.mouse.click(1000, 40)
        expect(p.locator(".sp-left .mpick .tag").first).to_be_visible()
        p.locator(".sp-left .more-h").click()
        p.locator(".sp-main .selbar").get_by_text("年份", exact=True).click()
        hits.first.click()
        expect(p.locator(".detail .qimg").first).to_be_visible()
        hits.first.locator("label.check").click()
        self.button("加入题组").click()
        dlg = p.get_by_role("dialog")
        dlg.get_by_label("名称").fill("测试 搜索页")
        dlg.get_by_role("button", name="加入题组").click()
        self.toast_ok()
        p.locator(".sp-box input").fill("")
        p.locator(".sp-left .mpick .rm").first.click()
        p.locator(".sp-left").get_by_role("button", name="清除").first.click()
        expect(p.locator(".sp-recent .rec").first).to_be_visible()
        p.locator(".sp-left .select").first.click()
        p.get_by_role("option", name="9618 Computer Science").click()
        self.go("search")
        expect(p.locator(".sp-left .select").first).to_contain_text("9618")

    def test_paper_code(self):
        p = self.page
        self.go("search")
        p.locator(".sp-box input").fill("9709/32/O/N/24")
        expect(p.locator(".hit").first).to_be_visible()


class SetsPage(Page):
    def open_set(self, name):
        self.page.locator(".setlist").get_by_text(name, exact=True).click()
        expect(self.page.locator(".sd-head h1")).to_have_text(name)

    def test_make_edit_output_delete(self):
        """New set named in place; an existing set: its paper, reordering, 输出, export and
        import of its JSON, then deleting it."""
        from manager import sets
        p = self.page
        items = questions(n=4)
        sid = make_set("测试 题组页", items)
        self.go("sets")
        self.button("新建题组").click()
        p.locator("input.title-edit").fill("测试 新建")
        p.locator("input.title-edit").press("Enter")
        expect(p.locator(".setlist")).to_contain_text("测试 新建")

        self.open_set("测试 题组页")
        expect(p.locator("img.sheet").first).to_have_js_property("complete", True)
        self.assertGreater(p.locator("img.sheet").first.evaluate("i => i.naturalWidth"), 0)
        self.button("编辑").click()
        p.locator(".sd-paper tbody tr[data-k], .dm-tablebox tbody tr[data-k]").first.click()
        self.button("下移题目").click()
        self.button("完成编辑").click()
        self.assertEqual(sets.get(sid)["items"][:2], [items[1], items[0]])

        self.button("输出").click()
        dlg = p.get_by_role("dialog")
        expect(dlg.locator(".op-file").first).to_be_visible()
        dlg.get_by_role("button", name="调整格式与内容").click()
        with p.expect_download() as d:
            dlg.get_by_role("button", name=re.compile("下载")).click()
        self.assertGreater(os.path.getsize(d.value.path()), 0)
        expect(dlg).to_have_count(0)

        p.locator(".sd-acts").get_by_role("button", name="更多操作").click()
        with p.expect_download() as d:
            p.get_by_role("menuitem", name="导出 JSON").click()
        exported = d.value.path()
        p.locator("input[type=file]").set_input_files(exported)
        self.toast_ok()
        self.assertEqual(sum(s["items"] == [items[1], items[0]] + items[2:] for s in sets.all_sets()), 2)

        row = p.locator(".setlist [role=option], .setlist li").filter(has_text="测试 题组页").first
        row.get_by_role("button", name="更多操作").click()
        p.get_by_role("menuitem", name="删除题组").click()
        p.get_by_role("dialog").get_by_role("button", name="删除题组").click()
        expect(p.locator(".setlist").get_by_text("测试 题组页", exact=True)).to_have_count(0)
        self.assertNotIn(sid, [s["id"] for s in sets.all_sets()])

    def test_board(self):
        """打开白板 shows the paper in the board; 完成 goes back to the set."""
        p = self.page
        sid = make_set("测试 白板", questions(n=3))
        self.go(f"sets/{sid}")
        self.button("打开白板").click()
        expect(p).to_have_url(re.compile(f"#/sets/{sid}/board/"))
        frame = p.frame_locator(".board-frame iframe")
        expect(frame.locator("canvas").first).to_be_visible()
        expect(p.locator(".board-at")).to_contain_text("第")
        self.button("完成").click()
        expect(p).to_have_url(re.compile(f"#/sets/{sid}$"))



def eventually(test, timeout=10):
    """Wait for a change the page saves on its own (after a short pause)."""
    import time
    end = time.time() + timeout
    while not test():
        if time.time() > end:
            raise AssertionError("not saved")
        time.sleep(0.2)


class TemplatesPage(Page):
    def test_make_change_delete(self):
        """A built-in template is read-only; a new one is named, changed (saved as it is
        changed), previewed with a set, then deleted."""
        from manager import templates
        p = self.page
        make_set("测试 模板预览", questions(n=2))
        self.go("templates")
        expect(p.locator(".lock-note")).to_be_visible()
        self.button("新建模板").click()
        self.button("重命名模板").click()
        p.locator("input.title-edit").fill("测试 模板")
        p.locator("input.title-edit").press("Enter")
        p.locator(".tpl-opts").get_by_text("ZIP", exact=True).click()
        p.locator(".tpl-opts label.check", has_text="题干文字").click()
        p.locator("textarea.tpl-src").fill("测试说明")
        eventually(lambda: any(t["name"] == "测试 模板" and "text" in t["settings"]["per_question"]
                               and t["body"].startswith("测试说明") for t in templates.all_templates()))
        p.get_by_role("tab", name="预览").click()
        expect(p.locator(".ex-docbody")).to_contain_text("测试说明")
        row = p.locator(".tpl-list [role=option], .tpl-list li").filter(has_text="测试 模板").first
        row.get_by_role("button", name="更多操作").click()
        p.get_by_role("menuitem", name="删除模板").click()
        p.get_by_role("dialog").get_by_role("button", name="删除模板").click()
        expect(p.locator(".tpl-list").get_by_text("测试 模板", exact=True)).to_have_count(0)
        self.assertFalse([t for t in templates.all_templates() if t["name"] == "测试 模板"])


class SettingsPage(Page):
    def test_options(self):
        """Footer options and 版面 change the preview and are saved; 配色 changes the page."""
        from manager import settings
        p = self.page
        make_set("测试 设置", questions())
        self.go("settings")
        sheet = p.locator(".sd-sheets img.sheet").first
        expect(sheet).to_be_visible()
        src = sheet.get_attribute("src")
        p.locator("label.check", has_text="页码").click()
        expect(sheet).not_to_have_attribute("src", src)
        p.locator(".space-cell").nth(0).click()
        p.locator("[role=slider]").press("ArrowRight")
        eventually(lambda: settings.load()["space"] == 1 and not settings.load()["footer_page"])
        p.locator(".dm-col, main").get_by_text("深色", exact=True).click()
        expect(p.locator("html")).to_have_attribute("data-theme", "dark")
        eventually(lambda: settings.load()["theme"] == "dark")



class FlowsPage(Page):
    def drag(self, src, dst_x, dst_y):
        box = src.bounding_box()
        self.page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        self.page.mouse.down()
        self.page.mouse.move(dst_x, dst_y, steps=8)
        self.page.mouse.up()

    def wire(self, a, b):
        """From node a's first output to node b's first input."""
        nodes = self.page.locator(".fl-in .nd")
        self.drag(nodes.nth(a).locator(".pt.r").first, *self.centre(nodes.nth(b).locator(".pt.l").first))

    def centre(self, el):
        box = el.bounding_box()
        return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2

    def test_build_run_rename_delete(self):
        """A new flow built in the editor (题库 → 限制数量 → 新建题组), run there, renamed,
        run again from its overview, then deleted."""
        from manager import flow, sets
        p = self.page
        self.go("templates/flows")
        self.button("新建流程").click()
        expect(p).to_have_url(re.compile("#/flows/"))
        fid = p.url.rsplit("/", 1)[1]
        canvas = p.locator(".fl").bounding_box()
        for i, label in enumerate(("题库", "限制数量", "新建题组")):
            p.locator(".fl-pal").get_by_role("button", name=label, exact=True).click()
            node = p.locator(".fl-in .nd").nth(i)
            expect(node).to_be_visible()
            self.drag(node.locator(".nd-h"), canvas["x"] + 120 + 230 * i, canvas["y"] + 200)
        self.wire(0, 1)
        self.wire(1, 2)
        p.locator(".fl-in .nd").nth(1).locator(".nd-h").click()
        p.locator(".fl-insp").get_by_label("条数").fill("3")
        self.button("运行流程").click()
        expect(p.locator(".outs .fo-row").first).to_contain_text("3 题")
        p.locator(".fl-bar").get_by_role("button", name="更多操作").click()
        p.get_by_role("menuitem", name="重命名").click()
        dlg = p.get_by_role("dialog")
        dlg.get_by_label("名称").fill("测试 流程")
        dlg.get_by_role("button", name="重命名").click()
        self.button("完成").click()
        expect(p).to_have_url(re.compile(f"#/templates/flows/{fid}$"))
        expect(p.locator(".fo-head h1")).to_have_text("测试 流程")
        self.assertEqual(flow.get(fid)["name"], "测试 流程")
        self.button("运行流程").click()
        expect(p.locator(".fo-sec .fo-row").first).to_contain_text("3 题")
        self.assertEqual([len(x["items"]) for x in sets.all_sets() if x.get("flow") == fid], [3])
        row = p.locator(".tpl-list [role=option], .tpl-list li").filter(has_text="测试 流程").first
        row.get_by_role("button", name="更多操作").click()
        p.get_by_role("menuitem", name="删除流程").click()
        p.get_by_role("dialog").get_by_role("button", name="删除流程").click()
        expect(p.locator(".tpl-list").get_by_text("测试 流程", exact=True)).to_have_count(0)

    def test_builtin_runs_and_is_locked(self):
        """A built-in flow runs from its overview; its editor cannot change it."""
        p = self.page
        self.go("templates/flows/example-shuffle")
        self.button("运行流程").click()
        expect(p.locator(".fo-sec .fo-row").first).to_be_visible(timeout=120000)
        self.button("编辑流程").click()
        expect(p.locator(".fl-pal button").first).to_be_disabled()
        p.locator(".fl-in .nd").first.locator(".nd-h").click()
        expect(p.locator(".fl-insp .lock-note")).to_be_visible()


if __name__ == "__main__":
    unittest.main()
