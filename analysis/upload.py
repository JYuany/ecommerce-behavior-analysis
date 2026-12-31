# -*- coding: utf-8 -*-
"""自定义数据上传解析与分析模块。

支持格式：
- Excel / CSV（.xlsx / .xls / .csv）：结构化表格分析
- Word（.docx）：段落、表格提取与文本分析
- PDF（.pdf）：分页文本提取与文本分析

对外提供统一入口 parse_upload() 以及表格/文本两类分析函数，
供 app.py 的「自定义上传数据」模式调用。
"""

from __future__ import annotations

import io
import re
from collections import Counter
from pathlib import Path

import pandas as pd

TABLE_EXTS = {".xlsx", ".xls", ".csv"}
DOC_EXTS = {".docx", ".pdf"}
SUPPORTED_EXTS = TABLE_EXTS | DOC_EXTS
MAX_UPLOAD_MB = 50

# 中文常见虚词 / 标点停用词（用于文本高频词统计）
STOP_WORDS = {
    "的", "了", "和", "是", "在", "有", "与", "及", "等", "为", "对", "中", "上", "下",
    "这", "那", "一个", "我们", "你们", "他们", "可以", "通过", "进行", "以及", "或者",
    "但是", "因为", "所以", "如果", "需要", "使用", "用于", "我们", "其中", "同时",
    "已经", "能够", "应该", "主要", "相关", "方面", "包括", "例如", "这个", "那个",
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "not",
    "you", "your", "our", "has", "have", "been", "will", "can", "all", "more", "into",
}


def parse_upload(file_bytes: bytes, filename: str, sheet_name: str | None = None) -> dict:
    """解析上传文件，返回统一结构的结果字典。

    Returns
    -------
    dict
        kind: "table" 或 "document"
        fmt: "Excel" / "CSV" / "Word" / "PDF"
        df: 表格数据（kind=table 时）
        sheets: Excel 工作表列表（kind=table 时）
        text: 提取文本（kind=document 时）
        pages / paragraphs / tables: 文档结构信息（kind=document 时）
        error: 解析失败时的中文错误说明
    """
    ext = Path(filename).suffix.lower()
    base = {"filename": filename, "fmt": "", "kind": "", "error": None}

    if ext not in SUPPORTED_EXTS:
        return {**base, "error": f"不支持的文件格式 {ext}，请上传 Excel / CSV / Word / PDF 文件。"}
    if len(file_bytes) > MAX_UPLOAD_MB * 1024 * 1024:
        return {**base, "error": f"文件超过 {MAX_UPLOAD_MB}MB 上限，请压缩或拆分后再上传。"}

    try:
        if ext in TABLE_EXTS:
            return _parse_table(file_bytes, ext, sheet_name, base)
        if ext == ".docx":
            return _parse_docx(file_bytes, base)
        if ext == ".pdf":
            return _parse_pdf(file_bytes, base)
    except Exception as exc:  # noqa: BLE001 - 统一向用户展示友好错误
        return {**base, "error": f"解析失败：{type(exc).__name__} - {exc}"}
    return {**base, "error": "未知解析错误"}


def _parse_table(file_bytes: bytes, ext: str, sheet_name: str | None, base: dict) -> dict:
    if ext == ".csv":
        # 依次尝试常见中文编码，避免 GBK CSV 乱码
        last_err = None
        for enc in ("utf-8-sig", "gb18030", "utf-8", "latin1"):
            try:
                df = pd.read_csv(io.BytesIO(file_bytes), encoding=enc)
                break
            except UnicodeDecodeError as exc:
                last_err = exc
        else:
            raise last_err or ValueError("无法识别 CSV 编码")
        return {**base, "fmt": "CSV", "kind": "table", "df": df, "sheets": []}

    xls = pd.ExcelFile(io.BytesIO(file_bytes))
    sheets = list(xls.sheet_names)
    target = sheet_name if sheet_name in sheets else sheets[0]
    df = pd.read_excel(io.BytesIO(file_bytes), sheet_name=target)
    return {**base, "fmt": "Excel", "kind": "table", "df": df, "sheets": sheets, "sheet": target}


def _parse_docx(file_bytes: bytes, base: dict) -> dict:
    from docx import Document

    doc = Document(io.BytesIO(file_bytes))
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]
    tables = []
    for tbl in doc.tables:
        rows = [[c.text.strip() for c in row.cells] for row in tbl.rows]
        if not rows:
            continue
        header, body = rows[0], rows[1:]
        if body:
            col_len = max(len(r) for r in body)
            header = (header + [""] * col_len)[:col_len]
            body = [(r + [""] * col_len)[:col_len] for r in body]
            tables.append(pd.DataFrame(body, columns=header))
        elif any(header):
            tables.append(pd.DataFrame([header]))

    text_parts = list(paragraphs)
    for t in tables:
        text_parts.extend(str(v) for v in t.astype(str).values.flatten() if str(v).strip())
    return {
        **base,
        "fmt": "Word",
        "kind": "document",
        "text": "\n".join(text_parts),
        "paragraphs": len(paragraphs),
        "tables": tables,
        "pages": None,
    }


def _parse_pdf(file_bytes: bytes, base: dict) -> dict:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(file_bytes))
    page_texts = [(page.extract_text() or "").strip() for page in reader.pages]
    return {
        **base,
        "fmt": "PDF",
        "kind": "document",
        "text": "\n".join(t for t in page_texts if t),
        "pages": len(reader.pages),
        "paragraphs": None,
        "tables": [],
    }


# ---------------- 结构化表格分析 ----------------

def infer_column_types(df: pd.DataFrame) -> dict:
    """推断每列为数值 / 时间 / 文本 / 布尔 / 空列。"""
    types = {}
    for col in df.columns:
        s = df[col].dropna()
        if s.empty:
            types[col] = "空列"
            continue
        if pd.api.types.is_bool_dtype(s):
            types[col] = "布尔"
        elif pd.api.types.is_numeric_dtype(s):
            types[col] = "数值"
        elif pd.api.types.is_datetime64_any_dtype(s):
            types[col] = "时间"
        else:
            sample = s.astype(str).head(200)
            parsed = pd.to_datetime(sample, errors="coerce", format="mixed")
            if parsed.notna().mean() >= 0.8:
                types[col] = "时间"
            else:
                types[col] = "文本"
    return types


def table_quality(df: pd.DataFrame) -> pd.DataFrame:
    """逐列数据质量报告：类型、非空、缺失、唯一值、示例。"""
    types = infer_column_types(df)
    rows = []
    n = len(df)
    for col in df.columns:
        s = df[col]
        missing = int(s.isna().sum() + (s.astype(str).str.strip() == "").sum())
        missing = min(missing, n)
        sample_vals = [str(v)[:30] for v in s.dropna().head(3).tolist()]
        rows.append({
            "列名": str(col),
            "推断类型": types[col],
            "非空数": n - missing,
            "缺失数": missing,
            "缺失率%": round(missing / n * 100, 2) if n else 0.0,
            "唯一值数": int(s.nunique(dropna=True)),
            "示例值": " | ".join(sample_vals),
        })
    return pd.DataFrame(rows)


def table_summary(df: pd.DataFrame) -> dict:
    """表级概览指标。"""
    missing_cells = int(df.isna().sum().sum())
    total_cells = max(len(df) * len(df.columns), 1)
    return {
        "数据行数": len(df),
        "字段数": len(df.columns),
        "总单元格数": total_cells,
        "缺失单元格": missing_cells,
        "整体缺失率%": round(missing_cells / total_cells * 100, 2),
        "完全重复行数": int(df.duplicated().sum()),
    }


def numeric_describe(df: pd.DataFrame) -> pd.DataFrame:
    """数值列描述性统计（保留两位小数）。"""
    num = df.select_dtypes(include="number")
    if num.empty:
        return pd.DataFrame()
    return num.describe().T.round(2).reset_index().rename(columns={"index": "数值列"})


def correlation_matrix(df: pd.DataFrame) -> pd.DataFrame:
    """数值列相关系数矩阵（至少 2 个数值列才有意义）。"""
    num = df.select_dtypes(include="number")
    if num.shape[1] < 2:
        return pd.DataFrame()
    return num.corr(numeric_only=True).round(3)


def column_distribution(df: pd.DataFrame, col: str, top_n: int = 15) -> pd.DataFrame:
    """单列分布：数值列分箱统计，类别列取值计数。"""
    if col not in df.columns:
        return pd.DataFrame()
    s = df[col].dropna()
    if pd.api.types.is_numeric_dtype(s):
        try:
            bins = pd.cut(s, bins=min(20, max(5, int(s.nunique() ** 0.5))), duplicates="drop")
            out = bins.value_counts().sort_index().reset_index()
            out.columns = ["区间", "数量"]
            out["区间"] = out["区间"].astype(str)
            return out
        except Exception:  # noqa: BLE001
            return pd.DataFrame()
    out = s.astype(str).value_counts().head(top_n).reset_index()
    out.columns = ["取值", "数量"]
    return out


def detect_ecommerce_schema(df: pd.DataFrame) -> bool:
    """检测上传表格是否符合本项目电商行为日志的核心字段。"""
    cols = {str(c).lower() for c in df.columns}
    keys = {"user_id", "event_time", "event_type", "price", "product_id"}
    return len(cols & keys) >= 3


# ---------------- 文档文本分析 ----------------

def text_stats(text: str) -> dict:
    """文本基础统计。"""
    clean = text or ""
    cjk = len(re.findall(r"[\u4e00-\u9fff]", clean))
    en_words = len(re.findall(r"[A-Za-z]+", clean))
    digits = len(re.findall(r"\d+", clean))
    lines = [ln.strip() for ln in clean.splitlines() if ln.strip()]
    return {
        "总字符数": len(clean),
        "中文字符数": cjk,
        "英文词数": en_words,
        "数字串数": digits,
        "非空行数": len(lines),
        "平均每行字符": round(len(clean) / len(lines), 1) if lines else 0.0,
    }


def top_words(text: str, top_n: int = 20) -> pd.DataFrame:
    """中文/英文高频词统计（jieba 分词 + 停用词过滤）。"""
    clean = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9\s]", " ", text or "")
    try:
        import jieba

        tokens = [
            w.lower() for w in jieba.lcut(clean)
            if len(w) >= 2 and not w.isdigit() and w.lower() not in STOP_WORDS
        ]
    except Exception:  # noqa: BLE001 - 极端情况下退化为正则分词
        tokens = [
            w.lower() for w in re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z]{2,}", clean)
            if w.lower() not in STOP_WORDS
        ]
    counter = Counter(tokens)
    if not counter:
        return pd.DataFrame(columns=["词语", "出现次数"])
    return pd.DataFrame(counter.most_common(top_n), columns=["词语", "出现次数"])


def build_excel_report(df: pd.DataFrame | None, text: str | None, filename: str) -> bytes:
    """将上传数据的分析结果打包为多 Sheet Excel。"""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        if df is not None:
            pd.DataFrame(list(table_summary(df).items()), columns=["指标", "数值"]).to_excel(
                writer, sheet_name="表级概览", index=False)
            table_quality(df).to_excel(writer, sheet_name="字段质量报告", index=False)
            desc = numeric_describe(df)
            if not desc.empty:
                desc.to_excel(writer, sheet_name="描述性统计", index=False)
            df.head(1000).to_excel(writer, sheet_name="数据预览", index=False)
        if text is not None:
            pd.DataFrame(list(text_stats(text).items()), columns=["指标", "数值"]).to_excel(
                writer, sheet_name="文本统计", index=False)
            top_words(text).to_excel(writer, sheet_name="高频词Top20", index=False)
    return buf.getvalue()
