#!/usr/bin/env python3
"""
collect.py — 扫描 macOS 本机已安装的 App，输出结构化 JSON。

用法:
    python3 src/collect.py -o data/apps.json

输出字段:
    dir         .app 目录名
    name        显示名（CFBundleDisplayName > CFBundleName > 目录名）
    bundle      CFBundleIdentifier
    version     CFBundleShortVersionString
    size_mb     du -sm
    last_used   kMDItemLastUsedDate (YYYY-MM-DD)，空串表示系统无记录
    added       kMDItemDateAdded (YYYY-MM-DD)
    mas         是否来自 Mac App Store
    icon        icons/<name>.png 相对路径，无图标为 null
"""

import argparse
import json
import os
import plistlib
import subprocess
import sys

# macOS 上 Safari 等系统应用是符号链接，du 会得到 0
SYMLINK_REAL = {
    "Safari.app": "/System/Volumes/Preboot/Cryptexes/App/System/Applications/Safari.app",
}

# iOS 应用移植到 Mac 后，真正的 Info.plist 藏在 .app/Wrapper/<Xxx>.app 里。
# 注意：Wrapper 直接在 .app 下，不在 Contents 下。
WRAPPER_CANDIDATES = (
    "Wrapper/Runner.app",
    "Wrapper/discover.app",
    "Wrapper/Jiaobei.app",
)

SKIP_DIRS = {"Utilities"}  # 目录，不是 .app


def mdls(path: str, attr: str) -> str:
    """读 Spotlight 元数据，取日期部分。"""
    try:
        out = subprocess.run(
            ["mdls", "-raw", "-name", attr, path],
            capture_output=True, text=True, timeout=10,
        ).stdout.strip()
    except Exception:
        return ""
    if not out or out == "(null)":
        return ""
    return out[:10]  # "2026-12-07 07:06:32 +0000" -> "2026-12-07"


def use_count(path: str) -> int | None:
    """打开次数。Spotlight 不一定有记录，没有就返回 None。"""
    try:
        out = subprocess.run(
            ["mdls", "-raw", "-name", "kMDItemUseCount", path],
            capture_output=True, text=True, timeout=10,
        ).stdout.strip()
        return int(out)
    except Exception:
        return None


def wrapper_dirs(app_dir: str) -> list[str]:
    """列出 .app/Wrapper 下的内层 .app。iOS 移植应用用这个结构。"""
    base = os.path.join(app_dir, "Wrapper")
    if not os.path.isdir(base):
        return []
    return [
        os.path.join(base, d)
        for d in sorted(os.listdir(base))
        if d.endswith(".app") and os.path.isdir(os.path.join(base, d))
    ]


def read_plist(app_dir: str) -> dict:
    candidates = [os.path.join(app_dir, "Contents", "Info.plist")]
    for w in wrapper_dirs(app_dir):
        candidates.append(os.path.join(w, "Info.plist"))
    for p in candidates:
        if os.path.exists(p):
            try:
                return plistlib.load(open(p, "rb"))
            except Exception:
                continue
    return {}


def du_mb(path: str) -> int:
    if path in SYMLINK_REAL:
        path = SYMLINK_REAL[path]
    try:
        out = subprocess.run(
            ["du", "-sm", path], capture_output=True, text=True, timeout=30
        ).stdout
        return int(out.split()[0])
    except Exception:
        return 0


def extract_icon(app_dir: str, out_dir: str, name: str) -> str | None:
    """把 .icns 转成 256px PNG。返回相对路径或 None。"""
    os.makedirs(out_dir, exist_ok=True)
    safe = name.replace("/", "_").replace(" ", "_")
    dest = os.path.join(out_dir, f"{safe}.png")
    if os.path.exists(dest):
        return f"icons/{safe}.png"

    info = read_plist(app_dir)
    icns = None

    ic = info.get("CFBundleIconFile")
    if ic:
        for cand in (
            os.path.join(app_dir, "Contents", "Resources", ic),
            os.path.join(app_dir, "Contents", "Resources", ic + ".icns"),
        ):
            if os.path.exists(cand):
                icns = cand
                break

    if not icns:
        res = os.path.join(app_dir, "Contents", "Resources")
        if os.path.isdir(res):
            found = sorted(f for f in os.listdir(res) if f.endswith(".icns"))
            if found:
                icns = os.path.join(res, found[0])

    # iOS wrapper 应用：用 Wrapper 内层 .app 里的 AppIcon PNG
    if not icns:
        for base in wrapper_dirs(app_dir):
            for f in os.listdir(base):
                if f.startswith("AppIcon") and f.endswith(".png"):
                    src = os.path.join(base, f)
                    # iOS 的 PNG 是 CgBI 变体，浏览器解码不了，
                    # 统一用 sips 重新编码成标准 PNG
                    r = subprocess.run(
                        ["sips", "-s", "format", "png", "-Z", "256",
                         src, "--out", dest],
                        capture_output=True, timeout=30,
                    )
                    if r.returncode == 0 and os.path.exists(dest):
                        return f"icons/{safe}.png"

    if not icns:
        return None

    try:
        r = subprocess.run(
            ["sips", "-s", "format", "png", "-Z", "256", icns, "--out", dest],
            capture_output=True, timeout=30,
        )
        if r.returncode == 0 and os.path.exists(dest):
            return f"icons/{safe}.png"
    except Exception:
        pass
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apps", default="/Applications", help="扫描目录")
    ap.add_argument("-o", "--output", default="data/apps.json")
    ap.add_argument("--icons", default="outputs/icons", help="图标输出目录")
    ap.add_argument("--cdp", default=None, help="CDP 数据（可选）")
    args = ap.parse_args()

    rows = []
    for entry in sorted(os.listdir(args.apps)):
        if not entry.endswith(".app"):
            continue
        full = os.path.join(args.apps, entry)
        if not os.path.isdir(full):
            continue

        info = read_plist(full)
        if not info:
            # 空壳目录（无 Info.plist），不是有效应用
            print(f"  skip {entry} (no Info.plist)", file=sys.stderr)
            continue
        name = (
            info.get("CFBundleDisplayName")
            or info.get("CFBundleName")
            or entry[:-4]
        )

        row = {
            "dir": entry,
            "name": name,
            "bundle": info.get("CFBundleIdentifier", ""),
            "version": info.get("CFBundleShortVersionString", ""),
            "size_mb": du_mb(full),
            "last_used": mdls(full, "kMDItemLastUsedDate"),
            "use_count": use_count(full),
            "added": mdls(full, "kMDItemDateAdded"),
            "mas": os.path.isdir(os.path.join(full, "Contents", "_MASReceipt")),
            "icon": extract_icon(full, args.icons, name),
        }
        rows.append(row)
        print(f"  {name:32} {row['size_mb']:>5} MB  {row['last_used'] or '—'}",
              file=sys.stderr)

    os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
    json.dump(rows, open(args.output, "w"), ensure_ascii=False, indent=1)
    total = sum(r["size_mb"] for r in rows) / 1024
    print(f"\n{len(rows)} apps, {total:.1f} GB -> {args.output}", file=sys.stderr)


if __name__ == "__main__":
    main()
