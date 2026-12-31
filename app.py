# -*- coding: utf-8 -*-
"""
电商用户行为分析与 RFM / 留存可视化看板（Streamlit 入口）。

启动方式：
    streamlit run app.py
或双击 run.bat
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from data.generate_data import generate, OUTPUT_PATH
from analysis.clean import run as clean_run, CLEANED_PATH
from analysis import metrics as M
from analysis import upload as U

st.set_page_config(
    page_title="电商用户行为分析看板",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# 统一的浅色主题配色
COLOR_PRIMARY = "#2E6BE6"
COLOR_SEQ = ["#2E6BE6", "#4C9AFF", "#00B3A6", "#F5A623", "#E85D75"]
COLOR_SCALE = "Blues"
CHART_FONT = dict(family="sans serif", size=12, color="#1E2A3A")


def apply_chart_style(fig: go.Figure, height: int = 380, **kwargs) -> go.Figure:
    """统一图表字体、透明背景与边距，保持整站视觉一致。"""
    layout = dict(
        font=CHART_FONT,
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        height=height,
        **kwargs,
    )
    fig.update_layout(**layout)
    return fig


# 注入轻量 CSS：美化 KPI 指标卡、标签页与整体间距（U2）
st.markdown(
    """
    <style>
    .block-container { padding-top: 2rem; padding-bottom: 3rem; }
    div[data-testid="stMetric"] {
        background: #F4F7FC;
        border: 1px solid #E3EBF7;
        border-left: 4px solid #2E6BE6;
        border-radius: 10px;
        padding: 14px 16px;
        box-shadow: 0 1px 3px rgba(30, 42, 58, 0.05);
    }
    div[data-testid="stMetric"] label { color: #5A6B82; font-size: 0.85rem; }
    div[data-testid="stMetric"] [data-testid="stMetricValue"] {
        color: #16324F; font-weight: 700; font-size: 1.5rem;
    }
    div[data-testid="stMetricDelta"] { font-size: 0.8rem; }
    h1 { color: #16324F; font-weight: 700; }
    h2 { color: #1E3A5F; font-weight: 600; }
    .stTabs [data-baseweb="tab-list"] { gap: 8px; }
    .stTabs [data-baseweb="tab"] { font-weight: 600; }
    .dash-banner {
        background: linear-gradient(110deg, #1E4FA8 0%, #2E6BE6 55%, #4C9AFF 100%);
        border-radius: 12px; padding: 22px 28px; margin-bottom: 1rem;
        box-shadow: 0 3px 12px rgba(46, 107, 230, 0.20);
    }
    .dash-banner-title { color: #FFFFFF; font-size: 1.65rem; font-weight: 700; letter-spacing: 0.3px; }
    .dash-footer {
        margin-top: 2.5rem; padding-top: 1rem; border-top: 1px solid #E3EBF7;
        color: #8A9BB0; font-size: 0.82rem; text-align: center;
    }
    .insight-card {
        background: #FFFFFF; border: 1px solid #E3EBF7; border-left: 4px solid #2E6BE6;
        border-radius: 10px; padding: 14px 16px; height: 100%;
        box-shadow: 0 1px 3px rgba(30, 42, 58, 0.05);
    }
    .insight-title { color: #16324F; font-weight: 700; font-size: 0.95rem; margin-bottom: 6px; }
    .insight-desc { color: #5A6B82; font-size: 0.85rem; line-height: 1.5; }
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------- 自定义数据上传分析（独立模式） ----------------

def _render_table_upload(res: dict):
    """渲染结构化表格（Excel / CSV）的分析结果。"""
    data = res["df"]
    s = U.table_summary(data)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("数据行数", f"{s['数据行数']:,}")
    c2.metric("字段数", f"{s['字段数']:,}")
    c3.metric("整体缺失率", f"{s['整体缺失率%']:.2f}%")
    c4.metric("完全重复行", f"{s['完全重复行数']:,}")

    if U.detect_ecommerce_schema(data):
        st.success(
            "检测到上传数据包含电商行为日志的核心字段（user_id / event_time / event_type / price 等），"
            "可在左侧切换回「内置电商行为数据」模式查看 RFM、漏斗与留存分析；"
            "若希望用上传数据替换内置数据集，可将其保存为 data/user_behavior.csv 后重启。"
        )

    st.subheader("字段质量报告")
    st.dataframe(U.table_quality(data), width="stretch", hide_index=True)

    desc = U.numeric_describe(data)
    if not desc.empty:
        st.subheader("数值列描述性统计")
        st.dataframe(desc, width="stretch", hide_index=True)

    st.subheader("单列分布")
    col_pick = st.selectbox("选择要查看分布的列", list(data.columns), key="upload_dist_col")
    dist = U.column_distribution(data, col_pick)
    if not dist.empty:
        x_col, y_col = dist.columns[0], dist.columns[1]
        fig = px.bar(dist, x=x_col, y=y_col, color=y_col, color_continuous_scale=COLOR_SCALE, text=y_col)
        fig.update_traces(textposition="outside")
        fig.update_layout(xaxis_title="", yaxis_title="数量", coloraxis_showscale=False)
        st.plotly_chart(apply_chart_style(fig, 340, margin=dict(t=20, l=40, r=20, b=60)), width="stretch")
    else:
        st.info("该列暂无法生成分布图。")

    corr = U.correlation_matrix(data)
    if not corr.empty:
        st.subheader("数值列相关性热力图")
        fig = px.imshow(corr, text_auto=".2f", aspect="auto", color_continuous_scale=COLOR_SCALE)
        st.plotly_chart(apply_chart_style(fig, 380, margin=dict(t=20, l=20, r=20, b=20)), width="stretch")

    st.subheader("数据预览（前 100 行）")
    st.dataframe(data.head(100), width="stretch", hide_index=True)

    st.subheader("导出上传数据分析结果")
    e1, e2 = st.columns(2)
    with e1:
        st.download_button(
            "⬇ 导出解析数据（CSV）",
            data=data.to_csv(index=False, encoding="utf-8-sig"),
            file_name=f"{Path(res['filename']).stem}_parsed.csv",
            mime="text/csv",
        )
    with e2:
        st.download_button(
            "⬇ 导出分析报告（Excel 多 Sheet）",
            data=U.build_excel_report(data, None, res["filename"]),
            file_name=f"{Path(res['filename']).stem}_analysis.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )


def _render_document_upload(res: dict):
    """渲染 Word / PDF 文档的文本分析结果。"""
    text = res["text"]
    sts = U.text_stats(text)
    c1, c2, c3, c4 = st.columns(4)
    if res["fmt"] == "PDF":
        c1.metric("页数", f"{res['pages']:,}")
    else:
        c1.metric("段落数", f"{res['paragraphs']:,}")
    c2.metric("总字符数", f"{sts['总字符数']:,}")
    c3.metric("中文字符数", f"{sts['中文字符数']:,}")
    c4.metric("非空行数", f"{sts['非空行数']:,}")

    with st.expander("文本基础统计明细"):
        st.dataframe(
            pd.DataFrame(list(sts.items()), columns=["指标", "数值"]),
            width="stretch", hide_index=True,
        )

    st.subheader("高频词 Top 20")
    words = U.top_words(text, 20)
    if not words.empty:
        fig = px.bar(
            words.sort_values("出现次数"),
            x="出现次数", y="词语", orientation="h",
            color="出现次数", color_continuous_scale=COLOR_SCALE, text="出现次数",
        )
        fig.update_traces(textposition="outside")
        fig.update_layout(xaxis_title="出现次数", yaxis_title="", coloraxis_showscale=False)
        st.plotly_chart(apply_chart_style(fig, 480, margin=dict(t=20, l=80, r=40, b=30)), width="stretch")
        st.dataframe(words, width="stretch", hide_index=True)
    else:
        st.info("未提取到有效词语，请检查文档是否包含可选中文本（扫描版 PDF 需先 OCR）。")

    if res["tables"]:
        st.subheader(f"文档内表格（共 {len(res['tables'])} 张）")
        for i, t in enumerate(res["tables"], 1):
            st.markdown(f"**表格 {i}**")
            st.dataframe(t.head(50), width="stretch", hide_index=True)

    with st.expander("提取文本预览（前 3000 字）"):
        st.text(text[:3000] if text else "（未提取到文本）")

    st.subheader("导出文档分析结果")
    e1, e2, e3 = st.columns(3)
    with e1:
        st.download_button(
            "⬇ 提取文本（TXT）",
            data=text.encode("utf-8-sig"),
            file_name=f"{Path(res['filename']).stem}_text.txt",
            mime="text/plain",
        )
    with e2:
        st.download_button(
            "⬇ 高频词统计（CSV）",
            data=words.to_csv(index=False, encoding="utf-8-sig"),
            file_name=f"{Path(res['filename']).stem}_words.csv",
            mime="text/csv",
        )
    with e3:
        st.download_button(
            "⬇ 分析报告（Excel）",
            data=U.build_excel_report(None, text, res["filename"]),
            file_name=f"{Path(res['filename']).stem}_analysis.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )


def render_upload_page():
    """「自定义上传数据」模式主页面。"""
    st.markdown(
        """
        <div class="dash-banner">
            <div class="dash-banner-title">📁 自定义数据上传分析</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.caption("支持 Excel（.xlsx/.xls）、CSV、Word（.docx）、PDF，单文件最大 50MB；仅在本地浏览器会话中解析，不上传至服务器。")

    uploaded = st.file_uploader(
        "上传要分析的文件",
        type=["xlsx", "xls", "csv", "docx", "pdf"],
        key="custom_upload",
        help="Excel / CSV 自动生成字段质量、描述统计、分布与相关性分析；Word / PDF 自动提取文本并统计高频词。",
    )
    if uploaded is None:
        st.info("请在上方选择文件，上传后即可自动生成分析报告。")
        c1, c2 = st.columns(2)
        with c1:
            st.markdown(
                '<div class="insight-card"><div class="insight-title">📈 表格数据（Excel / CSV）</div>'
                '<div class="insight-desc">字段类型推断、缺失率与重复行检测、逐列质量报告、数值列描述统计、'
                '单列分布图、数值相关性热力图，支持导出 CSV 与多 Sheet Excel 报告。</div></div>',
                unsafe_allow_html=True,
            )
        with c2:
            st.markdown(
                '<div class="insight-card"><div class="insight-title">📄 文档数据（Word / PDF）</div>'
                '<div class="insight-desc">提取段落与表格文本，统计页数/段落数、字符数、中英文词数，'
                '生成中文/英文高频词 Top20 图表，支持导出 TXT、词频 CSV 与 Excel 报告。</div></div>',
                unsafe_allow_html=True,
            )
        return

    file_bytes = uploaded.getvalue()
    sheet_name = None
    if Path(uploaded.name).suffix.lower() in (".xlsx", ".xls"):
        try:
            xls = pd.ExcelFile(io.BytesIO(file_bytes))
            if len(xls.sheet_names) > 1:
                sheet_name = st.selectbox("选择工作表", xls.sheet_names, key="upload_sheet")
        except Exception:  # noqa: BLE001 - 解析错误由 parse_upload 统一提示
            pass

    with st.spinner("正在解析并分析文件..."):
        res = U.parse_upload(file_bytes, uploaded.name, sheet_name)

    if res["error"]:
        st.error(res["error"])
        return
    st.caption(f"当前文件：{res['filename']}（{res['fmt']}）")
    if res["kind"] == "table":
        _render_table_upload(res)
    else:
        _render_document_upload(res)

    st.markdown(
        '<div class="dash-footer">自定义数据仅在本地会话中解析 · '
        '如需切换回内置电商行为分析，请在左侧选择「内置电商行为数据」</div>',
        unsafe_allow_html=True,
    )


@st.cache_data(show_spinner="正在加载并清洗真实电商行为数据...")
def load_cleaned_data() -> tuple[pd.DataFrame, dict]:
    if not OUTPUT_PATH.exists():
        generate(save=True)
    df, report = clean_run(save=True)
    return df, report


def ensure_started():
    """数据不存在时自动引导，老师无需手动执行任何脚本。"""
    if not OUTPUT_PATH.exists() and not CLEANED_PATH.exists():
        generate(save=True)


# ---------------- 侧边栏顶部：分析模式切换 ----------------
st.sidebar.title("📊 电商用户行为分析")
analysis_mode = st.sidebar.radio(
    "分析模式",
    ["内置电商行为数据", "自定义上传数据"],
    key="analysis_mode",
)
st.sidebar.divider()

if analysis_mode == "自定义上传数据":
    render_upload_page()
    st.stop()

ensure_started()
df, quality_report = load_cleaned_data()

# ---------------- 侧边栏 ----------------
st.sidebar.subheader("筛选条件")
categories = sorted(df["category"].dropna().unique().tolist())
min_date, max_date = df["event_time"].min().date(), df["event_time"].max().date()

selected_cats = st.sidebar.multiselect(
    "商品品类", categories, default=categories, key="cat_sel"
)
date_range = st.sidebar.date_input(
    "时间范围", value=(min_date, max_date), min_value=min_date, max_value=max_date,
    key="date_sel",
)
def _reset_filters():
    """在 widget 实例化前重置筛选状态（Streamlit 回调规范）。"""
    st.session_state["cat_sel"] = categories
    st.session_state["date_sel"] = (min_date, max_date)


st.sidebar.button("重置筛选", on_click=_reset_filters, width="stretch")

# 兼容只选单日的情况：仅统计该日，而非退化为全量
if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
    d1, d2 = pd.Timestamp(date_range[0]), pd.Timestamp(date_range[1]) + pd.Timedelta(days=1)
    mask = (df["event_time"] >= d1) & (df["event_time"] < d2)
    date_active = (date_range[0] != min_date) or (date_range[1] != max_date)
elif isinstance(date_range, (tuple, list)) and len(date_range) == 1:
    d1, d2 = pd.Timestamp(date_range[0]), pd.Timestamp(date_range[0]) + pd.Timedelta(days=1)
    mask = (df["event_time"] >= d1) & (df["event_time"] < d2)
    date_active = True
else:
    mask = pd.Series(True, index=df.index)
    date_active = False
cat_active = len(selected_cats) < len(categories)
is_filtered = cat_active or date_active
filtered = df[mask & df["category"].isin(selected_cats)].copy()

st.sidebar.divider()
st.sidebar.metric("当前筛选行为数", f"{len(filtered):,}")
st.sidebar.metric("覆盖用户数", f"{filtered['user_id'].nunique():,}")
st.sidebar.caption("数据来源：Kaggle 公开电商行为数据集（2019-Oct 抽样 50 万条）")

if filtered.empty:
    st.warning("当前筛选条件下没有数据，请调整品类或时间范围，或点击左侧「重置筛选」。")
    st.stop()

# ---------------- 顶部 Banner（U3） ----------------
st.markdown(
    """
    <div class="dash-banner">
        <div class="dash-banner-title">📊 电商用户行为分析与 RFM / 留存看板</div>
    </div>
    """,
    unsafe_allow_html=True,
)
if is_filtered:
    parts = []
    if cat_active:
        parts.append(f"{len(selected_cats)}/{len(categories)} 个品类")
    if date_active:
        d_start = date_range[0] if isinstance(date_range, (tuple, list)) else min_date
        d_end = (date_range[1] if isinstance(date_range, (tuple, list)) and len(date_range) == 2
                 else date_range[0] if isinstance(date_range, (tuple, list)) else min_date)
        parts.append(f"{d_start} ~ {d_end}")
    st.info(f"当前已启用筛选（{' ｜ '.join(parts)}），以下指标随筛选范围联动；可在左侧点「重置筛选」恢复全量。")

tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(
    ["① 整体概览", "② 转化漏斗", "③ RFM 用户分群", "④ 留存分析", "⑤ 品类与时段", "⑥ 数据说明与导出"]
)

# ---------- ① 整体概览 ----------
with tab1:
    ov = M.overview(filtered)

    # 核心洞察摘要卡（F5，随筛选联动自动生成）
    _rfm_d, _rfm_s = M.rfm(filtered)
    _funnel = M.funnel(filtered)
    _rep = M.repeat_stats(filtered)
    _ret_d, _ret_s = M.retention_daily(filtered)
    _vip = _rfm_s[_rfm_s["客户分群"] == "重要价值客户"]
    _vip_share = f"{_vip.iloc[0]['消费占比%']:.1f}%" if len(_vip) else "—"
    _vip_users = f"{_vip.iloc[0]['用户占比%']:.1f}%" if len(_vip) else "—"
    _conv = ov["购买转化率(事件级)"]
    _drop = "—"
    if len(_funnel) >= 2:
        _rates = [
            (_funnel.iloc[i]["用户数"] / _funnel.iloc[i - 1]["用户数"] * 100,
             f"{_funnel.iloc[i - 1]['环节']}→{_funnel.iloc[i]['环节']}")
            for i in range(1, len(_funnel)) if _funnel.iloc[i - 1]["用户数"] > 0
        ]
        if _rates:
            _low, _stage = min(_rates, key=lambda x: x[0])
            _drop = f"{_stage}（{_low:.1f}%）"
    _insights = [
        ("💎 高价值客户", f"「重要价值客户」占购买用户 {_vip_users}，贡献 {_vip_share} 的成交额", "#2E6BE6"),
        ("📉 转化关键环节", f"事件级购买转化率 {_conv}%；流失最大环节为 {_drop}", "#E85D75"),
        ("🔁 留存与复购", f"次日留存 {_ret_s['次日留存率%']}%，购买用户复购率 {_rep['复购率%']}%", "#00B3A6"),
    ]
    _icols = st.columns(3)
    for _col, (_title, _desc, _accent) in zip(_icols, _insights):
        _col.markdown(
            f"<div class='insight-card' style='border-left-color:{_accent}'>"
            f"<div class='insight-title'>{_title}</div>"
            f"<div class='insight-desc'>{_desc}</div></div>",
            unsafe_allow_html=True,
        )

    kpis = [
        ("总成交额 GMV", f"¥{ov['总成交额(GMV)']:,.0f}"),
        ("订单数", f"{ov['订单数']:,}"),
        ("独立用户 UV", f"{ov['独立用户数(UV)']:,}"),
        ("客单价", f"¥{ov['客单价']:,.2f}"),
        ("购买转化率", f"{ov['购买转化率(事件级)']}%"),
        ("人均行为数", f"{ov['人均行为数']}"),
    ]
    cols = st.columns(3)
    for i, (label, val) in enumerate(kpis):
        cols[i % 3].metric(label, val)

    st.subheader("每日成交额与活跃用户趋势")
    daily = (
        filtered.copy()
        .assign(day=filtered["event_time"].dt.date)
        .groupby("day")
        .agg(
            GMV=("price", lambda s: s[filtered.loc[s.index, "event_type"] == "purchase"].sum()),
            活跃用户=("user_id", "nunique"),
            行为数=("event_type", "size"),
        )
        .reset_index()
    )
    fig = go.Figure()
    fig.add_trace(
        go.Bar(x=daily["day"], y=daily["GMV"], name="GMV (¥)", marker_color="#4C9AFF", opacity=0.75)
    )
    fig.add_trace(
        go.Scatter(
            x=daily["day"], y=daily["活跃用户"], name="活跃用户数",
            yaxis="y2", line=dict(color="#E85D75", width=2),
        )
    )
    apply_chart_style(
        fig, height=380,
        barmode="group", hovermode="x unified",
        yaxis=dict(title="GMV (¥)"),
        yaxis2=dict(title="活跃用户数", overlaying="y", side="right"),
        legend=dict(orientation="h", y=1.08),
        margin=dict(t=50, l=60, r=60, b=40),
    )
    st.plotly_chart(fig, width="stretch")

    st.caption(f"数据区间：{ov['数据起始']} ~ {ov['数据截止']} ｜ 总行为数：{ov['总行为数']:,} ｜ 独立商品数：{ov['独立商品数']:,}")

# ---------- ② 转化漏斗 ----------
with tab2:
    f = M.funnel(filtered)
    c1, c2 = st.columns([1.2, 1])
    with c1:
        fig = go.Figure(
            go.Funnel(
                y=f["环节"],
                x=f["用户数"],
                textinfo="value+percent initial",
                marker=dict(color=COLOR_SEQ),
            )
        )
        apply_chart_style(fig, height=400, margin=dict(t=30, l=40, r=40, b=30))
        st.plotly_chart(fig, width="stretch")
    with c2:
        st.subheader("漏斗明细")
        st.dataframe(f, width="stretch", hide_index=True)
        browse = f.loc[f["环节"] == "浏览", "用户数"].values[0]
        buy = f.loc[f["环节"] == "购买", "用户数"].values[0]
        st.info(
            f"业务观察：浏览用户 {browse:,} 人，最终购买 {buy:,} 人，"
            f"浏览→购买整体转化率 {buy / browse * 100:.2f}%；"
            "可结合各环节转化率定位流失最大的环节，针对性优化转化路径。"
        )

# ---------- ③ RFM 用户分群 ----------
with tab3:
    rfm_detail, rfm_summary = M.rfm(filtered)
    st.subheader("客户价值八分群汇总")
    c1, c2 = st.columns([1.3, 1])
    with c1:
        fig = px.bar(
            rfm_summary.sort_values("用户数", ascending=True),
            x="用户数", y="客户分群", orientation="h",
            color="消费占比%", color_continuous_scale=COLOR_SCALE,
            text="用户数", height=420,
        )
        fig.update_traces(textposition="outside")
        apply_chart_style(fig, height=420, margin=dict(t=20, l=110, r=40, b=30), coloraxis_showscale=False)
        st.plotly_chart(fig, width="stretch")
    with c2:
        st.dataframe(rfm_summary, width="stretch", hide_index=True)

    st.subheader("分群策略建议")
    st.markdown(
        "- **重要价值客户**（高 R / 高 F / 高 M）：核心资产，提供会员专属权益与优先服务，防止流失。\n"
        "- **重要保持客户**（低 R / 高 F / 高 M）：历史高价值但近期沉默，通过召回券与个性化推送激活。\n"
        "- **重要发展客户**（高 R / 低 F / 高 M）：近期消费高但频次低，引导复购与连带购买。\n"
        "- **一般挽留客户**（低 R / 低 F / 低 M）：价值偏低，控制营销投入，低成本触达即可。"
    )
    with st.expander("查看 RFM 用户明细（前 500 行）"):
        st.dataframe(rfm_detail.head(500), width="stretch", hide_index=True)

# ---------- ④ 留存分析 ----------
with tab4:
    ret_daily, ret_summary = M.retention_daily(filtered)
    k1, k2, k3 = st.columns(3)
    k1.metric("次日留存率", f"{ret_summary['次日留存率%']}%")
    k2.metric("7 日留存率", f"{ret_summary['7日留存率%']}%")
    k3.metric("30 日留存率", f"{ret_summary['30日留存率%']}%")

    st.subheader("月度购买留存热力矩阵（行=首购月，列=首购后第 N 月）")
    mat = M.retention_monthly(filtered)
    fig = px.imshow(
        mat, text_auto=".1f", aspect="auto", color_continuous_scale=COLOR_SCALE,
        labels=dict(x="首购后第 N 月", y="首购月份", color="留存率 %"),
    )
    apply_chart_style(fig, height=380, margin=dict(t=20, l=60, r=20, b=20))
    st.plotly_chart(fig, width="stretch")

    with st.expander("查看逐日留存明细"):
        st.dataframe(ret_daily.tail(60), width="stretch", hide_index=True)

# ---------- ⑤ 品类与时段 ----------
with tab5:
    cat = M.category_stats(filtered)
    st.subheader("品类表现")
    c1, c2 = st.columns([1.3, 1])
    with c1:
        fig = px.bar(
            cat.sort_values("GMV", ascending=True), x="GMV", y="category",
            orientation="h", color="GMV", color_continuous_scale=COLOR_SCALE,
            height=380,
        )
        apply_chart_style(fig, height=380, margin=dict(t=20, l=90, r=40, b=30), coloraxis_showscale=False)
        st.plotly_chart(fig, width="stretch")
    with c2:
        st.dataframe(cat, width="stretch", hide_index=True)

    st.subheader("24 小时行为与购买转化")
    hourly = M.hourly_stats(filtered)
    fig = go.Figure()
    fig.add_trace(go.Bar(x=hourly["hour"], y=hourly["行为数"], name="行为数", marker_color="#4C9AFF"))
    fig.add_trace(
        go.Scatter(
            x=hourly["hour"], y=hourly["购买转化率%"], name="购买转化率 %",
            yaxis="y2", line=dict(color="#F5A623", width=3),
        )
    )
    apply_chart_style(
        fig, height=320,
        hovermode="x unified",
        xaxis=dict(title="小时", dtick=2),
        yaxis=dict(title="行为数"),
        yaxis2=dict(title="购买转化率 %", overlaying="y", side="right"),
        legend=dict(orientation="h", y=1.1),
        margin=dict(t=45, l=60, r=60, b=40),
    )
    st.plotly_chart(fig, width="stretch")

    rep = M.repeat_stats(filtered)
    st.info(
        f"复购分析：购买用户 {rep['购买用户数']:,} 人，其中复购用户 {rep['复购用户数']:,} 人，"
        f"复购率 {rep['复购率%']}%，人均购买 {rep['人均购买次数']} 次，最高 {rep['最高购买次数']} 次。"
    )

    # 品牌与热销商品 Top10 排行（F3）
    st.subheader("品牌与热销商品 Top 10（按 GMV）")
    tb = M.top_brands(filtered, 10)
    tp = M.top_products(filtered, 10)
    c1, c2 = st.columns([1.1, 1])
    with c1:
        st.markdown("**品牌 GMV Top 10**")
        if not tb.empty:
            fig = px.bar(
                tb.sort_values("GMV", ascending=True), x="GMV", y="brand",
                orientation="h", color="GMV", color_continuous_scale=COLOR_SCALE,
                height=380,
            )
            apply_chart_style(fig, height=380, margin=dict(t=15, l=90, r=40, b=30), coloraxis_showscale=False)
            st.plotly_chart(fig, width="stretch")
        else:
            st.info("当前筛选下无购买数据")
    with c2:
        st.markdown("**热销商品 GMV Top 10**")
        st.dataframe(tp, width="stretch", hide_index=True)

# ---------- ⑥ 数据说明与导出 ----------
with tab6:
    st.subheader("数据清洗质量报告")
    st.dataframe(
        pd.DataFrame(list(quality_report.items()), columns=["指标", "数值"]),
        width="stretch", hide_index=True,
    )
    st.subheader("一键导出分析结果（CSV）")
    rfm_detail, rfm_summary = M.rfm(filtered)
    exp1, exp2, exp3, exp4 = st.columns(4)
    with exp1:
        st.download_button(
            "清洗后数据", data=filtered.to_csv(index=False, encoding="utf-8-sig"),
            file_name="user_behavior_cleaned.csv", mime="text/csv",
        )
    with exp2:
        st.download_button(
            "RFM 用户明细", data=rfm_detail.to_csv(index=False, encoding="utf-8-sig"),
            file_name="rfm_detail.csv", mime="text/csv",
        )
    with exp3:
        st.download_button(
            "RFM 分群汇总", data=rfm_summary.to_csv(index=False, encoding="utf-8-sig"),
            file_name="rfm_summary.csv", mime="text/csv",
        )
    with exp4:
        st.download_button(
            "品类分析", data=M.category_stats(filtered).to_csv(index=False, encoding="utf-8-sig"),
            file_name="category_stats.csv", mime="text/csv",
        )

    exp5, exp6, exp7, exp8 = st.columns(4)
    _daily_export = (
        filtered.assign(day=filtered["event_time"].dt.date)
        .groupby("day")
        .agg(GMV=("price", lambda s: s[filtered.loc[s.index, "event_type"] == "purchase"].sum()),
             活跃用户=("user_id", "nunique"), 行为数=("event_type", "size"))
        .reset_index()
    )
    with exp5:
        st.download_button(
            "转化漏斗", data=M.funnel(filtered).to_csv(index=False, encoding="utf-8-sig"),
            file_name="funnel.csv", mime="text/csv",
        )
    with exp6:
        st.download_button(
            "留存矩阵", data=M.retention_monthly(filtered).to_csv(encoding="utf-8-sig"),
            file_name="retention_monthly.csv", mime="text/csv",
        )
    with exp7:
        st.download_button(
            "每日趋势", data=_daily_export.to_csv(index=False, encoding="utf-8-sig"),
            file_name="daily_trend.csv", mime="text/csv",
        )
    with exp8:
        st.download_button(
            "品牌/商品 Top10",
            data=pd.concat(
                [M.top_brands(filtered, 10).assign(维度="品牌", 名称=lambda d: d["brand"]).drop(columns="brand"),
                 M.top_products(filtered, 10).assign(维度="商品", 名称=lambda d: d["product_id"]).drop(columns="product_id")],
                ignore_index=True,
            )[["维度", "名称", "订单数", "GMV", "购买用户数"]].to_csv(index=False, encoding="utf-8-sig"),
            file_name="top10_brand_product.csv", mime="text/csv",
        )

    st.subheader("一键导出 Excel（多 Sheet 汇总）")
    st.caption("Excel 汇总各维度分析表（10 个 Sheet）；清洗后明细与 RFM 用户明细数据量大，请用上方 CSV 按钮单独导出。")
    if st.button("生成并下载 Excel 汇总报告", width="stretch"):
        with st.spinner("正在打包 Excel 汇总表..."):
            buf = io.BytesIO()
            with pd.ExcelWriter(buf, engine="openpyxl") as writer:
                pd.DataFrame(list(quality_report.items()), columns=["指标", "数值"]).to_excel(
                    writer, sheet_name="清洗质量报告", index=False)
                pd.DataFrame(list(M.overview(filtered).items()), columns=["指标", "数值"]).to_excel(
                    writer, sheet_name="整体概览", index=False)
                M.funnel(filtered).to_excel(writer, sheet_name="转化漏斗", index=False)
                rfm_summary.to_excel(writer, sheet_name="RFM分群汇总", index=False)
                M.retention_monthly(filtered).to_excel(writer, sheet_name="月度留存矩阵")
                M.category_stats(filtered).to_excel(writer, sheet_name="品类分析", index=False)
                M.hourly_stats(filtered).to_excel(writer, sheet_name="时段分析", index=False)
                M.top_brands(filtered, 10).to_excel(writer, sheet_name="品牌Top10", index=False)
                M.top_products(filtered, 10).to_excel(writer, sheet_name="商品Top10", index=False)
                _daily_export.to_excel(writer, sheet_name="每日趋势", index=False)
            excel_bytes = buf.getvalue()
        st.success(f"已生成，共 {len(excel_bytes)/1000:.0f} KB，点击下方按钮下载。")
        st.download_button(
            "⬇ 下载 Excel 汇总报告",
            data=excel_bytes,
            file_name="ecommerce_analysis_report.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    st.caption("说明：数据取自 Kaggle 公开电商行为数据集并按固定步长系统抽样，所有指标均可复现，报告与运行结果严格一致。")

    with st.expander("指标口径与计算方法说明（供报告核对）"):
        st.markdown(
            "**数据来源与抽样**  \n"
            "Kaggle 公开数据集 *eCommerce behavior data from multi category store*（REES46，CC BY 4.0），"
            "取 `2019-Oct` 全月约 4000 万行，按固定步长 `every_n=80` 均匀系统抽样 50 万条，覆盖整月，完全可复现。\n\n"
            "**数据清洗规则**  \n"
            "① 解析 `event_time` 并按数据主区间过滤非法/越界时间；② 仅保留 `view/cart/purchase` 等合法行为类型；"
            "③ 剔除异常价格（≤0 或 >50000）；④ 缺失品类/品牌填充为「未分类 / 未知品牌」；⑤ 去除完全重复记录。\n\n"
            "**整体概览 KPI**  \n"
            "- **GMV**：`purchase` 事件的 `price` 之和；**订单数**：`purchase` 事件条数；**客单价**：GMV ÷ 订单数。\n"
            "- **独立用户 UV**：去重 `user_id` 数；**购买转化率（事件级）**：订单数 ÷ 浏览事件数；"
            "**人均行为数**：总行为数 ÷ UV。\n\n"
            "**转化漏斗（用户级）**  \n"
            "统计完成过各行为的去重用户数，相对首环节（浏览）转化率 = 该环节用户数 ÷ 浏览用户数；"
            "仅展示数据中实际存在的环节（本数据集无「收藏」）。\n\n"
            "**RFM 用户价值八分群**  \n"
            "仅基于 `purchase` 行为，按用户计算 R（最近一次购买距数据末日+1 天的天数，越小越好）、"
            "F（购买频次）、M（累计消费金额）；各维度按分位数均匀打 1~5 分（R 方向反转），"
            "以 3 分为界将 R/F/M 判为高/低，组合成八类客户分群。\n\n"
            "**留存分析**  \n"
            "- 次日 / 7 日 / 30 日留存：按用户**首次活跃日**构建队列，统计第 1/7/30 天仍活跃的用户占比；"
            "仅对观察窗口已成熟的队列求均值，避免尾部未成熟队列拉低结果。\n"
            "- 月度购买留存热力矩阵：按用户**首次购买月**构建队列，统计首购后第 N 月的复购用户占比。\n\n"
            "**复购率**：购买用户中购买次数 ≥ 2 的占比；**人均购买次数**：购买用户的平均订单数。"
        )

# ---------------- 页脚（U3） ----------------
st.markdown(
    '<div class="dash-footer">数据来源：Kaggle 公开电商行为数据集（2019-Oct 抽样 50 万条） · '
    '指标口径与计算方法见「⑥ 数据说明与导出」 · '
    '如需分析自己的 Excel / Word / PDF 数据，请在左侧切换「自定义上传数据」模式</div>',
    unsafe_allow_html=True,
)
