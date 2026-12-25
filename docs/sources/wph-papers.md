# Edexcel IAL 物理真题（WPH）

规格 XPH11 / YPH11，2018 版。六个单元按 CAIE 的标准入库，用于刷题页、练习工作台、组卷与批改。
各单元的入库进度见 [status.md](../status.md)。

| 单元 | 名称 | 满分 | 时间 | 选择题 |
|---|---|---:|---|---|
| WPH11 | Mechanics and Materials | 80 | 1 小时 30 分 | 10 题 |
| WPH12 | Waves and Electricity | 80 | 1 小时 30 分 | 10 题 |
| WPH13 | Practical Skills in Physics I | 50 | 1 小时 20 分 | 无 |
| WPH14 | Further Mechanics, Fields and Particles | 90 | 1 小时 45 分 | 10 题 |
| WPH15 | Thermodynamics, Radiation, Oscillations and Cosmology | 90 | 1 小时 45 分 | 10 题 |
| WPH16 | Practical Skills in Physics II | 50 | 1 小时 20 分 | 无 |

每年一月、六月、十月三季；部分考季另有 1A 平行卷。旧规格 WPH01–06 不入库，只用来给课本练习题找评分方案。

## 1. 补收新卷的步骤

2020 年至 2026 年六月的六个单元都已入库。有新考季时按下列步骤补收，以单元 4 的两个考季为例：

```bash
python3 pipeline/fetch/fetch_pearson.py list && python3 pipeline/fetch/fetch_pearson.py get --units 4 --series j22 s22
python3 -I pipeline/split/wph_papers.py extract --units 4 --series j22 s22
python3 pipeline/ocr/ocr.py raw/wph/work/ocr_input.json data/imgWPH raw/ocr/q_WPH_papers.jsonl 4 --pack 10 --figures data/imgWPH/fig
python3 -I pipeline/split/wph_papers.py add --units 4 --series j22 s22 --write
python3 -I pipeline/tags/wph_topics.py questions --write
python3 pipeline/text/split_parts.py --syllabus WPH --write
python3 -I pipeline/text/wph_screen.py screen --units 4 --series j22 s22
```

1. `extract` 报告的问题须为 0。有问题的卷 `add` 不会写入；对照原页确认是原件本身不一致的，记入 `SOURCE_DIFFERS`。
2. 目视几张题图，确认裁切完整。
3. 新题全部按 [review.md](../review.md) 第 2 节用 API 审校。`screen` 只用于审校之前估计 OCR 质量，或不审校时筛出要看的题。
4. `normalize_text.py` 与 `check_latex.py` 的结果都为 0 后，按 [pipeline.md](../pipeline.md) 第 2 节收尾，更新 [status.md](../status.md)。

不要省略 `--series`：对已入库的旧卷重跑 `add` 会覆盖题干与已写入的更正。

2026 年一月、六月的卷在官网需要登录，用镜像站：

```bash
python3 pipeline/fetch/fetch_pearson.py mirror --series j26 s26
```

`fetch_pearson.py table` 列出各单元、各考季已有与缺少的文件。

评分方案的解析规则改动后，重新 `extract`，再用 `schemes` 更新已入库题的 `ms_text`。分值或答案会变的题只列出、不写入：

```bash
python3 -I pipeline/split/wph_papers.py schemes --units 1 2 3 --write
```

## 2. 字段

- `id` 为 `WPH_j23_11_q05`：考季 `j`、`s`、`o` 分别是一月、六月、十月；`_11a` 是 1A 卷，`_13u` 是未启用卷。
- `component` 是单元号，`paper` 为 `WPH/11`。`topic` 是内容主题（如 `1.3`），`subtopic` 是考点号（如 `1.3.9`）。
- 选择题写 `qtype='mcq'`、`options`、`answer`。
- `question_text` 是文字层，`question_latex` 是 OCR；`ms_text` 来自评分方案的文字层，
  `ms_latex` 是审校后的评分细则；审校时判断无需改动的题与选择题没有 `ms_latex`，页面改用 `ms_text`。
- PDF 在 `data/papers/`：`WPH_j23_qp_11.pdf`、`_ms_`、`_er_`（考官报告，从 WPH14 起随卷复制，不写入题目行）。

## 3. 核对

| 检查（`extract`） | 违反时说明 |
|---|---|
| 题号连续，全卷总分等于 80、50 或 90 | 有题切丢或重复 |
| 小问分值之和等于「Total for Question」 | 分值漏读 |
| 评分方案各小问合计等于题面 | 评分方案切错或漏行 |
| 选择题有答案字母 | 题号偏移 |
| 试卷与评分方案的小问标号一致 | 标号漏读 |

`wph_screen.py screen` 把文字层的每一行正文与 OCR 文本比较，只比字母与数字，不占 Claude 额度。文字层会把分式拆散，
因此约一半的标记是误报，需要看题图判断。筛出的题多时用 `wph_screen.py batches` 生成子 agent 批次，见 [review.md](../review.md)。

## 4. 版式差异

各年的版式不同，下列情况都在 `wph_papers.py` 中处理。改动解析规则后，对全部已入库的单元重跑 `extract`，问题须仍为 0。

**试卷**

- 版心与题号列的位置按每页实测，不写死。页脚只认页面下方 10% 以内的行。
- 部分字体缺 ToUnicode，字符码比实际小 29，由 `decode` 还原。
- `*14`、`*(c)` 的星号表示书面表达评分，题号与标号前的星号去掉。
- 浅灰色印的分值低于墨迹阈值，裁图范围另算入文字行；换页处的末行分值同样按文字行补全。
- 2026 年六月的 1A 卷在每个小问前重复印题号，切题时去掉。
- 两题共用的题干（“Questions 9 and 10 refer to …”）加到组内每一题的题图与文本前。
- 某题的 Total 出现在下一题题号之后时直接报错，避免一题吞掉后面整卷。

**评分方案**

- 列位置按每页表头定；没有表头的续页沿用上一页的列。
- 小问标号写法不一（`11a`、`17b(ii)`、`12(b(i)`、断成两行的 `13(b)(iii`），统一为 `(b)(ii)` 形式。
- 没有印小计时用各分值之和；只有一个小问缺小计而整题 Total 有印时，取差值。EITHER / OR 两种做法的分值不相加。
- 选择题答案的写法有五种；答案行含竖排分式时会高于题号，仍归该题。
- 2026 年一月的 1A 卷为横版，并用另一种字体重复印题干，这些行不计入。
- 部分年份公式字母每个重复两次，整份判定后去重。
- 分式、根号在文字层里是平铺的，`ms_text` 只适合检索与核对分值，由审校改写为 `ms_latex`。

## 5. 考纲与主题

```bash
python3 -I pipeline/tags/syllabus_wph.py raw/specs/9781446957783_IAL_Physics_Iss3.pdf --write
python3 -I pipeline/tags/wph_topics.py chapters --write
python3 -I pipeline/tags/wph_topics.py questions --write
```

考纲有 171 条考点与 16 个 core practical。

- **真题**由模型按小问标注考点（`api_tasks.py`，见 [review.md](../review.md)），`topic_source` 为 `model`，`wph_topics.py` 不改动这些题。
  单元 4–6 的实验题常考单元 1–2 的内容（测密度、弹性形变、电阻率），表内没有对应考点的 18 题在 `pipeline/tags/physics_tag_fixes.json` 中人工定码。
- **练习题**与新补收的卷先由 `wph_topics.py` 标注：主题由单元或章节限定，考点按 TF-IDF 取最接近的一条，只是近似。

## 6. 来源

- Pearson 官网：试卷、评分方案、考官报告都是原件，没有第三方水印。清单来自官网检索页的 Algolia 服务。
- 镜像站 edephy.alevelclouds.com：只用于 2026 年一月、六月，文件是 Pearson 原件，没有考官报告。
- 每个站点的说明见 [network.md](../network.md)。
