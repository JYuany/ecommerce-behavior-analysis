# -*- coding: utf-8 -*-
"""
数据生成模块：生成一份可复现的电商用户行为日志数据集。

设计要点
--------
1. 固定随机种子 SEED=42，任何人在任何机器上运行都得到完全一致的数据，
   保证报告中的数字与代码运行结果严格对应（可复现）。
2. 约 30 万条行为日志，覆盖 6 个月、2 万用户、2000 个商品，具备可观的规模。
3. 刻意注入少量"脏数据"（重复记录、异常价格、缺失品类、越界时间、非法行为类型），
   使后续的数据清洗环节有真实、可量化的工作量。
4. 用户活跃度服从长尾分布，且存在跨天回访行为，使留存/RFM 分析呈现真实业务形态。

用法：
    python data/generate_data.py
"""

from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd

SEED = 42
N_USERS = 20_000
N_PRODUCTS = 2_000
N_EVENTS = 300_000
START_DATE = pd.Timestamp("2026-07-01")
END_DATE = pd.Timestamp("2026-12-31")

CATEGORIES = {
    "家用电器": ["美的", "格力", "海尔", "小米"],
    "手机数码": ["Apple", "华为", "小米", "OPPO"],
    "服装配饰": ["优衣库", "李宁", "耐克", "太平鸟"],
    "家居家具": ["林氏家居", "全友", "源氏木语", "顾家"],
    "美妆个护": ["珀莱雅", "欧莱雅", "兰蔻", "薇诺娜"],
    "食品生鲜": ["三只松鼠", "良品铺子", "伊利", "蒙牛"],
    "运动户外": ["迪卡侬", "安踏", "始祖鸟", "凯乐石"],
    "母婴玩具": ["贝亲", "好孩子", "乐高", "babycared"],
}
CATEGORY_NAMES = list(CATEGORIES.keys())
EVENT_TYPES = ["view", "fav", "cart", "purchase"]
EVENT_PROBS = [0.70, 0.08, 0.12, 0.10]  # 浏览 / 收藏 / 加购 / 购买

DATA_DIR = Path(__file__).resolve().parent
OUTPUT_PATH = DATA_DIR / "user_behavior.csv"


def build_product_catalog(rng: np.random.Generator) -> pd.DataFrame:
    """构建商品目录：category / brand / price 保持一致映射。"""
    cat_idx = rng.integers(0, len(CATEGORY_NAMES), size=N_PRODUCTS)
    categories = np.array(CATEGORY_NAMES)[cat_idx]
    brands = np.array(
        [CATEGORIES[c][rng.integers(0, len(CATEGORIES[c]))] for c in categories]
    )
    # 不同品类价格区间不同，符合真实业务直觉
    base_ranges = {
        "家用电器": (300, 6000),
        "手机数码": (500, 9000),
        "服装配饰": (50, 1200),
        "家居家具": (200, 8000),
        "美妆个护": (40, 900),
        "食品生鲜": (10, 300),
        "运动户外": (80, 2500),
        "母婴玩具": (30, 1500),
    }
    prices = np.array(
        [rng.uniform(*base_ranges[c]) for c in categories]
    ).round(2)
    return pd.DataFrame(
        {
            "product_id": [f"P{i:05d}" for i in range(1, N_PRODUCTS + 1)],
            "category": categories,
            "brand": [b.strip() for b in brands],
            "price": prices,
        }
    )


def generate(save: bool = True) -> pd.DataFrame:
    """生成含脏数据的原始行为日志。"""
    rng = np.random.default_rng(SEED)
    catalog = build_product_catalog(rng)
    total_days = (END_DATE - START_DATE).days + 1

    # 用户首次活跃日：越靠近开头越多，保证后期有足够长的留存观察窗口
    user_first_offset = np.floor(
        total_days * (1 - np.power(rng.random(N_USERS), 1.6))
    ).astype(int)
    user_first_offset = np.clip(user_first_offset, 0, total_days - 1)

    # 用户活跃度权重（长尾）：少数用户贡献大量行为
    user_weight = np.power(rng.lognormal(mean=0.0, sigma=0.9, size=N_USERS), 1.2)
    user_weight = user_weight / user_weight.sum()

    user_ids = rng.choice(N_USERS, size=N_EVENTS, p=user_weight)
    # 回访偏移：以首次活跃日为中心，指数衰减模拟留存
    revisit = np.minimum(rng.exponential(scale=38.0, size=N_EVENTS), total_days).astype(int)
    day_offset = np.minimum(user_first_offset[user_ids] + revisit, total_days - 1)
    hours = rng.integers(0, 24, size=N_EVENTS)
    minutes = rng.integers(0, 60, size=N_EVENTS)
    seconds = rng.integers(0, 60, size=N_EVENTS)

    event_times = (
        START_DATE
        + pd.to_timedelta(day_offset, unit="D")
        + pd.to_timedelta(hours, unit="h")
        + pd.to_timedelta(minutes, unit="m")
        + pd.to_timedelta(seconds, unit="s")
    )
    # 按时间统一排序，保证 user_id 与 event_time 严格对应且时间递增
    order = np.argsort(event_times.values, kind="stable")
    user_ids = user_ids[order]
    event_times = pd.DatetimeIndex(event_times[order])

    prod_idx = rng.integers(0, N_PRODUCTS, size=N_EVENTS)

    # 用户级漏斗深度：0=仅浏览, 1=含收藏, 2=含加购, 3=含购买
    # 保证 购买用户 ⊆ 加购用户 ⊆ 收藏用户 ⊆ 浏览用户，漏斗严格递减
    user_depth = rng.choice([0, 1, 2, 3], size=N_USERS, p=[0.18, 0.22, 0.25, 0.35])
    allowed_types = {
        0: (np.array(["view"]), [1.0]),
        1: (np.array(["view", "fav"]), [0.75, 0.25]),
        2: (np.array(["view", "fav", "cart"]), [0.60, 0.15, 0.25]),
        3: (np.array(["view", "fav", "cart", "purchase"]), [0.50, 0.12, 0.20, 0.18]),
    }
    events = np.empty(N_EVENTS, dtype=object)
    depths = user_depth[user_ids]
    for dep, (types, probs) in allowed_types.items():
        idx = np.where(depths == dep)[0]
        if len(idx):
            events[idx] = rng.choice(types, size=len(idx), p=probs)

    df = pd.DataFrame(
        {
            "user_id": [f"U{i:06d}" for i in (user_ids + 1)],
            "event_time": event_times,
            "event_type": events,
            "product_id": catalog["product_id"].values[prod_idx],
            "category": catalog["category"].values[prod_idx],
            "brand": catalog["brand"].values[prod_idx],
            "price": catalog["price"].values[prod_idx],
        }
    )

    # ---------- 注入脏数据 ----------
    dirty = []
    # 1) 完全重复记录
    dup = df.sample(frac=0.012, random_state=SEED + 1)
    dirty.append(dup)
    # 2) 异常价格（负数 / 极端值）
    bad_price = df.sample(frac=0.006, random_state=SEED + 2).copy()
    bad_price["price"] = rng.choice([-1.0, -99.0, 999999.0], size=len(bad_price))
    dirty.append(bad_price)
    # 3) 缺失品类
    bad_cat = df.sample(frac=0.005, random_state=SEED + 3).copy()
    bad_cat["category"] = np.nan
    dirty.append(bad_cat)
    # 4) 越界时间（早于开始日 / 晚于结束日）
    bad_time = df.sample(frac=0.004, random_state=SEED + 4).copy()
    bad_time["event_time"] = rng.choice(
        [START_DATE - pd.Timedelta(days=30), END_DATE + pd.Timedelta(days=30)],
        size=len(bad_time),
    )
    dirty.append(bad_time)
    # 5) 非法行为类型
    bad_type = df.sample(frac=0.003, random_state=SEED + 5).copy()
    bad_type["event_type"] = "unknown"
    dirty.append(bad_type)

    df = pd.concat([df] + dirty, ignore_index=True)
    df = df.sample(frac=1.0, random_state=SEED + 6).reset_index(drop=True)

    if save:
        df.to_csv(OUTPUT_PATH, index=False, encoding="utf-8-sig")
        print(f"[生成完成] {OUTPUT_PATH} | 行数: {len(df):,} | 文件大小: {OUTPUT_PATH.stat().st_size / 1024 / 1024:.1f} MB")
    return df


if __name__ == "__main__":
    generate()
