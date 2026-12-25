# CAIE 真题

适用于 9709、9231、9618、9702。9702 只收卷 1、2、4、5，不收卷 3 实验操作卷（用户决定）。

## 1. 来源

| 站点 | 用于 |
|---|---|
| dynamicpapers.com | 9709、9618 的默认来源 |
| pastpapers.papacambridge.com | 9231、9702；dynamicpapers 缺的文件；cie.fraft.cn 上文字层不可读的文件 |
| cie.fraft.cn | 按清单补缺。部分文件被重排到 Letter 纸上，或字体没有 Unicode 映射，不能用来切题，只供阅读 |

下载命令见 [network.md](../network.md)。同一份卷有多个版本时用 `best_copy.py`，保留切出总分等于满分的一份；
`--ms` 对评分细则做同样的比较。

下载后先去水印，再切题：

```bash
python3 pipeline/fetch/strip_watermark.py raw/pdf raw/ms
```

`strip_watermark.py` 处理以下几种情况，处理后检查文件的全部对象，不得再出现站点名称与追踪文字：

- papacambridge：把原卷包在 `/R` 层里的，只保留这一层；重排过的压缩版，在叠加层开始处截断；用 FPDF 重新打包的，还原为原尺寸并删去标志图与链接；
- dynamicpapers：删去页眉里的网址；
- 页面资源中未画出的水印对象、文档属性与 XMP 元数据里的站点名称。

study-plugin 仓库的 `shared/strip_watermark.py` 是同一份代码，两处一起改。

## 2. 补收新卷

```bash
python3 pipeline/fetch/fetch_fraft.py <科目> --papers <卷号…> --years <起>-<止>
python3 pipeline/fetch/strip_watermark.py raw/pdf raw/ms
python3 pipeline/db/add_papers.py add --write
python3 pipeline/ocr/ocr.py raw/new_papers/questions.json data/img<科目> raw/ocr/q_<批次>.jsonl 4 --pack 10 --figures data/img<科目>/fig
python3 pipeline/ocr/apply_reocr.py raw/ocr/q_<批次>.jsonl --check-text --syllabus <科目> --failed failed.txt
```

`failed.txt` 里的题去掉 `--pack` 单张重读，再写入：

```bash
python3 pipeline/ocr/apply_reocr.py raw/ocr/q_<批次>.jsonl --check-text --syllabus <科目> --second raw/ocr/q_<批次>_single.jsonl --write
```

评分细则（`<目录>` 里放本批评分细则的链接）：

```bash
python3 pipeline/ocr/ocr_ms.py <目录> raw/ocr/ms_<批次>.jsonl 2
python3 pipeline/ocr/parse_ms_ocr.py raw/ocr/ms_<批次>.jsonl raw/ocr/ms_<批次>_parsed.json
python3 pipeline/ocr/merge_ms_ocr.py raw/ocr/ms_<批次>_parsed.json data/caie.db
python3 pipeline/db/add_papers.py finish --write
```

然后标主题（9702 用 `physics_topics.py --write`，其他科目用 `tag_batches.py`），把 PDF 复制到 `data/papers/`，
再按 [pipeline.md](../pipeline.md) 第 2 节收尾。

- 合包 OCR（`--pack 10`）每分钟约 50 张，逐张提交约 3 张。合包时模型偶尔漏掉一段，所以必须带 `--check-text`：
  小问标号序列要与文字层一致，选择题要有选项字母与问句。
- 评分细则页面是横向旋转的，`ocr_ms.py` 已打开方向识别。

## 3. 切分规则

改动 `split_qp.py`、`split_ms.py` 前先读本节。

**试卷**

- 按行切分，不按文本块：行内公式会生成独立的块，其纵坐标略高于所在行，按块切会把下一题的公式划进上一题。
- 分值须同时满足「在行尾」与「右对齐到 x1 ≥ 530」。只看行尾会把数组下标 `Table[3]`、追踪表的列头 `[10]` 算成分值。
- 9618 的正文可以低到 y = 785，页脚边界不能写死。
- 题目首行带分式或列向量时，该行高出题号，仍归本题。
- 卷末的附加页、版权文字按位置截断；卷中间的整页 BLANK PAGE 跳过，不当作卷尾。`BLANK_RE` 区分大小写，封面的「blank pages」不算。
- 9702 卷 1 每题 1 分，写 `qtype='mcq'`、`options`、`answer`。

**评分细则**

- 用 `pdftotext -layout` 解析，不用 PyMuPDF 的坐标。分值列的位置逐页变化，每页按表头重新定位。
- 小计与题面分值不符、而评分代码之和相符时，取后者。仍读不出的，对照 PDF 核定后记入 `ms_totals_checked.json`。
- 9702 没有小问小计，以评分代码合计为总分：代码含 C1；卷 5 每个得分点记 1 分；只认评分代码所在列上的代码。
  OCR 版本只在代码合计等于题面分值时写入。

**不变量**

| 检查 | 违反时说明 |
|---|---|
| 每份卷各题分值之和等于官方总分：9709 卷 1、3 为 75，其余 50；9231 卷 1、2 为 75，卷 3、4 为 50；9618 为 75；9702 卷 1 为 40、卷 2 为 60、卷 4 为 100、卷 5 为 30 | 有题漏切、重复或分值读错 |
| 题面分值等于评分细则合计（`totals_agree`） | 评分细则切错或漏行 |

## 4. OCR 的常见错误

- 模型陷入重复循环，输出一串相同的字符、换行或数字。整图重跑结果相同；`fix_garbled.py` 切成 900 px 横条分别识别可以恢复大部分。
  9618 的真值表本来就是重复片段，判断时要排除。
- 表格还原成 HTML，由 `html_tables.py` 转成竖线表格。9618 的 BNF 题里 `<symbol>` 是题目内容，不是标签。
- 换行写成字面的 `\n`，由 `fix_newlines.py` 还原，`\neq`、`\nu` 等命令保留。
- 答题横线读成成百上千个下划线，`apply_reocr.py` 写回时去掉。

## 5. 主题

| 科目 | 方法 |
|---|---|
| 9709、9231、9618 | `retag.py` 先按关键词与考纲打分，再由 tagger 子 agent 按小问标注（见 [review.md](../review.md)） |
| 9702 | 补收时先由 `physics_topics.py` 打分（教材各章正文加考纲原文做 TF-IDF，再加 `terms_9702.py` 的术语），再由 `api_tasks.py` 按小问标注到考纲小节 |

- `topic_source` 为 `model` 的是模型逐题读过的；`topic_margin` 是关键词打分中第一与第二的分差，0 表示平局、标签不可靠。
- 9702 卷 1、2 用第 1–11 节，卷 4、5 用全部各节。卷 5 几乎每题都有不确定度小问，因此主标签在有其他主题时不取第 1 节，小问标签照实保留。
- 2021 年卷 1、2 属旧考纲，AS 部分含电场；这些小问标到现行考纲第 18 节，写在 `pipeline/tags/physics_tag_fixes.json`。
- `physics_topics.py` 单独使用时，人工抽查 100 题，86 题节号正确。
