# data 分支与同步

## 为什么分成两个分支

数据库、题图与页面数据都由流水线生成,每次重新生成都会整体变化。若由 `main`
跟踪,每次变化都会在历史中留下一份完整副本:`caie.db` 约 98 MB，`data.js` 约
20 MB，题图合计约 430 MB。

现在的做法是:

- `main` 只保存代码与文档,历史正常累积。
- `data` 是孤立分支,与 `main` 没有共同祖先,且始终只有一个提交。每次更新都改写
  这个提交并强制推送,旧版本不再被任何引用指向,由 GitHub 定期回收。

## data/ 的内容

| 路径 | 内容 | 由谁生成 |
|---|---|---|
| `caie.db` | 主库:questions、chapters、attempts、q_fts | `pipeline/db/combine.py`、`pipeline/db/add_papers.py` 等 |
| `img9709/` `img9231/` `img9618/` `img9702/` | CAIE 逐题裁图,16 级灰度 PNG(`lib/png16.py`,下同) | `pipeline/split/crop.py` |
| `imgWPH/` | WPH 真题与练习题逐题裁图,150 dpi、16 级灰度,跨页的上下拼接 | `pipeline/split/wph_papers.py extract`、`pipeline/books/` 各练习题脚本 |
| `img*/fig/` | 题干里的插图(OCR 版面检测切出),`<题号>_<序号>.jpg`,`question_latex` 以 `<img src="imgWPH/fig/…">` 引用 | `pipeline/ocr/ocr.py --figures` |
| `img9709_ans/` `img9231_ans/` `img9618_ans/` `img9702_ans/` | 带答题区的裁图,刷题页白板以此为底图;只收题图漏掉了点线答题行的题,文件名与题图相同 | `pipeline/split/recrop.py --rows` |
| `books/<书>/` | 教材章节 Markdown 与插图 | `pipeline/books/split_chapters.py` |
| `concepts/9618/` | 9618 每章复习页与卷 2 词汇表 | `pipeline/explain/concept_pages.py`、`glossary.py` |
| `sources/<考试>/<主题>/` | 用户提供的笔记、教材扫描与练习材料：原件、逐页的页图与文字，各目录有 README.md；`sources/index.json` 为总目录 | 原件手动放入，其余由 `pipeline/books/sources.py` 生成 |
| `papers/` | 原卷、评分细则与 WPH 考官报告 PDF,文件名即 `questions.qp_pdf`、`questions.ms_pdf`;数据管理页打开原卷、整卷题目卷直接用原卷 | CAIE 从 `raw/pdf`、`raw/ms` 复制，WPH 由 `wph_papers.py add` 复制 |
| `data.js` `textbooks.js` | 页面读取的数据 | `pipeline/export/build_site.py` |
| `practice.html` `textbook.html` `vendor/` | 从 `assets/` 复制的页面 | `pipeline/export/build_site.py` |

`questions.image` 与 `chapters.path` 中存放的都是相对 `data/` 的路径。

## 命令

```bash
python3 sync.py update          # 日常更新:代码(当前分支,只快进)加数据
python3 sync.py pull            # 只取回最新数据到 data/;首次运行时创建 worktree
python3 sync.py pull --gc       # 同上,并清理旧版本占用的本地磁盘
python3 sync.py pull --no-auto  # 取回后不运行自动流程(manage.py auto,题库有更新时写 exports/chapters/)
python3 sync.py status          # 当前版本与本地改动
python3 sync.py push -m "说明"  # 提交 data/ 的改动并覆盖远程 data 分支
python3 sync.py pin NAME        # 给 data/ 当前版本打标签 data-NAME 并推送(本地运行;云端不能推送标签)
python3 sync.py pull --ref NAME # 取回标签 data-NAME 的那一版;update 同样可加 --ref
```

数据管理页运行期间会定时做与 `pull` 相同的事(`manager/update.py`),`data/` 有本地改动或固定在标签时不做。`pull` 把是否固定
记在本机 git 配置 `sync.dataref` 中(标签名,或为空)。

`data` 分支只保留一个提交,旧版本只有打了标签才会保留。稳定分支的用法见 [guide.md](guide.md) 第 7 节。

`push` 使用 `--force-with-lease`,并在推送前检查远程版本是否仍是上次 `pull` 的
版本。若远程已被别处更新,`push` 会中止,避免覆盖对方的结果。

取回时 `sync.py` 把分支取到专用引用 `refs/sync/<分支>`,再复制到 `refs/remotes/origin/<分支>`。
它不读 `.git/FETCH_HEAD`:这个文件为所有取回共用，另一个终端同时运行 `git fetch` 会改写它。

数据提交的根目录一定有 `caie.db`。`pull` 在重置 `data/` 之前、`push` 与 `pin` 在动手之前都检查这一点，
目标不是数据提交就中止，不改动 `data/`,也不推送。测试见 `tests/test_sync.py`。

### 文件大小上限

GitHub 拒收超过 100 MiB（104,857,600 字节）的单个文件，`push` 在提交前检查。`caie.db` 目前 97.5 MB，页大小为 1024 字节
（默认的 4096 字节会使文件达到 107.6 MB）。再次超过上限时，先用 `VACUUM` 整理；仍然超过，就把全文索引 `q_fts` 改为引用
`questions` 表（FTS5 的 external content），它目前另存了一份题干与评分细则，约 19 MB，写入该索引的脚本约 20 处都要改。

推送被拒时本地改动保留，可以直接重试。

## 修改数据后的标准步骤(云端)

```bash
python3 sync.py pull --no-auto              # 云端不写 exports/,不运行自动流程
# …运行流水线,写入 data/caie.db 或题图…
python3 pipeline/export/build_site.py       # 修改数据库后必须执行,否则页面读到旧数据
python3 sync.py push -m "重裁 9709 题图"
```
