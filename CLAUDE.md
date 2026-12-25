# 给 Claude 的项目说明

## 数据位置

- 代码在 `main` 分支。数据库、题图、教材与页面在 `data/`,它是 `data` 分支的
  git worktree。会话开始时运行 `python3 sync.py pull --no-auto` 取回数据(云端不需要写 `exports/`)。
- 修改 `data/` 后:先运行 `python3 pipeline/export/build_site.py`,再运行
  `python3 sync.py push -m "<说明>"`。`data` 分支始终只有一个提交,push 会改写它。
- 不要把 `data/`、`raw/`、`exports/` 下的任何文件提交到 `main`。
- 所有路径经 `lib/paths.py` 解析,新脚本不得写死路径。

## claude.ai 上的 skill(study 插件)

skill 都在 claude.ai 的 study 插件里(调用名 `study:exam-paper-review` 等)。插件源文件在私有仓库 Maimai-l/study-plugin,
本仓库不再存放插件；修改时把该仓库加进会话(可推送),按其 README「怎么改」做：在最新 main 上改、升版本号、`python3 build.py`、
直接推 main,被拒就 rebase 后重推，不强推。
- `pipeline/fetch/strip_watermark.py` 与 study-plugin 的 `shared/strip_watermark.py` 一起改;`lib/source_pages.py` 与
  study-plugin 的 `shared/qbank.py` 中按页取材料的部分一起改。
- 改了 `caie.db` 的结构或 data 分支的路径，同一次改动里到 study-plugin 改 `shared/qbank.py` / `shared/get_paper.py` 并推送。

## 文档

- `docs/guide.md`:给用户的使用手册(安装、同步、命令、稳定分支)
- `docs/status.md`:数据现状、待办与已知不足,接手时先读。数据有变化时直接改写相应的行,不追加记录
- `docs/pipeline.md`:运行要求、标准步骤、执行顺序、脚本索引
- `docs/sources/`:各来源的做法(CAIE 真题、WPH 真题、教材与原始材料、练习题)
- `docs/review.md`:子 agent 审校、标注与详解的步骤、规则和用量
- `docs/INTEGRATION.md`:数据库结构、用户数据与题组 JSON
- `docs/data-sync.md`:data 分支
- `docs/network.md`:需要访问的站点。新增外部来源时必须更新此表和 `docs/allowed-domains.txt`(白名单,一行一个域名)
- 文档只写现行做法与现状。计划完成或做法被取代后，原文移到 `attic/docs/` 并在 `attic/README.md` 登记

## 测试

- 修改 `manager/` 或 `manage.py` 后运行 `python3 -m unittest discover tests`,全部通过后再提交。
  新增页面或流程时在 `tests/test_manager.py`(接口)与 `tests/test_pages.py`(浏览器)中补上对应的流程;
  `manage.py` 的窗口代码对应 `tests/test_window.py`。发布记录在 `docs/releases/`。

## 协作约定

- 用户在多伦多(`America/Toronto`)。用量按 5 小时窗口轮换，重置时间会变动，以会话最新的 `rate_limit_event`
  (`list_events`,字段 `unifiedWindows`)为准。大批量的子 agent 任务按窗口分配任务量，每个窗口开始时用定时任务启动一轮。
- 汇报一律用中文。
- 仓库内的技术决定(参数、实验结论、脚本取舍、数据修正方式)由 Claude 自己做出并执行，不询问用户；汇报时说明决定与依据。
- 汇报不用比喻、不口语化，表达清楚、语句通顺;对用户回复也遵守这一条。
- 分支与合并:在会话分配的工作分支上开发;改完提交、推送，自己开 PR 并合并(merge 方式),再把 main 快进合并回工作分支并推送。
  数据改动另用 `sync.py push`。PR 正文用中文，列出改动、核对与已知不足。
- 改数据库前先备份到会话 scratchpad,写入后把其余题目与备份逐行比对，确认没有被改动;CAIE 四科的结果不能因为新科目或新来源而变。
- 测试:`python3 -m unittest discover tests` 的结果要单独看，不要接在 `&&` 链里经 `tail` 吞掉失败;测试失败先查是代码问题还是
  测试里过时的假定，前者修代码，后者改测试的假定，不删测试。
- 子 agent:
  - 批量审校、校对、分类用 Haiku(便宜，质量够);改流水线、入库新来源这类工程任务用 Opus(general-purpose)。
  - 审校类批次每批 20 题/页(批次大小实验见 `docs/review.md`)。
  - 提示里写明：只写自己的结果文件，不改数据库与其他文件，不运行 `sync.py` 或 git,不启动子 agent。子 agent 会照本文件的
    「会话开始时 sync.py pull」去做，必须明确禁止。
  - 结果先 verify,再抽查约 5%;子 agent 报告的「原卷印错」逐条对照原页核实，多数其实是 OCR 读坏;看不清时宁可不改。
  - 开始大批量任务前先估算用量(按输入 token 当量：输入 1、写缓存 1.25、读缓存 0.1、输出 5),先跑一批试验再按实测校准。
    用户在意额度：没有明确要求时不要自行启动大批量任务。
- 用户提供的新材料(PDF、压缩包)先放 `data/sources/<考试>/<主题>/` 并写 README.md;入库时打标签(tags 列),
  练习材料用「精选」加来源标签。OCR 题图用 `ocr.py --figures` 保留插图，不再写 `[DIAGRAM]`。
- 用户已说明由他决定时机的事项(见 `docs/status.md`「待办」中标「等用户」的行),不要自行启动。
