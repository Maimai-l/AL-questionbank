# 审校、标注与详解

大批量任务占用 Claude 额度。没有用户的明确要求时不启动；待定的任务见 [status.md](status.md) 第 2 节。

## 1. 任务种类

| 任务 | 生成批次的脚本 | 子 agent | 结果存放 |
|---|---|---|---|
| 题干与评分细则审校 | `text/fix_batches.py plan` | Claude API（见第 2 节），或 general-purpose | `pipeline/text/text_fixes.jsonl` |
| WPH 题干校对（只处理筛出的题） | `text/wph_screen.py batches` | 同上 | 同上 |
| 扫描练习册题干校对（只处理筛出的题） | `text/book_screen.py batches` | 同上 | 同上 |
| 公式更正 | `ocr/latex_fix_batches.py plan` | 同上 | `pipeline/ocr/ms_fixes.jsonl` |
| 教材页校对 | `books/proof_batches.py` | 同上 | `pipeline/books/book_fixes.jsonl` |
| 主题标注（9709、9231、9618），按小问 | `tags/tag_batches.py plan` | tagger | `pipeline/tags/retag_model.json` |
| 主题标注（9702、WPH 真题），按小问 | `api_tasks.py`，`--task tag` | Claude API | `pipeline/text/api_runs/tag-1.json`、`pipeline/tags/physics_tag_fixes.json` |
| 练习册章节标签 | `tags/chapter_labels.py plan` | general-purpose，Haiku | `pipeline/tags/labels_mech_result.json` |
| 9618 详解 | `explain/explain_batches.py plan` | explainer | `questions.explanation` |
| 9702、WPH 真题结构题详解 | `api_tasks.py`，`--task explain` | Claude API | `pipeline/text/api_runs/explain-1.json` |
| 9618 术语与概念页 | `explain/term_tree.py`、`concepts.py`、`concept_pages.py` | termwriter；general-purpose | `exports/`、`data/concepts/9618/` |

结果文件随代码提交，可以重放，数据库重建后不需要重做。9618 的详解只在数据库中。

## 2. 步骤

1. **先用免费的方法缩小范围。** 有文字层的用 `wph_screen.py screen`，扫描件用 `book_screen.py`，公式用 `check_latex.py`。
2. **估算用量**，先跑一批，按实测校准后再继续。
3. **生成批次**，每批 20 题或 20 页。批次文件在 `raw/text_fix/<批次名>/batch_NN.md`，结果写到同目录的 `out/batch_NN.json`。
4. **派发子 agent**，每批一个。提示里写明：
   - 用 Read 打开批次文件，严格按其中的要求完成；
   - 只写自己的结果文件，不改数据库与其他文件；
   - 不运行 `sync.py` 或 git，不启动子 agent。子 agent 会读到 CLAUDE.md 中「会话开始时取回数据」的规定，因此必须明确禁止。
5. **检查**：`verify` 通过后抽查约 5%。报告为「原卷印错」的逐条对照原页，多数其实是 OCR 读错；看不清时不改。
6. **写回**：

```bash
python3 pipeline/text/fix_batches.py verify raw/text_fix/<批次名>/out/batch_01.json
```

```bash
python3 pipeline/text/fix_batches.py apply --write
```

然后按 [pipeline.md](pipeline.md) 第 2 节收尾，并提交 `text_fixes.jsonl`。

`plan` 的常用参数：`--syllabus`、`--component` 限定范围；`--skip-done` 跳过已有更正的题；`--focus diagrams` 只复核图示描述；
`--focus errata` 配合 `--notes` 更正原卷本身的错误。

### 用 Claude API 审校

`text/fix_api.py` 把同样的批次文件改由 Message Batches API 处理：每题一次请求，图片直接附上，价格为标准价的一半，
没有子 agent 的系统提示，也不重复读取上文。结果格式不变，仍用 `verify` 与 `apply` 写回。

在 GitHub Actions 上运行（`.github/workflows/api-review.yml`），key 存在仓库 Secret `CLAUDE_API_KEY`：

1. 改 `.github/api-review.json` 并推送到工作分支：`run` 为批次名，`plan` 为 `fix_batches.py plan` 的参数，`max_usd` 为费用上限。
   推送后自动生成批次、提交、等待结果。
2. 答案、批次号与费用提交回工作分支的 `pipeline/text/api_runs/<批次名>.json`；运行摘要在该次运行的 notice 中。
3. 在本地用同样的参数运行 `plan`，把上述文件复制为 `raw/text_fix/<批次名>/api.json`，再运行 `fetch`（不需要 key），
   得到 `out/batch_NN.json`，然后照常抽查、`verify`、`apply`。

- 云端会话不能调用 Claude API：2026-12-24 用两个 key 测试，都返回 403 `Access restricted by network policy`。
- `submit --dry-run` 只估算，不需要 key；估计费用超过上限时不提交；`"retry": true` 重做未通过核对的题。
- 默认 `claude-sonnet-5-6`、effort medium，与 Haiku 的比较见第 6 节。实测每题：9702 与 WPH 的结构题约 0.011–0.013 美元，
  数学 0.009，练习题 0.005，无图选择题 0.002。
- 选项是插图的选择题，写入前运行 `check_option_figures.py --run raw/text_fix/<批次名>`：模型看得到题图与插图文件名，
  看不到插图本身，会按文件序号标选项字母。
- 在自己的电脑上也可以直接运行 `submit` 与 `fetch`，用 `--ask-key` 输入 key。
- 所有批次合计的费用上限写在 `.github/api_review.py` 的 `TOTAL_USD`，超过时不提交。

### 用 Claude API 标注与写详解

`pipeline/api_tasks.py` 处理 9702 与 WPH 真题，同样经 `.github/api-review.json` 在 GitHub Actions 上运行：
`task` 写 `tag` 或 `explain`，`plan` 写选题参数（`--syllabus`、`--component`、`--ids`、`--sample N`、`--skip-done`）。
配置可以是一个列表，一次提交多个批次。结果推送回来后在本地合并，核对并写库：

```bash
python3 pipeline/api_tasks.py fetch explain-1
```

```bash
python3 pipeline/api_tasks.py apply explain-1 --write
```

- **标注**每次请求 16 题，只给文字；**详解**每次请求 1 题，附题图。都用 `claude-sonnet-5-6`、effort medium。
- 实测费用：标注 4446 题 6.02 美元，每题 0.0014 美元；详解 1850 题 36.4 美元，每题 0.020 美元（含重做的 147 题）。
- 标注试跑时 Haiku 每题 0.0002 美元，但 126 个 WPH 小问中只有 79 个与 Sonnet 一致，不一致处多数是 Sonnet 正确，因此用 Sonnet。
- `fetch` 与 `apply` 核对小问标签、主题码与公式，未通过的题不写库；`"retry": true` 重做这些题。
- 详解的输出格式给每个小问一个必填键。最初用小问数组时，18% 的回答只写了第一个小问就结束。
- 标注写库后运行 `split_parts.py --write`。新补收的卷用 `--skip-done` 只选还没有标注或详解的题。
- 详解中对评分细则提出的疑问逐条对照原页：多数是识别错误，更正评分细则后同时改掉详解里的说明。

## 3. 更正的规则

- 以正确为准：原卷印错的地方改为正确写法，依据写在 `why` 中。中间值舍入造成的末位差异、官方的接受范围和题目中的约数不算印错，照原卷保留。
- `text_fixes.jsonl` 每行记录 `id`、`column`、`base`、`text`、`why`。`base` 是改动前文本的 sha1 开头，只有当前文本与之相符时才会重放。
- 人工更正也写成同样格式的结果文件，经 `verify` 与 `apply` 写入，不直接改数据库。
- 9702 的更正写入 `question_latex`、`ms_latex`，文字层保留在 `question_text`、`ms_text`。

`verify` 检查：公式可以渲染；没有 `[DIAGRAM]`；评分细则每块末尾有分值且合计等于题面；小问与分值列表一致；保留了文字层的用词。
9702 的评分细则按行格式检查，代码合计应等于题面分值，列出多种解法时可以超出。
9709 与 9231 的评分细则另查评分码是否都在行末，以及每个小问能识别的评分码合计是否达到分值；写法不符时页面无法分列显示。
审校规则与页面读取的格式必须一致：改动任一处后，用 `python3 -m unittest tests.test_scheme` 检查全库，并在页面上抽看几题。

## 4. 主题标注的规则

- 按小问标注，主标签取各主题小问分值之和最大者；相同时取单个小问分值最高者，再相同取先出现者。
- 9702 卷 5 的主标签在有其他主题时不取第 1 节；考纲表外的内容在 `physics_tag_fixes.json` 中人工定码。
- `tag_batches.py apply` 校验题号集合与主题码，`write` 写库：`topic_source='model'`，小问结果存入 `topic_parts`。写完重跑 `split_parts.py`。
- 固定开销主要是系统提示与工具定义。tagger 只带 Read 工具，同样 12 题的用量比 general-purpose 少约 75%。`tag_batches.py` 默认每批 12 题，一个 tagger 依次处理 5–6 批。

## 5. 用量

用量折算成输入 token 当量：输入 1，写缓存 1.25，读缓存 0.1，输出 5。

| 任务 | 每题（页）实测 |
|---|---:|
| 逐题对照原卷审校（9702 卷 2、4，每批 20 题） | Sonnet 2.4 万；Haiku 5.7 万（2026-12-23） |
| 逐题对照原卷审校（9702 卷 1 选择题，每批 20 题） | Haiku 2.4 万（2026-12-23） |
| 只校对筛出的题（WPH、CIE Physics 练习册） | 约 1.6–2 万 |
| 教材页校对 | 约 3.2 万 |
| 主题标注（tagger，按 subagent_tokens 计） | 约 1500 |

用量按 5 小时窗口轮换，窗口时间见 [CLAUDE.md](../CLAUDE.md)。大批量任务按窗口分配，每个窗口开始时用定时任务启动一轮。

## 6. 模型对比（2026-12-23）

同一组 20 道 9702 卷 2、4 的题分别交给 Sonnet 与 Haiku，两份结果都通过 `verify`。Sonnet 用 47 万当量、2 分 14 秒，
Haiku 用 114 万当量、4 分 27 秒：Haiku 的调用次数多，每次重读上文。评分细则有实质分歧的两处对照原页，都是 Sonnet 正确
（`9702_s26_23_q05` 的 $q\bar{q}$ 漏横线，`9702_w24_43_q09` 的 `=` 写成 `≈`）。因此有小问的题用 Sonnet 审校。
当量没有计入单价：按 API 标准价，Haiku 每 token 是 Sonnet 的 1/20，费用低于 Sonnet；选 Sonnet 的依据是准确度。

2026-12-24 用 API 重审这 20 题（每题一次请求，批处理价）。五处错误都已对照原页：

| 错误 | Sonnet medium | Haiku medium，未列易漏项 | Haiku high |
|---|---|---|---|
| `9702_s25_43_q03` 缺小问分值 | 改正 | 漏 | 改正 |
| `9702_m26_22_q07` 缺小问分值 | 改正 | 漏 | 改正 |
| `9702_s26_23_q05` 反夸克横线 | 改正 | 漏 | 改正 |
| `9702_w24_43_q09` 的 `≈` 应为 `=` | 改正 | 漏 | 漏 |
| `9702_m26_22_q07` 评分细则的下划线词 | 改正 | 漏 | 漏 |
| 新增的内容错误 | 未发现 | 未发现 | 2 处：`9702_s26_23_q05` 删去一种答法；`9702_w24_43_q09` 的 B3 写成四个 B1 |
| 每题费用（美元，实测） | 0.0125 | 0.0011 | 0.0020 |

Sonnet 的格式疏漏：部分题少写 `[Total: n]`，`9702_s21_43_q01` 另一种答法的评分码少了括号；提示已补上这两项。

## 7. 批次大小实验（2026-11-14）

同一组 40 道 9702 题（卷 2、4、5，含 4 处已核实的错误），分别按每批 5、10、20、40 题交给 Haiku 子 agent：

| 每批题数 | 批数 | 读缓存合计 | 每题费用（当量） | 4 处已知错误找出 |
|---:|---:|---:|---:|---:|
| 5 | 8 | 7.5M | 9.2 万 | 3 |
| 10 | 4 | 11.0M | 7.7 万 | 2 |
| **20** | 2 | 15.3M | **7.2 万** | 3 |
| 40 | 1 | 24.3M | 8.9 万 | 4 |

- 批越小，固定开销分到每题越多；批越大，每一轮重读的上文越长。两者相加，20 题一批的每题费用最低，因此是 `--size` 的默认值。
- 四种大小没有显示出质量随批次变大而下降。样本只有 4 处错误，不能据此比较质量。
- 每题读图较少的任务固定开销占比更高，同样不低于每批 20 题。
