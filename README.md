# skills-map

一个 **Agent Skill**：扫描本机所有 Agent Skills（全局 / 项目级 / WorkBuddy 内置），生成一份**单文件、可离线打开**的技能地图 HTML。

![theme](https://img.shields.io/badge/theme-blue-2F6FE4) ![python](https://img.shields.io/badge/python-3.8%2B-3B7BE0) ![license](https://img.shields.io/badge/license-MIT-green)

## 它长什么样

- **筛选**：范围（全部 / 全局 / 项目 → 项目子分类）、来源、功能分类（14 类）、触发方式（自动 / 手动）
- **搜索**：按技能名、功能、触发词、描述全文
- **置顶**：卡片右上角图钉（悬停显示），置顶项排最前，状态存 localStorage
- **详情抽屉**：点任意卡片打开 → 详情字段 / 渲染后的 `SKILL.md` / 该技能目录下全部文件（点开看源码，二进制灰显、超大截断）
- **深链**：`技能地图.html?open=来源::技能名&tab=md|files`、`?scope=项目&proj=项目名`
- 单文件输出，不依赖网络、不依赖任何第三方 Python 包

## 安装

把整个 `skills-map/` 目录放进 `~/.workbuddy/skills/` 即可（WorkBuddy 用户级技能目录）：

```bash
git clone https://github.com/lujiaping/skills-map.git ~/.workbuddy/skills/skills-map
```

或直接下载 zip 解压到 `~/.workbuddy/skills/`。

## 使用

```bash
# 在任意目录执行，默认输出到当前目录的 技能地图.html
python3 ~/.workbuddy/skills/skills-map/scripts/build_map.py

# 可选参数
--out /path/to/技能地图.html   # 指定输出路径
--scan ~/work                  # 追加项目扫描根目录（可多次指定）
--no-builtin                   # 不包含 WorkBuddy 内置技能
--open                         # 生成后自动打开浏览器
```

也可以直接在对话里说「生成技能地图 / 整理技能 / 把所有技能列成网页」，技能会被自动触发。

环境变量 `WORKBUDDY_SKILLS_DIR` 可覆盖全局技能目录（默认 `~/.workbuddy/skills`）。

## 自动发现三类技能

| 类型 | 位置 | 说明 |
|---|---|---|
| 全局 | `~/.workbuddy/skills/<name>/SKILL.md` | 所有窗口可见 |
| 项目级 | `<扫描根目录>/**/.workbuddy/skills/<name>/SKILL.md` | 默认扫当前目录、`~/Documents`、`~/Desktop`，深度 ≤ 5；`.workbuddy` 的父目录名作为项目名 |
| 内置 | `~/.workbuddy/plugins/cache/**/SKILL.md` | 按 frontmatter 的 `name` 反查，同名取版本号最大的目录 |

## 元数据从哪来

`references/known.json` 内置了 169 条技能元数据（中文功能 / 触发时机 / 功能分类 / 中文描述），覆盖：

- Matt Pocock 的 `mattpocock/skills` 40 个
- 土豆姐 Poteto 的 `pstack` 63 个
- 常见自建技能 28 个
- WorkBuddy 内置 38 个

名字对不上的新技能会走兜底：功能取它自己描述的第一句，分类按关键词猜，描述原样展示。想给新技能补中文说明，往 `references/known.json` 的 `skills` 数组加一条即可：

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

## 目录结构

```
skills-map/
├── SKILL.md                 技能说明（给 Agent 读）
├── README.md                本文件
├── LICENSE                  MIT
├── scripts/build_map.py     生成器（只依赖 Python 3 标准库）
└── references/known.json    169 条技能元数据
```

## 致谢与许可

- 本项目代码以 [MIT](LICENSE) 许可发布。
- `references/known.json` 中关于 `mattpocock/skills`（[mattpocock/skills](https://github.com/mattpocock/skills)，MIT）与 `pstack`（[backnotprop/pstack](https://github.com/backnotprop/pstack)，MIT，镜像自 cursor/plugins/pstack）条目的中文摘要，是对这两个 MIT 项目公开文档的翻译与归纳，版权归原作者所有。
