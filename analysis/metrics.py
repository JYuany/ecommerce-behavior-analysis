# -*- coding: utf-8 -*-
"""
核心业务指标计算模块。

包含：
- overview          整体概览 KPI
- funnel            转化漏斗（用户级 + 事件级）
- rfm               RFM 模型与用户价值八分群
- retention_daily   次日 / 7 日 / 30 日留存率（按日活跃队列）
- retention_monthly 月度购买留存热力矩阵（按月首购队列）
- category_stats    品类表现分析
- hourly_stats      时段行为与转化分析
- repeat_stats      复购分析
"""

from __future__ import annotations

import numpy as np
import pandas as pd

FUNNEL_STAGES = ["view", "fav", "cart", "purchase"]
STAGE_CN = {"view": "浏览", "fav": "收藏", "cart": "加购", "purchase": "购买"}

RFM_LABELS = {
    (1, 1, 1): "重要价值客户",
    (0, 1, 1): "重要保持客户",
    (1, 0, 1): "重要发展客户",
    (0, 0, 1): "重要挽留客户",
    (1, 1, 0): "一般价值客户",
    (0, 1, 0): "一般保持客户",
    (1, 0, 0): "一般发展客户",
    (0, 0, 0): "一般挽留客户",
}


def overview(df: pd.DataFrame) -> dict:
    """整体概览 KPI。"""
    purchases = df[df["event_type"] == "purchase"]
    views = df[df["event_type"] == "view"]
    gmv = float(purchases["price"].sum())
    n_orders = len(purchases)
    n_users = int(df["user_id"].nunique())
    t_min, t_max = df["event_time"].min(), df["event_time"].max()
    return {
        "总行为数": len(df),
        "独立用户数(UV)": n_users,
        "独立商品数": int(df["product_id"].nunique()),
        "总成交额(GMV)": round(gmv, 2),
        "订单数": n_orders,
        "客单价": round(gmv / n_orders, 2) if n_orders else 0.0,
        "购买用户数": int(purchases["user_id"].nunique()),
        "购买转化率(事件级)": round(n_orders / len(views) * 100, 2) if len(views) else 0.0,
        "人均行为数": round(len(df) / n_users, 2) if n_users else 0.0,
        "数据起始": str(t_min.date()) if pd.notna(t_min) else "—",
        "数据截止": str(t_max.date()) if pd.notna(t_max) else "—",
    }


def funnel(df: pd.DataFrame) -> pd.DataFrame:
    """用户级转化漏斗：只保留数据中实际存在的环节（如真实数据集无「收藏」）。"""
    present = [s for s in FUNNEL_STAGES if (df["event_type"] == s).any()]
    counts = {s: int(df.loc[df["event_type"] == s, "user_id"].nunique()) for s in present}
    base = counts.get("view", df["user_id"].nunique())
    rows = [
        {
            "环节": STAGE_CN[s],
            "用户数": counts[s],
            "相对首环节转化率%": round(counts[s] / base * 100, 2) if base else 0.0,
        }
        for s in present
    ]
    return pd.DataFrame(rows)


def rfm(df: pd.DataFrame, reference_date: pd.Timestamp | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    RFM 模型：基于购买行为计算最近一次购买、购买频次、购买金额，
    按分位数打 1~5 分，并映射到用户价值八分群。
    返回 (用户明细表, 分群汇总表)。
    """
    p = df[df["event_type"] == "purchase"].copy()
    if reference_date is None:
        reference_date = df["event_time"].max().normalize() + pd.Timedelta(days=1)

    p["date"] = p["event_time"].dt.normalize()
    base = p.groupby("user_id").agg(
        recency_date=("date", "max"),
        frequency=("event_time", "count"),
        monetary=("price", "sum"),
    )
    base["recency"] = (reference_date - base["recency_date"]).dt.days.astype(int)

    def score(series: pd.Series, higher_better: bool) -> pd.Series:
        # 使用 rank 打散并列值，避免 qcut 因重复分位报错，再均匀分 5 档
        r = series.rank(method="first")
        q = pd.qcut(r, 5, labels=False, duplicates="drop")
        q = q.astype(int) + 1
        return q if higher_better else 6 - q

    base["R_score"] = score(base["recency"], higher_better=False)
    base["F_score"] = score(base["frequency"], higher_better=True)
    base["M_score"] = score(base["monetary"], higher_better=True)
    base["RFM"] = (
        base["R_score"].astype(str)
        + base["F_score"].astype(str)
        + base["M_score"].astype(str)
    )

    def label(row) -> str:
        key = (
            int(row["R_score"] >= 3),
            int(row["F_score"] >= 3),
            int(row["M_score"] >= 3),
        )
        return RFM_LABELS[key]

    base["客户分群"] = base.apply(label, axis=1)
    base["monetary"] = base["monetary"].round(2)
    detail = base.reset_index()[
        ["user_id", "recency", "frequency", "monetary", "R_score", "F_score", "M_score", "RFM", "客户分群"]
    ].rename(
        columns={"recency": "最近购买间隔(天)", "frequency": "购买频次", "monetary": "累计消费金额"}
    )

    summary = (
        detail.groupby("客户分群")
        .agg(
            用户数=("user_id", "count"),
            累计消费金额=("累计消费金额", "sum"),
            平均消费金额=("累计消费金额", "mean"),
            平均购买频次=("购买频次", "mean"),
            平均最近间隔=("最近购买间隔(天)", "mean"),
        )
        .round(2)
        .sort_values("累计消费金额", ascending=False)
        .reset_index()
    )
    summary["用户占比%"] = (summary["用户数"] / summary["用户数"].sum() * 100).round(2)
    summary["消费占比%"] = (summary["累计消费金额"] / summary["累计消费金额"].sum() * 100).round(2)
    return detail, summary


def retention_daily(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """
    按用户首次活跃日构建队列，计算次日 / 7 日 / 30 日活跃留存率。
    返回 (逐日留存明细, 汇总 dict)。
    """
    d = df[["user_id", "event_time"]].copy()
    d["active_date"] = d["event_time"].dt.normalize()
    first = d.groupby("user_id")["active_date"].min().rename("cohort_date")
    d = d.join(first, on="user_id")
    d["day_diff"] = (d["active_date"] - d["cohort_date"]).dt.days
    # 每个用户-间隔只计一次
    active = d.drop_duplicates(["user_id", "day_diff"])

    cohort_size = active[active["day_diff"] == 0].groupby("cohort_date")["user_id"].nunique()
    retained = (
        active[active["day_diff"].isin([1, 7, 30])]
        .groupby(["cohort_date", "day_diff"])["user_id"]
        .nunique()
        .unstack(fill_value=0)
    )
    for col in [1, 7, 30]:
        if col not in retained.columns:
            retained[col] = 0
    retained = retained.div(cohort_size, axis=0).mul(100).round(2)
    retained.columns = ["次日留存%", "7日留存%", "30日留存%"]
    retained = retained.reset_index()
    retained["cohort_date"] = retained["cohort_date"].dt.strftime("%Y-%m-%d")

    # 仅对"观察窗口已达该天数"的队列求均值，避免尾部未成熟队列拉低留存率
    max_date = d["active_date"].max()

    def mature_mean(col: str, days: int) -> float:
        cutoff = (max_date - pd.Timedelta(days=days)).strftime("%Y-%m-%d")
        vals = retained.loc[retained["cohort_date"] <= cutoff, col]
        return round(float(vals.mean()), 2) if len(vals) else 0.0

    summary = {
        "次日留存率%": mature_mean("次日留存%", 1),
        "7日留存率%": mature_mean("7日留存%", 7),
        "30日留存率%": mature_mean("30日留存%", 30),
    }
    return retained, summary


def retention_monthly(df: pd.DataFrame) -> pd.DataFrame:
    """月度购买留存热力矩阵：以用户首次购买月份为队列，统计后续各月复购占比。"""
    p = df[df["event_type"] == "purchase"][["user_id", "event_time"]].copy()
    p["ym"] = p["event_time"].dt.to_period("M")
    first = p.groupby("user_id")["ym"].min().rename("cohort")
    p = p.join(first, on="user_id")
    p["month_diff"] = (p["ym"].dt.year - p["cohort"].dt.year) * 12 + (
        p["ym"].dt.month - p["cohort"].dt.month
    )
    size = p[p["month_diff"] == 0].groupby("cohort")["user_id"].nunique()
    mat = (
        p.drop_duplicates(["user_id", "month_diff"])
        .groupby(["cohort", "month_diff"])["user_id"]
        .nunique()
        .unstack(fill_value=0)
        .div(size, axis=0)
        .mul(100)
        .round(2)
    )
    mat.index = mat.index.astype(str)
    return mat


def category_stats(df: pd.DataFrame) -> pd.DataFrame:
    """品类维度表现。"""
    g = df.groupby("category")
    out = pd.DataFrame(
        {
            "行为数": g.size(),
            "浏览量": g["event_type"].apply(lambda s: int((s == "view").sum())),
            "订单数": g["event_type"].apply(lambda s: int((s == "purchase").sum())),
            "GMV": g.apply(lambda x: x.loc[x["event_type"] == "purchase", "price"].sum(), include_groups=False),
        }
    )
    out["GMV"] = out["GMV"].round(2)
    out["客单价"] = (out["GMV"] / out["订单数"].replace(0, np.nan)).round(2)
    out["购买转化率%"] = (out["订单数"] / out["浏览量"].replace(0, np.nan) * 100).round(2)
    return out.sort_values("GMV", ascending=False).reset_index()


def hourly_stats(df: pd.DataFrame) -> pd.DataFrame:
    """时段行为与转化分析。"""
    g = df.groupby("hour")
    out = pd.DataFrame(
        {
            "行为数": g.size(),
            "订单数": g["event_type"].apply(lambda s: int((s == "purchase").sum())),
        }
    )
    out["购买转化率%"] = (out["订单数"] / out["行为数"] * 100).round(2)
    return out.reset_index()


def repeat_stats(df: pd.DataFrame) -> dict:
    """复购分析。"""
    p = df[df["event_type"] == "purchase"].groupby("user_id").size()
    buyers = len(p)
    repeat = int((p >= 2).sum())
    return {
        "购买用户数": buyers,
        "复购用户数": repeat,
        "复购率%": round(repeat / buyers * 100, 2) if buyers else 0.0,
        "人均购买次数": round(float(p.mean()), 2) if buyers else 0.0,
        "最高购买次数": int(p.max()) if buyers else 0,
    }


def top_brands(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """品牌 GMV 排行 Top N（基于购买行为）。"""
    p = df[df["event_type"] == "purchase"]
    cols = ["brand", "订单数", "GMV", "购买用户数"]
    if p.empty or "brand" not in p.columns:
        return pd.DataFrame(columns=cols)
    out = (
        p.groupby("brand")
        .agg(订单数=("event_type", "size"), GMV=("price", "sum"), 购买用户数=("user_id", "nunique"))
        .round(2)
        .sort_values("GMV", ascending=False)
        .head(n)
        .reset_index()
    )
    return out[cols]


def top_products(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """热销商品 GMV 排行 Top N（基于购买行为）。"""
    p = df[df["event_type"] == "purchase"]
    cols = ["product_id", "订单数", "GMV", "购买用户数"]
    if p.empty:
        return pd.DataFrame(columns=cols)
    out = (
        p.groupby("product_id")
        .agg(订单数=("event_type", "size"), GMV=("price", "sum"), 购买用户数=("user_id", "nunique"))
        .round(2)
        .sort_values("GMV", ascending=False)
        .head(n)
        .reset_index()
    )
    return out[cols]
