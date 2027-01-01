# Qwen4-35B-A3B on 8 GB VRAM — Windows deployment (RTX 4060 Laptop, 512K context)

**Built on [Skyrayss/halcyon](https://github.com/Skyrayss/halcyon) v0.2.0 (`e444232`).**
The engine, the server, the tokenizer tool and the build system are upstream's and are **not** in this
repository — clone upstream and apply `patches/0001-halcyon-v020-win-msvc-ple-direct.patch`.
This repository adds that 3-file Windows patch, one measured config, a weights manifest and four small
scripts (`deploy/qwen4-8g/`). No engine code was rewritten.

## Machine

| | |
|---|---|
| GPU | NVIDIA RTX 4060 Laptop, **8 GB** (sm_89, Windows WDDM) |
| CPU / RAM | Intel i5-13500HX (16 threads) / **15.7 GB** usable |
| OS / toolchain | Windows 11 · MSVC 19.44 · CUDA 12.9 (`-DCMAKE_CUDA_ARCHITECTURES=89-real`) · CMake + Ninja |
| Main weights | `SC117/Qwen4-35B-A3B-abliterated-UD-GGUF` — **UD-IQ2_XS** (default) or UD-IQ3_XXS |
| PLE / Engram table | `UD-Q8_K_XL` shard 2 (= `Qwen4-35B-A3B-ngram-Q8_0.gguf`), Q8_0, 20.27 GiB, `--ple-direct` |
| Vision | `unsloth/Qwen4-35B-A3B-GGUF` → `mmproj-F16.gguf` (0.90 GB), in-engine vision tower |
| Context | **524288 (512K)**, KV cache `nvfp4`, `--vram-pool --vram-physical --vram-reserve-mib 640` |
| Params | 81 engine flags + 57 `STRATA_*` env vars — `config/strata-qwen4-8g-iq2.json.tpl` / `…-iq3.json.tpl` |

## What this repository adds

1. **Windows/MSVC patch** — `patches/0001-halcyon-v020-win-msvc-ple-direct.patch`, 3 files, +20 lines:
   - `engine/src/poly/engine_vision.cpp` +10: `_putenv_s` shim for `setenv`/`unsetenv` (MSVC C3861);
   - `engine/src/poly/vit_gpu.cu` +4: `_fseeki64` on `_WIN32` (`fseeko` is not defined in MSVC);
   - `engine/src/poly/qwen4.cpp` +6: with `--ple-direct`, release the extra GGUF mmap
     (`ple_gg_.reset(); ple_gg_bytes_ = 0;`) — otherwise Windows keeps a conflicting cached mapping
     open on the same file (#1517).
2. **A measured config**: the two `config/strata-qwen4-8g-*.json.tpl` templates above
   (`@HOME@` / `@MODELS@`, same convention as upstream `render-config.py`), `--threads 6`,
   `--ram-experts-mib 7600`, `--expert-profile` 40×256, `--mtp-window 4`, `--prompt-cache 6`,
   `--prompt-cache-every 1024`, conversation cache 512 MiB + 16 GiB disk tier, `warm_start: true`.
3. **Weights manifest** (`deploy/qwen4-8g/weights_manifest.py`): HF repo + path + size + sha256 for
   each of the three files, including why the quant's shard 2 is *not* downloaded.
4. **Windows tools** (`deploy/qwen4-8g/`): `build-engine.ps1` (MSVC + CUDA + Ninja, `-Arch 86/89/120`),
   `start.ps1` (waits for `/v1/models`, smoke chat, `-Stop` only kills this repo's engine),
   `prepare.py` (tokenizer via upstream `terminal/tools/strata_tokenizer.py`, render config),
   `fetch_weights.py` (resume + sha256).

## Measurements (one machine — treat as a data point, not a promise)

All numbers below are from the 8 GB / 16 GB / Windows machine above.

### v0.2.0 vs the previous build — A-B-B-A, engine restarted every round, 60 s cooldown

| round | short decode median (10 runs) | short decode mean | 132.7K prompt prefill | long-prompt decode |
|---|---:|---:|---:|---:|
| A0 previous | 76.5 | 71.2 | 1078.1 tok/s | 40.9 |
| B1 v0.2.0 | **85.4** | 80.4 | **1298.8 tok/s** | 41.8 |
| B2 v0.2.0 | **85.4** | 84.4 | **1297.7 tok/s** | 40.4 |
| A1 previous | 75.5 | 68.2 | 1082.8 tok/s | 53.3 |

- Short decode **+12%** (median 76.5 → 85.4, reproduced twice); 132.7K cold prefill
  **+20%** (1078/1083 → 1298, 132,660–132,664 tokens).
- Long-prompt decode is noise (40.9 / 53.3 vs 41.8 / 40.4) — no conclusion.

### After the env sweep (57 `STRATA_*` vars): short decode median (10 runs)

| weights | short decode | 132.7K prefill |
|---|---:|---:|
| UD-IQ2_XS | **98.0 tok/s** | 1298 tok/s |
| UD-IQ3_XXS | **84.0 tok/s** (≈ −14%) | — |

The env bundle added ~18.5% to 132.7K prefill in the sweep (7 env rounds mean 1598 vs 4 baseline
rounds mean 1348 tok/s) and no short-decode difference. IQ3 prefill per new token was faster
(149 vs 125 tok/s) but decode was slower; quality vs IQ2 was **not** measured.

### Decode vs context — real conversation traffic, output-weighted

| context | UD-IQ2_XS | UD-IQ3_XXS |
|---|---:|---:|
| 100–150K | **77.7** | (130–160K: 56.2) |
| 150–200K | 67.1 | 59.9 (160–200K) |
| 200–240K | 64.6 | — |
| 240–260K | 64.1 | — |
| 260–280K | 57.3 | — |
| < 100K (IQ3 session) | — | 71.8 weighted (median 75.3) |

Win rate (expert cache hit) fell from 92.5% to 84.4% across a 278K session — the usual degradation.
Not thermal-throttled (63 °C idle at the time).

### Load / memory

| | UD-IQ2_XS | UD-IQ3_XXS |
|---|---:|---:|
| Load time | 55–68 s | 49.3 s |
| Experts in VRAM | 4386–4405 / 10496 | 3465 / 10496 (4.6 GiB) |
| VRAM in use (8188 MiB card) | ~7.3 GiB | ~7.4–7.6 GiB |

### `warm_start`

Enabled (`warm_start: true` in the config). Only requests that carry `tools` **and** a ≥2048-token
system/developer prefix trigger it. After a restart the warm thread pins that prefix in ~143 MiB host
RAM (`<config>.warm-start`); the next request with the same prefix shows `cache_n=4254 prompt_n=17`,
`prompt_ms` 558 vs 6552 cold, wall 2.06 s vs 8.30 s. Sending a request while the pin is in progress
aborts it (log: `stopped for a request`).

## Run (Windows, from the Halcyon clone root, after applying the patch)

```powershell
# 0) Upstream + this repository's files
git clone https://github.com/Skyrayss/halcyon halcyon
cd halcyon
git checkout e444232
git apply <this-repo>\patches\0001-halcyon-v020-win-msvc-ple-direct.patch
Copy-Item <this-repo>\config\strata-qwen4-8g-*.json.tpl .\config\
Copy-Item <this-repo>\deploy\qwen4-8g .\deploy\qwen4-8g -Recurse

# 1) Python env (skip installs you already have)
# 1) Python env (skip installs you already have)
cd terminal; python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m pip install cmake ninja      # only if you need to build the engine
cd ..

# 2) Build the engine for your GPU (MSVC Build Tools + CUDA toolkit required)
powershell -ExecutionPolicy Bypass -File deploy\qwen4-8g\build-engine.ps1 -Arch 89-real   # 4060 = sm_89; 30xx=86, 50xx=120

# 3) Weights (~33.2 GiB for iq2, 37.2 GiB for iq3) — HF, resumable + sha256
python deploy\qwen4-8g\fetch_weights.py --profile iq2
#    HF_ENDPOINT=https://hf-mirror.com works too

# 4) Tokenizer (upstream CLI) + render the config
python deploy\qwen4-8g\prepare.py --profile iq2

# 5) Start
powershell -ExecutionPolicy Bypass -File deploy\qwen4-8g\start.ps1 -Profile iq2 -Port 8083
```

## Weights (not in this repo)

| file | source (HF) | size (bytes) | sha256 |
|---|---|---:|---|
| IQ2_XS shard 1 | `SC117/Qwen4-35B-A3B-abliterated-UD-GGUF` `UD-IQ2_XS/…-00001-of-00002.gguf` | 12 999 819 360 | `ada8fa5a…8bc8f01` |
| IQ3_XXS shard 1 | same repo `UD-IQ3_XXS/…-00001-of-00002.gguf` | 17 301 864 544 | `55d3ffd1…be012d` |
| PLE table (Q8_0) | same repo `UD-Q8_K_XL/…-00002-of-00002.gguf` (byte-identical to UD-Q6_K / UD-Q6_K_XL shard 2) | 21 760 487 616 | `537fac73…067ba0e` |
| vision | `unsloth/Qwen4-35B-A3B-GGUF` `mmproj-F16.gguf` | 899 283 200 | `3805de49…b3e77ac6` |

Full sha256 values are in `deploy/qwen4-8g/weights_manifest.py`.
The quant's shard 2 is its low-precision PLE table — this config replaces it with the Q8_0 table,
so shard 2 is not downloaded. Model cards: upstream Qwen / unsloth / SC117 (Apache-2.0).

## What is NOT in this repo

- **No engine/server source** — upstream Skyrayss/halcyon v0.2.0 (`e444232`); the Windows fixes live in
  `patches/0001-halcyon-v020-win-msvc-ple-direct.patch`.
- **No weights** (33–37 GiB) — fetched from Hugging Face by `fetch_weights.py`, sha256-checked.
- **No prompts, chat logs, conversation cache or session data.** `config/*.tpl` holds only flags and
  env values; the runtime dir (`runtime/`, incl. `*.warm-start`, `conv-cache`, logs), `models/`,
  `build/` and the engine binary are git-ignored. No API key is in the repo (`api_key` in the template
  is `CHANGE_ME_LOCAL_KEY`; `start.ps1` takes `-ApiKey`).

## Credits / licence

- Engine, serve, tokenizer, docs: **Skyrayss/halcyon v0.2.0** — a fork of
  **Niko1221/Strata** + **VecSzn/PolyStrata**. MIT + Apache-2.0; see `LICENSE`, `LICENSE-APACHE`,
  `NOTICE`, `THIRD_PARTY_NOTICES.md`, `PATCHES.md`.
- This repository's patch, configs and scripts: MIT (same terms as the tree they modify).
- My numbers were measured with a learned `--expert-profile` (upstream's sample is the starting
  point; the engine updates it after answers).
