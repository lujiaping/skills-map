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
PINS_FILE = os.path.join(SKILL_ROOT, "pins.json")

def load_pins():
    try:
        data = json.load(open(PINS_FILE, encoding="utf-8"))
        seq = data.get("pins") if isinstance(data, dict) else data
        return [str(x) for x in seq] if isinstance(seq, list) else []
    except (OSError, ValueError):
        return []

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
  --line:#D9E3F1; --accent:#1F5FD6; --accent-soft:#E5EFFD; --accent-line:#CFE0FA; --on-accent:#FFFFFF;
  --matt:#3B7BE0; --pstack:#2FA39A; --mine:#E88B4D; --builtin:#7B6FD6;
  --auto:#15875A; --manual:#96601F; --pin:#1F5FD6;
  --toolbar:rgba(242,246,252,.94); --card-hover:#B7D0F5; --card-shadow:rgba(25,70,150,.10);
  --pinned-bg:#F4F9FF; --pinned-border:#A9C8F8; --soft-border:#B9D4FB;
  --auto-bg:#EAF8F2; --auto-border:#BFE6D5; --manual-bg:#FEF5E8; --manual-border:#F0D9B5;
  --pin-bg:#E5EFFD; --pin-border:#C7DCFB; --proj-fg:#4A5BC4; --proj-bg:#E8EEFC; --proj-border:#D2DBF6;
  --code-bg:#16263F; --code-fg:#E4EEFB; --clang:#8CA4C4; --quote-fg:#2B4A78;
  --fitem-line:#EDF2FA; --backdrop:rgba(12,28,52,.42); --drawer-shadow:rgba(15,45,100,.18);
  --mono:ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace;
}
body[data-theme="midnight"]{
  --paper:#0F1724; --card:#172337; --ink:#E6EEF9; --muted:#9DB0CA;
  --line:#26364F; --accent:#5B9CFF; --accent-soft:#1D3252; --accent-line:#34537F; --on-accent:#0B1524;
  --matt:#4C8BF0; --pstack:#39B8A9; --mine:#E79A5B; --builtin:#9A8BF0;
  --auto:#4DD4A1; --manual:#E9B45C; --pin:#5B9CFF;
  --toolbar:rgba(15,23,36,.94); --card-hover:#3B5B8C; --card-shadow:rgba(0,0,0,.35);
  --pinned-bg:#162944; --pinned-border:#3B6BB0; --soft-border:#3B5B8C;
  --auto-bg:#15332E; --auto-border:#245E4F; --manual-bg:#332A1A; --manual-border:#5E4A29;
  --pin-bg:#1D3252; --pin-border:#34537F; --proj-fg:#9DB0FF; --proj-bg:#232B52; --proj-border:#3B4478;
  --code-bg:#0A111C; --code-fg:#D8E6F8; --clang:#7790B4; --quote-fg:#B9D2F0;
  --fitem-line:#223149; --backdrop:rgba(0,0,0,.60); --drawer-shadow:rgba(0,0,0,.50);
}
body[data-theme="wabi"]{
  --paper:#F4F1E9; --card:#FBF9F3; --ink:#2C2A25; --muted:#6E6A5F;
  --line:#DED8C8; --accent:#8A6A45; --accent-soft:#EDE6D7; --accent-line:#D2C4A8; --on-accent:#FBF9F3;
  --matt:#6E7B5E; --pstack:#5E857A; --mine:#B07A4F; --builtin:#8B7A94;
  --auto:#5A7F5B; --manual:#9B6B39; --pin:#8A6A45;
  --toolbar:rgba(244,241,233,.94); --card-hover:#C8BBA0; --card-shadow:rgba(70,58,40,.10);
  --pinned-bg:#F2EADA; --pinned-border:#CBB894; --soft-border:#C8BBA0;
  --auto-bg:#E7EDE2; --auto-border:#C2D0BC; --manual-bg:#F2E7D8; --manual-border:#D9C3A5;
  --pin-bg:#EDE6D7; --pin-border:#D2C4A8; --proj-fg:#7A6348; --proj-bg:#EDE6D7; --proj-border:#D2C4A8;
  --code-bg:#2C2A25; --code-fg:#F0EAD9; --clang:#A9A08C; --quote-fg:#5B5142;
  --fitem-line:#EAE4D6; --backdrop:rgba(44,42,37,.42); --drawer-shadow:rgba(44,42,37,.22);
}
body[data-theme="dedao"]{
  --paper:#FFFFFF; --card:#FFFFFF; --ink:#333333; --muted:#666666;
  --line:#F0F0F0; --accent:#FF6B00; --accent-soft:#FFF4EB; --accent-line:#FFD9BC; --on-accent:#FFFFFF;
  --matt:#4A76C4; --pstack:#2FA39A; --mine:#FF6B00; --builtin:#7B6FD6;
  --auto:#1D9A6C; --manual:#B8781A; --pin:#FF6B00;
  --toolbar:rgba(255,255,255,.95); --card-hover:#FFD9BC; --card-shadow:rgba(0,0,0,.06);
  --pinned-bg:#FFF8F2; --pinned-border:#FFC79E; --soft-border:#FFD9BC;
  --auto-bg:#EAF8F2; --auto-border:#C6E8D9; --manual-bg:#FFF6E8; --manual-border:#F3D9B3;
  --pin-bg:#FFF4EB; --pin-border:#FFD9BC; --proj-fg:#FF6B00; --proj-bg:#FFF4EB; --proj-border:#FFD9BC;
  --code-bg:#1F1F1F; --code-fg:#F5F5F5; --clang:#999999; --quote-fg:#666666;
  --fitem-line:#F5F5F5; --backdrop:rgba(0,0,0,.40); --drawer-shadow:rgba(0,0,0,.16);
}
/* Qyin Liquid Glass 2.0 分层玻璃主题：固定光斑背景 + 半透镜片 + 145deg 方向性亮边 */
body[data-theme="glass"]{
  --paper:#E8F1FC; --card:rgba(255,255,255,.32); --ink:#12263F; --muted:#3B587A;
  --line:rgba(255,255,255,.62); --accent:#1B66D9; --accent-soft:rgba(227,240,255,.66); --accent-line:rgba(255,255,255,.78); --on-accent:#FFFFFF;
  --matt:#2C74E0; --pstack:#1E9C93; --mine:#DE7B3B; --builtin:#6E62D4;
  --auto:#0E7E57; --manual:#96601F; --pin:#1B66D9;
  --toolbar:rgba(255,255,255,.40); --card-hover:rgba(255,255,255,.90); --card-shadow:rgba(25,65,130,.14);
  --pinned-bg:rgba(226,241,255,.66); --pinned-border:rgba(255,255,255,.88); --soft-border:rgba(255,255,255,.85);
  --auto-bg:rgba(222,248,237,.70); --auto-border:rgba(255,255,255,.76); --manual-bg:rgba(255,242,222,.70); --manual-border:rgba(255,255,255,.76);
  --pin-bg:rgba(224,238,255,.74); --pin-border:rgba(255,255,255,.82); --proj-fg:#334EB8; --proj-bg:rgba(230,236,255,.72); --proj-border:rgba(255,255,255,.80);
  --code-bg:rgba(14,29,52,.82); --code-fg:#E7F1FC; --clang:#9AB2D2; --quote-fg:#25456E;
  --fitem-line:rgba(255,255,255,.46); --backdrop:rgba(18,38,68,.34); --drawer-shadow:rgba(14,42,90,.24);
  --drawer-bg:rgba(238,245,255,.62);
  background:
    radial-gradient(46vw 38vh at 8% 6%, #A8D5FF 0%, transparent 60%),
    radial-gradient(42vw 36vh at 88% 10%, #D9C6FF 0%, transparent 58%),
    radial-gradient(44vw 38vh at 76% 76%, #B7EDE0 0%, transparent 60%),
    radial-gradient(38vw 34vh at 18% 84%, #FFD4C2 0%, transparent 56%),
    linear-gradient(160deg,#E6F0FF 0%,#DCE9FB 52%,#EAF1FF 100%);
  background-attachment:fixed;
}
body[data-theme="glass"] .toolbar{
  -webkit-backdrop-filter:blur(20px) saturate(165%); backdrop-filter:blur(20px) saturate(165%);
  border-top:1px solid rgba(255,255,255,.72); border-bottom:1px solid rgba(255,255,255,.45);
  box-shadow:inset 0 1px 0 rgba(255,255,255,.65);
}
body[data-theme="glass"] .card,
body[data-theme="glass"] #q,
body[data-theme="glass"] .pin,
body[data-theme="glass"] .iconbtn,
body[data-theme="glass"] .flist,
body[data-theme="glass"] .fview,
body[data-theme="glass"] .theme-btn,
body[data-theme="glass"] .theme-menu,
body[data-theme="glass"] .dhead,
body[data-theme="glass"] .tabs,
body[data-theme="glass"] .drawer{
  -webkit-backdrop-filter:blur(15px) saturate(155%); backdrop-filter:blur(15px) saturate(155%);
  box-shadow:inset 0 1px 5px rgba(255,255,255,.60),inset 0 -1px 3px rgba(15,40,80,.09),0 8px 26px var(--card-shadow);
}
body[data-theme="glass"] .card:hover{
  box-shadow:inset 0 1px 6px rgba(255,255,255,.72),inset 0 -1px 3px rgba(15,40,80,.09),0 10px 30px var(--card-shadow);
}
body[data-theme="glass"] .drawer{background:var(--drawer-bg)}
body[data-theme="glass"] .card::after,
body[data-theme="glass"] .theme-btn::after,
body[data-theme="glass"] .theme-menu::after,
body[data-theme="glass"] .drawer::after{
  content:"";position:absolute;inset:0;padding:1.25px;border-radius:inherit;pointer-events:none;
  background:linear-gradient(145deg,rgba(255,255,255,.95) 5%,rgba(239,255,255,.28) 32%,rgba(22,32,52,.14) 54%,rgba(190,220,255,.36) 71%,rgba(255,255,255,.92) 95%);
  -webkit-mask:linear-gradient(#000 0 0) content-box,linear-gradient(#000 0 0);
  -webkit-mask-composite:xor;mask-composite:exclude;
}
body[data-theme="glass"] .theme-btn{position:relative}
body[data-theme="glass"] .chip{background:rgba(255,255,255,.34);-webkit-backdrop-filter:blur(8px);backdrop-filter:blur(8px)}
body[data-theme="glass"] .chip.on{background:rgba(27,102,217,.86);box-shadow:inset 0 1px 1px rgba(255,255,255,.42),0 2px 9px rgba(27,102,217,.24)}
body[data-theme="glass"] .badge.src{box-shadow:inset 0 1px 1px rgba(255,255,255,.38)}
[hidden]{display:none!important}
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
.toolbar{position:sticky;top:0;z-index:20;background:var(--toolbar);backdrop-filter:blur(8px);border-top:1px solid var(--line);padding:14px 0 12px}
.tbar{display:flex;align-items:center;gap:16px;flex-wrap:wrap}
#q{flex:1 1 260px;min-width:220px;height:38px;padding:0 14px;border:1px solid var(--line);border-radius:999px;background:var(--card);color:var(--ink);font-size:14px;outline:none}
#q:focus{border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
#count{font-size:12px;color:var(--muted);white-space:nowrap}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px;align-items:center}
.chips .lbl{font-size:11px;letter-spacing:.14em;color:var(--muted);margin-right:2px}
.chip{appearance:none;border:1px solid var(--line);background:transparent;color:var(--muted);padding:4px 12px;border-radius:999px;font-size:12px;cursor:pointer;transition:all .15s;font-family:inherit}
.chip:hover{border-color:var(--accent);color:var(--accent)}
.chip.on{background:var(--accent);border-color:var(--accent);color:var(--on-accent)}
.chip .n{opacity:.78;margin-left:4px;font-size:11px}

/* grid */
main.wrap{padding-top:24px;padding-bottom:70px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:16px}
.card{position:relative;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px 14px;display:flex;flex-direction:column;gap:8px;cursor:pointer;transition:transform .15s ease,box-shadow .15s ease,border-color .15s}
.card:hover{transform:translateY(-2px);box-shadow:0 6px 18px var(--card-shadow);border-color:var(--card-hover)}
.card.pinned{border-color:var(--pinned-border);background:var(--pinned-bg)}
.card-top{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding-right:30px}
.badge{font-size:11px;padding:2px 8px;border-radius:999px;border:1px solid transparent;white-space:nowrap}
.badge.src{color:var(--on-accent)}
.badge.src-matt{background:var(--matt)}
.badge.src-pstack{background:var(--pstack)}
.badge.src-mine{background:var(--mine)}
.badge.src-builtin{background:var(--builtin)}
.badge.cat{background:var(--accent-soft);color:var(--accent);border-color:var(--accent-line)}
.badge.mode{font-size:11px;padding:2px 8px;border-radius:999px;border:1px solid var(--line);color:var(--muted)}
.badge.mode.auto{color:var(--auto);border-color:var(--auto-border);background:var(--auto-bg)}
.badge.mode.manual{color:var(--manual);border-color:var(--manual-border);background:var(--manual-bg)}
.badge.pinbadge{background:var(--pin-bg);color:var(--pin);border-color:var(--pin-border)}
.badge.proj{background:var(--proj-bg);color:var(--proj-fg);border-color:var(--proj-border)}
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
.pin.on{background:var(--pin-bg);border-color:var(--soft-border);color:var(--pin)}
@media (hover:none){.pin{opacity:1;pointer-events:auto}}
.pin svg{width:14px;height:14px;display:block}
.empty{padding:60px 0;text-align:center;color:var(--muted);font-size:14px;display:none}
footer{border-top:1px solid var(--line);padding:20px 0 40px;color:var(--muted);font-size:12px;line-height:1.9}
footer code{font-family:var(--mono);background:var(--accent-soft);padding:1px 5px;border-radius:4px}

/* drawer */
.modal{position:fixed;inset:0;z-index:60;display:none}
.modal.show{display:block}
.backdrop{position:absolute;inset:0;background:var(--backdrop)}
.drawer{position:absolute;top:0;right:0;height:100%;width:min(880px,100%);background:var(--paper);border-left:1px solid var(--line);display:flex;flex-direction:column;box-shadow:-12px 0 40px var(--drawer-shadow);animation:slidein .18s ease}
@keyframes slidein{from{transform:translateX(24px);opacity:.6}to{transform:translateX(0);opacity:1}}
.dhead{padding:18px 24px 12px;border-bottom:1px solid var(--line);background:var(--card)}
.dhead-top{display:flex;align-items:flex-start;justify-content:space-between;gap:12px}
.dhead h2{margin:8px 0 0;font-family:var(--mono);font-size:20px;font-weight:600;word-break:break-word}
.dhead .badges{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.dhead-actions{display:flex;gap:8px;align-items:center}
.iconbtn{border:1px solid var(--line);background:var(--card);color:var(--muted);border-radius:8px;height:32px;padding:0 10px;font-size:12px;cursor:pointer;font-family:inherit;display:inline-flex;align-items:center;gap:6px}
.iconbtn:hover{border-color:var(--accent);color:var(--accent)}
.iconbtn.on{background:var(--pin-bg);border-color:var(--soft-border);color:var(--pin)}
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
.md pre.code,.code{background:var(--code-bg);color:var(--code-fg);border-radius:10px;padding:14px 16px;overflow:auto;font-family:var(--mono);font-size:12px;line-height:1.6;margin:12px 0;white-space:pre}
.md pre.code code,.code code{background:transparent;padding:0;color:inherit;font-size:inherit}
.clang{font-size:10.5px;letter-spacing:.1em;color:var(--clang);margin-bottom:8px;text-transform:uppercase}
.md blockquote{margin:10px 0;padding:6px 14px;border-left:3px solid var(--accent);background:var(--accent-soft);color:var(--quote-fg);border-radius:0 8px 8px 0}
.md hr{border:none;border-top:1px solid var(--line);margin:18px 0}
.md .tblwrap{overflow:auto;margin:12px 0}
.md table{border-collapse:collapse;font-size:12.5px;min-width:50%}
.md th,.md td{border:1px solid var(--line);padding:6px 10px;text-align:left;vertical-align:top}
.md th{background:var(--accent-soft);font-weight:600}
.md a{color:var(--accent)}

/* files */
.files{display:grid;grid-template-columns:250px 1fr;gap:16px;align-items:start}
.flist{border:1px solid var(--line);border-radius:10px;background:var(--card);max-height:62vh;overflow:auto}
.fitem{display:flex;justify-content:space-between;gap:8px;padding:7px 12px;font-size:12px;cursor:pointer;border-bottom:1px solid var(--fitem-line);font-family:var(--mono);color:var(--ink)}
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
/* 右上角主题切换 */
.theme-box{position:fixed;top:16px;right:20px;z-index:60;font-family:inherit}
.theme-btn{display:flex;align-items:center;gap:8px;height:34px;padding:0 12px;border-radius:999px;border:1px solid var(--line);background:var(--card);color:var(--ink);box-shadow:0 2px 10px var(--card-shadow);cursor:pointer;font-size:12px;font-family:inherit}
.theme-btn:hover{border-color:var(--accent)}
.theme-dot{width:10px;height:10px;border-radius:50%;background:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
.theme-chev{opacity:.6;font-size:10px}
.theme-menu{position:absolute;right:0;top:40px;min-width:154px;padding:6px;border-radius:12px;border:1px solid var(--line);background:var(--card);box-shadow:0 10px 30px var(--drawer-shadow)}
.theme-opt{display:flex;align-items:center;gap:9px;width:100%;padding:7px 10px;border:0;border-radius:8px;background:transparent;color:var(--ink);font-size:12px;cursor:pointer;text-align:left;font-family:inherit}
.theme-opt:hover{background:var(--accent-soft)}
.theme-opt.on{background:var(--accent-soft);color:var(--accent);font-weight:600}
.theme-swatch{width:14px;height:14px;border-radius:50%;border:1px solid rgba(128,128,128,.35);flex:none}
@media (max-width:640px){
  .hero h1{font-size:32px}
  .hero{padding:36px 0 18px}
  .grid{grid-template-columns:1fr}
  .drawer{width:100%}
}
</style>
</head>
<body>
<div class="theme-box" id="themeBox">
  <button class="theme-btn" id="themeBtn" title="切换主题"><span class="theme-dot" id="themeDot"></span><span id="themeLabel">学院蓝</span><span class="theme-chev">▾</span></button>
  <div class="theme-menu" id="themeMenu" hidden></div>
</div>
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
  <div>数据源：mattpocock/skills（MIT）· backnotprop/pstack（MIT）· ~/.workbuddy/skills 自建 · WorkBuddy 内置。置顶由本地服务写入 pins.json，换浏览器/重生成不丢（离线时退回浏览器本地）：<button id="pinsExport" style="border:0;background:none;color:var(--accent,#0f62fe);cursor:pointer;padding:0;font:inherit;text-decoration:underline">导出置顶 pins.json</button> · <button id="pinsImport" style="border:0;background:none;color:var(--accent,#0f62fe);cursor:pointer;padding:0;font:inherit;text-decoration:underline">导入置顶</button><input type="file" id="pinsFile" accept=".json,application/json" hidden></div>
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
const PIN_STATE_KEY = 'skills-map-pins-state-v1';
const DEFAULT_PINS = __PINS__;
const SRC_CLASS = {'Matt Pocock':'src-matt','土豆姐 pstack':'src-pstack','我自建':'src-mine','WorkBuddy 自带':'src-builtin'};
const PIN_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 17v5"/><path d="M9 10.8V4h6v6.8l2 3.2H7l2-3.2z"/></svg>';
const PIN_SVG_FILL = '<svg viewBox="0 0 24 24" fill="currentColor" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 17v5"/><path d="M9 10.8V4h6v6.8l2 3.2H7l2-3.2z"/></svg>';

let pins = DEFAULT_PINS.slice();
try {
  const savedState = localStorage.getItem(PIN_STATE_KEY);
  if (savedState) {
    const obj = JSON.parse(savedState);
    if (Array.isArray(obj.pins)) pins = obj.pins;
  } else {
    const legacy = localStorage.getItem(PIN_KEY);
    if (legacy) {
      const arr = JSON.parse(legacy);
      if (Array.isArray(arr)) pins = arr;
    }
  }
} catch(e){ pins = DEFAULT_PINS.slice(); }
const state = { q:'', src:'全部', cat:'全部', mode:'全部', scope:'全部', proj:'全部' };
let current = null;
let currentTab = 'info';

function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function keyOf(d){ return d.src + '::' + d.name; }
function isPinned(d){ return pins.indexOf(keyOf(d)) !== -1; }
const PINS_API = 'http://127.0.0.1:8765/api/pins';
function syncPinsToServer(){
  try{ fetch(PINS_API, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({pins})}).catch(()=>{}); }catch(e){}
}
function loadServerPins(){
  try{
    fetch(PINS_API, {method:'GET'}).then(r=>r.ok?r.json():Promise.reject()).then(obj=>{
      if(obj && Array.isArray(obj.pins)){
        pins = obj.pins.map(String);
        try{ localStorage.setItem(PIN_STATE_KEY, JSON.stringify({pins, updatedAt: Date.now()})); }catch(e){}
        render();
      }
    }).catch(()=>{});
  }catch(e){}
}
function savePins(){ try { localStorage.setItem(PIN_STATE_KEY, JSON.stringify({pins, updatedAt: Date.now()})); } catch(e){} syncPinsToServer(); }
function togglePin(d){
  const k = keyOf(d);
  const i = pins.indexOf(k);
  if(i >= 0) pins.splice(i,1); else pins.unshift(k);
  savePins();
  render();
  if(current && keyOf(current) === k) syncPinButton();
}

/* 置顶跨端口/跨文件持久化：导出 pins.json 放到 skills-map/ 目录，重生成时自动作为默认置顶 */
document.getElementById('pinsExport').addEventListener('click', ()=>{
  const blob = new Blob([JSON.stringify({pins}, null, 2)], {type:'application/json'});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'pins.json';
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href), 1000);
});
const pinsFileEl = document.getElementById('pinsFile');
document.getElementById('pinsImport').addEventListener('click', ()=>pinsFileEl.click());
pinsFileEl.addEventListener('change', e=>{
  const f = e.target.files && e.target.files[0];
  if(!f) return;
  const fr = new FileReader();
  fr.onload = ()=>{
    try{
      const obj = JSON.parse(fr.result);
      const arr = Array.isArray(obj) ? obj : obj.pins;
      if(!Array.isArray(arr)) throw 0;
      pins = arr.map(String);
      savePins(); render();
      alert('已导入 ' + pins.length + ' 条置顶');
    }catch(err){ alert('pins.json 格式不对'); }
  };
  fr.readAsText(f);
});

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
  box.querySelectorAll('.chip').forEach(b=>b.remove());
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

const CHIP_META = {
  scope: {el:'scopeChips', values:['全部','全局','项目']},
  proj:  {el:'projChips',  values:['全部',...PROJS], labels:{'全部':'全部项目'}},
  src:   {el:'srcChips',   values:['全部',...SRCS]},
  cat:   {el:'catChips',   values:['全部',...CATS]},
  mode:  {el:'modeChips',  values:['全部','自动','手动']}
};
const CHIP_KEYS = ['scope','proj','src','cat','mode'];

function chipValue(d, key){
  if(key==='scope') return d.scope==='project' ? '项目' : '全局';
  if(key==='proj') return d.proj || '';
  return d[key];
}

function chipCountsFor(key){
  const base = DATA.filter(d=>matches(d, key));
  const counts = {};
  base.forEach(d=>{ const v=chipValue(d,key); if(v) counts[v]=(counts[v]||0)+1; });
  counts['全部'] = base.length;
  return counts;
}

function refreshChips(){
  // 两轮收敛：某个筛选值在其它条件下不再存在时，自动回到「全部」
  for(let pass=0; pass<2; pass++){
    CHIP_KEYS.forEach(key=>{
      if(key==='proj' && state.scope!=='项目'){ state.proj='全部'; return; }
      const counts = chipCountsFor(key);
      if(state[key]!=='全部' && !(counts[state[key]]>0)) state[key]='全部';
    });
  }
  CHIP_KEYS.forEach(key=>{
    const meta = CHIP_META[key];
    const box = document.getElementById(meta.el);
    if(key==='proj' && state.scope!=='项目'){
      box.style.display = 'none'; box.querySelectorAll('.chip').forEach(b=>b.remove()); return;
    }
    box.style.display = '';
    const counts = chipCountsFor(key);
    const visible = meta.values.filter(v=>v==='全部' || (counts[v]||0)>0);
    buildChips(meta.el, visible, key, counts, meta.labels);
  });
}

function matches(d, skip){
  if(skip!=='scope'){
    if(state.scope==='全局' && d.scope==='project') return false;
    if(state.scope==='项目' && d.scope!=='project') return false;
  }
  if(skip!=='proj' && state.scope==='项目' && state.proj!=='全部' && d.proj!==state.proj) return false;
  if(skip!=='src' && state.src!=='全部' && d.src!==state.src) return false;
  if(skip!=='cat' && state.cat!=='全部' && d.cat!==state.cat) return false;
  if(skip!=='mode' && state.mode!=='全部' && d.mode!==state.mode) return false;
  if(skip!=='q' && state.q){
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
  refreshChips();
  const list = DATA.filter(d=>matches(d)).sort((a,b)=>{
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

/* ---------- 主题切换 ---------- */
const THEMES = [
  {id:'classic',  name:'学院蓝',   swatch:'#1F5FD6'},
  {id:'midnight', name:'深空夜色', swatch:'#0F1724'},
  {id:'wabi',     name:'侘寂纸感', swatch:'#8A6A45'},
  {id:'dedao',    name:'得到橙',   swatch:'#FF6B00'},
  {id:'glass',    name:'通透玻璃', swatch:'linear-gradient(135deg,#BFE0FF,#E2D6FF 50%,#D2F2EA)'}
];
const THEME_KEY = 'skills-map-theme-v1';
function applyTheme(id){
  const t = THEMES.find(x=>x.id===id) || THEMES[0];
  document.body.dataset.theme = t.id;
  document.getElementById('themeLabel').textContent = t.name;
  document.getElementById('themeDot').style.background = t.swatch;
  try{ localStorage.setItem(THEME_KEY, t.id); }catch(e){}
  document.querySelectorAll('#themeMenu .theme-opt').forEach(b=>b.classList.toggle('on', b.dataset.id===t.id));
}
(function(){
  const btn = document.getElementById('themeBtn'), menu = document.getElementById('themeMenu');
  menu.innerHTML = THEMES.map(t=>`<button class="theme-opt" data-id="${t.id}"><span class="theme-swatch" style="background:${t.swatch}"></span>${t.name}</button>`).join('');
  menu.addEventListener('click', e=>{
    const b = e.target.closest('.theme-opt'); if(!b) return;
    applyTheme(b.dataset.id); menu.hidden = true;
  });
  btn.addEventListener('click', e=>{ e.stopPropagation(); menu.hidden = !menu.hidden; });
  document.addEventListener('click', e=>{ if(!e.target.closest('#themeBox')) menu.hidden = true; });
  let saved = 'classic';
  try{ saved = localStorage.getItem(THEME_KEY) || 'classic'; }catch(e){}
  applyTheme(saved);
})();

/* ---------- init ---------- */
document.getElementById('q').addEventListener('input', e=>{ state.q = e.target.value.trim(); render(); });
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
loadServerPins();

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

# 注意：__DATA__ 里嵌着技能源码（含 __PINS__ 等占位符），必须最后插入，
# 否则后续全局替换会把值插进 JSON 字符串，破坏脚本语法。
html = (html.replace("__CATS__", json.dumps(CATS, ensure_ascii=False))
            .replace("__SRCS__", json.dumps(SRCS, ensure_ascii=False))
            .replace("__PROJS__", json.dumps(PROJS, ensure_ascii=False))
            .replace("__PINS__", json.dumps(load_pins(), ensure_ascii=False))
            .replace("__DATA__", data_json))

open(OUT, "w", encoding="utf-8").write(html)
print("written:", OUT, "|", round(os.path.getsize(OUT) / 1024 / 1024, 2), "MB")
if args.open:
    import webbrowser
    webbrowser.open("file://" + os.path.abspath(OUT))
