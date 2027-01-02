"""sync.py against a throwaway upstream: a single-branch clone of main with the data
branch as a worktree, as on the user's machines.

    python3 -m unittest tests.test_sync
"""
import json, os, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIT = shutil.which("git")


def run(*args, cwd, env=None, check=True):
    r = subprocess.run(args, cwd=cwd, env=env, text=True,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if check and r.returncode:
        raise AssertionError(f"{' '.join(args)}: {r.stdout}")
    return r


class SyncTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        up = self.up = os.path.join(self.tmp, "up")
        self.git("init", "-q", "-b", "main", up, cwd=self.tmp)
        shutil.copy(os.path.join(ROOT, "sync.py"), up)
        self.write(up, "manage.py", "")
        self.git("add", ".", cwd=up)
        self.git("commit", "-qm", "code", cwd=up)
        self.git("checkout", "-q", "--orphan", "data", cwd=up)
        self.git("rm", "-rqf", ".", cwd=up)
        self.write(up, "caie.db", "v1")
        self.git("add", ".", cwd=up)
        self.git("commit", "-qm", "data v1", cwd=up)
        self.git("checkout", "-q", "main", cwd=up)
        self.down = os.path.join(self.tmp, "down")
        self.git("clone", "-q", "--single-branch", "--branch", "main", up, self.down, cwd=self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def git(self, *args, cwd):
        return run(GIT, *args, cwd=cwd, env=self.env).stdout.strip()

    def write(self, d, name, text):
        with open(os.path.join(d, name), "w") as f:
            f.write(text)

    def sync(self, *args, env=None, check=True):
        return run(sys.executable, "sync.py", *args, *(["--no-auto"] if args[0] == "pull" else []),
                   cwd=self.down, env=env or self.env, check=check)

    def new_data(self, text, files=("caie.db",)):
        """Replace the upstream data branch's single commit."""
        up = self.up
        self.git("checkout", "-q", "data", cwd=up)
        self.git("rm", "-rqf", ".", cwd=up)
        for f in files:
            self.write(up, f, text)
        self.git("add", ".", cwd=up)
        self.git("commit", "-q", "--amend", "-m", f"data {text}", cwd=up)
        self.git("checkout", "-q", "main", cwd=up)

    def data_file(self):
        with open(os.path.join(self.down, "data", "caie.db")) as f:
            return f.read()

    def test_pull_and_update(self):
        self.sync("pull")
        self.assertEqual(self.data_file(), "v1")
        self.new_data("v2")                       # rewritten, not a fast-forward
        self.sync("pull")
        self.assertEqual(self.data_file(), "v2")
        self.assertEqual(self.git("rev-list", "--count", "HEAD", cwd=os.path.join(self.down, "data")), "1")

    def test_concurrent_fetch_rewrites_fetch_head(self):
        """Another terminal's fetch rewrites .git/FETCH_HEAD with main between sync.py's
        fetch and its use of the result: data/ must still get the data commit."""
        self.sync("pull")
        self.new_data("v2")
        shim = os.path.join(self.tmp, "bin")
        os.mkdir(shim)
        main = self.git("rev-parse", "origin/main", cwd=self.down)
        with open(os.path.join(shim, "git"), "w") as f:
            f.write(f'#!/bin/sh\n"{GIT}" "$@"; rc=$?\n'
                    f'case "$1" in fetch) printf "{main}\\t\\tbranch \'main\' of up\\n" '
                    f'> "$(\"{GIT}\" rev-parse --git-common-dir)/FETCH_HEAD";; esac\nexit $rc\n')
        os.chmod(os.path.join(shim, "git"), 0o755)
        env = dict(self.env, PATH=shim + os.pathsep + self.env["PATH"])
        self.sync("pull", env=env)
        self.assertEqual(self.data_file(), "v2")
        self.assertTrue(self.git("cat-file", "-e", "origin/data:caie.db", cwd=self.down) == "")

    def test_pull_refuses_a_commit_without_the_database(self):
        self.sync("pull")
        self.new_data("code", files=("README.md",))
        r = self.sync("pull", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("不是数据提交", r.stdout)
        self.assertEqual(self.data_file(), "v1")   # data/ untouched

    def test_push_refuses_when_data_holds_code(self):
        self.sync("pull")
        d = os.path.join(self.down, "data")
        main = self.git("rev-parse", "origin/main", cwd=self.down)
        self.git("reset", "-q", "--hard", main, cwd=d)              # what the race left behind
        self.git("update-ref", "refs/remotes/origin/data", main, cwd=self.down)
        r = run(sys.executable, "sync.py", "push", "-m", "x", cwd=self.down, env=self.env, check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("不是数据提交", r.stdout)
        self.assertEqual(self.git("log", "-1", "--format=%s", "data", cwd=self.up), "data v1")
        self.sync("pull", "--force")                                # and pull repairs it
        self.assertEqual(self.data_file(), "v1")

    def test_push_stops_at_a_file_over_the_limit(self):
        self.sync("pull")
        data = os.path.join(self.down, "data")
        with open(os.path.join(data, "caie.db"), "wb") as f:
            f.truncate(100 * 2**20 + 1)
        before = self.git("rev-parse", "HEAD", cwd=data)
        r = self.sync("push", "-m", "too big", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("100 MiB", r.stdout)
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=data), before)

    def test_a_refused_push_can_be_repeated(self):
        self.sync("pull")
        data = os.path.join(self.down, "data")
        self.write(data, "caie.db", "v2")
        hook = os.path.join(self.up, ".git", "hooks", "pre-receive")
        with open(hook, "w") as f:
            f.write("#!/bin/sh\nexit 1\n")
        os.chmod(hook, 0o755)
        self.assertIn("可以重试", self.sync("push", "-m", "v2", check=False).stdout)
        os.remove(hook)
        self.sync("push", "-m", "v2")
        self.assertEqual(self.git("show", "data:caie.db", cwd=self.up), "v2")

    def auto(self):
        """One check of the data manager (manager/update.py), run in the clone."""
        for name in ("lib/__init__.py", "lib/paths.py", "manager/__init__.py", "manager/update.py"):
            src, dst = os.path.join(ROOT, name), os.path.join(self.down, name)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if os.path.exists(src):
                shutil.copy(src, dst)
        code = "import json; from manager import update; c = update.run(log=lambda s: None); print(json.dumps([c, update.info()]))"
        return json.loads(run(sys.executable, "-c", code, cwd=self.down, env=self.env).stdout.splitlines()[-1])

    def db(self):
        with open(os.path.join(self.down, "data", "caie.db")) as f:
            return f.read()

    def test_automatic_update(self):
        """The running data manager takes a new version; it leaves alone data/ that is up to
        date, has local changes, or is kept at a tag; without the remote it says so."""
        self.sync("pull")
        self.assertEqual(self.auto()[0], False)
        self.new_data("v2")
        changed, info = self.auto()
        self.assertEqual((changed, self.db(), info["phase"], info["error"]), (True, "v2", "idle", None))
        self.new_data("v3")
        self.write(os.path.join(self.down, "data"), "caie.db", "mine")
        changed, info = self.auto()
        self.assertEqual((changed, self.db()), (False, "mine"))
        self.assertIn("本地改动", info["error"])
        self.sync("pull", "--force")
        self.git("remote", "set-url", "origin", os.path.join(self.tmp, "gone"), cwd=self.down)
        changed, info = self.auto()
        self.assertEqual((changed, self.db()), (False, "v3"))
        self.assertIn("连接中断", info["error"])

    def test_automatic_update_keeps_a_pinned_version(self):
        """pull --ref keeps data/ at the tag; a plain pull follows the newest again. The machine
        that made the tag goes on following."""
        self.sync("pull")
        self.sync("pin", "stable")
        self.new_data("v2")
        self.assertEqual((self.auto()[0], self.db()), (True, "v2"))
        self.sync("pull", "--ref", "stable")
        changed, info = self.auto()
        self.assertEqual((changed, info["pinned"], self.db()), (False, "data-stable", "v1"))
        # a clone pulled before the choice was recorded: known by the tag
        self.git("config", "--local", "--unset", "sync.dataref", cwd=self.down)
        self.assertEqual(self.auto()[1]["pinned"], "data-stable")
        self.sync("pull")
        self.assertEqual((self.auto()[1]["pinned"], self.db()), (None, "v2"))

    def test_push_replaces_the_single_commit(self):
        self.sync("pull")
        self.write(os.path.join(self.down, "data"), "caie.db", "v3")
        run(sys.executable, "sync.py", "push", "-m", "data v3", cwd=self.down, env=self.env)
        self.assertEqual(self.git("rev-list", "--count", "data", cwd=self.up), "1")
        self.assertEqual(self.git("show", "data:caie.db", cwd=self.up), "v3")


if __name__ == "__main__":
    unittest.main()
