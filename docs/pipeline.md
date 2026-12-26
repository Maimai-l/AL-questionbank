# 流水线

流水线把原卷、教材和练习材料变成 `data/` 里的数据库、题图与页面。本文写所有来源共用的部分：运行要求、执行顺序、
脚本索引、顺序约束、题图裁切与导出。各来源的做法另见：

| 文档 | 内容 |
|---|---|
| [sources/caie-papers.md](sources/caie-papers.md) | CAIE 四科真题（9709、9231、9618、9702） |
| [sources/wph-papers.md](sources/wph-papers.md) | Edexcel IAL 物理真题（WPH）与每周分批入库的步骤 |
| [sources/textbooks.md](sources/textbooks.md) | 教材正文，按页可取的原始材料 |
| [sources/practice-sets.md](sources/practice-sets.md) | 练习题（标签「精选」） |
| [review.md](review.md) | 审校、标注与详解：批次、提示、验收、用量 |

数据现状与待办在 [status.md](status.md)，外部站点在 [network.md](network.md)。

## 1. 运行要求

脚本可以在任意目录下用路径运行，例如 `python3 pipeline/tags/retag.py`。`python3 -I` 必须用脚本路径，不能用 `-m`。
路径由 `lib/paths.py` 解析：数据库是 `data/caie.db`，题图与教材在 `data/`，流水线输入（PDF、OCR 原始结果、批次）在 `raw/`。

| 项目 | 用途 |
|---|---|
| Python 3.11+ | `answer_lines.py` 的正则用了占有量词 |
| `pymupdf` | 解析与裁切 PDF |
| `pillow` | 题图存为 16 级灰度，`fix_garbled.py` 切横条 |
| `requests` | OCR 与下载 |
| `pdftotext`（poppler-utils） | `split_ms.py`、`rebuild_ms.py` |
| `node` | `check_latex.py` 用 KaTeX 渲染公式 |
| `cwebp` | 仅 `export_9709_p1.py` |
| `PADDLE_TOKEN` | OCR 接口的 token，见 [network.md](network.md) |

```bash
pip install pymupdf pillow requests
```

```bash
apt-get install -y poppler-utils
```

一个 OCR 任务最多 100 页，超过会超时，整个任务作废。脚本按 100 页分批。

## 2. 数据改动的标准步骤

```bash
python3 sync.py pull --no-auto
```

备份 `data/caie.db`，运行来源对应的脚本，然后依次运行：

```bash
python3 pipeline/text/split_parts.py --write
```

```bash
python3 pipeline/text/check_latex.py
```

```bash
python3 pipeline/export/build_site.py
```

```bash
python3 sync.py push -m "<说明>"
```

- 写库的脚本默认只报告，加 `--write` 才写入。
- 写入后与备份逐行比对：只有预期的行和列有变化；CAIE 四科不因新科目或新来源而变。
- `check_latex.py` 的结果须为 0 题。
- 已入库的旧卷不重跑 `wph_papers.py add` 或 `add_papers.py add`：题干会被重写，审校更正随之丢失。
- 题干与评分细则的更正一律经 `fix_batches.py apply` 记入 `pipeline/text/text_fixes.jsonl` 并提交，不直接改数据库。

## 3. 执行顺序

「建库」指从零重建；日常只用「补收」一列的脚本。

| 阶段 | 脚本 | 作用 |
|---|---|---|
| 1 下载 `fetch/` | `fetch_any.py` | CAIE 通用下载器，`--url-template` 指定站点 |
| | `fetch_fraft.py` | 按 cie.fraft.cn 的清单补下库中没有的试卷与评分细则 |
| | `fetch_pearson.py` | WPH 试卷、评分方案与考官报告 |
| | `best_copy.py` | 比较各站点的同一份卷，保留切得出满分的版本 |
| | `strip_watermark.py` | 去除第三方水印，下载后必须运行 |
| 2 切分 `split/` | `split_qp.py`、`split_ms.py` | CAIE 试卷与评分细则按题号切开 |
| | `wph_papers.py` | WPH 切题、裁图、评分方案、核对与入库 |
| 3 裁图 `split/` | `crop.py`、`furniture.py` | 见第 6 节 |
| 4 入库 `db/` | `add_papers.py` | 补收：就地切分、裁图、挂评分细则、标主题并插入（`add`），OCR 之后评质量（`finish`） |
| | `build_db.py`、`combine.py` | 建库：建单科库，合成 `data/caie.db` |
| 5 OCR `ocr/` | `ocr.py` | 题干转 LaTeX；`--pack N` 合包提交，`--figures DIR` 保留插图 |
| | `apply_reocr.py` | 把 OCR 结果写回 `question_latex`，`--check-text` 用文字层核对 |
| | `fill_figures.py` | 用 `--figures` 重做的 OCR 只取插图，替换题干中的 `[DIAGRAM]`，文字不动 |
| | `ocr_ms.py`、`parse_ms_ocr.py`、`merge_ms_ocr.py` | 评分细则整份 OCR、解析表格、写回 `ms_latex` |
| | `drop_partial_ms_ocr.py` | OCR 评分细则缺小问时改用文字层 |
| | `fix_garbled.py`、`salvage.py` | 切横条重读退化的 OCR；截断保留可读的前半段 |
| | `latex_fix_batches.py`、`apply_ms_fixes.py` | 对照原页更正公式，重放 `ms_fixes.jsonl` |
| 6 文本 `text/` | `clean_encoding.py`、`fix_newlines.py`、`html_tables.py` | 字形、换行、表格规整，按此顺序 |
| | `flag_quality.py`、`mark_partial.py` | 写 `q_quality`、`ms_quality` |
| | `fix_batches.py` | 审校批次的生成、检查、记录与重放，见 [review.md](review.md) |
| | `fix_api.py` | 把审校批次交给 Claude API（批处理），另需 `pip install anthropic`，见 [review.md](review.md) |
| | `normalize_text.py` | 机械更正：公式外的 `\$`、公式外的 LaTeX |
| | `split_parts.py` | 题干与评分细则按小问切开，写 `part_data` |
| 7 主题 `tags/` | `syllabus.py`、`syllabus_wph.py` | 考纲 PDF 写入 `syllabus.json` |
| | `retag.py`、`topic_model.py` | 9709、9231、9618：关键词与考纲打分 |
| | `physics_topics.py`、`wph_topics.py` | 9702、WPH 的打分标注，用于练习题与新补收的卷 |
| | `tag_batches.py` | 9709、9231、9618：tagger 子 agent 按小问标注 |
| | `../api_tasks.py` | 9702 与 WPH 真题：用 Claude API 按小问标注，见 [review.md](review.md) |
| | `chapter_labels.py` | 按练习册章节打标签（子 agent） |
| | `prereq.py` | 主题先修关系，写 `prereq.json` |
| 8 详解 `explain/` | `explain_batches.py` | 9618 分小问详解；9702 与 WPH 用 `../api_tasks.py` |
| | `term_tree.py`、`concepts.py`、`concept_pages.py`、`glossary.py` | 9618 术语、每章概念、复习页、卷 2 词汇 |
| 9 页面 `export/` | `build_site.py` | 生成 `data.js`、`textbooks.js` 与页面，最后运行 |

### 只报告或只在需要时使用的脚本

| 脚本 | 用途 |
|---|---|
| `text/check_latex.py` | 找出 KaTeX 无法渲染的公式 |
| `text/check_option_figures.py` | 选项是插图的选择题：核对插图与选项字母是否对应，另需 `pip install opencv-python-headless` |
| `text/audit_text.py` | 文本可读性统计 |
| `text/wph_screen.py`、`text/book_screen.py` | 免费筛查 WPH 真题、扫描练习册的 OCR 错误 |
| `text/review_batches.py` | 子 agent 抽样审查，只报告 |
| `split/audit_crops.py` | 不看图检查题图边界 |
| `tags/eval_tags.py` | 新旧标签方法对比 |
| `split/rebuild_text.py`、`split/rebuild_ms.py`、`split/recrop.py` | 切分或裁切规则改动后，就地重建题干、评分细则、题图 |
| `split/wph_papers.py schemes` | WPH 评分方案的解析规则改动后，只重写已入库题的 `ms_text` |
| `books/wph_exam_practice.py match` | 旧规格原卷有增补或更换后，重新匹配两册 Student Book 练习题的评分方案 |
| `split/ms_total_from_ocr.py` | 文字层读不出或读不全评分细则时，从审校后的 `ms_latex` 计算 `ms_total`、`totals_agree` |
| `text/fix_ms_prefix.py` | 把错放到下一题开头的评分细则移回原题 |
| `ocr/rescue_ocr_job.py`、`ocr/map_ocr_pages.py` | 重新下载已完成的 OCR 任务；核对 OCR 页与 PDF 页的对应 |

教材与练习材料的脚本（`pipeline/books/`）见对应来源的文档。

## 4. 顺序约束

- `combine.py` 重建 `questions` 表，之后必须依次重跑 `flag_quality.py`、`mark_partial.py`、`tag_batches.py write`、
  `apply_ms_fixes.py`、`fix_batches.py apply --write`、`api_tasks.py apply tag-1 --write`、`split_parts.py --write` 与 `api_tasks.py apply explain-1 --write`。
- `mark_partial.py` 在 `flag_quality.py` 之后，后者会覆盖 `q_quality`。
- `rebuild_text.py` 在 `rebuild_ms.py` 之前：后者按题面分值判定 `totals_agree`。
- `drop_partial_ms_ocr.py` 在 `merge_ms_ocr.py` 之后、`split_parts.py` 之前。
- `apply_ms_fixes.py` → `fix_batches.py apply --write` → `split_parts.py --write`。
- `tag_batches.py write` 在 `retag.py` 之后。`retag.py` 不改 `topic_source='model'` 的题，并跳过 9702。
- `split_parts.py` 读 `marks_parts` 与 `topic_parts`，标签或题干改动后要重跑。
- `explain_batches.py plan` 在 `split_parts.py` 之后；小问标签变化后，旧详解会因标签不符被 `apply` 拒收。
- `build_site.py` 最后运行，否则页面读到旧数据。

## 5. 文本格式

- **9702 评分细则**：每行 `答案  |  评分代码  |  说明`，列之间是两侧各两个空格的竖线。公式中的竖线不带这样的空格。
  单元格内换行存为 `<br>`。没有竖线的行接在上一行的答案之后；上一行有说明，或该行以 Allow、Ignore、Do not 等开头时，接在说明之后。
- **9709、9231 评分细则**：评分码写在行末，前面空两格（`$x = 3$  A1`）；说明放在所属评分点之后，每行以 `Guidance:` 开头；
  没有评分码的行并入下一个评分点的答案；小问以标签开头，最后一行末尾是 `  |  分值`。
- 三种写法都由 `lib/scheme.py` 与 `manager/bank.scheme_rows` 拆成答案、评分码、说明三列，刷题页、题库管理器、批改页与导出文件共用。
- **9618 评分细则**：每个小问一块，首行以小问标签开头，块内逐行写评分点、表格与代码，最后一行末尾是 `  |  分值`。
- **公式定界符**：只用 `$…$` 与 `$$…$$`。公式外的 LaTeX 命令、上标、下标会原样显示，`normalize_text.py` 负责包进公式。
- **正文中的美元符号**写作 `$\$$`。
- **插图**：`<img src="img…/fig/<题号>_<序号>.jpg">`，路径相对 `data/`。文件序号是识别次序，选项是两行两列的插图时可能是 A、C、B、D，不能按序号推断选项字母。
- **质量标记**：`ok` 完整；`partial` 读得通但有缺失；`degraded` 排版有损；`garbled`、`severe` 不可读；`missing` 没有。
  题图始终完整，文字以题图为准。

`normalize_text.py` 的输出带 `"mechanical": true`，`fix_batches.py verify` 对这类条目只报告原文没有的新问题。
`$` 不配对的行只列出，由人工改正。

```bash
python3 pipeline/text/normalize_text.py
```

```bash
python3 pipeline/text/fix_batches.py verify raw/text_fix/normalize/out/batch_01.json
```

```bash
python3 pipeline/text/fix_batches.py apply --write
```

## 6. CAIE 题图裁切

| 文件 | 职责 |
|---|---|
| `furniture.py` | 找出每页的固定元素：页码、页脚、水印、条形码、页边竖排文字、四角标记、BLANK PAGE |
| `split_qp.py` | 按题号切分，上下边界取自 `furniture.band`。点线答题行不进题干与题图，另记供带答题区的裁图使用 |
| `crop.py` | 裁切区域是题目范围与固定元素之间区域的交集，跨界的行与图形整条收入，但不越过本题与下一题的题号；残留的固定元素涂白 |
| `audit_crops.py` | 检查裁切区域是否压到固定元素、切断内容、漏掉内容、留有大片空白或与下一题重叠 |
| `recrop.py` | 按现行规则重出库中已有题目的题图，只改图不改库；`--rows` 生成 `img*_ans/` 下带答题区的裁图 |
| `to_png16.py` | 把题图改存为 16 级灰度，已是该格式的跳过 |

改动裁切规则后先审计，全部通过再重出题图：

```bash
python3 pipeline/split/audit_crops.py raw/pdf
```

```bash
python3 pipeline/split/audit_crops.py raw/pdf --crop rows
```

```bash
python3 pipeline/split/recrop.py && python3 pipeline/split/recrop.py --rows
```

题图一律为 150 dpi、16 级灰度 PNG（`lib/png16.py`），体积约为 8 位灰度的 63%。黑白两级会丢掉阴影区域，不用。
练习工作台的白板以带答题区的裁图为底图，没有时用题图。WPH 的题图由 `wph_papers.py` 直接裁切，不经过这些脚本。

## 7. 导出

产出写入项目文件夹旁的 `exports/`，`CAIE_EXPORTS` 可改位置；`build_site.py`、`export_web.py`、`export_textbooks.py` 写入 `data/`。

| 脚本 | 产出 |
|---|---|
| `build_site.py` | `data.js`、`textbooks.js` 与页面；后两个数据文件也可用 `export_web.py`、`export_textbooks.py` 单独生成 |
| `export_all_chapters.py` | 每章一个 ZIP，在 `exports/chapters/<考试>/`：章节正文、同主题真题、题图与评分细则。只有部分小问属于本章的题只给这些小问。`--syllabus`、`--chapter` 限定范围，`--no-images` 不含图片 |
| `export_project.py` | `questions.csv`（一题一行，含文本）与 `image-only-questions.csv`（只能看题图的题） |
| `export_9709_p1.py` | 9709 卷 1 的文本包与图片包 |
| `export_curated_hard_papers.py` | 六套人工挑选的难卷 |
| `export_cs_code_questions.py` | 9618 中要求写代码的题 |
| `index_export_zips.py` | 给每个导出 ZIP 嵌入统一索引，先试运行再加 `--write` |

`question_md.py` 是各导出共用的题目 Markdown：题干质量为 missing、garbled 或 partial 时不输出文本，提示以题图为准。
