# attic：归档的代码与文档

这里的内容不再使用，也不随项目更新，只供查证。

## 代码

| 文件 | 内容 |
|---|---|
| `mcp_server.py` | stdio MCP server，10 个工具，依赖 `progress.py`。需要时在 MCP 客户端注册绝对路径 `<项目根>/attic/mcp_server.py` |
| `progress.py` | 做题记录、掌握度与弱点诊断，读写 `caie.db` 的 `attempts` 表。现在的作答记录由 `app/store.py` 存到 `qb-work/attempts.db` |
| `import_admissions_ocr.py`、`render_tmua_imgs.py` | 入学考早期脚本，已被 `admissions/` 中的流程取代 |

## admissions/

入学考（TMUA、TSA、BMAT）的全部专用代码与说明，2026-11-14 归档。数据（1888 题的数据库行、题图、原卷、刷题页）在
`archive-admissions` 分支，恢复方法见该分支的 README.md。`lib/paths.py` 的 `ADM` 指向 `admissions/admissions_rebuild/`。

## docs/

| 文件 | 内容 | 现行文档 |
|---|---|---|
| `status-2026-12.md` | 2026 年 9 月至 12 月各批入库与审校的记录 | [docs/status.md](../docs/status.md) |
| `pipeline-2026-12.md` | 同一时期流水线各步骤的完整记录：做法的由来、实测数字、逐题处理 | [docs/pipeline.md](../docs/pipeline.md)、[docs/sources/](../docs/sources/) |
| `caie-design-2026-09.md` | 9709、9231、9618 建库时的设计与数据质量记录 | [docs/sources/caie-papers.md](../docs/sources/caie-papers.md) |
| `wph-plan-2026-12.md` | WPH 题库的构建计划与各阶段进度 | [docs/sources/wph-papers.md](../docs/sources/wph-papers.md) |
| `review-plan-2026-10.md` | 剑桥三科全量审校计划，2026-10-02 完成 | [docs/review.md](../docs/review.md) |
| `review-plan-2026-12.md` | 用 Claude API 审校数学四卷与全部物理的计划与各批费用，2026-12-24 完成 | [docs/review.md](../docs/review.md) |
| `tagging-plan-2026-09.md` | 主题标签重做的方案与实测 | [docs/review.md](../docs/review.md) |
| `integration-proposal-2026-08.md` | 用户状态表与 REST 接口的建议，未采用 | [docs/INTEGRATION.md](../docs/INTEGRATION.md) |
