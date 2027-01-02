#!/usr/bin/env python3
"""Keep data/ in step with the `data` branch on GitHub.

    python3 sync.py update          更新代码(当前分支,只快进)并取回最新数据:日常只用这一条
    python3 sync.py pull            取回最新的数据库、题图、教材与页面到 data/
                                    题库有更新时随后运行自动流程(manage.py auto);--no-auto 不运行
    python3 sync.py status          data/ 当前是哪个版本,有没有本地改动
    python3 sync.py push -m "说明"  把 data/ 的改动推上去(云端流水线用)
    python3 sync.py pin NAME        给 data/ 当前的版本打标签 data-NAME 并推到 GitHub,长期保留这一版
    python3 sync.py pull --ref NAME 取回标签 data-NAME 的那一版,而不是最新版(稳定分支用);update 同样可加 --ref

data/ 是 `data` 分支的 git worktree。这个分支始终只有一个提交:每次 push 都覆盖
上一版,所以仓库历史不会随数据库和图片的重新生成而增长。代价是 data/ 里不能保留
本地改动 —— pull 会拒绝覆盖未提交的改动,除非加 --force。详见 docs/data-sync.md。
"""
import argparse, os, subprocess, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
BRANCH = "data"
REMOTE = "origin"
MARK = "caie.db"          # every data commit has it at the root (lib/paths.py DB)
PIN = "sync.dataref"      # git config of this clone: the tag data/ is kept at, empty for the newest
MAX_FILE = 100 * 2**20    # GitHub refuses a push with a larger file


def git(*args, cwd=ROOT, capture=False, check=True):
    r = subprocess.run(["git", *args], cwd=cwd, text=True,
                       stdout=subprocess.PIPE if capture else None)
    if check and r.returncode != 0:
        sys.exit(f"失败: git {' '.join(args)}")
    return (r.stdout or "").strip() if capture else r.returncode


def fetch_branch(branch):
    """Bring refs/remotes/origin/<branch> up to date. The fetch writes a ref of its own,
    refs/sync/<branch>, which is then copied to the tracking ref:
    - "+refs/heads/x:refs/remotes/origin/x" on the command line fails on git 2.50 and
      later when the clone's configured refspec maps the same ref ("incorrect old value
      provided": one batch updates the ref twice);
    - .git/FETCH_HEAD is shared: a fetch in another terminal rewrites it in between, and
      origin/data once became main's commit that way."""
    git("fetch", REMOTE, f"+refs/heads/{branch}:refs/sync/{branch}")
    git("update-ref", f"refs/remotes/{REMOTE}/{branch}", f"refs/sync/{branch}")


def is_data(commit, cwd=ROOT):
    """A commit of the data branch has the database at its root; a code commit does not."""
    return git("cat-file", "-e", f"{commit}:{MARK}", cwd=cwd, check=False) == 0


def require_data(commit, what, cwd=ROOT):
    if not is_data(commit, cwd):
        sys.exit(f"{what} ({git('log', '-1', '--format=%h %s', commit, cwd=cwd, capture=True)}) "
                 f"根目录没有 {MARK},不是数据提交。已中止，没有改动 data/。")


def is_worktree():
    return os.path.exists(os.path.join(DATA, ".git"))


def dirty():
    return git("status", "--porcelain", cwd=DATA, capture=True)


def changed():
    """Files of data/ that a push would send: changed or new, not deleted."""
    out = subprocess.run(["git", "ls-files", "-z", "--modified", "--others", "--exclude-standard"],
                         cwd=DATA, text=True, stdout=subprocess.PIPE, check=True).stdout.split("\0")
    staged = subprocess.run(["git", "diff", "--cached", "--name-only", "-z"],
                            cwd=DATA, text=True, stdout=subprocess.PIPE, check=True).stdout.split("\0")
    return sorted({f for f in out + staged if f and os.path.isfile(os.path.join(DATA, f))})


def tag(name):
    return name if name.startswith("data-") else f"data-{name}"


def pinned():
    """The tag data/ is kept at (pull --ref), or None when it follows the newest version.
    pull records the choice in this clone's git configuration; a clone pulled before that
    was recorded counts as pinned when its data commit has a data- tag."""
    r = subprocess.run(["git", "config", "--local", "--get", PIN], cwd=ROOT, text=True, stdout=subprocess.PIPE)
    if r.returncode == 0:
        return r.stdout.strip() or None
    if not is_worktree():
        return None
    return next(iter(git("tag", "--points-at", "HEAD", "--list", "data-*", cwd=DATA, capture=True).split()), None)


def newest():
    """The commit of the data branch on GitHub, asked without fetching anything."""
    r = subprocess.run(["git", "ls-remote", REMOTE, f"refs/heads/{BRANCH}"], cwd=ROOT, text=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
    if r.returncode or not r.stdout.strip():
        raise OSError(r.stderr.strip() or f"{REMOTE} has no {BRANCH} branch")
    return r.stdout.split()[0]


def reset_to(target):
    """data/ becomes the target commit; uncommitted changes are lost (callers check dirty())."""
    git("reset", "-q", "--hard", target, cwd=DATA)
    git("clean", "-qfd", cwd=DATA)


def pull(force=False, gc=False, auto=True, ref=None):
    fetch_branch(BRANCH)
    target = f"{REMOTE}/{BRANCH}"
    if ref:                              # a pinned version instead of the newest
        target = tag(ref)
        git("fetch", REMOTE, f"+refs/tags/{target}:refs/tags/{target}", check=False)
        if git("rev-parse", "-q", "--verify", f"refs/tags/{target}", capture=True, check=False) == "":
            sys.exit(f"找不到标签 {target}。先在有这一版数据的机器上运行 python3 sync.py pin {ref}")
    require_data(target, target)
    if not is_worktree():
        if os.path.exists(DATA) and os.listdir(DATA):
            sys.exit(f"{DATA} 已存在且不是 worktree。先把它移走再 pull。")
        git("worktree", "prune")
        git("worktree", "add", "-B", BRANCH, DATA, target)
    else:
        if dirty() and not force:
            sys.exit("data/ 里有未提交的改动,pull 会覆盖它们。\n"
                     "确认不要这些改动就加 --force;要保留就先 push。")
        reset_to(target)
    git("config", "--local", PIN, target if ref else "")
    if gc:
        # 每次 push 都覆盖旧版本,旧对象只剩 reflog 引用;清掉它们释放磁盘
        git("reflog", "expire", "--expire=now", "--all")
        git("gc", "--prune=now", "--quiet")
    status()
    if auto:
        # 题库更新后运行自动流程;缺少依赖等失败只提示,数据已经取回
        if subprocess.run([sys.executable, os.path.join(ROOT, "manage.py"), "auto"]).returncode:
            print("自动流程没有完成。之后运行 python3 manage.py auto 重试")


def update(force=False, auto=True, ref=None):
    """The code (the checked-out branch, fast-forward only), then the data."""
    branch = git("rev-parse", "--abbrev-ref", "HEAD", capture=True)
    if git("status", "--porcelain", "--untracked-files=no", capture=True):
        sys.exit("代码目录有未提交的改动,先提交或撤销再 update。")
    fetch_branch(branch)        # by name: a single-branch clone fetches nothing else by default
    git("merge", "--ff-only", f"{REMOTE}/{branch}")
    print(f"代码: {branch} {git('log', '-1', '--format=%h %s', capture=True)}")
    pull(force=force, auto=auto, ref=ref)


def status():
    if not is_worktree():
        print("data/ 还没有取回。运行: python3 sync.py pull")
        return
    print(git("log", "-1", "--format=data 版本 %h  %ci%n说明: %s", cwd=DATA, capture=True))
    d = dirty()
    print(f"本地改动: {len(d.splitlines())} 个文件" if d else "本地改动: 无")


def pin(name):
    """Tag the data version in data/ and push the tag: the data branch keeps one commit,
    so an older version survives only through a tag."""
    if not is_worktree():
        sys.exit("data/ 不是 worktree,先 python3 sync.py pull")
    if dirty():
        sys.exit("data/ 里有未提交的改动,先 push 或 pull 再打标签。")
    require_data("HEAD", "data/ 当前的提交", cwd=DATA)
    t = tag(name)
    git("tag", "-f", t, "HEAD", cwd=DATA)
    git("push", "-f", REMOTE, f"refs/tags/{t}", cwd=DATA)
    if subprocess.run(["git", "config", "--local", "--get", PIN], cwd=ROOT, stdout=subprocess.DEVNULL).returncode:
        git("config", "--local", PIN, "")     # this machine made the tag, it still follows the newest version
    print(f"已打标签 {t}: {git('log', '-1', '--format=%h %s', cwd=DATA, capture=True)}")
    print(f"之后用 python3 sync.py pull --ref {name} 取回这一版")


def push(message):
    if not is_worktree():
        sys.exit("data/ 不是 worktree,先 python3 sync.py pull")
    fetch_branch(BRANCH)
    require_data(f"{REMOTE}/{BRANCH}", f"{REMOTE}/{BRANCH}")
    require_data("HEAD", "data/ 当前的提交", cwd=DATA)
    if not os.path.exists(os.path.join(DATA, MARK)):
        sys.exit(f"data/ 里没有 {MARK},不像数据目录。已中止，没有推送。")
    base = git("rev-parse", f"{REMOTE}/{BRANCH}", capture=True)
    head = git("rev-parse", "HEAD", cwd=DATA, capture=True)
    if base != head:
        sys.exit("远程 data 分支在你上次 pull 之后被别处更新过。\n"
                 "先把 data/ 的改动另存,pull 之后再合并,避免覆盖对方的结果。")
    big = [f for f in changed() if os.path.getsize(os.path.join(DATA, f)) > MAX_FILE]
    if big:
        sys.exit(f"超过 GitHub 单文件 100 MiB 的上限,没有推送:{' '.join(big)}\n"
                 "caie.db 的处理办法见 docs/data-sync.md「文件大小上限」。")
    git("add", "-A", cwd=DATA)
    if not dirty():
        print("data/ 没有改动,不需要 push")
        return
    # 单提交分支:改写唯一的提交,再用 lease 强推,确保覆盖的正是 pull 下来的那一版
    git("commit", "--amend", "-q", "-m", message, cwd=DATA)
    if git("push", f"--force-with-lease={BRANCH}:{base}", REMOTE, f"HEAD:{BRANCH}", cwd=DATA, check=False):
        git("reset", "-q", "--soft", base, cwd=DATA)     # the next push starts from the remote's version again
        sys.exit("推送失败,data/ 的改动保留在本地,可以重试。")
    status()


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    up = sub.add_parser("update")
    up.add_argument("--force", action="store_true")
    up.add_argument("--no-auto", action="store_true", help="不运行自动流程")
    up.add_argument("--ref", help="数据取标签 data-REF 的版本(见 pin),不取最新版")
    pl = sub.add_parser("pull")
    pl.add_argument("--force", action="store_true", help="覆盖 data/ 里的本地改动")
    pl.add_argument("--gc", action="store_true", help="取回后清理旧版本占用的磁盘")
    pl.add_argument("--no-auto", action="store_true", help="不运行自动流程")
    pl.add_argument("--ref", help="取回标签 data-REF 的版本(见 pin),不取最新版")
    sub.add_parser("status")
    pn = sub.add_parser("pin")
    pn.add_argument("name", help="标签名,如 stable 或 2026-10-03;实际标签为 data-NAME")
    ps = sub.add_parser("push")
    ps.add_argument("-m", "--message", required=True)
    a = p.parse_args()
    if a.cmd == "update":
        update(a.force, not a.no_auto, a.ref)
    elif a.cmd == "pull":
        pull(a.force, a.gc, not a.no_auto, a.ref)
    elif a.cmd == "status":
        status()
    elif a.cmd == "pin":
        pin(a.name)
    else:
        push(a.message)


if __name__ == "__main__":
    main()
