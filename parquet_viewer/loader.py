"""Parquet 读取与元数据/统计信息提取（不依赖 GUI，可单独使用与测试）。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from pandas.api import types as ptypes

PARQUET_EXTENSIONS = (".parquet", ".parq", ".pq")


def is_parquet_path(path: str) -> bool:
    return os.path.isfile(path) and path.lower().endswith(PARQUET_EXTENSIONS)


def human_size(num: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(num) < 1024 or unit == "TB":
            return f"{num:.0f} {unit}" if unit == "B" else f"{num:.2f} {unit}"
        num /= 1024
    return f"{num:.2f} TB"


@dataclass
class ParquetInfo:
    path: str
    file_size: int
    num_rows: int
    num_columns: int
    num_leaf_columns: int
    num_row_groups: int
    created_by: str
    format_version: str
    serialized_size: int
    key_value: dict[str, str] = field(default_factory=dict)


def read_info(path: str) -> ParquetInfo:
    with pq.ParquetFile(path) as pf:
        md = pf.metadata
        kv: dict[str, str] = {}
        if md.metadata:
            for k, v in md.metadata.items():
                kv[k.decode("utf-8", "replace")] = v.decode("utf-8", "replace")
        return ParquetInfo(
            path=os.path.abspath(path),
            file_size=os.path.getsize(path),
            num_rows=md.num_rows,
            num_columns=len(pf.schema_arrow),
            num_leaf_columns=md.num_columns,
            num_row_groups=md.num_row_groups,
            created_by=md.created_by or "",
            format_version=str(md.format_version),
            serialized_size=md.serialized_size,
            key_value=kv,
        )


def table_to_pandas(table: pa.Table) -> pd.DataFrame:
    """把 Arrow 表转换为 DataFrame，遇到越界时间戳等问题时逐级降级。"""
    try:
        return table.to_pandas()
    except (pa.ArrowException, ValueError, OverflowError):
        pass
    try:
        return table.to_pandas(timestamp_as_object=True, date_as_object=True)
    except (pa.ArrowException, ValueError, OverflowError):
        pass
    data = {}
    for name, column in zip(table.column_names, table.columns):
        key = name
        while key in data:  # 防止重名列被覆盖
            key = f"{key}_"
        data[key] = column.to_pylist()
    return pd.DataFrame(data)


def load_dataframe(
    path: str, max_rows: int | None = None, columns: list[str] | None = None
) -> tuple[pd.DataFrame, bool]:
    """读取 Parquet 为 DataFrame。

    max_rows 为 None 或 0 时读取全部；否则仅读取前 max_rows 行（按批读取，避免整文件进内存）。
    返回 (DataFrame, 是否被截断)。
    """
    with pq.ParquetFile(path) as pf:
        total = pf.metadata.num_rows
        if not max_rows or total <= max_rows:
            return table_to_pandas(pf.read(columns=columns)), False

        batches: list[pa.RecordBatch] = []
        count = 0
        for batch in pf.iter_batches(batch_size=min(65536, max_rows), columns=columns):
            batches.append(batch)
            count += batch.num_rows
            if count >= max_rows:
                break
        table = pa.Table.from_batches(batches).slice(0, max_rows)
        return table_to_pandas(table), True


# ---------------------------------------------------------------------------
# 以下函数返回用于界面展示的 DataFrame
# ---------------------------------------------------------------------------

def summary_frame(info: ParquetInfo) -> pd.DataFrame:
    rows = [
        ("文件路径", info.path),
        ("文件大小", f"{human_size(info.file_size)} ({info.file_size:,} 字节)"),
        ("总行数", f"{info.num_rows:,}"),
        ("列数（顶层字段）", f"{info.num_columns:,}"),
        ("物理列数（叶子列）", f"{info.num_leaf_columns:,}"),
        ("行组数", f"{info.num_row_groups:,}"),
        ("格式版本", info.format_version),
        ("创建者", info.created_by),
        ("Footer 元数据大小", human_size(info.serialized_size)),
    ]
    return pd.DataFrame(rows, columns=["属性", "值"])


def key_value_frame(info: ParquetInfo) -> pd.DataFrame:
    rows = []
    for k, v in info.key_value.items():
        if k == "ARROW:schema":
            v = f"（Arrow 序列化 schema，已省略，{len(v):,} 字符）"
        rows.append((k, v))
    return pd.DataFrame(rows, columns=["键", "值"])


def schema_frame(path: str) -> pd.DataFrame:
    with pq.ParquetFile(path) as pf:
        rows = []
        for i, f in enumerate(pf.schema_arrow):
            meta = ""
            if f.metadata:
                meta = "; ".join(
                    f"{k.decode('utf-8', 'replace')}={v.decode('utf-8', 'replace')}"
                    for k, v in f.metadata.items()
                )
            rows.append(
                {
                    "#": i,
                    "字段名": f.name,
                    "Arrow 类型": str(f.type),
                    "可空": "是" if f.nullable else "否",
                    "字段元数据": meta,
                }
            )
    return pd.DataFrame(rows, columns=["#", "字段名", "Arrow 类型", "可空", "字段元数据"])


def leaf_columns_frame(path: str) -> pd.DataFrame:
    with pq.ParquetFile(path) as pf:
        md = pf.metadata
        ps = pf.schema
        n = len(ps)
        comp = [0] * n
        uncomp = [0] * n
        encodings: list[set[str]] = [set() for _ in range(n)]
        codecs: list[set[str]] = [set() for _ in range(n)]
        for g in range(md.num_row_groups):
            rg = md.row_group(g)
            for j in range(rg.num_columns):
                cc = rg.column(j)
                comp[j] += cc.total_compressed_size
                uncomp[j] += cc.total_uncompressed_size
                encodings[j].update(cc.encodings)
                codecs[j].add(cc.compression)
        rows = []
        for j in range(n):
            c = ps.column(j)
            rows.append(
                {
                    "#": j,
                    "列路径": c.path,
                    "物理类型": c.physical_type,
                    "逻辑类型": str(c.logical_type),
                    "压缩算法": ", ".join(sorted(codecs[j])),
                    "编码": ", ".join(sorted(encodings[j])),
                    "压缩后大小": human_size(comp[j]),
                    "未压缩大小": human_size(uncomp[j]),
                    "最大定义级别": c.max_definition_level,
                    "最大重复级别": c.max_repetition_level,
                }
            )
    return pd.DataFrame(rows)


def row_groups_frame(path: str) -> pd.DataFrame:
    with pq.ParquetFile(path) as pf:
        md = pf.metadata
        rows = []
        for i in range(md.num_row_groups):
            rg = md.row_group(i)
            comp = sum(rg.column(j).total_compressed_size for j in range(rg.num_columns))
            uncomp = sum(rg.column(j).total_uncompressed_size for j in range(rg.num_columns))
            codecs = sorted({rg.column(j).compression for j in range(rg.num_columns)})
            rows.append(
                {
                    "行组": i,
                    "行数": f"{rg.num_rows:,}",
                    "压缩后大小": human_size(comp),
                    "未压缩大小": human_size(uncomp),
                    "压缩比": f"{uncomp / comp:.2f}" if comp else "-",
                    "压缩算法": ", ".join(codecs),
                }
            )
    return pd.DataFrame(rows, columns=["行组", "行数", "压缩后大小", "未压缩大小", "压缩比", "压缩算法"])


STATS_COLUMNS = [
    "列名", "类型", "非空数", "空值数", "空值率", "唯一值数",
    "最小值", "最大值", "均值", "标准差", "中位数", "最常见值", "最常见值次数",
]


def _hashable_series(s: pd.Series) -> pd.Series:
    try:
        s.nunique()
        return s
    except TypeError:  # list / dict / ndarray 等不可哈希
        return s.map(lambda v: repr(v.tolist()) if hasattr(v, "tolist") else repr(v))


def column_stats(df: pd.DataFrame) -> pd.DataFrame:
    n = len(df)
    rows = []
    for i, name in enumerate(df.columns):
        s = df.iloc[:, i]
        nulls = int(s.isna().sum())
        row: dict = {
            "列名": str(name),
            "类型": str(s.dtype),
            "非空数": n - nulls,
            "空值数": nulls,
            "空值率": f"{nulls / n:.2%}" if n else "-",
        }
        non_null = _hashable_series(s.dropna())
        row["唯一值数"] = int(non_null.nunique())
        try:
            if ptypes.is_bool_dtype(s):
                pass
            elif ptypes.is_numeric_dtype(s):
                num = s.astype("float64")
                row.update(
                    最小值=num.min(), 最大值=num.max(), 均值=num.mean(),
                    标准差=num.std(), 中位数=num.median(),
                )
            elif ptypes.is_datetime64_any_dtype(s) or ptypes.is_timedelta64_dtype(s):
                row.update(最小值=str(s.min()), 最大值=str(s.max()))
        except (TypeError, ValueError):
            pass
        if len(non_null):
            vc = non_null.value_counts()
            row["最常见值"] = str(vc.index[0])[:200]
            row["最常见值次数"] = int(vc.iloc[0])
        rows.append(row)
    return pd.DataFrame(rows, columns=STATS_COLUMNS)
