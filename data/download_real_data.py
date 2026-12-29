# -*- coding: utf-8 -*-
"""
真实数据集下载与抽样脚本（可选，用于重现数据来源）。

数据来源：Kaggle "eCommerce behavior data from multi category store"
    https://www.kaggle.com/datasets/mkechinov/ecommerce-behavior-data-from-multi-category-store
    作者 Michael Kechinov / REES46 Marketing Platform，License: CC BY 4.0

原理：
    该数据集在 Kaggle 上以单个 ZIP64 包提供（约 4.6GB），其中 2019-Oct.csv
    的 deflate 压缩流约 1.73GB。本脚本通过 HTTP Range 只下载 2019-Oct.csv
    对应的压缩流（避免下载整个包），流式解压后按固定步长系统抽样 50 万行，
    映射为项目统一 schema 并保存为 data/user_behavior.csv。

说明：
    项目已附带抽样好的 data/user_behavior.csv，老师检查时无需运行本脚本、
    无需联网。本脚本仅用于说明数据如何从公开数据集 reproducible 地获得。
"""

from __future__ import annotations

import io
import struct
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

DATASET_URL = (
    "https://www.kaggle.com/api/v1/datasets/download/"
    "mkechinov/ecommerce-behavior-data-from-multi-category-store"
)
# 2019-Oct.csv 在 ZIP 中的压缩流位置（由 ZIP64 中央目录解析得到）
OCT_LOCAL_OFF = 2_874_125_007
OCT_COMP_SIZE = 1_732_595_584  # 精确值：中央目录起点 4606720653 - 数据起点 2874125069
HEADER_LEN = 30 + 12 + 20      # local header + name(12) + extra(20)
OCT_DATA_START = OCT_LOCAL_OFF + HEADER_LEN

TARGET_ROWS = 500_000
CHUNK = 8 * 1024 * 1024        # 8MB per Range request
WORKERS = 4                    # 并发分段数（代理环境下不宜过高）
DATA_DIR = Path(__file__).resolve().parent
RAW_DEFLATE = DATA_DIR / "raw" / "2019-Oct.deflate"
OUTPUT_CSV = DATA_DIR / "user_behavior.csv"

# 行为类型映射：真实数据 -> 项目统一 schema
EVENT_MAP = {"view": "view", "cart": "cart", "purchase": "purchase"}


def get_signed_url() -> str:
    for attempt in range(5):
        try:
            r = requests.get(DATASET_URL, allow_redirects=False, timeout=30)
            r.raise_for_status()
            return r.headers["location"]
        except Exception as e:
            if attempt == 4:
                raise
            print(f"  获取下载链接重试 ({attempt+1}/5): {e}", flush=True)
            time.sleep(3)


def download_deflate(signed_url: str) -> None:
    """分块 Range 下载 2019-Oct.csv 的 deflate 压缩流（支持断点续传）。"""
    RAW_DEFLATE.parent.mkdir(parents=True, exist_ok=True)
    existing = RAW_DEFLATE.stat().st_size if RAW_DEFLATE.exists() else 0
    if existing >= OCT_COMP_SIZE:
        print(f"[跳过下载] 压缩流已完整: {existing:,} bytes")
        return
    start = OCT_DATA_START + existing
    end = OCT_DATA_START + OCT_COMP_SIZE - 1
    segments = []
    cur = start
    while cur <= end:
        segments.append((cur, min(cur + CHUNK - 1, end)))
        cur += CHUNK

    def fetch(seg):
        s, e = seg
        expect = e - s + 1
        for attempt in range(6):
            try:
                r = requests.get(signed_url, headers={"Range": f"bytes={s}-{e}"}, timeout=120)
                if r.status_code == 416:
                    return b""
                r.raise_for_status()
                if len(r.content) == expect:  # 校验长度，避免代理返回错误内容
                    return r.content
            except Exception as ex:
                pass
            time.sleep(2 + attempt * 2)
        raise RuntimeError(f"分段下载失败: bytes={s}-{e}")

    t0 = time.time()
    done_bytes = existing
    with open(RAW_DEFLATE, "ab" if existing else "wb") as f:
        with ThreadPoolExecutor(max_workers=WORKERS) as ex:
            for i, content in enumerate(ex.map(fetch, segments)):
                if not content:
                    break
                f.write(content)
                done_bytes += len(content)
                if (i + 1) % 10 == 0 or i == len(segments) - 1:
                    f.flush()
                    speed = (done_bytes - existing) / max(time.time() - t0, 1) / 1e6
                    print(f"  已下载 {done_bytes/1e6:.0f}/{OCT_COMP_SIZE/1e6:.0f} MB ({speed:.1f} MB/s)", flush=True)
    print(f"[下载完成] {RAW_DEFLATE} ({RAW_DEFLATE.stat().st_size:,} bytes)", flush=True)


def stream_to_schema(path: Path, every_n: int) -> pd.DataFrame:
    """流式解压 deflate 流 → 按固定步长抽样 → 映射为统一 schema。"""
    dec = zlib.decompressobj(-15)  # raw deflate
    buf = ""
    rows = []
    kept = 0
    lineno = 0
    with open(path, "rb") as f:
        while True:
            data = f.read(4 * 1024 * 1024)
            if not data:
                break
            text = dec.decompress(data).decode("utf-8", errors="replace")
            buf += text
            lines = buf.split("\n")
            buf = lines.pop()  # 保留不完整的末行
            for line in lines:
                lineno += 1
                if lineno % every_n != 0:
                    continue
                parts = line.rstrip("\r").split(",")
                if len(parts) < 9:
                    continue
                et = parts[1]
                if et not in EVENT_MAP:
                    continue
                try:
                    price = float(parts[6])
                except ValueError:
                    continue
                category = parts[4].split(".")[0] if parts[4] else ""
                # 原始 event_time 形如 "2019-10-01 00:00:00 UTC"，去掉 UTC 后缀
                event_time = parts[0].replace(" UTC", "").strip()
                rows.append(
                    (
                        "U" + parts[7],
                        event_time,
                        et,
                        "P" + parts[2],
                        category,
                        parts[5],
                        price,
                    )
                )
                kept += 1
                if kept >= TARGET_ROWS:
                    break
            if kept >= TARGET_ROWS:
                break
    cols = ["user_id", "event_time", "event_type", "product_id", "category", "brand", "price"]
    df = pd.DataFrame(rows, columns=cols).head(TARGET_ROWS)
    print(f"[抽样完成] 扫描 {lineno:,} 行，取 {len(df):,} 行，步长 every_n={every_n}")
    return df


def main() -> None:
    signed_url = get_signed_url()
    download_deflate(signed_url)
    # 总行数约 4240 万，每 80 行取 1 行（留出过滤余量），最终精确截断为 50 万行
    df = stream_to_schema(RAW_DEFLATE, every_n=80)
    df.to_csv(OUTPUT_CSV, index=False, encoding="utf-8-sig")
    print(f"[保存] {OUTPUT_CSV} ({len(df):,} 行)")


if __name__ == "__main__":
    main()
