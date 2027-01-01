#!/usr/bin/env python3
"""下载 Qwen4-35B-A3B 本机部署包需要的权重（HF 公开仓库，只用到标准库）。

用法（在 kit 目录里）：
    python fetch_weights.py --profile iq2            # 默认 iq2：主权重 + engram 表 + mmproj ≈ 33.2 GiB
    python fetch_weights.py --profile iq3            # 37.2 GiB
    python fetch_weights.py --profile iq2 --dest D:\\models
    python fetch_weights.py --profile iq2 --list     # 只打印清单
    python fetch_weights.py --profile iq2 --verify   # 只核对已有文件（大小 + sha256），不下载

国内可以设镜像：  set HF_ENDPOINT=https://hf-mirror.com   （PowerShell: $env:HF_ENDPOINT='https://hf-mirror.com'）

断点续传：下载中的文件写 <名字>.part；中断后重跑会从已下载字节继续。
下完会核对 sha256（--no-sha 可跳过，不建议）。
"""
from __future__ import annotations

import argparse
import hashlib
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from weights_manifest import files_for

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

HF = os.environ.get("HF_ENDPOINT", "https://huggingface.co").rstrip("/")
UA = "halcyon-8g-kit/1.0 (weight fetcher)"
CHUNK = 8 << 20


def url_for(item):
    return f"{HF}/{item['repo']}/resolve/main/{urllib.parse.quote(item['path'])}"


def human(n):
    for unit in ("B", "KiB", "MiB", "GiB"):
        if n < 1024 or unit == "GiB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{n} B"
        n /= 1024.0
    return f"{n:.1f} GiB"


def sha256_of(path, label=""):
    h = hashlib.sha256()
    done = 0
    total = os.path.getsize(path)
    t0 = time.time()
    with open(path, "rb") as f:
        while True:
            block = f.read(CHUNK)
            if not block:
                break
            h.update(block)
            done += len(block)
            if time.time() - t0 > 3:
                print(f"    sha256 {done / total * 100:5.1f}%", flush=True)
                t0 = time.time()
    return h.hexdigest()


def verify(path, item, do_sha=True):
    """返回 (ok, msg)。"""
    if not os.path.isfile(path):
        return False, "missing"
    size = os.path.getsize(path)
    if size != item["size"]:
        return False, f"size {size} != {item['size']}"
    if not do_sha:
        return True, "size ok (sha skipped)"
    digest = sha256_of(path, item["dest"])
    if digest != item["sha256"]:
        return False, f"sha256 {digest} != {item['sha256']}"
    return True, "size + sha256 ok"


def download(item, dest_root, do_sha=True):
    dest = os.path.join(dest_root, item["dest"])
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    part = dest + ".part"

    if os.path.isfile(dest) and os.path.getsize(dest) == item["size"]:
        ok, msg = verify(dest, item, do_sha)
        if ok:
            print(f"[skip] {item['dest']} — {msg}", flush=True)
            return True
        print(f"[bad ] {item['dest']} — {msg}; 重新下载", flush=True)
        os.remove(dest)

    have = os.path.getsize(part) if os.path.isfile(part) else 0
    if have > item["size"]:
        print(f"[warn] {part} 比目标还大，删掉重下", flush=True)
        os.remove(part)
        have = 0

    req = urllib.request.Request(url_for(item), headers={"User-Agent": UA})
    if have:
        req.add_header("Range", f"bytes={have}-")
        print(f"[resume] {item['dest']} 从 {human(have)} 继续", flush=True)
    else:
        print(f"[get ] {item['dest']} ({human(item['size'])}) ← {item['repo']}", flush=True)

    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            status = resp.status
            if status == 206:
                mode = "ab"
                if have == 0:
                    raise RuntimeError("服务器返回 206 但我们没有分片，重试")
            elif status == 200:
                mode = "wb"       # 服务器忽略了 Range，从头来
                have = 0
                if os.path.isfile(part):
                    os.remove(part)
            else:
                raise RuntimeError(f"HTTP {status}")
            done = have
            t0 = time.time()
            last = t0
            with open(part, mode) as f:
                while True:
                    block = resp.read(CHUNK)
                    if not block:
                        break
                    f.write(block)
                    done += len(block)
                    now = time.time()
                    if now - last > 5:
                        speed = (done - have) / max(now - t0, 1e-6)
                        print(f"    {item['dest']}: {done / item['size'] * 100:5.1f}%  "
                              f"{human(done)} / {human(item['size'])}  {human(speed)}/s", flush=True)
                        last = now
    except urllib.error.HTTPError as e:
        print(f"[fail] {item['dest']} — HTTP {e.code} {e.reason}  ({url_for(item)})", flush=True)
        return False
    except Exception as e:  # noqa: BLE001 — 网络错误种类多，报出来继续下一个
        print(f"[fail] {item['dest']} — {e!r}", flush=True)
        return False

    got = os.path.getsize(part)
    if got != item["size"]:
        print(f"[fail] {item['dest']} — 下完了但大小不对: {got} != {item['size']}（保留 .part，重跑会续传）",
              flush=True)
        return False
    if do_sha:
        digest = sha256_of(part, item["dest"])
        if digest != item["sha256"]:
            print(f"[fail] {item['dest']} — sha256 不对: {digest} != {item['sha256']}", flush=True)
            return False
    os.replace(part, dest)
    print(f"[ ok ] {item['dest']}  ({human(item['size'])})", flush=True)
    return True


def main():
    ap = argparse.ArgumentParser(description="Qwen4-35B-A3B 本机部署包的权重下载")
    ap.add_argument("--profile", default="iq2", choices=["iq2", "iq3", "all"])
    ap.add_argument("--dest", default=os.path.join(ROOT, "models"),
                    help="权重落地目录（默认 <仓库根>/models）")
    ap.add_argument("--list", action="store_true", help="只列清单，不下载")
    ap.add_argument("--verify", action="store_true", help="只核对已有文件，不下载")
    ap.add_argument("--no-sha", action="store_true", help="跳过 sha256 校验")
    args = ap.parse_args()

    items = files_for(args.profile)
    do_sha = not args.no_sha
    total = sum(i["size"] for i in items)
    print(f"profile={args.profile}  目标目录={args.dest}  合计 {human(total)}（{len(items)} 个文件）")
    for i in items:
        print(f"  {i['size']:>14}  {i['sha256'][:16]}…  {i['dest']}\n"
              f"                  ← {i['repo']}/{i['path']}   [{i['note']}]")
    if args.list:
        return 0

    if args.verify:
        bad = 0
        for i in items:
            dest = os.path.join(args.dest, i["dest"])
            ok, msg = verify(dest, i, do_sha)
            print(("[ok  ] " if ok else "[MISS] ") + i["dest"] + " — " + msg)
            bad += 0 if ok else 1
        print(f"verify: {len(items) - bad}/{len(items)} ok")
        return 0 if bad == 0 else 1

    failed = []
    for i in items:
        if not download(i, args.dest, do_sha):
            failed.append(i["dest"])
    if failed:
        print("\n失败的文件（重跑同一命令会续传）:")
        for f in failed:
            print("  " + f)
        return 1
    print(f"\n全部就绪 → {args.dest}\n下一步: python prepare.py --profile {args.profile}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
