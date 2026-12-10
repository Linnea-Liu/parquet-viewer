"""基于 matplotlib 的图表面板。"""

from __future__ import annotations

import math

import matplotlib

matplotlib.use("QtAgg")

import matplotlib.dates as mdates  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.backends.backend_qtagg import (  # noqa: E402
    FigureCanvasQTAgg,
    NavigationToolbar2QT,
)
from matplotlib.figure import Figure  # noqa: E402
from pandas.api import types as ptypes  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .models import format_value  # noqa: E402

matplotlib.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
matplotlib.rcParams["axes.unicode_minus"] = False

HIST, BAR, LINE, SCATTER, BOX = "直方图", "柱状图（值计数）", "折线图", "散点图", "箱线图"
CHART_TYPES = [HIST, BAR, LINE, SCATTER, BOX]
ROWNUM = "（行号）"
MAX_POINTS = 200_000


def _naive_datetime(s: pd.Series) -> pd.Series:
    if ptypes.is_datetime64_any_dtype(s) and getattr(s.dt, "tz", None) is not None:
        return s.dt.tz_localize(None)
    return s


def _numeric(s: pd.Series, name: str, allow_datetime: bool = True) -> pd.Series:
    if ptypes.is_bool_dtype(s):
        return s.astype("float64")
    if ptypes.is_datetime64_any_dtype(s):
        if not allow_datetime:
            raise ValueError(f"列「{name}」是时间类型，该图表不支持")
        return _naive_datetime(s)
    if ptypes.is_timedelta64_dtype(s):
        return s.dt.total_seconds()
    if ptypes.is_numeric_dtype(s):
        return s.astype("float64")
    try:
        conv = pd.to_numeric(s, errors="coerce")
    except (TypeError, ValueError):
        conv = None
    if conv is None or conv.notna().sum() == 0:
        raise ValueError(f"列「{name}」不是数值类型，无法绘制{('该图表')}")
    return conv


def _downsample(n: int) -> int:
    return max(1, math.ceil(n / MAX_POINTS))


class ChartPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._df = pd.DataFrame()

        self.type_combo = QComboBox()
        self.type_combo.addItems(CHART_TYPES)
        self.x_combo = QComboBox()
        self.y_combo = QComboBox()
        for combo in (self.x_combo, self.y_combo):
            combo.setMinimumWidth(160)
        self.bins_spin = QSpinBox()
        self.bins_spin.setRange(1, 1000)
        self.bins_spin.setValue(50)
        self.topn_spin = QSpinBox()
        self.topn_spin.setRange(1, 500)
        self.topn_spin.setValue(20)
        self.plot_btn = QPushButton("绘制")

        controls = QHBoxLayout()
        for label, widget in (
            ("图表类型", self.type_combo),
            ("X 列", self.x_combo),
            ("Y 列", self.y_combo),
            ("分箱数", self.bins_spin),
            ("Top N", self.topn_spin),
        ):
            controls.addWidget(QLabel(label))
            controls.addWidget(widget)
        controls.addWidget(self.plot_btn)
        controls.addStretch(1)

        self.figure = Figure(figsize=(8, 5), tight_layout=True)
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.toolbar = NavigationToolbar2QT(self.canvas, self)
        self.msg = QLabel("选择列后点击「绘制」。图表基于「数据」页当前筛选后的结果。")

        layout = QVBoxLayout(self)
        layout.addLayout(controls)
        layout.addWidget(self.toolbar)
        layout.addWidget(self.canvas, 1)
        layout.addWidget(self.msg)

        self.type_combo.currentIndexChanged.connect(self._update_controls)
        self.plot_btn.clicked.connect(self.plot)
        self._update_controls()

    # ------------------------------------------------------------------
    def set_dataframe(self, df: pd.DataFrame) -> None:
        self._df = df
        prev_x, prev_y = self.x_combo.currentText(), self.y_combo.currentText()
        first_numeric = next(
            (i for i in range(df.shape[1])
             if ptypes.is_numeric_dtype(df.iloc[:, i]) and not ptypes.is_bool_dtype(df.iloc[:, i])),
            None,
        )
        for combo, prev, with_rownum in ((self.x_combo, prev_x, True), (self.y_combo, prev_y, False)):
            combo.blockSignals(True)
            combo.clear()
            if with_rownum:
                combo.addItem(ROWNUM, -1)
            for i, col in enumerate(df.columns):
                combo.addItem(str(col), i)
            idx = combo.findText(prev) if prev else -1
            if idx < 0:
                if with_rownum:
                    idx = combo.findData(first_numeric) if first_numeric is not None else min(1, combo.count() - 1)
                else:
                    idx = combo.findData(first_numeric) if first_numeric is not None else 0
            combo.setCurrentIndex(max(idx, 0))
            combo.blockSignals(False)

    def _update_controls(self) -> None:
        kind = self.type_combo.currentText()
        self.y_combo.setEnabled(kind in (LINE, SCATTER))
        self.bins_spin.setEnabled(kind == HIST)
        self.topn_spin.setEnabled(kind == BAR)

    def _column(self, combo: QComboBox) -> tuple[str, pd.Series | None]:
        pos = combo.currentData()
        if pos is None or pos < 0:
            return ROWNUM, None
        return str(self._df.columns[pos]), self._df.iloc[:, pos]

    # ------------------------------------------------------------------
    def plot(self) -> None:
        self.figure.clear()
        ax = self.figure.add_subplot(111)
        try:
            if self._df.empty:
                raise ValueError("没有可绘制的数据")
            info = self._draw(ax, self.type_combo.currentText())
            self.msg.setText(info)
        except Exception as exc:  # 图表错误不应让程序崩溃
            ax.clear()
            ax.set_axis_off()
            ax.text(0.5, 0.5, str(exc), ha="center", va="center", transform=ax.transAxes, wrap=True)
            self.msg.setText(f"绘制失败：{exc}")
        self.canvas.draw_idle()

    def _draw(self, ax, kind: str) -> str:
        x_name, xs = self._column(self.x_combo)
        y_name, ys = self._column(self.y_combo)

        if kind in (HIST, BAR, BOX) and xs is None:
            raise ValueError("请在「X 列」中选择一个数据列")

        if kind == HIST:
            v = _numeric(xs, x_name).dropna()
            if ptypes.is_datetime64_any_dtype(v):
                ax.hist(mdates.date2num(v.to_numpy()), bins=self.bins_spin.value(), color="#4C72B0")
                ax.xaxis_date()
                self.figure.autofmt_xdate()
            else:
                v = v[np.isfinite(v)]
                ax.hist(v.to_numpy(), bins=self.bins_spin.value(), color="#4C72B0", edgecolor="white")
            ax.set_xlabel(x_name)
            ax.set_ylabel("频数")
            ax.set_title(f"{x_name} 分布")
            return f"直方图：{len(v):,} 个非空值"

        if kind == BAR:
            s = xs
            try:
                vc = s.value_counts(dropna=False)
            except TypeError:
                vc = s.map(lambda v: format_value(v, max_len=None)).value_counts(dropna=False)
            total_cats = len(vc)
            vc = vc.head(self.topn_spin.value())
            labels = [format_value(k, max_len=30) for k in vc.index]
            pos = np.arange(len(vc))
            ax.bar(pos, vc.to_numpy(), color="#55A868")
            ax.set_xticks(pos, labels, rotation=45, ha="right")
            ax.set_ylabel("计数")
            ax.set_title(f"{x_name} 值计数（Top {len(vc)} / 共 {total_cats} 类）")
            return f"柱状图：共 {total_cats:,} 个不同取值，显示前 {len(vc)} 个"

        if kind == BOX:
            v = _numeric(xs, x_name, allow_datetime=False).dropna()
            v = v[np.isfinite(v)]
            ax.boxplot(v.to_numpy())
            ax.set_xticks([1], [x_name])
            ax.set_title(f"{x_name} 箱线图")
            return f"箱线图：{len(v):,} 个非空值"

        if ys is None:
            raise ValueError("请在「Y 列」中选择一个数据列")
        y = _numeric(ys, y_name).reset_index(drop=True)

        if kind == LINE:
            if xs is None:
                x = pd.Series(np.arange(len(y)))
            else:
                x = xs.reset_index(drop=True)
                if ptypes.is_datetime64_any_dtype(x):
                    x = _naive_datetime(x)
                if ptypes.is_numeric_dtype(x) or ptypes.is_datetime64_any_dtype(x):
                    order = x.sort_values(kind="mergesort").index
                    x, y = x.loc[order], y.loc[order]
            step = _downsample(len(y))
            ax.plot(x.to_numpy()[::step], y.to_numpy()[::step], linewidth=1, color="#C44E52")
            ax.set_xlabel(x_name)
            ax.set_ylabel(y_name)
            ax.set_title(f"{y_name} 随 {x_name} 变化")
            if ptypes.is_datetime64_any_dtype(x):
                self.figure.autofmt_xdate()
            note = f"（每 {step} 点取 1 点）" if step > 1 else ""
            return f"折线图：{len(y):,} 个点{note}"

        if kind == SCATTER:
            if xs is None:
                x = pd.Series(np.arange(len(y)), name=x_name)
            else:
                x = _numeric(xs, x_name).reset_index(drop=True)
            pts = pd.DataFrame({"x": x, "y": y}).dropna()
            sampled = ""
            if len(pts) > MAX_POINTS:
                pts = pts.sample(MAX_POINTS, random_state=0)
                sampled = f"（随机抽样 {MAX_POINTS:,} 点）"
            ax.scatter(pts["x"].to_numpy(), pts["y"].to_numpy(), s=6, alpha=0.6, color="#8172B2")
            ax.set_xlabel(x_name)
            ax.set_ylabel(y_name)
            ax.set_title(f"{y_name} vs {x_name}")
            return f"散点图：{len(pts):,} 个点{sampled}"

        raise ValueError(f"未知图表类型：{kind}")
