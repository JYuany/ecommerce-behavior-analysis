# -*- coding: utf-8 -*-
"""
数据清洗与质量评估模块。

适配真实公开数据集（Kaggle eCommerce behavior data, 2019-Oct 抽样），
同时兼容固定种子生成的模拟数据。清洗规则：
1. 时间字段解析，过滤缺失/非法时间与明显越界时间（自适应数据区间，非硬编码年份）
2. 过滤非法行为类型（仅保留 view/fav/cart/purchase）
3. 过滤异常价格（<=0 或 > 50000）
4. 缺失品类 / 品牌填充为占位值（真实数据的 category_code、brand 天然存在缺失）
5. 去除完全重复记录
6. 补充日期/小时/月份等派生字段，供后续分析使用

返回清洗后的 DataFrame 与结构化质量报告（用于报告与看板展示）。
"""

from __future__ import annotations

from pathlib import Path
import sys
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from data.generate_data import EVENT_TYPES, OUTPUT_PATH, generate

VALID_PRICE_RANGE = (0, 50_000)
CLEANED_PATH = Path(__file__).resolve().parent.parent / "data" / "user_behavior_cleaned.csv"


def load_raw(path: Path | None = None) -> pd.DataFrame:
    """读取原始数据；若不存在则回退为生成模拟数据。"""
    path = path or OUTPUT_PATH
    if not path.exists():
        generate()
    return pd.read_csv(path, encoding="utf-8-sig")


def clean(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """执行清洗并返回 (清洗后数据, 质量报告字典)。"""
    report = {"原始行数": len(df)}
    d = df.copy()

    # 1) 时间解析 + 越界过滤（自适应数据主区间，容忍首尾各 1 天）
    d["event_time"] = pd.to_datetime(d["event_time"], errors="coerce")
    n_bad_time = int(d["event_time"].isna().sum())
    valid_times = d["event_time"].dropna()
    lo = valid_times.min().normalize() - pd.Timedelta(days=1)
    hi = valid_times.max().normalize() + pd.Timedelta(days=2)
    out_of_range = (d["event_time"] < lo) | (d["event_time"] > hi)
    n_out_range = int(out_of_range.sum())
    d = d[d["event_time"].notna() & ~out_of_range].copy()
    report["非法/缺失时间"] = n_bad_time
    report["越界时间"] = n_out_range

    # 2) 非法行为类型
    n_bad_type = int((~d["event_type"].isin(EVENT_TYPES)).sum())
    d = d[d["event_type"].isin(EVENT_TYPES)].copy()
    report["非法行为类型"] = n_bad_type

    # 3) 异常价格
    price = pd.to_numeric(d["price"], errors="coerce")
    bad_price = price.isna() | (price <= VALID_PRICE_RANGE[0]) | (price > VALID_PRICE_RANGE[1])
    n_bad_price = int(bad_price.sum())
    d = d[~bad_price].copy()
    d["price"] = pd.to_numeric(d["price"], errors="coerce")
    report["异常价格"] = n_bad_price

    # 4) 缺失品类 / 品牌填充（真实数据固有缺失，采用填充而非丢弃以保留数据量）
    n_missing_cat = int((d["category"].isna() | (d["category"].astype(str).str.strip() == "")).sum())
    d["category"] = d["category"].fillna("未分类").replace("", "未分类")
    if "brand" in d.columns:
        d["brand"] = d["brand"].fillna("未知品牌").replace("", "未知品牌")
    report["缺失品类(已填充)"] = n_missing_cat

    # 5) 完全重复记录
    n_dup = int(d.duplicated().sum())
    d = d.drop_duplicates().copy()
    report["重复记录"] = n_dup

    # 6) 派生字段
    d["date"] = d["event_time"].dt.date
    d["hour"] = d["event_time"].dt.hour
    d["month"] = d["event_time"].dt.to_period("M").astype(str)
    d = d.sort_values("event_time").reset_index(drop=True)

    report["清洗后行数"] = len(d)
    report["剔除总行数"] = len(df) - len(d)
    report["保留率"] = round(len(d) / len(df) * 100, 2)
    report["用户数"] = int(d["user_id"].nunique())
    report["商品数"] = int(d["product_id"].nunique())
    return d, report


def run(save: bool = True) -> tuple[pd.DataFrame, dict]:
    raw = load_raw()
    cleaned, report = clean(raw)
    if save:
        cleaned.to_csv(CLEANED_PATH, index=False, encoding="utf-8-sig")
    return cleaned, report


if __name__ == "__main__":
    _, rep = run(save=True)
    print("=== 数据清洗质量报告 ===")
    for k, v in rep.items():
        print(f"{k}: {v}")
    print(f"\n清洗结果已保存至: {CLEANED_PATH}")
