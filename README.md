# Qwen4-35B-A3B on 8 GB VRAM — Windows deployment

Deployment notes, a Windows/MSVC patch, a tuned config, a weights manifest and a few scripts for running
**Qwen4-35B-A3B** on an 8 GB laptop GPU under **Windows**, with the
[Halcyon](https://github.com/Skyrayss/halcyon) v0.2.0 engine.

> **The engine is not in this repository.** Halcyon v0.2.0 (`e444232`) is upstream — a fork of
> [Niko1221/Strata](https://github.com/Niko1221/Strata) + [PolyStrata](https://github.com/simplexai-labs/PolyStrata),
> MIT + Apache-2.0. Clone it, apply `patches/0001-halcyon-v020-win-msvc-ple-direct.patch`, copy `config/` and
> `deploy/qwen4-8g/` into the clone, then build and run. Nothing here rewrites engine code: the patch is
> 3 files, +20 lines.

**Measured on**: NVIDIA RTX 4060 Laptop **8 GB** (sm_89, Windows WDDM) · Intel i5-13500HX · 15.7 GB usable RAM ·
Windows 11 · MSVC 19.44 · CUDA 12.9 · **512K context**, KV `nvfp4`.

## What is here

| path | what |
|---|---|
| `patches/0001-halcyon-v020-win-msvc-ple-direct.patch` | 3 files, +20 lines: `_putenv_s` shim, `_fseeki64`, drop the extra `--ple-direct` mmap on Windows |
| `config/strata-qwen4-8g-iq2.json.tpl` / `…-iq3.json.tpl` | measured config: 81 engine flags + 57 `STRATA_*` env vars, `@HOME@` / `@MODELS@` placeholders |
| `deploy/qwen4-8g/weights_manifest.py` | Hugging Face repo + path + size + sha256 for the three weight files (and why shard 2 is not downloaded) |
| `deploy/qwen4-8g/build-engine.ps1` | MSVC + CUDA + Ninja build, `-Arch 86/89/120` |
| `deploy/qwen4-8g/fetch_weights.py` | resumable download + sha256 |
| `deploy/qwen4-8g/prepare.py` | tokenizer via upstream's tool, renders the config |
| `deploy/qwen4-8g/start.ps1` | start/stop, waits for `/v1/models`, smoke chat |
| `QWEN4-8G-WINDOWS.md` | the full write-up: measurements, what was tried, what is not here |

## Run it

```powershell
git clone https://github.com/Skyrayss/halcyon halcyon
cd halcyon
git checkout e444232
git apply <this-repo>\patches\0001-halcyon-v020-win-msvc-ple-direct.patch
Copy-Item <this-repo>\config\strata-qwen4-8g-*.json.tpl .\config\
Copy-Item <this-repo>\deploy\qwen4-8g .\deploy\qwen4-8g -Recurse

# python env for the server
cd terminal; python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m pip install cmake ninja   # only if you build the engine
cd ..

# engine (MSVC Build Tools + CUDA toolkit required), weights, tokenizer + config, start
powershell -ExecutionPolicy Bypass -File deploy\qwen4-8g\build-engine.ps1 -Arch 89-real
python deploy\qwen4-8g\fetch_weights.py --profile iq2
python deploy\qwen4-8g\prepare.py --profile iq2
powershell -ExecutionPolicy Bypass -File deploy\qwen4-8g\start.ps1 -Profile iq2 -Port 8083
```

`-Arch`: 4060 = sm_89; 30xx = 86; 50xx = 120. `HF_ENDPOINT=https://hf-mirror.com` works for the weight download.

## Portable pack (no Python, no compiler)

Release [`qwen4-8g-win-1`](https://github.com/tsumugiu/halcyon-qwen4-35b-4060-8g-16g-512k/releases/tag/qwen4-8g-win-1)
carries `halcyon-windows-x64-sm89.zip` (617 MB): CPython 3.12.13, the sm_89 engine + CUDA 12.9 runtime +
MSVC runtime, serve and this config inside. Unzip, double-click `一键启动.bat` (IQ2_XS) or `一键启动-IQ3.bat`
(IQ3_XXS). Weights — 33.2 GiB for IQ2_XS, 37.2 GiB for IQ3_XXS — are downloaded from Hugging Face on first start.

## Numbers (one machine — a data point, not a promise)

| | |
|---|---:|
| short decode median, UD-IQ2_XS | **98.0 tok/s** |
| short decode median, UD-IQ3_XXS | **84.0 tok/s** |
| 132.7K cold prompt prefill | **1298 tok/s** |
| decode at 100–150K context (output-weighted) | **77.7 tok/s** |
| draft acceptance, 170–197K context sessions | ~70% |

Method, variance and the runs this was not measured on: `QWEN4-8G-WINDOWS.md`.

## Not in this repository

- No engine / server source (upstream: Skyrayss/halcyon @ `e444232`).
- No weights (33–37 GiB) — `fetch_weights.py` downloads them from Hugging Face with sha256.
- No prompts, chat logs, conversation cache or session data.

## Licence / credits

- Engine, serve, tokenizer: **Skyrayss/halcyon v0.2.0**, a fork of **Niko1221/Strata** + **PolyStrata** —
  MIT + Apache-2.0 (see `LICENSE`, `LICENSE-APACHE`, `NOTICE`, `THIRD_PARTY_NOTICES.md`).
- This repository's patch, configs and scripts: MIT (same terms as the tree they patch).
