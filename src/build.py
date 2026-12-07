#!/usr/bin/env python3
"""
build.py — 把 apps.json 渲染成一份可发布的年度软件盘点页面。

用法:
    python3 src/build.py \
        --data data/apps.json \
        --config config.json \
        --icons outputs/icons \
        -o outputs/index.html
"""

import argparse
import json
import os
import re
import datetime

# ---------------------------------------------------------------- 工具

CATEGORY_RULES = [
    ("AI 助手 & Agent", r"claude|chatgpt|copilot|cursor|windsurf|trae|devin|"
                        r"ollama|lm studio|perplexity|poe|kimi|doubao|豆包|"
                        r"qianwen|千问|通义|文心|智谱|minimax|agent|grok|"
                        r"muse|magpie|alma|mem|harness|opencode|zcode"),
    ("终端 & Shell", r"iterm|terminal|ghostty|kaku|warp|kitty|alacritty|"
                     r"hyper|tabby|otty|herdr|orca|rex|tern|lody|cromma|"
                     r"nexus|shell|wt"),
    ("编辑器 & IDE", r"xcode|goland|pycharm|intellij|webstorm|clion|rider|"
                     r"rubymine|phpstorm|datagrip|fleet|nova|sublime|"
                     r"bbedit|textmate|zed|android studio|vs ?code|code"),
    ("开发工具", r"docker|orbstack|postman|apifox|insomnia|dbeaver|"
                 r"sequel|tableplus|mongodb|redis|compass|navicat|"
                 r"github|gitlab|sourcetree|fork|tower|beyond compare|"
                 r"kaleidoscope|switchhosts|proxyman|charles|surge"),
    ("输入 & 效率", r"input|rime|squirrel|鼠须管|输入法|paste|clipboard|"
                    r"raycast|alfred|hammerspoon|bettertouchtool|"
                    r"keyboard maestro|magnet|rectangle|amethyst|"
                    r"cleanmymac|appcleaner|dropzone|mouser|snipaste|"
                    r"shottr|cleanshot"),
    ("网络 & 代理", r"clash|surge|shadowrocket|quantumult|stash|"
                    r"v2ray|sing-box|hiddify|flclash|bettbox|wireshark|"
                    r"tunnelblick|tailscale|zerotier|openvpn|wireguard"),
    ("笔记 & 写作", r"obsidian|notion|logseq|roam|craft|bear|ulysses|"
                    r"typora|marktext|siyuan|思源|anki|marginnote|"
                    r"xmind|mindnode|scrivener|zotero|readwise"),
    ("通讯 & 社交", r"wechat|微信|qq|telegram|discord|slack|feishu|飞书|"
                    r"lark|dingtalk|钉钉|zoom|tencent meeting|腾讯会议|"
                    r"teams|skype|whatsapp|line|signal|mattermost|"
                    r"wecom|企业微信"),
    ("影音 & 娱乐", r"music|spotify|netflix|iina|vlc|infuse|plex|"
                    r"downie|permute|handbrake|garageband|logic|"
                    r"final cut|imovie|davinci|obs|audacity|"
                    r"podcast|喜马拉雅|bilibili|哔哩|抖音|tiktok"),
    ("浏览器 & 系统", r"safari|chrome|edge|firefox|arc|brave|opera|"
                      r"quark|夸克|homebrew|testflight|app store|"
                      r"system|settings|preview|textedit|font book"),
]


def guess_category(name: str, bundle: str) -> str:
    hay = f"{name} {bundle}".lower()
    for cat, pat in CATEGORY_RULES:
        if re.search(pat, hay):
            return cat
    return "其他"


def fmt_size(mb: int) -> str:
    return f"{mb / 1024:.1f} GB" if mb >= 1024 else f"{mb} MB"


def icon_url(name: str) -> str | None:
    safe = name.replace("/", "_").replace(" ", "_")
    return f"icons/{safe}.png"


def esc(s: str) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


# ---------------------------------------------------------------- 主体

def build(data, cfg, icons_dir, out_path):
    descriptions = cfg.get("descriptions", {})
    manual_cats = cfg.get("categories", {})
    renaming = cfg.get("display_names", {})

    # 显示名（只影响展示，不影响 key）
    for a in data:
        a["label"] = renaming.get(a["name"], a["name"])

    # 归一化：应用名 -> 分类（配置里显式指定的优先）
    cat_of = {}
    for cat, names in manual_cats.items():
        for n in names:
            cat_of[n] = cat
    for a in data:
        if a["name"] not in cat_of:
            cat_of[a["name"]] = guess_category(a["name"], a.get("bundle", ""))

    # 只保留有图标文件的
    for a in data:
        ic = icon_url(a["name"])
        a["icon"] = ic if ic and os.path.exists(os.path.join(icons_dir, os.path.basename(ic))) else None

    total_mb = sum(a["size_mb"] for a in data)
    today = datetime.date.today()

    def months_since(d):
        if not d:
            return None
        try:
            dt = datetime.date.fromisoformat(d[:10])
        except ValueError:
            return None
        return (today.year - dt.year) * 12 + (today.month - dt.month)

    for a in data:
        a["_months"] = months_since(a.get("last_used"))

    alive = [a for a in data if a["_months"] is not None and a["_months"] <= 1]
    dormant = [a for a in data if a not in alive]
    alive.sort(key=lambda x: -x["size_mb"])
    dormant.sort(key=lambda x: (-(x["_months"] or 999), -x["size_mb"]))

    top10 = sorted(data, key=lambda x: -x["size_mb"])[:10]
    top10_mb = sum(a["size_mb"] for a in top10)

    # 分类聚合
    cats = {}
    for a in data:
        c = cat_of[a["name"]]
        cats.setdefault(c, []).append(a)
    cat_rows = sorted(
        ((c, len(v), sum(a["size_mb"] for a in v)) for c, v in cats.items()),
        key=lambda x: -x[2],
    )

    title = cfg.get("title", "我的年度软件盘点")
    author = cfg.get("author", "")
    year = cfg.get("year", today.year)

    # ---- 图标马赛克 ----
    # 排序方式默认按打开次数（越常用越靠前）。
    # use_count 是累计值，所以刚装不久就高频使用的应用会排在后面。
    sort_mode = cfg.get("mosaic_sort", "frequency")

    def freq(a):
        return a.get("use_count") if a.get("use_count") is not None else -1

    def recency(a):
        m = a.get("_months")
        return 999 if m is None else m

    if sort_mode == "recency":
        ordered = sorted(data, key=lambda a: (recency(a), -freq(a), a["label"]))
    elif sort_mode == "size":
        ordered = sorted(data, key=lambda a: (-a["size_mb"], a["label"]))
    else:  # frequency
        ordered = sorted(data, key=lambda a: (-freq(a), a["label"]))

    alive_names = {a["name"] for a in alive}

    mosaic = []
    for a in ordered:
        if not a["icon"]:
            continue
        cls = "live" if a["name"] in alive_names else "off"
        n = a.get("use_count")
        tip = f'{a["label"]} · 打开 {n} 次' if n is not None else a["label"]
        mosaic.append(f'<i class="t {cls}" title="{esc(tip)}" '
                      f'style="background-image:url({a["icon"]})"></i>')
    mosaic_html = "".join(mosaic)

    if mosaic_html:
        mosaic_section = f'''<section class="slide">
  <div class="reveal">
    <p class="claim" style="font-size:clamp(21px,3.2vw,28px);margin-bottom:34px">
      这是它们全部的样子
    </p>
    <div class="mosaic">{mosaic_html}</div>
    <div class="legend">
      <span>从左到右 = 打开次数从多到少</span>
      <span>亮的 <b>{len(alive)}</b> 个最近一个月用过</span>
      <span>灰的 <b>{len(dormant)}</b> 个更久没动</span>
    </div>
  </div>
</section>'''
    else:
        # 没有图标（例如用示例数据试跑）时不显示空白屏
        mosaic_section = ""

    # ---- Top 10 条形 ----
    max_mb = top10[0]["size_mb"] if top10 else 1
    bars = []
    for a in top10:
        pct = a["size_mb"] / max_mb * 100
        w = a["size_mb"] / total_mb * 100
        bars.append(f'''<div class="bar-row">
  <div class="bar-name">{esc(a["label"])}</div>
  <div class="bar-track"><i style="width:{pct:.1f}%"></i></div>
  <div class="bar-val">{fmt_size(a["size_mb"])}</div>
</div>''')
    bars_html = "".join(bars)

    # ---- 分类卡片 ----
    max_cat = cat_rows[0][2] if cat_rows else 1

    # 选一个能整除的分类列数，避免最后一行留空
    n_cats = len(cat_rows)
    cols = next((c for c in (5, 4, 3, 2, 1) if n_cats % c == 0), 3)

    cat_html = ""
    for c, n, mb in cat_rows:
        cat_html += f'''<div class="cat">
  <div class="cat-name">{esc(c)}</div>
  <div class="cat-num">{n}<span>个</span></div>
  <div class="cat-bar"><i style="width:{mb / max_cat * 100:.0f}%"></i></div>
  <div class="cat-mb">{fmt_size(mb)}</div>
</div>'''

    # ---- 全量清单（折叠） ----
    def app_line(a):
        d = descriptions.get(a["name"], "")
        ic = (f'<img src="{a["icon"]}" alt="" loading="lazy">' if a["icon"]
              else '<em class="noicon"></em>')
        ver = f'<code>{esc(a["version"])}</code>' if a["version"] else ""
        return (f'<li>{ic}<div class="al"><b>{esc(a["label"])}</b>{ver}'
                f'{f"<p>{esc(d)}</p>" if d else ""}</div>'
                f'<span>{fmt_size(a["size_mb"])}</span></li>')

    list_html = ""
    for c, n, mb in cat_rows:
        items = sorted(cats[c], key=lambda x: -x["size_mb"])
        list_html += (f'<h4>{esc(c)}<i>{n} 个 · {fmt_size(mb)}</i></h4>'
                      f'<ul>{"".join(app_line(a) for a in items)}</ul>')

    # ---- 观察：正文支持 {变量} 占位，便于复用 ----
    notes = cfg.get("notes", [])
    vars_ = {
        "total": len(data),
        "total_gb": f"{total_mb / 1024:.1f}",
        "alive": len(alive),
        "dormant": len(dormant),
        "alive_gb": f"{sum(x['size_mb'] for x in alive) / 1024:.1f}",
        "dormant_gb": f"{(total_mb - sum(x['size_mb'] for x in alive)) / 1024:.1f}",
        "top10_gb": f"{top10_mb / 1024:.1f}",
        "top10_pct": f"{top10_mb / total_mb * 100:.0f}",
        "biggest_cat": cat_rows[0][0] if cat_rows else "",
        "biggest_cat_n": cat_rows[0][1] if cat_rows else 0,
        "biggest_cat_gb": f"{cat_rows[0][2] / 1024:.1f}" if cat_rows else "0",
        "terminal_n": len(cats.get("终端 & Shell", [])),
    }

    def fill(s: str) -> str:
        try:
            return s.format(**vars_)
        except (KeyError, IndexError):
            return s

    notes_html = "".join(
        f'<section class="note"><h3>{esc(fill(n["title"]))}</h3>{fill(n["body"])}</section>'
        for n in notes
    )

    html = f'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<style>
*{{margin:0;padding:0;box-sizing:border-box}}
:root{{
  --bg:#07080b; --sur:#0e1015; --sur2:#151821; --line:#1d212c;
  --fg:#f2f4f8; --dim:#98a0b3; --dim2:#5e6577;
  --a1:#6d8cff; --a2:#b07cff;
  --tile:rgba(255,255,255,.07);
  --ring:rgba(255,255,255,.09);
  --max:760px;
}}
@media (prefers-color-scheme:light){{
  :root{{--bg:#fcfcfd;--sur:#fff;--sur2:#f3f4f8;--line:#e6e8ef;
    --fg:#0b0d12;--dim:#5b6273;--dim2:#8d94a6;--a1:#3050e8;--a2:#8030e8;
    --tile:rgba(0,0,0,.035);
    --ring:rgba(0,0,0,.07)}}
}}
html{{scroll-behavior:smooth}}
body{{
  background:var(--bg);color:var(--fg);
  font:16px/1.7 -apple-system,BlinkMacSystemFont,"SF Pro SC","PingFang SC",
       "Helvetica Neue",Inter,sans-serif;
  -webkit-font-smoothing:antialiased;
}}
#prog{{position:fixed;top:0;left:0;height:2px;width:0;
  background:linear-gradient(90deg,var(--a1),var(--a2));z-index:99;
  transition:width .1s linear}}
.wrap{{max-width:var(--max);margin:0 auto;padding:0 24px}}

/* ---------- 分屏 ---------- */
.slide{{
  min-height:100vh;display:flex;flex-direction:column;
  justify-content:center;padding:96px 0;position:relative;
}}
.slide.tight{{min-height:auto;padding:72px 0}}

/* 淡入用纯 CSS 滚动驱动动画：不支持时内容照常可见，绝不会出现空白 */
.reveal{{opacity:1;transform:none}}
@supports (animation-timeline: view()){{
  @media (prefers-reduced-motion: no-preference){{
    .reveal{{
      animation: rise linear both;
      animation-timeline: view();
      animation-range: entry 5% entry 55%;
    }}
  }}
}}
@keyframes rise{{
  from{{opacity:0;transform:translateY(24px)}}
  to{{opacity:1;transform:none}}
}}

/* ---------- 封面 ---------- */
.kick{{font-size:12px;letter-spacing:.22em;text-transform:uppercase;
  color:var(--a1);font-weight:650;margin-bottom:26px}}
.mega{{font-size:clamp(88px,23vw,220px);line-height:.86;font-weight:800;
  letter-spacing:-.045em;font-variant-numeric:tabular-nums;
  background:linear-gradient(160deg,var(--fg) 30%,var(--a1) 75%,var(--a2));
  -webkit-background-clip:text;background-clip:text;color:transparent}}
.mega-sub{{font-size:clamp(20px,3.4vw,30px);font-weight:640;letter-spacing:-.02em;
  margin-top:6px;color:var(--dim)}}
.mega-line{{margin-top:38px;font-size:17px;color:var(--dim);max-width:530px}}
.scrollcue{{margin-top:56px;font-size:12px;color:var(--dim2);
  letter-spacing:.14em;text-transform:uppercase}}

/* ---------- 大字陈述 ---------- */
.claim{{font-size:clamp(26px,4.6vw,42px);line-height:1.32;font-weight:700;
  letter-spacing:-.025em;max-width:660px}}
.claim em{{font-style:normal;
  background:linear-gradient(100deg,var(--a1),var(--a2));
  -webkit-background-clip:text;background-clip:text;color:transparent}}
.claim small{{display:block;font-size:16px;font-weight:400;color:var(--dim);
  letter-spacing:0;line-height:1.75;margin-top:26px;max-width:520px}}

/* ---------- 图标马赛克 ---------- */
.mosaic{{display:flex;flex-wrap:wrap;gap:9px;margin:8px 0 30px;
  max-width:660px}}
/* 每个格子垫一层极淡的底 + 一道细描边：
   让深色、透明背景的 Logo 也能看出轮廓 */
.t{{width:44px;height:44px;border-radius:11px;background-size:contain;
  background-repeat:no-repeat;background-position:center;display:block;
  background-color:var(--tile);
  box-shadow:inset 0 0 0 1px var(--ring);
  transition:transform .25s,opacity .25s,filter .25s}}
.t.live{{box-shadow:0 2px 10px rgba(0,0,0,.35),inset 0 0 0 1px var(--ring)}}
/* 沉睡的图标要淡，但不能淡到看不出是什么 */
.t.off{{opacity:.34;filter:saturate(.25) brightness(.8)}}
.t:hover{{transform:scale(1.16);opacity:1;filter:none;z-index:2}}
.legend{{display:flex;gap:26px;font-size:13px;color:var(--dim2);
  flex-wrap:wrap}}
.legend b{{color:var(--fg);font-weight:650}}

/* ---------- 条形榜 ---------- */
.bars{{margin:6px 0 0}}
.bar-row{{display:grid;grid-template-columns:1fr 2.1fr auto;
  align-items:center;gap:16px;padding:7px 0}}
.bar-name{{font-size:13.5px;font-weight:560;color:var(--fg);
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.bar-track{{height:7px;background:var(--sur2);border-radius:4px;overflow:hidden}}
.bar-track i{{display:block;height:100%;border-radius:4px;
  background:linear-gradient(90deg,var(--a1),var(--a2))}}
.bar-val{{font-size:12px;color:var(--dim2);font-variant-numeric:tabular-nums;
  text-align:right;min-width:56px}}

/* ---------- 分类 ---------- */
.cats{{display:grid;gap:2px;background:var(--sur);
  border:1px solid var(--line);border-radius:12px;overflow:hidden;
  margin-top:8px;grid-template-columns:repeat(var(--cols),1fr)}}
@media(max-width:760px){{.cats{{grid-template-columns:repeat(2,1fr)}}}}
.cat{{background:var(--sur);padding:16px 17px;border:1px solid var(--line);
  border-radius:2px}}
.cat-name{{font-size:12px;color:var(--dim);margin-bottom:10px;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.cat-num{{font-size:23px;font-weight:740;letter-spacing:-.02em;
  font-variant-numeric:tabular-nums;line-height:1}}
.cat-num span{{font-size:12px;font-weight:500;color:var(--dim2);margin-left:3px}}
.cat-bar{{height:2px;background:var(--sur2);border-radius:1px;margin:11px 0 8px;
  overflow:hidden}}
.cat-bar i{{display:block;height:100%;
  background:linear-gradient(90deg,var(--a1),var(--a2))}}
.cat-mb{{font-size:11px;color:var(--dim2);font-variant-numeric:tabular-nums}}

/* ---------- 观察 ---------- */
.note{{margin:0 0 46px;max-width:600px}}
.note h3{{font-size:19px;font-weight:680;letter-spacing:-.015em;margin-bottom:12px}}
.note p{{font-size:15.5px;color:var(--dim);line-height:1.8;margin-bottom:12px}}
.note p:last-child{{margin-bottom:0}}
.note b{{color:var(--fg);font-weight:620}}
.note blockquote{{border-left:2px solid var(--a1);padding-left:16px;
  margin:18px 0;color:var(--dim);font-size:15.5px}}

/* ---------- 折叠清单 ---------- */
details{{margin-top:16px;border-top:1px solid var(--line)}}
summary{{list-style:none;cursor:pointer;padding:26px 0;font-size:15px;
  font-weight:620;color:var(--fg);display:flex;align-items:center;gap:12px}}
summary::-webkit-details-marker{{display:none}}
summary::after{{content:"展开";font-size:11px;font-weight:500;color:var(--dim2);
  border:1px solid var(--line);padding:3px 9px;border-radius:20px;
  margin-left:auto;transition:.2s}}
details[open] summary::after{{content:"收起"}}
summary:hover::after{{border-color:var(--a1);color:var(--a1)}}
h4{{font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:var(--dim2);
  font-weight:600;margin:30px 0 12px;display:flex;align-items:baseline;gap:10px}}
h4 i{{font-style:normal;letter-spacing:0;text-transform:none;font-size:11px;
  color:var(--dim2);opacity:.75}}
ul{{list-style:none}}
li{{display:flex;align-items:center;gap:12px;padding:8px 6px;border-radius:8px}}
li:hover{{background:var(--sur)}}
li img,li .noicon{{width:26px;height:26px;border-radius:7px;flex:0 0 26px;
  object-fit:contain}}
li .noicon{{background:var(--sur2)}}
.al{{flex:1;min-width:0;display:flex;align-items:baseline;gap:8px;flex-wrap:wrap}}
.al b{{font-size:13.5px;font-weight:580}}
.al code{{font-size:10.5px;color:var(--dim2);font-family:ui-monospace,Menlo,monospace;
  background:var(--sur2);padding:1px 5px;border-radius:4px}}
.al p{{font-size:12px;color:var(--dim2);width:100%;margin:1px 0 0;line-height:1.5}}
li>span{{font-size:11px;color:var(--dim2);font-variant-numeric:tabular-nums;
  white-space:nowrap}}

/* ---------- 页脚 ---------- */
footer{{padding:60px 0 100px;border-top:1px solid var(--line);
  font-size:12.5px;color:var(--dim2);line-height:2}}
footer code{{font-family:ui-monospace,Menlo,monospace;font-size:11.5px;
  background:var(--sur2);padding:1px 5px;border-radius:4px}}

@media(max-width:600px){{
  .t{{width:37px;height:37px;border-radius:9px}}
  .mosaic{{gap:7px}}
  .slide{{padding:64px 0}}
  .bar-row{{grid-template-columns:1fr 1.4fr auto;gap:10px}}
}}
@media(prefers-reduced-motion:reduce){{
  .reveal{{opacity:1;transform:none;transition:none}}
}}
</style>
</head>
<body>
<div id="prog"></div>

<div class="wrap">

<!-- 1 封面 -->
<section class="slide">
  <div class="reveal">
    <div class="kick">{esc(year)} · Annual Review</div>
    <div class="mega">{len(data)}</div>
    <div class="mega-sub">个应用</div>
    <p class="mega-line">把 <code>/Applications</code> 翻了一遍。{fmt_size(total_mb)}，
      每一个都记下了版本、体积和最后一次打开的时间。</p>
    <div class="scrollcue">往下看 ↓</div>
  </div>
</section>

<!-- 2 结论 -->
<section class="slide">
  <div class="reveal">
    <p class="claim">其中只有 <em>{len(alive)} 个</em>，这一个月里打开过。
      <small>剩下 {len(dormant)} 个安静地占着
        {fmt_size(total_mb - sum(a["size_mb"] for a in alive))}。</small>
    </p>
  </div>
</section>

<!-- 3 马赛克（没有图标时整屏隐藏） -->
{mosaic_section}

<!-- 4 体积 -->
<section class="slide">
  <div class="reveal">
    <p class="claim">前十个，吃掉<em>{top10_mb / total_mb * 100:.0f}% 的硬盘</em>。
      <small>合计 {fmt_size(top10_mb)}，占全部的 {top10_mb / total_mb * 100:.0f}%。
        剩下 {len(data) - 10} 个分另外 {100 - top10_mb / total_mb * 100:.0f}%。</small>
    </p>
    <div class="bars">{bars_html}</div>
  </div>
</section>

<!-- 5 分类 -->
<section class="slide">
  <div class="reveal">
    <p class="claim" style="font-size:clamp(21px,3.2vw,28px);margin-bottom:26px">
      分进十个抽屉
    </p>
    <div class="cats" style="--cols:{cols}">{cat_html}</div>
  </div>
</section>

<!-- 6 观察 -->
<section class="slide tight">
  <div class="reveal">
    {notes_html}
  </div>
</section>

<!-- 7 全量清单 -->
<section class="slide tight">
  <div class="reveal">
    <p class="claim" style="font-size:clamp(21px,3.2vw,28px)">全量清单</p>
    <details>
      <summary>{len(data)} 个应用 · {fmt_size(total_mb)} · 按类别与体积</summary>
      {list_html}
    </details>
  </div>
</section>

<footer>
  <p>采集于 {today.isoformat()} ｜ {esc(author) if author else ""}</p>
  <p>体积为 <code>du -sm</code>，版本取自 <code>CFBundleShortVersionString</code>，
    "最后使用"来自 Spotlight 的 <code>kMDItemLastUsedDate</code>。
    系统无记录的条目归入沉睡组。</p>
</footer>

</div>

<script>
// 滚动进度
const prog = document.getElementById('prog');
addEventListener('scroll', () => {{
  const h = document.documentElement;
  const p = h.scrollTop / (h.scrollHeight - h.clientHeight) * 100;
  prog.style.width = p + '%';
}}, {{passive: true}});

// 淡入交给 CSS（animation-timeline: view()），这里不再干预元素可见性
</script>
</body>
</html>'''

    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w") as f:
        f.write(html)
    print(f"wrote {out_path}  ({len(html) / 1024:.0f} KB)")


def build_markdown(data, cfg, icons_dir, out_path):
    """生成一份 Markdown 版清单，方便贴进博客或纯文本场合。"""
    descriptions = cfg.get("descriptions", {})
    renaming = cfg.get("display_names", {})
    manual_cats = cfg.get("categories", {})

    cat_of = {}
    for cat, names in manual_cats.items():
        for n in names:
            cat_of[n] = cat
    for a in data:
        cat_of.setdefault(a["name"],
                          guess_category(a["name"], a.get("bundle", "")))
        a["label"] = renaming.get(a["name"], a["name"])

    total_mb = sum(a["size_mb"] for a in data)
    alive = [a for a in data if a["last_used"] and a["last_used"] >= "2026-12"]

    cats = {}
    for a in data:
        cats.setdefault(cat_of[a["name"]], []).append(a)

    L = []
    L.append(f"# {cfg.get('title', '年度软件盘点')}\n")
    L.append(f"> 共 **{len(data)}** 个应用，合计 **{total_mb / 1024:.1f} GB**。"
             f"采集于 {datetime.date.today().isoformat()}。  ")
    L.append('> "最后使用"取自 Spotlight `kMDItemLastUsedDate`，'
             "空值表示系统无记录。\n")
    L.append("---\n")

    for cat in sorted(cats, key=lambda c: -sum(a["size_mb"] for a in cats[c])):
        items = sorted(cats[cat], key=lambda a: -a["size_mb"])
        mb = sum(a["size_mb"] for a in items)
        L.append(f"## {cat}　{len(items)} 个 · {fmt_size(mb)}\n")
        L.append("| | 应用 | 版本 | 体积 | 最后使用 | 说明 |")
        L.append("|---|---|---|---|---|---|")
        for a in items:
            ic = a.get("icon") or ""
            mark = f"![{a['label']}]({ic})" if ic else ""
            L.append(f"| {mark} | **{a['label']}** | `{a['version'] or '—'}` | "
                     f"{fmt_size(a['size_mb'])} | {a['last_used'] or '—'} | "
                     f"{descriptions.get(a['name'], '')} |")
        L.append("")

    L.append(f"---\n\n**最近一个月用过：{len(alive)} 个**　"
             f"**沉睡：{len(data) - len(alive)} 个**\n")

    with open(out_path, "w") as f:
        f.write("\n".join(L))
    print(f"wrote {out_path}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/apps.json")
    ap.add_argument("--config", default="config.json")
    ap.add_argument("--icons", default="outputs/icons")
    ap.add_argument("-o", "--output", default="outputs/index.html")
    ap.add_argument("--markdown", default=None,
                    help="另外生成一份 Markdown 清单到这个路径")
    args = ap.parse_args()

    data = json.load(open(args.data))
    cfg = {}
    if os.path.exists(args.config):
        cfg = json.load(open(args.config))

    build(data, cfg, args.icons, args.output)

    if args.markdown:
        build_markdown(data, cfg, args.icons, args.markdown)


if __name__ == "__main__":
    main()
