# claude.ai 上的 study 插件

`study/` 是插件本身(与 claude.ai 上的 study 插件同一布局):`.claude-plugin/plugin.json`、`README.md` 与 `skills/` 下的
6 个 skill(index、learning-planner、after-class、chapter-tutor、exam-paper-review、exam-bank-pipeline)。`shared/` 是
exam-bank-pipeline 与 exam-paper-review 共用的脚本，打包时放进这两个 skill 的 `scripts/`。

`shared/` 里的脚本不依赖仓库,在 claude.ai 的沙盒里单独运行:

| 脚本 | 用途 |
|---|---|
| `get_paper.py` | 下载 qp、ms、等级线:先取本仓库 data 分支的 `papers/`,再依次试 fraft、papacambridge、dynamicpapers;`--source` 指定站点,交出的文件都去水印 |
| `strip_watermark.py` | `pipeline/fetch/strip_watermark.py` 的独立副本 |
| `qbank.py` | 只下载 `caie.db`,按卷、按题、按主题取题干与评分细则;`chapter` 按主题列出教材章节，取单章正文(`--save` 连同插图写到目录) |

改完后在 `study/.claude-plugin/plugin.json` 里升版本号，再打包，交给用户在 claude.ai 上传(替换 study 插件):

```bash
python3 skills/build.py        # 生成 exports/study-plugin.zip
```

`strip_watermark.py` 与仓库里的那份要一起改。
