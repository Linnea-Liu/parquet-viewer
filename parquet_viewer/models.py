"""基于 pandas DataFrame 的 Qt 表格模型（只渲染可见单元格，适合大表）。"""

from __future__ import annotations

import json
import math
from datetime import date, datetime

import numpy as np
import pandas as pd
from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QColor

NULL_TEXT = "null"
_NULL_COLOR = QColor(150, 150, 150)


def is_null(value) -> bool:
    if value is None:
        return True
    try:
        res = pd.isna(value)
    except (TypeError, ValueError):
        return False
    return res is True or (isinstance(res, (bool, np.bool_)) and bool(res))


def to_python(value):
    """把 numpy / pandas 对象转换为可 JSON 序列化的 Python 对象。"""
    if isinstance(value, np.ndarray):
        return [to_python(v) for v in value.tolist()]
    if isinstance(value, (list, tuple)):
        return [to_python(v) for v in value]
    if isinstance(value, dict):
        return {str(k): to_python(v) for k, v in value.items()}
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, bytes):
        return value.hex() if len(value) > 64 else repr(value)
    if isinstance(value, (pd.Timestamp, datetime, date)):
        return str(value)
    return value


def format_value(value, max_len: int | None = 200) -> str:
    if is_null(value):
        return NULL_TEXT
    if isinstance(value, (float, np.floating)):
        text = "inf" if math.isinf(value) else format(float(value), ".10g")
    elif isinstance(value, (np.ndarray, list, tuple, dict)):
        try:
            text = json.dumps(to_python(value), ensure_ascii=False, default=str)
        except (TypeError, ValueError):
            text = str(value)
    elif isinstance(value, bytes):
        text = repr(value)
    else:
        text = str(value)
    if max_len is not None and len(text) > max_len:
        text = text[:max_len] + "…"
    return text


def pretty_value(value) -> str:
    """单元格详情对话框使用的完整格式化文本。"""
    if isinstance(value, (np.ndarray, list, tuple, dict)):
        try:
            return json.dumps(to_python(value), ensure_ascii=False, indent=2, default=str)
        except (TypeError, ValueError):
            pass
    return format_value(value, max_len=None)


class DataFrameModel(QAbstractTableModel):
    def __init__(self, df: pd.DataFrame | None = None, parent=None):
        super().__init__(parent)
        self._df = df if df is not None else pd.DataFrame()

    # ---- 数据访问 ----
    def dataframe(self) -> pd.DataFrame:
        return self._df

    def set_dataframe(self, df: pd.DataFrame) -> None:
        self.beginResetModel()
        self._df = df
        self.endResetModel()

    def raw_value(self, row: int, column: int):
        return self._df.iat[row, column]

    # ---- Qt 接口 ----
    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._df)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else self._df.shape[1]

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        if role not in (Qt.DisplayRole, Qt.ToolTipRole, Qt.ForegroundRole, Qt.TextAlignmentRole):
            return None
        value = self._df.iat[index.row(), index.column()]
        if role == Qt.DisplayRole:
            return format_value(value)
        if role == Qt.ToolTipRole:
            text = format_value(value, max_len=2000)
            return text if len(text) > 40 else None
        if role == Qt.ForegroundRole:
            return _NULL_COLOR if is_null(value) else None
        if role == Qt.TextAlignmentRole:
            if isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, bool):
                return int(Qt.AlignRight | Qt.AlignVCenter)
            return int(Qt.AlignLeft | Qt.AlignVCenter)
        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal:
            if section >= self._df.shape[1]:
                return None
            if role == Qt.DisplayRole:
                return str(self._df.columns[section])
            if role == Qt.ToolTipRole:
                return f"{self._df.columns[section]}\n类型: {self._df.dtypes.iloc[section]}"
        else:
            if role == Qt.DisplayRole and section < len(self._df):
                return str(self._df.index[section])
        return None

    def sort(self, column, order=Qt.AscendingOrder):
        if column < 0 or column >= self._df.shape[1] or self._df.empty:
            return
        ascending = order == Qt.AscendingOrder
        s = self._df.iloc[:, column].reset_index(drop=True)
        try:
            positions = s.sort_values(ascending=ascending, kind="mergesort", na_position="last").index
        except (TypeError, ValueError):
            key = s.map(lambda v: (is_null(v), format_value(v, max_len=None)))
            positions = key.sort_values(ascending=ascending, kind="mergesort").index
        self.layoutAboutToBeChanged.emit()
        self._df = self._df.iloc[positions.to_numpy()]
        self.layoutChanged.emit()
