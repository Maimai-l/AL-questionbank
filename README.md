# AL Question Bank

离线题库,共 8979 题(2026-12-21 统计):真题 7711 题，精选练习题 1268 题。

| 科目 | 真题 | 卷子 | 年份 | 核对情况 |
|---|---:|---:|---|---|
| 9709 Mathematics | 2070 | 252 | 2021–2026 | 题干、评分细则与图示已逐题对照原卷 |
| 9231 Further Mathematics | 981 | 140 | 2021–2026 | 同上 |
| 9618 Computer Science | 970 | 130 | 2021–2026 | 同上;卷 1–3 有分小问详解 |
| 9702 Physics(卷 1、2、4、5) | 2482 | 168 | 2021–2026 | 已 OCR,大部分未对照原卷审校 |
| WPH Edexcel IAL Physics(单元 1–4) | 1193 | 83 | 2019–2026 | 题图、OCR 题干、评分方案、小问齐全;WPH11 筛查标出的题干已校对 |

WPH 单元 4 目前只入库了第一批(2024 年十月至 2026 年六月,9 份);单元 5、6 尚未入库。

精选题是真题以外的练习题,`tags` 含「精选」和来源标签，刷题页、练习工作台与数据管理页都能按标签筛选:

| 科目 | 来源 | 题数 | 评分细则 |
|---|---|---:|---|
| 9709 | CIE Mechanics 练习册(力学 1–9 章) | 145 | 139 题有 |
| 9231 | CIE FM 练习册(卷 3,含 2020 年卷与样卷) | 62 | 56 题有(样卷 6 题没有) |
| 9702 | CIE Physics 练习册(Sang & Jones,章末题 108、章内 Exercise 529) | 637 | 书中无答案 |
| WPH | Hodder Edexcel A Level Physics 1 章末练习 | 220 | 书中无答案 |
| WPH | Edexcel IAL Student Book 1 Exam practice | 109 | 33 题有(取自旧规格原卷) |
| WPH | Kinematics 练习题(PMT 汇编、选择题) | 94 | 56 道选择题有答案，其余没有 |
| WPH | Forces 练习题 | 16 | 没有 |

另有 PMT 专题汇编的 15 道 WPH11 真题，只加了专题标签，计在真题里。

其他内容:

- 136 章教材正文(Markdown,含 Edexcel IAL 物理两册 29 章)与官方大纲的解析结果(含 WPH 考纲 171 条考点)。
- 原卷 PDF(`data/papers/`,试卷、评分细则与 WPH 考官报告，共 1571 份)。
- 按页可取的原始材料(`data/sources/`:教材扫描、笔记、练习题 PDF、练习册),用 `qb.py sources / source / pages` 查。

入学考(TMUA、TSA、BMAT)已于 2026-11 归档：数据在 `archive-admissions` 分支，脚本在 `attic/admissions/`。
数据现状与待办见 [docs/status.md](docs/status.md)。

## 仓库的组织方式

仓库分为两个分支:

| 分支 | 内容 | 历史 |
|---|---|---|
| `main` | 代码、页面源文件、文档、大纲与先修关系 | 正常累积 |
| `data` | `caie.db`、题图、原卷 PDF、原始材料、教材章节、可直接打开的刷题页 | 始终只有一个提交,每次更新覆盖上一版 |

`data` 分支检出在 `data/` 目录下(git worktree),`main` 不跟踪它。这样重新生成
数据库或题图时,仓库历史不会增长。详细说明见 [docs/data-sync.md](docs/data-sync.md)。

流水线在云端沙盒中运行,结果推送到 `data` 分支;本地只需取回。

## 本地使用

首次:

```bash
git clone --single-branch --branch main https://github.com/Maimai-l/AL-questionbank.git
cd AL-questionbank
python3 sync.py pull
```

之后每次需要最新数据时:

```bash
python3 sync.py pull
```

打开 `data/practice.html` 刷题，打开 `data/textbook.html` 看教材。两个页面均可离线使用。

`data/` 在本地是只读副本。`sync.py pull` 会覆盖其中的改动,有未提交改动时会先拒绝执行。
题库有更新时,`sync.py pull` 随后运行自动流程,把章节包写到 `exports/chapters/`。

## 数据管理页

依赖:`pip install -r manager/requirements.txt`(可选依赖见该文件)。

```bash
python3 manage.py                                     # 查询、题组、导出、批量生成,局域网可访问
python3 manage.py window                              # 同上,在独立窗口中打开(需要 pip install pywebview)
python3 manage.py auto                                # 题库更新后运行自动流程(题库没变时不运行)
```

macOS 上可以在访达中双击 `manage.command` 打开窗口。测试:`python3 -m unittest discover tests`(见 `manager/README.md`)。

## 命令行

```bash
python3 qb.py stats                                   # 各科题数与数据位置
python3 qb.py find --syllabus 9709 --topic 1.7 --marks 6-8
python3 qb.py show 9231_s23_31_q04 --full
python3 qb.py paper --syllabus 9618 --component 3 --exclude-year 2025
python3 qb.py find --tag 精选 --syllabus WPH          # 按标签查精选题
python3 qb.py chapters                                # 教材章节与主题码的对应情况
python3 qb.py sources --text "terminal velocity"      # 原始材料列表，或全文搜页
python3 qb.py pages edx_ial_phy1 32-33                # 按书内页码取文字与页图
```

任何 `qb.py` 命令加 `--json` 可输出机器可读格式。

## 目录

```text
qb.py                 查询、组卷、统计;qb.py serve 启动刷题服务(app/)
manage.py             数据管理页入口(manager/)
sync.py               取回与推送 data/
app/                  刷题服务:页面、作答记录、手写批改
manager/              数据管理页:查询、题组、导出、批量生成、白板
lib/                  paths.py(全部路径在此解析)、db.py(数据库连接)
pipeline/
  fetch/              下载试卷
  split/              CAIE 按题号切分题目与评分细则,逐题裁图
  ocr/                OCR 与结果合并、修补
  text/               正文清洗与质量标记
  tags/               大纲解析、主题标注、先修关系
  books/              教材与原始材料分页、分章、入库;练习册与练习题切题
  db/                 单科建库、合库、补卷
  explain/            分小问详解、术语与概念页
  export/             生成页面数据与各类分发 ZIP
assets/               页面源文件 practice.html、textbook.html 与离线 KaTeX
attic/                暂不使用的 MCP server、做题记录模块、已被取代的脚本与归档的入学考流程(admissions/)
docs/                 文档
.claude/agents/       流水线用的子 agent 定义(explainer、tagger、termwriter、transcriber)
syllabus.json         官方大纲解析结果
prereq.json           主题先修关系
data/                 data 分支的 worktree(不属于 main)
```

## 文档

- [docs/guide.md](docs/guide.md):使用手册:安装、同步、页面与命令、个人数据、稳定分支
- [docs/status.md](docs/status.md):数据现状与待办,接手时先读
- [docs/pipeline.md](docs/pipeline.md):流水线各阶段、执行顺序与脚本索引
- [docs/data-sync.md](docs/data-sync.md):`data` 分支的结构与同步方式
- [docs/network.md](docs/network.md):流水线需要访问的站点
- [docs/INTEGRATION.md](docs/INTEGRATION.md):数据库 schema 与对接契约
- [docs/reference.md](docs/reference.md):CAIE 三科的设计与数据质量记录
- [docs/wph-plan.md](docs/wph-plan.md):Edexcel IAL 物理(WPH)题库构建计划
- [docs/data-manager.md](docs/data-manager.md)、[docs/ui-text.md](docs/ui-text.md):数据管理页的需求说明与界面规范;
  发布记录在 [docs/releases/](docs/releases/)
- [docs/review-plan.md](docs/review-plan.md)、[docs/tagging-plan.md](docs/tagging-plan.md):已完成的审校与标签重做记录

Claude 使用的 skill(study 插件)已迁到私有仓库 Maimai-l/study-plugin,本仓库不再存放。

## 版权

试卷与评分细则版权归 UCLES / Cambridge International、Pearson Edexcel 与 UAT-UK,教材与练习册版权归原出版方。
仅供个人使用,不得公开分发。
