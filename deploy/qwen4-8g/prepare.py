#!/usr/bin/env python3
"""准备 Windows 上的 Qwen4-8G 部署（在 halcyon fork 仓库根目录下运行本脚本）：

    python deploy\\qwen4-8g\\prepare.py --profile iq2

做三件事：
  1) 核对权重（models\\ 下，按 weights_manifest.py 的大小）
  2) 抽 tokenizer —— 直接调上游的 terminal\\tools\\strata_tokenizer.py --gguf ... --out runtime
  3) 渲染 config\\strata-qwen4-8g-<profile>.json（@HOME@ → 仓库根，@MODELS@ → 权重目录）
     并写 config\\models_dir.txt，和上游 render-config.py 用同一个约定。

为什么不用 render-config.py 来渲染：它把 @HOME@ 换成 os.path.abspath() 的 Windows 反斜杠路径，
直接塞进 JSON 字符串里会出现 \\U / \\x 之类非法转义（json.loads 报错）。我们的模板渲染用 /。
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from weights_manifest import files_for

ROOT = Path(__file__).resolve().parents[2]     # deploy/qwen4-8g/prepare.py → 仓库根


def fail(msg):
    print("[error] " + msg, file=sys.stderr)
    raise SystemExit(2)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="iq2", choices=["iq2", "iq3"])
    ap.add_argument("--models", default=None, help="权重目录（默认 <仓库根>/models）")
    args = ap.parse_args()

    models = Path(args.models).resolve() if args.models else ROOT / "models"
    tools = ROOT / "terminal" / "tools" / "strata_tokenizer.py"
    if not tools.is_file():
        fail(f"缺上游工具 {tools} —— 先把 Skyrayss/halcyon v0.2.0 (e444232) clone 下来、git apply patches\\0001-halcyon-v020-win-msvc-ple-direct.patch，"
             "再把本仓库的 config/ 与 deploy/ 拷进 clone 根，并在 clone 根运行本脚本")

    # 1) 权重
    items = files_for(args.profile)
    missing = [i["dest"] for i in items if not (models / i["dest"]).is_file()
               or (models / i["dest"]).stat().st_size != i["size"]]
    if missing:
        fail("权重不全（%s）：%s\n先运行：python deploy\\qwen4-8g\\fetch_weights.py --profile %s"
             % (models, ", ".join(missing), args.profile))

    model_path = models / next(i["dest"] for i in items if i["dest"].startswith("sc117/"))

    # 2) 专家画像样例 → runtime（引擎会在答案后写回它）
    runtime = ROOT / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    sample = ROOT / "terminal" / "data" / "profiles" / "qwen4exp-40x256.prof"
    prof = runtime / "qwen4exp-40x256.prof"
    if not sample.is_file():
        fail(f"缺专家画像样例 {sample}")
    if not prof.is_file():
        prof.write_bytes(sample.read_bytes())
        print(f"专家画像：拷贝样例 → {prof}")
    else:
        print(f"专家画像：已有 {prof}（引擎自己会更新）")

    # 3) tokenizer（上游 CLI 写 runtime\tokenizer\<files>）
    tok_dir = runtime / "tokenizer"
    if not (tok_dir / "vocab.json").is_file():
        print("抽 tokenizer:", model_path.name)
        subprocess.run([sys.executable, str(tools), "--gguf", str(model_path), "--out", str(runtime)],
                       check=True)
    else:
        print(f"tokenizer：已有 {tok_dir}")

    # 4) 渲染配置（与上游 render-config.py 的约定一致；见文件头说明）
    tpl = ROOT / "config" / f"strata-qwen4-8g-{args.profile}.json.tpl"
    if not tpl.is_file():
        fail(f"缺模板 {tpl}")
    text = tpl.read_text(encoding="utf-8")
    text = text.replace("@HOME@", ROOT.as_posix()).replace("@MODELS@", models.as_posix())
    if "@HOME@" in text or "@MODELS@" in text:
        fail("模板占位符没替换干净")
    out = ROOT / "config" / f"strata-qwen4-8g-{args.profile}.json"
    out.write_text(text, encoding="utf-8")
    json.loads(text)
    (ROOT / "config" / "models_dir.txt").write_text(models.as_posix() + "\n", encoding="utf-8")

    cfg = json.loads(text)
    argslist = cfg["args"]

    def argval(flag):
        return argslist[argslist.index(flag) + 1]

    print("\n配置已写:", out)
    for name, p in {
        "exe": Path(cfg["exe"]),
        "model": Path(argval("--model")),
        "ple-gguf": Path(argval("--ple-gguf")),
        "expert-profile": Path(argval("--expert-profile")),
        "draft-vocab-file": Path(argval("--draft-vocab-file")),
        "tokenizer": Path(cfg["tokenizer"]) / "vocab.json",
        "vision.mmproj": Path(cfg["vision"]["mmproj"]),
    }.items():
        print(("  [ok  ] " if p.exists() else "  [缺  ] ") + f"{name:<16} {p}")
    print("\n下一步: powershell -ExecutionPolicy Bypass -File deploy\\qwen4-8g\\start.ps1 -Profile " + args.profile)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
