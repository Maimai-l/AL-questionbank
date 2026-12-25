# AL Question Bank

离线的 A Level 题库，共 9871 题（2026-12-24 统计）：真题 8537 题，练习题 1334 题。

| 科目 | 真题 | 试卷 | 年份 | 练习题 |
|---|---:|---:|---|---:|
| 9709 Mathematics | 2070 | 252 | 2021–2026 | 145 |
| 9231 Further Mathematics | 1037 | 148 | 2020–2026 | 6 |
| 9618 Computer Science | 970 | 130 | 2021–2026 | — |
| 9702 Physics（卷 1、2、4、5） | 2482 | 168 | 2021–2026 | 637 |
| WPH Edexcel IAL Physics（单元 1–6） | 1978 | 140 | 2019–2026 | 546 |

每题有整题题图、可检索的题干、按小问切开的数据和主题标签；真题附评分细则，9618、9702 与 WPH 的结构题另有分小问详解。
练习题来自教材与练习册，带「精选」与来源标签，多数没有评分细则。各科的审校程度、缺口与待办见 [docs/status.md](docs/status.md)。

另有 136 章教材正文、官方考纲的解析结果、原卷 PDF，以及可按页取用的笔记与教材扫描。

## 本地使用

首次：

```bash
git clone --single-branch --branch main https://github.com/Maimai-l/AL-questionbank.git
cd AL-questionbank
python3 sync.py pull
```

之后更新代码与数据：

```bash
python3 sync.py update
```

| 用途 | 打开方式 |
|---|---|
| 刷题页、教材页（离线） | 用浏览器打开 `data/practice.html`、`data/textbook.html` |
| 练习工作台：白板作答、判分、复盘 | `python3 qb.py serve` |
| 数据管理页：查询、题组、练习卷、导出、批量生成 | `python3 manage.py` |
| 命令行查询与组卷 | `python3 qb.py find --syllabus 9709 --topic 1.7 --marks 6-8` |

安装依赖、全部命令、个人数据的位置与常见问题见 [docs/guide.md](docs/guide.md)。

## 仓库的组织方式

| 分支 | 内容 | 历史 |
|---|---|---|
| `main` | 代码、页面源文件、文档、考纲与先修关系 | 正常累积 |
| `data` | `caie.db`、题图、原卷 PDF、原始材料、教材章节、可直接打开的页面 | 只有一个提交，每次更新覆盖上一版 |

`data` 分支检出在 `data/` 目录（git worktree），`main` 不跟踪它。流水线在云端运行，结果推送到 `data` 分支，本地只需取回。
入学考（TMUA、TSA、BMAT）已归档到 `archive-admissions` 分支。

```text
qb.py                 查询、组卷、统计；qb.py serve 启动练习工作台
manage.py             数据管理页入口
sync.py               取回与推送 data/
app/                  练习工作台
manager/              数据管理页
lib/                  路径解析、数据库连接、题图与评分细则格式
pipeline/             流水线：fetch split ocr text tags books db explain export
assets/               刷题页、教材页的源文件与离线 KaTeX
tests/                测试
docs/                 文档
attic/                归档的代码与文档
.claude/agents/       流水线用的子 agent 定义
syllabus.json         官方考纲解析结果
prereq.json           主题先修关系
data/                 data 分支的 worktree（不属于 main）
```

## 文档

| 读者 | 文档 | 内容 |
|---|---|---|
| 使用者 | [docs/guide.md](docs/guide.md) | 安装、同步、页面与命令、个人数据、稳定分支、排查 |
| 维护者 | [docs/status.md](docs/status.md) | 数据现状、待办、已知不足；接手时先读 |
| | [docs/pipeline.md](docs/pipeline.md) | 流水线：运行要求、标准步骤、执行顺序、脚本索引 |
| | [docs/sources/](docs/sources/) | 各来源的做法：[CAIE 真题](docs/sources/caie-papers.md)、[WPH 真题](docs/sources/wph-papers.md)、[教材与原始材料](docs/sources/textbooks.md)、[练习题](docs/sources/practice-sets.md) |
| | [docs/review.md](docs/review.md) | 审校、标注与详解的步骤、规则和用量 |
| | [docs/data-sync.md](docs/data-sync.md) | `data` 分支的内容与同步方式 |
| | [docs/network.md](docs/network.md) | 需要访问的站点与环境变量 |
| 开发者 | [docs/INTEGRATION.md](docs/INTEGRATION.md) | 数据库结构、用户数据、接口与题组 JSON |
| | [docs/data-manager.md](docs/data-manager.md)、[docs/ui-text.md](docs/ui-text.md) | 数据管理页的功能说明与界面规范 |
| | [app/README.md](app/README.md)、[manager/README.md](manager/README.md) | 两个服务的代码结构 |
| | [docs/releases/](docs/releases/) | 发布记录 |

已完成的计划与旧记录在 [attic/docs/](attic/README.md)。

## 测试

```bash
python3 -m unittest discover tests
```

需要 `data/` 与 `manager/requirements.txt` 中的依赖，说明见 [manager/README.md](manager/README.md)。

## 版权

试卷与评分细则版权归 UCLES / Cambridge International、Pearson Edexcel 与 UAT-UK，教材与练习册版权归原出版方。
仅供个人使用，不得公开分发。
