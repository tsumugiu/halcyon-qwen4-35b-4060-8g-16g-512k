"""Qwen4-35B-A3B（SC117 去审查 UD 量化 + unsloth engram 表）权重的唯一下载清单。

所有信息来自 2027-01-01 查询到的 Hugging Face 仓库文件列表 / LFS sha256：
- SC117/Qwen4-35B-A3B-abliterated-UD-GGUF  的 SHA256SUMS.txt 与 tree API
- unsloth/Qwen4-35B-A3B-GGUF               的 tree API（engram/ 与根目录）
下载脚本与准备脚本都从这里读，别在别处再写一份。
"""

SHARED = [
    {
        # 我们本机这份 Qwen4-35B-A3B-ngram-Q8_0.gguf 的 sha256 就是下面这个
        # (537fac73…)，与 SC117 的 UD-Q6_K / UD-Q6_K_XL / UD-Q8_K_XL 三个量化的
        # -00002-of-00002.gguf 逐字节相同（同一个 Q8_0 PLE 表）。
        # unsloth 的 engram/Qwen4-35B-A3B-engram-Q8_0.gguf_file 是同一张表，
        # 但差 3 个 split 编号整数，sha 不同（0d6fdae2…）。这里用 SC117 那份，
        # 因为本机实测跑的就是它。
        "repo": "SC117/Qwen4-35B-A3B-abliterated-UD-GGUF",
        "path": "UD-Q8_K_XL/Qwen4-35B-A3B-abliterated-UD-Q8_K_XL-00002-of-00002.gguf",
        "size": 21760487616,
        "sha256": "537fac733dd303202d4d13e517fd27eb0726b4e6452a45ae6540fa5db067ba0e",
        "dest": "engram/Qwen4-35B-A3B-ngram-Q8_0.gguf",
        "note": "PLE / per-layer n-gram 表（per_layer_token_embd.weight），Q8_0，20.27 GiB；--ple-gguf 指向它",
    },
    {
        "repo": "unsloth/Qwen4-35B-A3B-GGUF",
        "path": "mmproj-F16.gguf",
        "size": 899283200,
        "sha256": "3805de49141d2695d7d399ec67766b9f9d9b5f7b00050c1f3e78b3793be77ac6",
        "dest": "unsloth/mmproj-F16.gguf",
        "note": "视觉塔 mmproj（F16，0.84 GiB）；配置里 vision.mmproj 指向它",
    },
]

PROFILES = {
    "iq2": [
        {
            "repo": "SC117/Qwen4-35B-A3B-abliterated-UD-GGUF",
            "path": "UD-IQ2_XS/Qwen4-35B-A3B-abliterated-UD-IQ2_XS-00001-of-00002.gguf",
            "size": 12999819360,
            "sha256": "ada8fa5ac4ee0bd63a40026d8f85ca94ed90a6b63a195d634783d03918bc8f01",
            "dest": "sc117/Qwen4-35B-A3B-abliterated-UD-IQ2_XS-00001-of-00002.gguf",
            "note": "主权重分片 1（12.11 GiB）。分片 2 就是 PLE 表；我们改用 unsloth engram Q8_0，所以不下载它",
        },
    ],
    "iq3": [
        {
            "repo": "SC117/Qwen4-35B-A3B-abliterated-UD-GGUF",
            "path": "UD-IQ3_XXS/Qwen4-35B-A3B-abliterated-UD-IQ3_XXS-00001-of-00002.gguf",
            "size": 17301864544,
            "sha256": "55d3ffd175c5bfa4518a0fe3ae424c355b2979b995b0c30f94a783a377be012d",
            "dest": "sc117/Qwen4-35B-A3B-abliterated-UD-IQ3_XXS-00001-of-00002.gguf",
            "note": "主权重分片 1（16.11 GiB）。比 IQ2_XS 大 4.3 GB、慢 10–15%，我们只测过没留作默认",
        },
    ],
}


def files_for(profile: str):
    """profile: iq2 | iq3 | all"""
    names = list(PROFILES) if profile == "all" else [profile]
    out = []
    for name in names:
        out.extend(PROFILES[name])
    out.extend(SHARED)
    return out
