---
name: skills-map
description: "扫描本机所有 Agent Skills（全局 ~/.workbuddy/skills、各项目 .workbuddy/skills、WorkBuddy 内置插件），生成一份可筛选、可搜索、可置顶、能看详情/SKILL.md/源码的技能地图 HTML（单文件、离线可开）。当用户说「技能地图」「整理技能」「把所有技能列成网页」「生成技能总览」「看看我装了哪些技能」时使用。"
---

# 技能地图（skills-map）

把本机能加载的全部技能汇总成一个单文件 HTML 页面：**筛选（范围/来源/功能/触发）+ 搜索 + 置顶 + 详情抽屉（详情 / SKILL.md 渲染 / 源码查看）**。

## 怎么跑

```bash
# 在任意目录执行，默认输出到当前目录的 技能地图.html
python3 ~/.workbuddy/skills/skills-map/scripts/build_map.py

# 常用参数
python3 .../build_map.py --out /path/to/技能地图.html   # 指定输出路径
python3 .../build_map.py --scan ~/work                  # 追加项目扫描根目录（可多次）
python3 .../build_map.py --no-builtin                   # 不包含 WorkBuddy 内置技能
python3 .../build_map.py --open                         # 生成后自动打开浏览器
```

只依赖 Python 3 标准库，**不需要 pip 安装任何东西**，Windows / macOS / Linux 都能跑。

### 跨浏览器保留置顶（可选）

浏览器 `localStorage` 按端口隔离，换端口或换浏览器会丢置顶。启动本地服务即可用一份 `pins.json` 统一保存：

```bash
python3 .../skills-map/scripts/map_server.py            # 默认 http://127.0.0.1:8765/技能地图.html
```

打开该地址后，置顶会写入 `skills-map/pins.json` 并自动作为下次生成时的默认置顶，换浏览器也不丢；离线打开 HTML 时退回浏览器本地存储，并可点页面底部「导出/导入置顶 pins.json」。

## 它会自动发现三类技能

| 类型 | 位置 | 说明 |
|---|---|---|
| 全局 | `~/.workbuddy/skills/<name>/SKILL.md` | 所有窗口可见 |
| 项目级 | `<扫描根目录>/**/.workbuddy/skills/<name>/SKILL.md` | 默认扫当前目录、`~/Documents`、`~/Desktop`，深度 ≤ 5；每个 `.workbuddy/skills` 的父目录名作为项目名 |
| 内置 | `~/.workbuddy/plugins/cache/**/SKILL.md` | 按 frontmatter 的 `name` 反查，同名取版本号最大的目录 |

环境变量 `WORKBUDDY_SKILLS_DIR` 可覆盖全局技能目录。

## 页面里有什么

- **范围**：全部 / 全局 / 项目；选「项目」时展开项目子分类（各项目名 + 数量）
- **来源**：Matt Pocock / 土豆姐 pstack / 我自建 / WorkBuddy 自带
- **功能**：14 类（需求与规划、设计与架构、编码与实现、测试与验证、调试与审查、复盘与改进、工程原则、写作与表达、协作与交接、工程配置、内容与视频、文档与办公、数据与采集、工具与平台；未知技能归「其他」）
- **触发**：自动 / 手动（按 frontmatter 是否带 `disable-model-invocation: true`）
- **搜索**：名字、功能、触发词、描述全文
- **置顶**：卡片右上角图钉（悬停显示），存 localStorage，置顶项排最前
- **详情抽屉**：详情字段 / SKILL.md（渲染后的 Markdown）/ 文件（列该技能目录下文件，点开看源码；二进制灰显，超大截断）
- **深链**：`?open=来源::技能名&tab=md|files`、`?scope=项目&proj=项目名`

## 元数据从哪来

`references/known.json` 内置了 169 个技能的「中文功能 / 触发时机 / 功能分类 / 中文描述」，覆盖 Matt Pocock 40 个、土豆姐 pstack 63 个、自建 27 个、WorkBuddy 内置 38 个（外加本技能自己）。
- 名字能对上的技能：用 known.json 里的中文文案和分类。
- 对不上的新技能：从它自己的 `SKILL.md` 描述里取第一句当功能，按关键词猜分类，描述原样展示（英文就显示英文）。
- 想让新技能也有漂亮的中文说明：往 `references/known.json` 的 `skills` 数组里加一条即可：

```json
{"name": "my-skill", "repo": "mine", "cat": "工具与平台", "fn": "一句话功能", "trig": "什么时候触发"}
```

`repo` 取值：`matt` / `pstack` / `mine` / `builtin`。

## 输出限制（防止页面过大）

- 文本文件单文件最多嵌入 30000 字符，超出截断并标「已截断」
- 单个技能最多嵌入 120000 字符，超出部分只列文件名不嵌内容
- 二进制文件只列名不嵌入
- 跳过 `vendor / corpus / node_modules / assets / dist / build / .git / __pycache__` 目录
- 每个技能最多列 80 个文件

## 常见问题

- **页面很大**：本机 168 个技能约 5.8 MB，浏览器打开正常；如果只想看列表，可把 `scripts/build_map.py` 里 `SKILL_CAP` / `FILE_CAP` 调小。
- **某个项目没扫到**：用 `--scan <项目根目录>` 追加；或确认项目里确实有 `.workbuddy/skills/` 目录。
- **改了技能后**：重跑一次脚本即可，页面会重新生成。
- **别的电脑上**：把整个 `skills-map/` 目录拷到对方的 `~/.workbuddy/skills/` 下即可；或直接跑 `scripts/build_map.py`，不依赖本机任何路径。
