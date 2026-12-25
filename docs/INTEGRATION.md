# 数据库结构与接口

本文说明 `data/caie.db` 的表结构、用户数据的位置与题组交换格式。

## 文件与约定

| 项目 | 位置 / 约定 |
| --- | --- |
| SQLite 主库 | `data/caie.db` |
| 题目主键 | `questions.id`，全局唯一字符串；接口与题组 JSON 一律使用它 |
| 题图 | `data/<questions.image>` |
| 教材章节文件 | `data/<chapters.path>` |
| JSON 文本列 | `parts`、`marks_parts`、`topic_all`、`mark_codes`、`qp_pages`、`options`、`option_texts`、`topic_parts`、`part_data`、`explanation`、`tags`；读取后解析 JSON |

题库包含 9709、9231、9618、9702 与 WPH 五科，题数见 [status.md](status.md)。真题与练习题在同一张表里，练习题的 `tags` 含「精选」。不要把导出 ZIP 当作本地题库的数据源：ZIP 是可分发子集，`caie.db` 是全集。

## 数据表

### `questions`（只读）

一行是一道题。常用字段：

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| `id` | TEXT PK | 全局题目 ID，例如 `9709_m21_12_q01`、`WPH_j23_11_q05`、`9702_pwb_ch09_q01` |
| `syllabus` | TEXT | `9709` / `9231` / `9618` / `9702` / `WPH` |
| `component`, `component_name` | TEXT | 试卷组件及显示名；WPH 真题为单元号，练习题为章号或材料代号 |
| `paper`, `variant`, `year`, `month`, `session`, `series` | TEXT / INTEGER | 试卷来源；练习题的 `month` 为 0（Kinematics 选择题除外） |
| `q`, `parts`, `marks`, `marks_parts` | INTEGER / TEXT | 题号、小问、分值；几个小问合印一个分值时，没印的为 `null` |
| `part_data` | TEXT | 按小问切开的题干与评分细则：`{"stem", "text_split", "parts": [{"label", "marks", "topic", "sub", "intro", "text", "ms", "task"}]}` |
| `topic`, `topic_name`, `subtopic`, `subtopic_name` | TEXT | 知识点标签；可能为空 |
| `topic_all`, `topic_parts` | TEXT | 候选主题（按可能性排序）；各小问的主题 |
| `topic_source`, `topic_margin`, `topic_note` | TEXT / INTEGER | 标签来源（`model`、`keyword`、`syllabus`、`syllabus+keyword`、`workbook`、`book`）、关键词打分的分差、说明 |
| `qtype`, `options`, `option_texts`, `answer` | TEXT | 选择题的 `qtype` 为 `mcq`，其余为空；选项字母、选项文字、答案。部分练习题没有答案 |
| `tags` | TEXT | 标签数组；没有标签时为 NULL |
| `explanation` | TEXT | 分小问详解，9618、9702 与 WPH 的真题结构题有：`{"parts": [{"label", "approach", "points", "pitfalls", "answer", "terms"}]}` |
| `image` | TEXT | 主题图相对 `data/` 的路径；可能为空 |
| `question_text`, `question_latex` | TEXT | PDF 文字层 / OCR 或审校后的文本，含 `$…$` 公式与 `<img>` 插图；显示时优先用 `question_latex` |
| `ms_text`, `ms_latex` | TEXT | 评分细则，来源同上；显示时优先用 `ms_latex` |
| `ms_total`, `totals_agree` | INTEGER | 评分细则合计分值；与题面分值是否一致 |
| `qp_pdf`, `ms_pdf`, `qp_pages` | TEXT | 原卷与评分细则的文件名（在 `data/papers/`）、题目所在页（从 0 起） |
| `q_quality`, `ms_quality` | TEXT | 文本质量：`ok`、`partial`、`degraded`、`severe`、`garbled`、`missing`，含义见 [pipeline.md](pipeline.md) 第 5 节 |

读取题目：

```sql
SELECT id, syllabus, paper, session, q, marks,
       topic, topic_name, question_text, question_latex,
       ms_text, ms_latex, image
FROM questions
WHERE id = :question_id;
```

按题图显示时，将 `image` 拼到 `data/` 下。题干 Markdown/HTML 中还可能有 `img9709/`、`img9231/`、`img9618/`、`img9702/` 或 `imgWPH/` 开头的内嵌图片路径，也相对 `data/`。

### `chapters`（只读）

教材章节索引。`id` 是章节 ID，`book` 与 `chapter_no` 指明教材与章号，`path` 指向 Markdown，`page_from`、`page_to` 是教材 PDF 的页码。
`topic`、`subtopic` 可用来匹配题目。`coverage` 是章节正文覆盖考纲学习目标的比例，不是学习进度。

### `q_fts`（只读）

FTS5 全文索引，列为 `id`、`question_text`、`ms_text`、`topic_name`。修改这三列文字的脚本负责同步更新索引。

### `attempts`

数据库中的 `attempts` 表目前没有记录，也没有程序使用。`data/` 在每次 `sync.py pull` 时整体替换，不要把用户数据写进 `caie.db`。

## 用户数据

用户数据存在仓库旁边的 `qb-work/`（`paths.WORK`，环境变量 `QB_WORK` 可改），不进 `data/`，不随 `sync.py` 推送。

| 内容 | 位置 | 读写它的代码 |
| --- | --- | --- |
| 作答记录 | `attempts.db` | `app/store.py` |
| 手写笔迹 | `ink/`、`boards/` | `app/`、`manager/board.py` |
| 题组 | `sets/`，每组一个 JSON | `manager/sets.py` |
| 批量生成的流程与结果 | `flows/` | `manager/flow.py` |

`attempts.db` 的 `attempts` 表每行是一次作答，`(qid, n)` 唯一：

| 字段 | 含义 |
| --- | --- |
| `qid`, `n` | 题目 ID；第几次作答 |
| `board` | 白板 ID |
| `started`, `marked` | 开始与判分的时间（Unix 秒）；未判分时 `marked` 为 NULL |
| `score`, `max`, `marks` | 得分、满分、各小问的判分（JSON） |
| `note`, `seconds` | 备注；作答用时 |

## 现有接口

| 服务 | 启动 | 接口 |
| --- | --- | --- |
| 练习工作台 | `python3 qb.py serve`（端口 8900） | `app/server.py`：`/api/filters`、`/api/questions`、`/api/question/{id}`、`/api/attempt`、`/api/review`、`/q/<题图路径>` |
| 数据管理页 | `python3 manage.py`（端口 8910） | `manager/server.py`：查询、搜索、题组、练习卷、白板、流程、模板与设置 |
| 命令行 | `python3 qb.py … --json` | 查询与组卷，输出 JSON |

## 题组 JSON

导出 ZIP 内的 `index.json` 用题目 ID 标识题目。模型只需返回：

```json
{
  "schema": "alevel-question-set/v1",
  "title": "练习题组",
  "items": [
    {
      "archive_id": "9709_p1_question_bank",
      "question_ids": ["9709_m21_12_q01", "9709_m21_12_q06"]
    }
  ]
}
```

本地端按 `question_ids` 查询 `questions.id`；`archive_id` 用于追踪模型使用了哪个导出包，不可作为本地查询范围，也不应读取 ZIP。

## 边界

- 用参数化 SQL，不把筛选文本直接拼进 SQL。
- `caie.db` 只读；修改题库只经流水线（[pipeline.md](pipeline.md)）。
- 题图路径限制在 `data/` 及其允许的子目录内，拒绝 `..` 与绝对路径。
- `caie.db` 的表结构或 `data/` 的路径有变化时，同一次改动里更新 study-plugin 仓库的 `shared/qbank.py`、`shared/get_paper.py`。
