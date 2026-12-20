# Changelog

## v1.3.0 — 2026-10-31

报告页改版为 AI好记式「左模块 / 右详解 / 浮动视频」布局（模板 r6）。digest 结构、校验规则不变，旧 digest 可直接重渲染。

- 布局：顶栏（标题 / 日期 / 关键词标签 / 视频开关 / 原链接 / 导出 Markdown）+ 左右两栏，分隔条可拖动调宽，左栏可收起
- 左栏「总结拓展」：9 张模块卡片（思维导图、精华速览、内容结构、主要观点、金句、观点冲突、讨论热点、评论区、资源术语），拖动调整顺序并记住，第一位默认打开；没有数据的模块自动隐藏
- 思维导图：由 framework 自动生成的横向彩色分支图，可折叠 / 全部收起、拖动平移、⌘/Ctrl+滚轮缩放、适应画布、全屏、导出 SVG / PNG；「文字大纲」视图 + 复制 Markdown 大纲；点节点右侧定位段落并 seek
- 右栏「详解」：译稿按章节归组（吸顶章节标题 + 本章概要），中文精读 / 中英对照 / 英文原文三档；段落角标（金句 / 观点 / 热点 / 冲突 / 资源）点了在左栏打开对应条目；阅读进度 + 上一章 / 下一章
- 视频浮窗：拖动标题栏移动、右下角缩放（16:9）、小 / 中 / 大三档、复位、收起画面只留声音、关闭后从顶栏重开；位置大小记在 localStorage；窄屏自动改为视频吸顶
- 朗读：新增「朗读范围」（右侧详解 / 左侧当前模块）；双击左右任意段落起读；提示条可关闭
- 修复：Bilibili 分支给 `const DUR` 赋值会抛错，改为 `let`
- `render_report.py` 注入 `meta.md_name`，顶栏「导出」直接下载同目录的 Markdown

## v1.2.4 — 2026-10-03

文档与安装健壮性调整（无功能 / 数据变动）：安装不再绑定某一个具体 agent，
README 重构为「短入口 + 深读文档」。

安装与可移植性：

- `install.sh`：默认目标目录不再硬编码。改为按「`$1` → `$SKILLS_DIR` → 自动探测
  `$HOME/.*/skills`（探测到多个时打印全部候选、取排序后的第一个）→ `~/.agent-skills`」
  的顺序解析，并在安装前打印实际落点。原有的「显式传路径」「`--link`」
  「重复安装自动备份」行为保持不变
- `local_fetch.sh`：Python 解释器不再写死某个托管 venv 的绝对路径，改为
  「`$PY` → 自动探测常见托管 venv → `python3`」，本机托管环境仍会被优先命中
- README（中 / 英）、`SKILL.md`、`docs/index.html`：安装示例去掉平台专属路径，
  统一写成「你的 agent 的 skills 目录」，任何加载 `SKILL.md` 的 agent 都能对号入座；
  `SKILL.md` 的环境说明改为通用写法（低版本 Python 的升级举例改用
  `uv python install` / `brew install python@3.12`）

README 重构：

- 正文 379 → 231 行、27 KB → 15 KB（英文 252 → 205 行）。合并重复的「和通用助手有什么
  不同」，FAQ 由 11 段长答压成 8 条一行式，目录树与次要安装方式折叠进 `<details>`，
  「快速开始」提到首屏（安装从第 115 行提前到第 20 行）；删掉的长目录按评审清单
  补回两行紧凑版
- 「报告页的交互」（12 行密集散文）下沉到 `docs/report-page.md` / `.en.md`，
  README 只留 4 个卖点 + 链接
- 「抓取链路：被 YouTube 拦了怎么办」（约 100 行）下沉到 `docs/captions.md` / `.en.md`，
  README 只留 6 层降级表 + 退出码 + 云 IP 的两行命令

文档校验：

- 新增 `tests/test_docs_links.py`：离线校验 Markdown 的相对链接与页内锚点
  （按 GitHub slugger 规则算锚点，含同文件锚点），测试 81 → 83 项，覆盖链接 97 条
- 该测试当场抓出两处既有死链：`PRIVACY.md` → `README.md#合规说明`、
  `docs/case-study.md` → `README.md#安装`，均指向已不存在的标题，
  已改为 `#合规与隐私` / `#快速开始`

## v1.2.3 — 2026-10-02

安全修复与工程质量（无功能 / 数据变动）。

安全：

- 本地 TTS 代理（`serve_report.py`）：`/tts` 与 `/tts/status` 增加同源校验——Origin 优先于 Referer，
  只放行 `127.0.0.1` / `localhost` / `::1`；无 Origin / Referer 的请求（curl、顶层导航）仍放行。
  同时删除两处 `Access-Control-Allow-Origin: *`。此前用户开着任意网页，就可能被跨域 POST 到
  `http://127.0.0.1:<port>/tts` 白烧付费额度（localhost CSRF）
- 外部转写抓取（`page_fallback.py`）：在原有字面量主机名校验之外，补上 DNS 解析校验
  （`_ip_public` / `_resolve_safe` / `_url_fetchable`）与重定向目标二次校验（`_SafeRedirectHandler`），
  堵住「域名解析到内网」与「urllib 默认透明跟随重定向」两条绕过路径

修复：

- 本地预览服务：`allow_reuse_address` 原先在实例构造后才赋值，等于没生效。重启服务时端口处于
  TIME_WAIT 会导致绑定失败并静默跳到相邻端口，用户按原链接打开即连接被拒
- 本地 TTS 代理：未配置密钥时的 501 响应 `Content-Length` 手写为 43，实际 body 只有 37 字节，
  浏览器会一直等待不存在的字节。所有 JSON 响应现在统一由一处写入
- `release.yml`：`gh release create` 遇已有 Release 会失败，改为先探测再决定 create / edit，
  重建 tag 不再让工作流变红；另加 `workflow_dispatch` 入口，可手动指定历史 tag 重新生成正文
  （手动触发不加 `--latest`）。"抽不到段落"与"抽到空段落"从静默降级改为直接失败——
  正文为空正是上次没被发现的原因

工程：

- 引入 `ruff`（规则集 E,F,W,I,B,UP）与覆盖率门禁，CI 拆出独立 `lint` job
  （ruff 版本钉住，避免上游发版把徽章打红）；覆盖率计量排除三个纯网络脚本
  （`fetch_youtube.py` / `fetch_transcript_browser.py` / `analyze_signals.py`，
  需要联网与凭据、CI 跑不到）并说明原因，离线可测面实测 48%，门槛 45
  （CI 里装的是 `coverage[toml]`——Python 3.10 没有标准库 `tomllib`，裸 `coverage`
  读不了 `pyproject.toml`，会直接报 "Can't read 'pyproject.toml' without TOML support"）
- 测试 19 → 81 项：新增 `tests/test_transcript_utils.py`（字幕解析全格式）、
  `tests/test_render_report.py`（校验与渲染）、`tests/test_security.py` 扩充（起真实
  `127.0.0.1` 服务端跑端到端断言）
- `render_report.py` / `transcript_utils.py` 的格式整理已用「同一输入跑 HEAD 版与本版」比对，
  `report.md` 与 `report.html` SHA256 完全一致

文档：

- README 补演示动图（`docs/images/demo.gif`，18 帧滚动预览）并补全目录结构，中英文同步
- 新增 `CODE_OF_CONDUCT.md`、`ROADMAP.md`、`.github/CODEOWNERS`、issue 模板配置；
  `CONTRIBUTING.md` 增加 lint / 覆盖率跑法与 `good first issue` 入门任务
- `SKILL.md` 的 `description` 改为触发导向（原来 891 字符塞满了实现细节）
- CHANGELOG 修正 v1.0.0 / v1.1.0 顺序为严格倒序

## v1.2.2 — 2026-10-02

文档完善（无代码 / 功能变动），把 v1.2.1 的新能力写进 README。

- README（中 / 英）新增「报告页的交互」/「The report page」小节：无干扰常驻护盾、全文朗读三音源（微软 Edge 晓晓 Neural / 豆包 / 浏览器原生）+ 双击正文起读 + 时间戳「分 / 秒」读法、页内播放自动化、离线单文件分享
- 抓取链路表新增「自动浏览器导出『显示文字记录』」层（共 6 层），并补充「出口 IP 是云 IP（agent / 沙箱）时：本机一键抓取」小节（`local_fetch.sh`）
- 目录结构补全 `fetch_transcript_browser.py` / `serve_report.py` / `tts_config.example.json` / `local_fetch.sh`
- 使用段说明渲染会自动拉起本地预览服务、直接双击 `report.html` 的降级行为

## v1.2.1 — 2026-10-02

服务端 TTS 音源、自动浏览器导出字幕、本机一键抓取（无功能/数据回归，skill 子目录整体更新）。

- 云端 TTS 音源与本地代理：新增 `scripts/serve_report.py`，支持微软 Edge 晓晓 Neural（免费最自然）与豆包（火山引擎）服务端合成；密钥仅经本地 `/tts` 代理、不进报告 HTML / 仓库；朗读音源按可用度自动优选「Edge 晓晓 → 豆包 → 浏览器原生」
- 自动浏览器导出字幕：新增 `scripts/fetch_transcript_browser.py`，Playwright 驱动本机已登录 Chrome 点开「显示文字记录」抽取自带时间戳文字稿，补全多层字幕兜底链路（yt-dlp → 页面降级 → 外部转写 → 浏览器导出 → 粘贴）
- 本机一键抓取：新增 `local_fetch.sh`，在本地正常 IP + 已登录 Chrome 一次性抓取全部数据，专用于绕过云沙箱出口 IP 被 YouTube 风控（仅「抓取」需联网，翻译/解构/渲染在 agent 内）
- 配置样例：新增 `scripts/tts_config.example.json`（豆包 appid/token 占位，切勿提交真实密钥）
- 安全：根 `.gitignore` 增加 `tts_config.json`，避免真实 TTS 密钥误提交

## v1.2.0 — 2026-10-01

报告页新增浏览器原生语音朗读（零依赖、离线可用）。

- 全文译稿逐段朗读：工具栏新增 `朗读 / 停止` 按钮、语言下拉（中文 / English / 中英双语）、语速下拉（0.85×–1.5×）
- 朗读时当前段高亮（左侧红条）并自动滚动到视野；中文走 `zh-CN` 语音、英文走 `en-US` 语音，双语模式先读中文再读英文原文
- 健壮性：`epoch` 令牌防止切语言 / 停止时的竞态重读；每 5s 一次 `resume()` 心跳规避 Chrome 长句截断；浏览器不支持 Web Speech API 时自动移除按钮并提示
- 测试：新增 `tests/test_tts.py`（7 项静态断言，校验控件 / API / 语言语速选项 / 高亮样式）

## v1.1.4 — 2026-10-01

隐私透明化与上手优化（无功能 / 数据变动）。

- 隐私：新增 `PRIVACY.md`，明确数据流向（视频 URL 发往 YouTube/InnerTube、描述里的 Substack 链接经 SSRF 校验、翻译走 agent 自身模型、cookies 仅本地读取、无服务器 / 遥测）
- 上手：README 增加「让 agent 帮你装」复制即用提示（无需命令行），中英文同步
- 演示：README 效果区增加在线交互版说明，并预留演示 GIF 占位（`docs/images/demo.gif` 录制后取消注释即生效）

## v1.1.3 — 2026-10-01

进阶成熟度（无功能 / 数据变动）。

- Release 自动化：新增 `.github/workflows/release.yml`，推送 `v*` 标签即由 CI 从 CHANGELOG.md 抽取对应段落自动发 GitHub Release 并标记为 Latest（不再需要手动 UI；git push 无法建 Release 的痛点已解决）
- 测试：新增 `tests/test_example_report.py`，冒烟校验 `docs/example-report.html` 与 `examples/netflix-elizabeth-stone/` 的 report.html/report.md/digest.json 为有效渲染产物
- 依赖与安全：新增 `.github/dependabot.yml`（pip + github-actions 月度更新，保持 yt-dlp / youtube-transcript-api 与 Action 不过期）
- 协作模板：新增 PR 模板与 Issue 模板（bug / feature YAML 表单）

## v1.1.2 — 2026-10-01

成熟度与测试（无功能 / 数据变动）。

- 测试：新增 `tests/test_security.py`（标准库，无需联网），覆盖 Substack 抓取的 SSRF 防护与报告标题转义
- CI：新增 `.github/workflows/ci.yml`，push/PR 到 main 时用 Python 3.10–3.12 跑 `py_compile` + 测试
- 安全修复：SSRF 防护 `_host_safe` 修正对 IPv6 字面量（`::1` / `fe80::1`）和 `host:port` 形式的误放行
- 贡献：`CONTRIBUTING.md`；README 增加 CI 状态徽章；报告标题转义抽出 `_escape_title` 便于测试
- 文档：README 现有 7 张截图（`docs/images/*.jpg`）已覆盖效果预览

## v1.1.1 — 2026-10-01

隐私、安全与发布完善（无功能 / 数据变动）。

- 隐私：全部提交作者署名改为 `chanyanming-a11y`（去除真实姓名）；`marketplace.json` owner 元数据同步
- 发布：新增 GitHub Pages 在线示例（`docs/index.html` + `docs/example-report.html`）、Claude Code 插件市场清单（`.claude-plugin/marketplace.json`）、SKILL.md description 补充 negative triggers
- 安全：限制 Substack 外部转写抓取仅允许公网域名（阻断内网 / 元数据 SSRF）；报告 HTML 标题改用 `html.escape` 转义
- 依赖与文档：锁定核心依赖版本、新增 `SECURITY.md`、README 补充版权与公开分享提示

## v1.1.0 — 2026-09-30

报告页改版，去掉模板感。功能、数据和布局不变。

- 视觉：主栏从一叠圆角卡片改成连续的文档，章节之间用细线分隔；只保留一种强调色（时间码），去掉渐变、环形进度、彩色胶囊标签和大引号装饰；标题和金句改用衬线字体
- 文案：去掉页面里的 emoji 和星级评分；板块说明从固定套话改成根据数据生成（例如「共 6 组，其中 2 组是嘉宾自己说法之间的张力」）；同一位嘉宾的名字只写一次；字幕来源显示为可读的名称
- 示例报告的正文按新的文风重写，并修正一处数字错误：快问快答的回看峰值比第二高的片段高出约 70%，不是「一倍多」
- `references/analysis-framework.md` 新增 5.4「文风」一节，约束以后生成的报告
- 修复：讨论热点的说明文字读错了 `signals.json` 的字段名，导致不显示评论时间戳数量
- 页面里嵌入的数据只保留画图需要的字段（时间和提及次数），不再带评论原文

## v1.0.0 — 2026-09-30

首个公开版本。

- 六步流水线：抓取 → 翻译 → 解构 → 热度补充 → 压缩 → 渲染，最后做校验
- 报告包含 10 个部分，内嵌播放器，所有时间点都能点击跳转，并附 Markdown 版
- 抓取遇到 YouTube 拦截时自动降级：先从公开网页拿数据、用 InnerTube 拉评论，再找 Substack 外部转写；退出码 `4` 表示只缺字幕
- 信号分析：检测回看高峰（过滤开场高峰、收紧扩展范围），评论时间戳按间隔聚类，同一条评论只计一次，观众自制的时间戳目录降权
- 校验：检查每个总结项的时间戳；金句逐字比对原文，同一句话出现多次时取离标注最近的一处
- 新增 `render_report.py --no-transcript`，公开分享报告时可以去掉全文译稿
- 支持的字幕格式：json3、vtt、srt、带时间戳的 txt、带说话人分离的 JSON
- 示例：Netflix CPTO Elizabeth Stone @ Lenny's Podcast（113 个时间点，校验 0 error）
