#!/usr/bin/env python3
"""技能地图生成器：扫描本机所有 Agent Skills，输出单文件 HTML（可离线打开）。

用法:
    python3 build_map.py                      # 输出到当前目录的 技能地图.html
    python3 build_map.py --out /path/x.html   # 指定输出路径
    python3 build_map.py --scan ~/work        # 追加项目扫描根目录（可多次指定）
    python3 build_map.py --no-builtin         # 不包含 WorkBuddy 内置技能
    python3 build_map.py --open               # 生成后用默认浏览器打开

自动发现三类技能:
    1. 全局     ~/.workbuddy/skills/<name>/SKILL.md
    2. 项目级   扫描根目录下 */.workbuddy/skills/<name>/SKILL.md
                （默认扫描：当前目录、~/Documents、~/Desktop，深度 <= 5）
    3. 内置     ~/.workbuddy/plugins/cache 下按 SKILL.md frontmatter 的 name 反查
"""
import argparse
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(HERE)
KNOWN_PATH = os.path.join(SKILL_ROOT, "references", "known.json")

HOME = os.path.expanduser("~")
SKILLS_DIR = os.environ.get("WORKBUDDY_SKILLS_DIR", os.path.join(HOME, ".workbuddy", "skills"))
PLUGIN_CACHE = os.path.join(HOME, ".workbuddy", "plugins", "cache")

TEXT_EXT = {".md", ".markdown", ".txt", ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs",
            ".json", ".yaml", ".yml", ".sh", ".bash", ".toml", ".ini", ".cfg", ".html", ".htm",
            ".css", ".mmd", ".tla", ".sql", ".xml", ".dot"}
SKIP_DIRS = {"vendor", "corpus", "node_modules", ".git", "__pycache__", "dist", "build", "assets"}
SKIP_SCAN = {".git", "node_modules", "vendor", "Library", "Pictures", "Music", "Movies", "Applications"}
FILE_CAP = 30000
SKILL_CAP = 120000
MAX_FILES = 80

SRC_MATT = "Matt Pocock"
SRC_PSTACK = "土豆姐 pstack"
SRC_MINE = "我自建"
SRC_BUILTIN = "WorkBuddy 自带"
SRC_LABEL = {"matt": SRC_MATT, "pstack": SRC_PSTACK, "mine": SRC_MINE, "builtin": SRC_BUILTIN}
SRC_ORDER = {SRC_MATT: 0, SRC_PSTACK: 1, SRC_MINE: 2, SRC_BUILTIN: 3}

CATS_BASE = ["需求与规划", "设计与架构", "编码与实现", "测试与验证", "调试与审查", "复盘与改进",
             "工程原则", "写作与表达", "协作与交接", "工程配置", "内容与视频", "文档与办公",
             "数据与采集", "工具与平台"]

# 关键词 -> 功能分类（用于 known.json 里没有的技能）
CAT_RULES = [
    ("内容与视频", ("视频", "剪辑", "字幕", "剪映", "视频号", "直播", "封面", "小红书", "抖音", "文案")),
    ("文档与办公", ("表格", "excel", "xlsx", "csv", "ppt", "幻灯片", "word", "docx", "pdf", "xmind",
                  "脑图", "思维导图", "腾讯文档", "金山文档", "wps", "办公")),
    ("数据与采集", ("采集", "爬虫", "抓取", "入库", "录入", "财报", "行情", "金融", "股票", "对账")),
    ("测试与验证", ("测试", "验证", "tdd", "benchmark", "回归", "verify", "proof")),
    ("调试与审查", ("调试", "审查", "review", "debug", "interrogate", "bug", "诊断")),
    ("复盘与改进", ("复盘", "重构", "retro", "reflect", "correct", "改进")),
    ("设计与架构", ("架构", "设计", "domain", "architect", "prototype", "深模块")),
    ("需求与规划", ("需求", "规划", "计划", "spec", "grill", "ticket", "调研", "research")),
    ("写作与表达", ("写作", "文案", "改写", "解释", "teach", "unslop", "文档站")),
    ("协作与交接", ("交接", "handoff", "协作", "团队", "triage", "分诊", "swarm", "ketchup", "bro")),
    ("工程配置", ("配置", "setup", "install", "hook", "lint", "pre-commit", "git")),
    ("工具与平台", ("小程序", "部署", "发布", "云服务", "数据库", "浏览器", "playwright", "桌面",
                  "nas", "插件", "连接器", "支付", "会议", "知识库")),
]


def parse_args():
    ap = argparse.ArgumentParser(description="生成技能地图 HTML")
    ap.add_argument("--out", default=os.path.join(os.getcwd(), "技能地图.html"), help="输出文件路径")
    ap.add_argument("--scan", action="append", default=[], help="额外的项目扫描根目录，可多次指定")
    ap.add_argument("--no-builtin", action="store_true", help="不包含 WorkBuddy 内置技能")
    ap.add_argument("--open", action="store_true", help="生成后用默认浏览器打开")
    return ap.parse_args()


def parse_frontmatter(path):
    try:
        txt = open(path, encoding="utf-8", errors="ignore").read()
    except OSError:
        return {"_dmi": False}
    m = re.match(r"^---\n(.*?)\n---", txt, re.S)
    block = m.group(1) if m else ""
    out = {}
    lines = block.split("\n")
    i = 0
    while i < len(lines):
        mm = re.match(r"^([a-zA-Z_-]+):\s*(.*)$", lines[i])
        if mm:
            k, v = mm.group(1), mm.group(2).strip()
            if v in ("|", "|-", ">", ">-", "|+"):
                buf = []
                i += 1
                while i < len(lines) and (lines[i].startswith(" ") or lines[i].strip() == ""):
                    buf.append(lines[i].strip())
                    i += 1
                out[k] = " ".join(x for x in buf if x)
                continue
            out[k] = v.strip("\"'")
        i += 1
    out["_dmi"] = str(out.get("disable-model-invocation", "")).strip().lower() == "true"
    return out


def first_sentence(text, limit=48):
    text = (text or "").strip().replace("\n", " ")
    if not text:
        return ""
    m = re.split(r"[。！？.!?]\s*", text)
    s = m[0] if m and m[0] else text
    return s[:limit]


def guess_cat(desc, name):
    low = (desc or "").lower() + " " + (name or "").lower()
    for cat, words in CAT_RULES:
        for w in words:
            if w in low:
                return cat
    return "其他"


def collect_files(root):
    """返回 (文件列表, 总文件数)。SKILL.md 排最前。"""
    all_files = []
    for dp, dn, fn in os.walk(root):
        dn[:] = sorted(x for x in dn if x not in SKIP_DIRS)
        for f in sorted(fn):
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, root)
            try:
                sz = os.path.getsize(p)
            except OSError:
                continue
            all_files.append((rel, p, sz))
    all_files.sort(key=lambda x: (0 if x[0] == "SKILL.md" else 1, x[0]))

    out, budget = [], SKILL_CAP
    for rel, p, sz in all_files[:MAX_FILES]:
        ext = os.path.splitext(rel)[1].lower()
        item = {"p": rel, "s": sz}
        if ext in TEXT_EXT and sz <= 60000:
            try:
                c = open(p, encoding="utf-8", errors="ignore").read()
            except OSError:
                c = ""
            if len(c) > FILE_CAP:
                c = c[:FILE_CAP] + "\n…（已截断）"
                item["t"] = True
            if budget <= 0:
                item["skip"] = True
            else:
                item["c"] = c
                budget -= len(c)
        else:
            item["bin"] = True
        out.append(item)
    return out, len(all_files)


def build_plugin_index():
    idx = {}
    if not os.path.isdir(PLUGIN_CACHE):
        return idx
    for dp, dn, fn in os.walk(PLUGIN_CACHE):
        if "SKILL.md" in fn:
            f = parse_frontmatter(os.path.join(dp, "SKILL.md"))
            name = f.get("name")
            if name:
                idx.setdefault(name, []).append(dp)
    for k in idx:
        idx[k].sort()
    return idx


def scan_project_dirs(roots):
    """返回 [(proj_name, skills_dir)]，按 realpath 去重。"""
    out, seen = [], set()
    for base in roots:
        base = os.path.abspath(os.path.expanduser(base))
        if not os.path.isdir(base):
            continue
        for dp, dn, fn in os.walk(base):
            depth = dp[len(base):].count(os.sep)
            if depth >= 5:
                dn[:] = []
                continue
            dn[:] = [d for d in dn if d not in SKIP_SCAN]
            if os.path.basename(dp) == ".workbuddy" and "skills" in dn:
                skills_dir = os.path.join(dp, "skills")
                rp = os.path.realpath(skills_dir)
                if rp not in seen:
                    seen.add(rp)
                    out.append((os.path.basename(os.path.dirname(dp)), skills_dir))
                dn[:] = [d for d in dn if d != "skills"]
    return out


def rel_label(root):
    try:
        rel = os.path.relpath(root, HOME).replace(os.sep, "/")
    except ValueError:
        # Windows 跨盘（如 C: 家目录 vs F:/D: 项目）relpath 会报错，退回绝对路径
        rel = os.path.abspath(root).replace(os.sep, "/")
    parts = rel.split("/")
    while parts and parts[0] in ("Documents", "Desktop", "workbuddy"):
        parts.pop(0)
    return "/".join(parts)


def load_known():
    try:
        data = json.load(open(KNOWN_PATH, encoding="utf-8"))
    except OSError:
        return {}, {}, []
    entries = data.get("skills", [])
    by_name, by_installed = {}, {}
    for e in entries:
        by_name.setdefault(e["name"], []).append(e)
        if e.get("installed_as"):
            by_installed[e["installed_as"]] = e
    return by_name, by_installed, entries


def pick_known(by_name, name, dirname, path):
    cands = by_name.get(name, [])
    if not cands:
        return None
    if len(cands) == 1:
        return cands[0]
    for c in cands:
        if c.get("installed_as") == dirname:
            return c
    low = path.lower()
    for c in cands:
        if c.get("repo") == "pstack" and "pstack" in low:
            return c
        if c.get("repo") == "matt" and "matt" in low:
            return c
    return cands[0]


args = parse_args()
by_name, by_installed, known_entries = load_known()
items = []

def add(name, src, cat, fn, trig, desc, mode, orig, root, path_label, scope="global", proj=""):
    files, total = collect_files(root) if root and os.path.isdir(root) else ([], 0)
    items.append({
        "i": 0, "name": name, "src": src, "cat": cat, "fn": fn, "trig": trig,
        "desc": desc, "mode": mode, "orig": orig, "path": path_label,
        "scope": scope, "proj": proj, "nfiles": total, "files": files,
    })

def meta_for(root, dirname, name):
    """返回 (known, fn, trig, cat, desc, mode)"""
    f = parse_frontmatter(os.path.join(root, "SKILL.md"))
    desc = f.get("description") or f.get("description_zh") or ""
    mode = "手动" if f.get("_dmi") else "自动"
    k = pick_known(by_name, name, dirname, root)
    if not k:
        k = by_installed.get(dirname) or pick_known(by_name, dirname, dirname, root)
    if k:
        cat = k.get("cat") or guess_cat(desc, name)
        fn = k.get("fn") or first_sentence(desc)
        trig = k.get("trig") or "见描述"
        if k.get("repo") in ("matt", "pstack") and k.get("desc"):
            desc = k["desc"]
    else:
        cat = guess_cat(desc, name)
        fn = first_sentence(desc) or name
        trig = "见描述"
    return k, fn, trig, cat, desc, mode

# ---------- 1. 全局技能 ----------
if os.path.isdir(SKILLS_DIR):
    for dirname in sorted(os.listdir(SKILLS_DIR)):
        root = os.path.join(SKILLS_DIR, dirname)
        if not os.path.isfile(os.path.join(root, "SKILL.md")):
            continue
        f = parse_frontmatter(os.path.join(root, "SKILL.md"))
        name = f.get("name") or dirname
        k, fn, trig, cat, desc, mode = meta_for(root, dirname, name)
        if k:
            src = SRC_LABEL.get(k.get("repo"), SRC_MINE)
            if src == SRC_BUILTIN:
                src = SRC_MINE
            orig = "自建" if k.get("repo") == "mine" else "外部仓库"
        else:
            src, orig = SRC_MINE, "自建"
        add(name, src, cat, fn, trig, desc, mode, orig, root,
            "~/.workbuddy/skills/" + dirname, scope="global")

# ---------- 2. 项目级技能 ----------
roots = [os.getcwd(), os.path.join(HOME, "Documents"), os.path.join(HOME, "Desktop")] + list(args.scan)
for proj, skills_dir in scan_project_dirs(roots):
    for dirname in sorted(os.listdir(skills_dir)):
        root = os.path.join(skills_dir, dirname)
        if not os.path.isfile(os.path.join(root, "SKILL.md")):
            continue
        f = parse_frontmatter(os.path.join(root, "SKILL.md"))
        name = f.get("name") or dirname
        k, fn, trig, cat, desc, mode = meta_for(root, dirname, name)
        add(name, SRC_MINE, cat, fn, trig, desc, mode, "自建", root,
            rel_label(root), scope="project", proj=proj)

# ---------- 3. 内置技能 ----------
if not args.no_builtin:
    plugin_idx = build_plugin_index()
    for e in known_entries:
        if e.get("repo") != "builtin":
            continue
        dirs = plugin_idx.get(e["name"], [])
        if not dirs:
            continue
        root = dirs[-1]
        add(e["name"], SRC_BUILTIN, e.get("cat") or "工具与平台", e.get("fn") or "",
            e.get("trig") or "", e.get("fn") or "", "自动", "内置", root,
            "~/.workbuddy/plugins/cache/" + os.path.relpath(root, PLUGIN_CACHE), scope="global")

# ---------- 排序 / 分类清单 ----------
items.sort(key=lambda d: (SRC_ORDER.get(d["src"], 9), 0 if d["scope"] == "global" else 1,
                          d["proj"], d["name"].lower()))
for i, d in enumerate(items):
    d["i"] = i

used_cats = {d["cat"] for d in items}
CATS = [c for c in CATS_BASE if c in used_cats] + sorted(c for c in used_cats if c not in CATS_BASE)
SRCS = [s for s in (SRC_MATT, SRC_PSTACK, SRC_MINE, SRC_BUILTIN) if any(d["src"] == s for d in items)]
PROJS = []
for d in items:
    if d["scope"] == "project" and d["proj"] not in PROJS:
        PROJS.append(d["proj"])

OUT = args.out
print("技能总数:", len(items), "| 全局:", sum(1 for d in items if d["scope"] == "global"),
      "| 项目:", sum(1 for d in items if d["scope"] == "project"))
print("来源:", {s: sum(1 for d in items if d["src"] == s) for s in SRCS})
print("项目:", PROJS)

data_json = json.dumps(items, ensure_ascii=False).replace("</", "<\\/")

html = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>技能地图 · Agent Skills 总览</title>
<style>
:root{
  --paper:#F2F6FC; --card:#FFFFFF; --ink:#17263C; --muted:#3B4E6B;
  --line:#D9E3F1; --accent:#1F5FD6; --accent-soft:#E5EFFD;
  --matt:#3B7BE0; --pstack:#2FA39A; --mine:#E88B4D; --builtin:#7B6FD6;
  --auto:#15875A; --manual:#96601F; --pin:#1F5FD6;
  --mono:ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace;
}
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{
  background:var(--paper); color:var(--ink);
  font:14px/1.65 -apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;
  -webkit-font-smoothing:antialiased;
}
.wrap{max-width:1240px;margin:0 auto;padding:0 24px}

/* header */
.hero{padding:56px 0 28px}
.kicker{margin:0 0 6px;font-size:12px;letter-spacing:.22em;color:var(--accent);text-transform:uppercase}
.hero h1{margin:0;font-family:"Songti SC","Noto Serif SC",Georgia,serif;font-size:42px;font-weight:600;letter-spacing:.06em;line-height:1.2}
.lead{margin:10px 0 0;color:var(--muted);font-size:15px}
.stats{display:flex;flex-wrap:wrap;gap:28px;margin-top:22px}
.stat b{display:block;font-size:26px;font-weight:600;font-family:"Songti SC",Georgia,serif;line-height:1.1}
.stat span{font-size:12px;color:var(--muted);letter-spacing:.08em}

/* toolbar */
.toolbar{position:sticky;top:0;z-index:20;background:rgba(242,246,252,.94);backdrop-filter:blur(8px);border-top:1px solid var(--line);padding:14px 0 12px}
.tbar{display:flex;align-items:center;gap:16px;flex-wrap:wrap}
#q{flex:1 1 260px;min-width:220px;height:38px;padding:0 14px;border:1px solid var(--line);border-radius:999px;background:var(--card);color:var(--ink);font-size:14px;outline:none}
#q:focus{border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
#count{font-size:12px;color:var(--muted);white-space:nowrap}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px;align-items:center}
.chips .lbl{font-size:11px;letter-spacing:.14em;color:var(--muted);margin-right:2px}
.chip{appearance:none;border:1px solid var(--line);background:transparent;color:var(--muted);padding:4px 12px;border-radius:999px;font-size:12px;cursor:pointer;transition:all .15s;font-family:inherit}
.chip:hover{border-color:var(--accent);color:var(--accent)}
.chip.on{background:var(--accent);border-color:var(--accent);color:#FFFFFF}
.chip .n{opacity:.78;margin-left:4px;font-size:11px}

/* grid */
main.wrap{padding-top:24px;padding-bottom:70px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:16px}
.card{position:relative;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px 14px;display:flex;flex-direction:column;gap:8px;cursor:pointer;transition:transform .15s ease,box-shadow .15s ease,border-color .15s}
.card:hover{transform:translateY(-2px);box-shadow:0 6px 18px rgba(25,70,150,.10);border-color:#B7D0F5}
.card.pinned{border-color:#A9C8F8;background:#F4F9FF}
.card-top{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding-right:30px}
.badge{font-size:11px;padding:2px 8px;border-radius:999px;border:1px solid transparent;white-space:nowrap}
.badge.src{color:#fff}
.badge.src-matt{background:var(--matt)}
.badge.src-pstack{background:var(--pstack)}
.badge.src-mine{background:var(--mine)}
.badge.src-builtin{background:var(--builtin)}
.badge.cat{background:var(--accent-soft);color:var(--accent);border-color:#CFE0FA}
.badge.mode{font-size:11px;padding:2px 8px;border-radius:999px;border:1px solid var(--line);color:var(--muted)}
.badge.mode.auto{color:var(--auto);border-color:#BFE6D5;background:#EAF8F2}
.badge.mode.manual{color:var(--manual);border-color:#F0D9B5;background:#FEF5E8}
.badge.pinbadge{background:#E5EFFD;color:var(--pin);border-color:#C7DCFB}
.badge.proj{background:#E8EEFC;color:#4A5BC4;border-color:#D2DBF6}
.chips.sub{padding-left:10px;border-left:2px solid var(--line);margin-top:8px}
.card h3{margin:2px 0 0;font-size:15px;font-weight:600;line-height:1.35;font-family:var(--mono);word-break:break-word}
.fn{margin:0;font-size:13.5px;color:var(--ink)}
.trig{margin:0;font-size:12.5px;color:var(--muted)}
.trig b{color:var(--accent);font-weight:600;margin-right:4px;font-size:11.5px;letter-spacing:.06em}
.desc{margin:0;font-size:12.5px;color:var(--muted);line-height:1.65;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.how{margin-top:auto;padding-top:8px;border-top:1px dashed var(--line);font-size:12px;color:var(--muted);display:flex;justify-content:space-between;gap:10px;align-items:center}
.how code{font-family:var(--mono);font-size:11.5px;color:var(--accent);background:var(--accent-soft);padding:1px 6px;border-radius:4px}
.open-hint{color:var(--accent);white-space:nowrap}
.pin{position:absolute;top:12px;right:12px;width:28px;height:28px;border-radius:8px;border:1px solid var(--line);background:var(--card);color:var(--muted);display:flex;align-items:center;justify-content:center;cursor:pointer;padding:0;opacity:0;pointer-events:none;transition:opacity .15s ease,background .15s ease,border-color .15s ease,color .15s ease}
.card:hover .pin,.card:focus-within .pin,.card.pinned .pin{opacity:1;pointer-events:auto}
.pin:hover{border-color:var(--pin);color:var(--pin)}
.pin.on{background:#E5EFFD;border-color:#B9D4FB;color:var(--pin)}
@media (hover:none){.pin{opacity:1;pointer-events:auto}}
.pin svg{width:14px;height:14px;display:block}
.empty{padding:60px 0;text-align:center;color:var(--muted);font-size:14px;display:none}
footer{border-top:1px solid var(--line);padding:20px 0 40px;color:var(--muted);font-size:12px;line-height:1.9}
footer code{font-family:var(--mono);background:var(--accent-soft);padding:1px 5px;border-radius:4px}

/* drawer */
.modal{position:fixed;inset:0;z-index:60;display:none}
.modal.show{display:block}
.backdrop{position:absolute;inset:0;background:rgba(12,28,52,.42)}
.drawer{position:absolute;top:0;right:0;height:100%;width:min(880px,100%);background:var(--paper);border-left:1px solid var(--line);display:flex;flex-direction:column;box-shadow:-12px 0 40px rgba(15,45,100,.18);animation:slidein .18s ease}
@keyframes slidein{from{transform:translateX(24px);opacity:.6}to{transform:translateX(0);opacity:1}}
.dhead{padding:18px 24px 12px;border-bottom:1px solid var(--line);background:var(--card)}
.dhead-top{display:flex;align-items:flex-start;justify-content:space-between;gap:12px}
.dhead h2{margin:8px 0 0;font-family:var(--mono);font-size:20px;font-weight:600;word-break:break-word}
.dhead .badges{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.dhead-actions{display:flex;gap:8px;align-items:center}
.iconbtn{border:1px solid var(--line);background:var(--card);color:var(--muted);border-radius:8px;height:32px;padding:0 10px;font-size:12px;cursor:pointer;font-family:inherit;display:inline-flex;align-items:center;gap:6px}
.iconbtn:hover{border-color:var(--accent);color:var(--accent)}
.iconbtn.on{background:#E5EFFD;border-color:#B9D4FB;color:var(--pin)}
.iconbtn svg{width:13px;height:13px}
.tabs{display:flex;gap:4px;padding:0 24px;border-bottom:1px solid var(--line);background:var(--card)}
.tab{appearance:none;border:none;background:transparent;padding:10px 14px;font-size:13px;color:var(--muted);cursor:pointer;border-bottom:2px solid transparent;font-family:inherit}
.tab.on{color:var(--ink);border-bottom-color:var(--accent);font-weight:600}
.tab .n{font-size:11px;color:var(--muted);margin-left:4px}
.dbody{flex:1;overflow:auto;padding:20px 24px 40px}

.kv{display:grid;grid-template-columns:88px 1fr;gap:8px 14px;font-size:13.5px;margin:0 0 16px}
.kv dt{color:var(--muted);font-size:12px;letter-spacing:.06em;padding-top:2px}
.kv dd{margin:0;line-height:1.7}
.kv dd code{font-family:var(--mono);font-size:12px;background:var(--accent-soft);padding:1px 6px;border-radius:4px;color:var(--accent)}
.kv dd.path{font-family:var(--mono);font-size:12px;color:var(--muted);word-break:break-all}
.sec{margin-top:18px}
.sec h4{margin:0 0 8px;font-size:12px;letter-spacing:.12em;color:var(--accent);font-weight:600}
.sec p{margin:0;font-size:13.5px;line-height:1.75}

/* markdown */
.md{font-size:13.5px;line-height:1.75;word-break:break-word}
.md h1,.md h2,.md h3,.md h4,.md h5,.md h6{font-weight:600;line-height:1.4;margin:22px 0 10px}
.md h1{font-size:21px;padding-bottom:8px;border-bottom:1px solid var(--line)}
.md h2{font-size:17px;padding-bottom:6px;border-bottom:1px solid var(--line)}
.md h3{font-size:15px}
.md h4,.md h5,.md h6{font-size:13.5px;color:var(--muted)}
.md p{margin:10px 0}
.md ul,.md ol{margin:8px 0;padding-left:22px}
.md li{margin:4px 0}
.md code{font-family:var(--mono);font-size:12px;background:var(--accent-soft);padding:1px 5px;border-radius:4px}
.md pre.code,.code{background:#16263F;color:#E4EEFB;border-radius:10px;padding:14px 16px;overflow:auto;font-family:var(--mono);font-size:12px;line-height:1.6;margin:12px 0;white-space:pre}
.md pre.code code,.code code{background:transparent;padding:0;color:inherit;font-size:inherit}
.clang{font-size:10.5px;letter-spacing:.1em;color:#8CA4C4;margin-bottom:8px;text-transform:uppercase}
.md blockquote{margin:10px 0;padding:6px 14px;border-left:3px solid var(--accent);background:var(--accent-soft);color:#2B4A78;border-radius:0 8px 8px 0}
.md hr{border:none;border-top:1px solid var(--line);margin:18px 0}
.md .tblwrap{overflow:auto;margin:12px 0}
.md table{border-collapse:collapse;font-size:12.5px;min-width:50%}
.md th,.md td{border:1px solid var(--line);padding:6px 10px;text-align:left;vertical-align:top}
.md th{background:var(--accent-soft);font-weight:600}
.md a{color:var(--accent)}

/* files */
.files{display:grid;grid-template-columns:250px 1fr;gap:16px;align-items:start}
.flist{border:1px solid var(--line);border-radius:10px;background:var(--card);max-height:62vh;overflow:auto}
.fitem{display:flex;justify-content:space-between;gap:8px;padding:7px 12px;font-size:12px;cursor:pointer;border-bottom:1px solid #EDF2FA;font-family:var(--mono);color:var(--ink)}
.fitem:last-child{border-bottom:none}
.fitem:hover{background:var(--accent-soft)}
.fitem.on{background:var(--accent-soft);color:var(--accent);font-weight:600}
.fitem .fs{color:var(--muted);font-size:11px;white-space:nowrap}
.fitem.bin{cursor:default;opacity:.55}
.fview{border:1px solid var(--line);border-radius:10px;background:var(--card);min-height:200px;max-height:62vh;overflow:auto}
.fvhead{position:sticky;top:0;display:flex;justify-content:space-between;gap:10px;padding:8px 14px;font-size:12px;font-family:var(--mono);background:var(--accent-soft);color:var(--accent);border-bottom:1px solid var(--line)}
.fview pre.code{margin:0;border-radius:0;max-height:none}
.fvempty{padding:30px 16px;color:var(--muted);font-size:12.5px;text-align:center}
@media (max-width:820px){
  .files{grid-template-columns:1fr}
  .flist{max-height:200px}
}
@media (max-width:640px){
  .hero h1{font-size:32px}
  .hero{padding:36px 0 18px}
  .grid{grid-template-columns:1fr}
  .drawer{width:100%}
}
</style>
</head>
<body>
<div class="wrap">
  <header class="hero">
    <p class="kicker">Local Agent Skills</p>
    <h1>技能地图</h1>
    <p class="lead">本地能加载的全部技能：两个外部仓库、自建技能、WorkBuddy 自带。点任意卡片看详情、SKILL.md 与源码；点右上角图钉可置顶。</p>
    <div class="stats" id="stats"></div>
  </header>
</div>

<div class="toolbar">
  <div class="wrap">
    <div class="tbar">
      <input id="q" type="search" placeholder="搜索技能名 / 功能 / 触发词…" autocomplete="off">
      <span id="count"></span>
    </div>
    <div class="chips" id="scopeChips"><span class="lbl">范围</span></div>
    <div class="chips sub" id="projChips" style="display:none"><span class="lbl">项目</span></div>
    <div class="chips" id="srcChips"><span class="lbl">来源</span></div>
    <div class="chips" id="catChips"><span class="lbl">功能</span></div>
    <div class="chips" id="modeChips"><span class="lbl">触发</span></div>
  </div>
</div>

<main class="wrap">
  <div class="grid" id="grid"></div>
  <div class="empty" id="empty">没有匹配的技能，换个关键词或清掉筛选试试。</div>
</main>

<footer class="wrap">
  <div>说明 · 「自动」= 模型可自行匹配触发；「手动」= 建议显式点名，如 <code>用 grilling 技能…</code>。WorkBuddy 不读 disable-model-invocation 字段，手动技能理论也能被自动匹配，只是描述里多写「Use for /xxx」，命中率低。</div>
  <div>数据源：mattpocock/skills（MIT）· backnotprop/pstack（MIT）· ~/.workbuddy/skills 自建 · WorkBuddy 内置。置顶状态保存在浏览器本地 localStorage。</div>
</footer>

<div class="modal" id="modal" aria-hidden="true">
  <div class="backdrop" id="backdrop"></div>
  <aside class="drawer" role="dialog" aria-modal="true" aria-labelledby="dname">
    <div class="dhead">
      <div class="dhead-top">
        <div>
          <div class="badges" id="dbadges"></div>
          <h2 id="dname"></h2>
        </div>
        <div class="dhead-actions">
          <button class="iconbtn" id="dpin" title="置顶"></button>
          <button class="iconbtn" id="dclose" title="关闭 (Esc)">关闭</button>
        </div>
      </div>
    </div>
    <div class="tabs" id="dtabs">
      <button class="tab on" data-tab="info">详情</button>
      <button class="tab" data-tab="md">SKILL.md</button>
      <button class="tab" data-tab="files">文件<span class="n" id="fn"></span></button>
    </div>
    <div class="dbody" id="dbody"></div>
  </aside>
</div>

<script>
const DATA = __DATA__;
const CATS = __CATS__;
const SRCS = __SRCS__;
const PROJS = __PROJS__;
const CHIP_GROUP = {srcChips:'src', catChips:'cat', modeChips:'mode', scopeChips:'scope', projChips:'proj'};

const PIN_KEY = 'skills-map-pins-v1';
const SRC_CLASS = {'Matt Pocock':'src-matt','土豆姐 pstack':'src-pstack','我自建':'src-mine','WorkBuddy 自带':'src-builtin'};
const PIN_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 17v5"/><path d="M9 10.8V4h6v6.8l2 3.2H7l2-3.2z"/></svg>';
const PIN_SVG_FILL = '<svg viewBox="0 0 24 24" fill="currentColor" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 17v5"/><path d="M9 10.8V4h6v6.8l2 3.2H7l2-3.2z"/></svg>';

let pins = [];
try { pins = JSON.parse(localStorage.getItem(PIN_KEY) || '[]'); } catch(e){ pins = []; }
const state = { q:'', src:'全部', cat:'全部', mode:'全部', scope:'全部', proj:'全部' };
let current = null;
let currentTab = 'info';

function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function keyOf(d){ return d.src + '::' + d.name; }
function isPinned(d){ return pins.indexOf(keyOf(d)) !== -1; }
function savePins(){ try { localStorage.setItem(PIN_KEY, JSON.stringify(pins)); } catch(e){} }
function togglePin(d){
  const k = keyOf(d);
  const i = pins.indexOf(k);
  if(i >= 0) pins.splice(i,1); else pins.unshift(k);
  savePins();
  render();
  if(current && keyOf(current) === k) syncPinButton();
}

function stat(){
  const total = DATA.length;
  const auto = DATA.filter(d=>d.mode==='自动').length;
  const manual = DATA.filter(d=>d.mode==='手动').length;
  const srcs = new Set(DATA.map(d=>d.src)).size;
  const pinN = pins.filter(k=>DATA.some(d=>keyOf(d)===k)).length;
  const projN = DATA.filter(d=>d.scope==='project').length;
  document.getElementById('stats').innerHTML = [
    [total,'个技能'],[srcs,'个来源'],[CATS.length,'个功能分类'],[auto,'自动触发'],[manual,'手动点名'],[projN,'项目技能'],[pinN,'已置顶']
  ].map(([n,l])=>`<div class="stat"><b>${n}</b><span>${l}</span></div>`).join('');
}

function buildChips(el, values, key, counts, labelMap){
  const box = document.getElementById(el);
  values.forEach(v=>{
    const b = document.createElement('button');
    b.className = 'chip' + (state[key]===v?' on':'');
    b.dataset.v = v;
    b.dataset.group = el;
    b.innerHTML = esc((labelMap && labelMap[v]) || v) + `<span class="n">${counts[v]||0}</span>`;
    b.onclick = ()=>{
      state[key] = (state[key]===v && v!=='全部') ? '全部' : v;
      if(key === 'scope' && state.scope !== '项目') state.proj = '全部';
      render();
    };
    box.appendChild(b);
  });
}

function initChips(){
  const cnt = (fn)=>{ const m={}; DATA.forEach(d=>{const k=fn(d); m[k]=(m[k]||0)+1;}); return m; };
  const srcCnt = cnt(d=>d.src); srcCnt['全部']=DATA.length;
  const catCnt = cnt(d=>d.cat); catCnt['全部']=DATA.length;
  const modeCnt = cnt(d=>d.mode); modeCnt['全部']=DATA.length;
  const projList = DATA.filter(d=>d.scope==='project');
  const scopeCnt = {'全部':DATA.length, '全局':DATA.length-projList.length, '项目':projList.length};
  const projCnt = {'全部':projList.length};
  PROJS.forEach(p=>{ projCnt[p] = projList.filter(d=>d.proj===p).length; });
  buildChips('scopeChips',['全部','全局','项目'],'scope',scopeCnt);
  buildChips('projChips',['全部',...PROJS],'proj',projCnt,{'全部':'全部项目'});
  buildChips('srcChips',['全部',...SRCS],'src',srcCnt);
  buildChips('catChips',['全部',...CATS],'cat',catCnt);
  buildChips('modeChips',['全部','自动','手动'],'mode',modeCnt);
}

function matches(d){
  if(state.scope==='全局' && d.scope==='project') return false;
  if(state.scope==='项目'){
    if(d.scope!=='project') return false;
    if(state.proj!=='全部' && d.proj!==state.proj) return false;
  }
  if(state.src!=='全部' && d.src!==state.src) return false;
  if(state.cat!=='全部' && d.cat!==state.cat) return false;
  if(state.mode!=='全部' && d.mode!==state.mode) return false;
  if(state.q){
    const q = state.q.toLowerCase();
    const hay = (d.name+' '+d.fn+' '+d.trig+' '+d.desc).toLowerCase();
    if(!hay.includes(q)) return false;
  }
  return true;
}

function card(d){
  const srcCls = SRC_CLASS[d.src]||'src-mine';
  const modeCls = d.mode==='自动'?'auto':'manual';
  const pin = isPinned(d);
  const how = d.mode==='手动'
    ? `点名：<code>用 ${esc(d.name)} 技能</code>`
    : `直接说需求，或点名：<code>用 ${esc(d.name)} 技能</code>`;
  return `<article class="card${pin?' pinned':''}" data-k="${esc(keyOf(d))}">
    <button class="pin${pin?' on':''}" title="${pin?'取消置顶':'置顶'}" aria-label="置顶">${pin?PIN_SVG_FILL:PIN_SVG}</button>
    <div class="card-top">
      <span class="badge src ${srcCls}">${esc(d.src)}</span>
      <span class="badge cat">${esc(d.cat)}</span>
      <span class="badge mode ${modeCls}">${esc(d.mode)}</span>
      ${d.scope==='project' ? `<span class="badge proj">项目 · ${esc(d.proj)}</span>` : ''}
      ${pin?'<span class="badge pinbadge">已置顶</span>':''}
    </div>
    <h3>${esc(d.name)}</h3>
    <p class="fn">${esc(d.fn)}</p>
    <p class="trig"><b>触发</b>${esc(d.trig)}</p>
    <p class="desc">${esc(d.desc||'')}</p>
    <div class="how"><span>${how}</span><span class="open-hint">详情 →</span></div>
  </article>`;
}

function render(){
  const list = DATA.filter(matches).sort((a,b)=>{
    const pa = isPinned(a)?1:0, pb = isPinned(b)?1:0;
    if(pa !== pb) return pb - pa;
    return a.i - b.i;
  });
  document.getElementById('grid').innerHTML = list.map(card).join('');
  document.getElementById('empty').style.display = list.length? 'none':'block';
  document.getElementById('count').textContent = `显示 ${list.length} / ${DATA.length} 个`;
  document.getElementById('projChips').style.display = (state.scope==='项目') ? '' : 'none';
  document.querySelectorAll('.chip').forEach(b=>{
    const g = CHIP_GROUP[b.dataset.group] || 'mode';
    b.classList.toggle('on', b.dataset.v === state[g]);
  });
  stat();
}

document.getElementById('grid').addEventListener('click', e=>{
  const pinBtn = e.target.closest('.pin');
  const cardEl = e.target.closest('.card');
  if(!cardEl) return;
  const k = cardEl.dataset.k;
  const d = DATA.find(x=>keyOf(x)===k);
  if(!d) return;
  if(pinBtn){ e.stopPropagation(); togglePin(d); return; }
  openDrawer(d);
});

/* ---------- 详情抽屉 ---------- */
const modal = document.getElementById('modal');
const dbody = document.getElementById('dbody');

function openDrawer(d){
  current = d; currentTab = 'info';
  document.getElementById('dbadges').innerHTML = `
    <span class="badge src ${SRC_CLASS[d.src]||'src-mine'}">${esc(d.src)}</span>
    <span class="badge cat">${esc(d.cat)}</span>
    <span class="badge mode ${d.mode==='自动'?'auto':'manual'}">${esc(d.mode)}</span>` +
    (d.scope==='project' ? `<span class="badge proj">项目 · ${esc(d.proj)}</span>` : '');
  document.getElementById('dname').textContent = d.name;
  document.getElementById('fn').textContent = d.nfiles ? ` (${d.nfiles})` : '';
  syncPinButton();
  syncTabs();
  renderTab();
  modal.classList.add('show');
  modal.setAttribute('aria-hidden','false');
  dbody.scrollTop = 0;
}

function closeDrawer(){ modal.classList.remove('show'); modal.setAttribute('aria-hidden','true'); current = null; }

function syncPinButton(){
  const btn = document.getElementById('dpin');
  const on = isPinned(current);
  btn.className = 'iconbtn' + (on?' on':'');
  btn.innerHTML = (on?PIN_SVG_FILL:PIN_SVG) + (on?' 已置顶':' 置顶');
  btn.onclick = ()=>{ togglePin(current); };
}

function syncTabs(){
  document.querySelectorAll('#dtabs .tab').forEach(t=>t.classList.toggle('on', t.dataset.tab === currentTab));
}

document.getElementById('dtabs').addEventListener('click', e=>{
  const t = e.target.closest('.tab'); if(!t) return;
  currentTab = t.dataset.tab; syncTabs(); renderTab(); dbody.scrollTop = 0;
});
document.getElementById('dclose').onclick = closeDrawer;
document.getElementById('backdrop').onclick = closeDrawer;
document.addEventListener('keydown', e=>{ if(e.key === 'Escape' && modal.classList.contains('show')) closeDrawer(); });

function howText(d){
  return d.mode === '手动' ? `点名：用 ${d.name} 技能` : `直接描述需求，或点名：用 ${d.name} 技能`;
}

function renderTab(){
  const d = current; if(!d) return;
  if(currentTab === 'info'){
    dbody.innerHTML = `
      <dl class="kv">
        <dt>功能</dt><dd>${esc(d.fn)}</dd>
        <dt>触发条件</dt><dd>${esc(d.trig)}</dd>
        <dt>怎么用</dt><dd><code>${esc(howText(d))}</code></dd>
        <dt>来源</dt><dd>${esc(d.src)}</dd>
        <dt>范围</dt><dd>${d.scope==='project' ? '项目技能 · ' + esc(d.proj) : '全局技能'}</dd>
        <dt>分类</dt><dd>${esc(d.cat)}（原始分类：${esc(d.orig)}）</dd>
        <dt>文件</dt><dd>${d.nfiles} 个（点上方「文件」标签查看）</dd>
        <dt>本地路径</dt><dd class="path">${esc(d.path)}</dd>
      </dl>
      <div class="sec"><h4>完整说明</h4><p>${esc(d.desc||'（无）')}</p></div>`;
    return;
  }
  if(currentTab === 'md'){
    const f = d.files.find(x=>x.p === 'SKILL.md');
    if(!f || !f.c){ dbody.innerHTML = `<div class="fvempty">这个技能没有可显示的 SKILL.md 文件。</div>`; return; }
    dbody.innerHTML = `<div class="md">${renderMd(f.c)}</div>`;
    return;
  }
  if(currentTab === 'files'){
    if(!d.files.length){ dbody.innerHTML = `<div class="fvempty">没有找到文件。</div>`; return; }
    const firstViewable = d.files.findIndex(f=>f.c && !f.skip);
    dbody.innerHTML = `<div class="files">
      <div class="flist" id="flist">${d.files.map((f,i)=>{
        const cls = 'fitem' + (f.bin||f.skip ? ' bin' : '') + (i===firstViewable ? ' on' : '');
        return `<div class="${cls}" data-i="${i}"><span>${esc(f.p)}</span><span class="fs">${fmtSize(f.s)}</span></div>`;
      }).join('')}</div>
      <div class="fview" id="fview"></div>
    </div>`;
    showFile(firstViewable >= 0 ? firstViewable : 0);
    document.getElementById('flist').addEventListener('click', e=>{
      const it = e.target.closest('.fitem'); if(!it) return;
      const i = +it.dataset.i;
      const f = d.files[i];
      if(f.bin || f.skip) return;
      document.querySelectorAll('#flist .fitem').forEach(x=>x.classList.toggle('on', +x.dataset.i === i));
      showFile(i);
    });
    return;
  }
}

function showFile(i){
  const d = current; const f = d.files[i];
  const view = document.getElementById('fview');
  if(!view) return;
  if(!f){ view.innerHTML = '<div class="fvempty">没有文件</div>'; return; }
  if(f.bin){ view.innerHTML = `<div class="fvhead"><span>${esc(f.p)}</span><span>${fmtSize(f.s)}</span></div><div class="fvempty">二进制文件，无法预览。</div>`; return; }
  if(f.skip){ view.innerHTML = `<div class="fvhead"><span>${esc(f.p)}</span><span>${fmtSize(f.s)}</span></div><div class="fvempty">该技能文本过多，此文件未内嵌，可在本地打开：<br><code>${esc(d.path)}/${esc(f.p)}</code></div>`; return; }
  view.innerHTML = `<div class="fvhead"><span>${esc(f.p)}${f.t?'（已截断）':''}</span><span>${fmtSize(f.s)}</span></div><pre class="code"><code>${esc(f.c||'')}</code></pre>`;
}

function fmtSize(n){ if(n==null) return ''; if(n < 1024) return n + ' B'; if(n < 1048576) return (n/1024).toFixed(1) + ' KB'; return (n/1048576).toFixed(1) + ' MB'; }

/* ---------- 轻量 Markdown 渲染 ---------- */
function renderMd(src){
  if(!src) return '';
  let s = String(src).replace(/\r\n/g,'\n');
  s = s.replace(/^---\n[\s\S]*?\n---\n?/, '');
  const codes = [];
  s = s.replace(/```([^\n`]*)\n([\s\S]*?)```/g, (m, lang, code)=>{
    codes.push({lang: lang.trim(), code});
    return '\n@@CODE' + (codes.length-1) + '@@\n';
  });
  s = esc(s);
  const lines = s.split('\n');
  const out = [];
  let i = 0;
  const inline = (t)=> t
    .replace(/`([^`]+)`/g,'<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g,'<strong>$1</strong>')
    .replace(/(^|[^*])\*([^*\n]+)\*/g,'$1<em>$2</em>')
    .replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g,'<a href="$2" target="_blank" rel="noopener">$1</a>');
  while(i < lines.length){
    const line = lines[i];
    let m;
    if((m = line.match(/^@@CODE(\d+)@@$/))){
      const c = codes[+m[1]];
      out.push('<pre class="code">' + (c.lang ? '<div class="clang">'+esc(c.lang)+'</div>' : '') + '<code>' + esc(c.code) + '</code></pre>');
      i++; continue;
    }
    if(/^\s*$/.test(line)){ i++; continue; }
    if((m = line.match(/^(#{1,6})\s+(.*)$/))){
      const lv = m[1].length;
      out.push('<h'+lv+'>' + inline(m[2]) + '</h'+lv+'>'); i++; continue;
    }
    if(/^\s*(-{3,}|\*{3,})\s*$/.test(line)){ out.push('<hr>'); i++; continue; }
    if(/^\s*&gt;\s?/.test(line)){
      const buf = [];
      while(i < lines.length && /^\s*&gt;/.test(lines[i])){ buf.push(lines[i].replace(/^\s*&gt;\s?/,'')); i++; }
      out.push('<blockquote>' + inline(buf.join(' ')) + '</blockquote>'); continue;
    }
    if(/^\s*\|.*\|\s*$/.test(line) && i+1 < lines.length && /^\s*\|[\s:|-]+\|\s*$/.test(lines[i+1])){
      const head = line.trim().replace(/^\||\|$/g,'').split('|').map(x=>inline(x.trim()));
      i += 2;
      const rows = [];
      while(i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])){
        rows.push(lines[i].trim().replace(/^\||\|$/g,'').split('|').map(x=>inline(x.trim()))); i++;
      }
      out.push('<div class="tblwrap"><table><thead><tr>' + head.map(h=>'<th>'+h+'</th>').join('') +
        '</tr></thead><tbody>' + rows.map(r=>'<tr>'+r.map(c=>'<td>'+c+'</td>').join('')+'</tr>').join('') +
        '</tbody></table></div>');
      continue;
    }
    if(/^\s*([-*+]|\d+[.)])\s+/.test(line)){
      const ordered = /^\s*\d+[.)]\s+/.test(line);
      const tag = ordered ? 'ol' : 'ul';
      const items = [];
      while(i < lines.length && /^\s*([-*+]|\d+[.)])\s+/.test(lines[i])){
        items.push(lines[i].replace(/^\s*([-*+]|\d+[.)])\s+/,'')); i++;
      }
      out.push('<'+tag+'>' + items.map(t=>'<li>'+inline(t)+'</li>').join('') + '</'+tag+'>');
      continue;
    }
    const buf = [line]; i++;
    while(i < lines.length && !/^\s*$/.test(lines[i]) && !/^(#{1,6}\s|@@CODE|\s*\||\s*([-*+]|\d+[.)])\s+|&gt;)/.test(lines[i])){
      buf.push(lines[i]); i++;
    }
    out.push('<p>' + inline(buf.join(' ')) + '</p>');
  }
  return out.join('\n');
}

/* ---------- init ---------- */
document.getElementById('q').addEventListener('input', e=>{ state.q = e.target.value.trim(); render(); });
initChips();
(function(){
  try{
    const p = new URLSearchParams(location.search);
    const sc = p.get('scope');
    if(sc && ['全局','项目'].indexOf(sc)>=0) state.scope = sc;
    const pj = p.get('proj');
    if(pj && PROJS.indexOf(pj)>=0){ state.scope = '项目'; state.proj = pj; }
  }catch(e){}
})();
render();

/* 深链：?open=来源::技能名&tab=md|files */
(function(){
  try{
    const p = new URLSearchParams(location.search);
    const k = p.get('open');
    if(k){
      const d = DATA.find(x=>keyOf(x)===k);
      if(d){
        openDrawer(d);
        const t = p.get('tab');
        if(t && ['info','md','files'].indexOf(t)>=0){ currentTab = t; syncTabs(); renderTab(); }
      }
    }
  }catch(e){}
})();
</script>
</body>
</html>
"""

html = (html.replace("__CATS__", json.dumps(CATS, ensure_ascii=False))
            .replace("__SRCS__", json.dumps(SRCS, ensure_ascii=False))
            .replace("__PROJS__", json.dumps(PROJS, ensure_ascii=False))
            .replace("__DATA__", data_json))

open(OUT, "w", encoding="utf-8").write(html)
print("written:", OUT, "|", round(os.path.getsize(OUT) / 1024 / 1024, 2), "MB")
if args.open:
    import webbrowser
    webbrowser.open("file://" + os.path.abspath(OUT))
