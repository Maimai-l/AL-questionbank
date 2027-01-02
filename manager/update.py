"""Keeping the bank up to date while the data manager runs (docs/data-manager.md, 6.1): asks
GitHub for the data branch's commit now and then, and when it is a new one fetches it and
puts it in place, as `python3 sync.py pull` does. Only the data; the program itself is
updated by `python3 sync.py update`.

The fetch runs beside the page. Only while the files of data/ are being replaced do the
page's requests wait (server.py, hold). data/ with local changes, or kept at a tag
(sync.py pull --ref), is left alone.
"""
import os
import subprocess
import threading
import time

import sync
from lib import paths

EVERY = 30 * 60                          # seconds between checks
FIRST = 15                               # the first one after the start
_lock = threading.Lock()
_state = {"phase": "idle", "error": None, "checked": None}
replacing = False                        # the files of data/ are being replaced: requests wait

# the server has no terminal to ask for a password in, and a dead connection must end
for k, v in {"GIT_TERMINAL_PROMPT": "0", "GIT_HTTP_LOW_SPEED_LIMIT": "1000", "GIT_HTTP_LOW_SPEED_TIME": "60"}.items():
    os.environ.setdefault(k, v)


def managed():
    """data/ is the one sync.py keeps (not a folder named by CAIE_DATA or CAIE_DB)."""
    return sync.is_worktree() and os.path.samefile(os.path.dirname(paths.DB), sync.DATA)


def info():
    """What the settings page shows, and the version the page watches."""
    if not managed():
        return {**_state, "managed": False, "version": str(os.path.getmtime(paths.DB)), "date": None, "pinned": None}
    r = subprocess.run(["git", "log", "-1", "--format=%H %cd", "--date=format-local:%Y-%m-%d %H:%M"], cwd=sync.DATA,
                       capture_output=True, text=True, timeout=30)
    version, _, date = r.stdout.strip().partition(" ")
    return {**_state, "managed": True, "version": version, "date": date, "pinned": sync.pinned()}


def run(log=print):
    """Check once, and update when there is a new version. True when data/ changed."""
    global replacing
    if not managed() or sync.pinned() or not _lock.acquire(blocking=False):
        return False                     # nothing to follow, or a check is already running
    try:
        _state.update(phase="checking", error=None)
        new = sync.newest()
        _state["checked"] = time.strftime("%Y-%m-%d %H:%M")
        if new == sync.git("rev-parse", "HEAD", cwd=sync.DATA, capture=True):
            return False
        if sync.dirty():
            _state["error"] = "题库无法更新（data 文件夹有本地改动）"
            return False
        _state["phase"] = "downloading"
        sync.fetch_branch(sync.BRANCH)
        target = f"{sync.REMOTE}/{sync.BRANCH}"
        sync.require_data(target, target)
        _state["phase"] = "replacing"
        replacing = True
        sync.reset_to(target)
        log("题库已更新: " + sync.git("log", "-1", "--format=%h %s", cwd=sync.DATA, capture=True))
        return True
    except (OSError, subprocess.SubprocessError) as e:
        _state["error"] = "题库无法更新（连接中断）"
        log(f"题库无法更新: {e}")
    except SystemExit as e:              # sync.py ends the program on a git error
        _state["error"] = "题库无法更新（数据无法取回）"
        log(f"题库无法更新: {e}")
    finally:
        replacing = False
        _state["phase"] = "idle"
        _lock.release()
    return False
