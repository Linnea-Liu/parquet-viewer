"""主窗口：文件浏览、数据表格、结构/元数据/统计、图表。"""

from __future__ import annotations

import os
import time
import traceback
from dataclasses import dataclass

import numpy as np
import pandas as pd
from PySide6.QtCore import QDir, QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QAction, QGuiApplication, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDockWidget,
    QFileDialog,
    QFileSystemModel,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableView,
    QTabWidget,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from . import loader
from .charts import ChartPanel
from .models import DataFrameModel, format_value, pretty_value

NAME_FILTERS = ["*.parquet", "*.parq", "*.pq"]
DEFAULT_MAX_ROWS = 1_000_000


@dataclass
class LoadResult:
    token: int
    path: str
    info: loader.ParquetInfo
    df: pd.DataFrame
    truncated: bool
    summary_df: pd.DataFrame
    schema_df: pd.DataFrame
    leaf_df: pd.DataFrame
    row_groups_df: pd.DataFrame
    kv_df: pd.DataFrame
    elapsed: float


def load_parquet(token: int, path: str, max_rows: int | None) -> LoadResult:
    t0 = time.perf_counter()
    info = loader.read_info(path)
    df, truncated = loader.load_dataframe(path, max_rows)
    return LoadResult(
        token=token,
        path=path,
        info=info,
        df=df,
        truncated=truncated,
        summary_df=loader.summary_frame(info),
        schema_df=loader.schema_frame(path),
        leaf_df=loader.leaf_columns_frame(path),
        row_groups_df=loader.row_groups_frame(path),
        kv_df=loader.key_value_frame(info),
        elapsed=time.perf_counter() - t0,
    )


class _LoadSignals(QObject):
    finished = Signal(object)
    failed = Signal(int, str)


class LoadTask(QRunnable):
    """在后台线程读取文件，避免界面卡顿。"""

    def __init__(self, token: int, path: str, max_rows: int | None):
        super().__init__()
        self.token, self.path, self.max_rows = token, path, max_rows
        self.signals = _LoadSignals()

    def run(self):
        try:
            result = load_parquet(self.token, self.path, self.max_rows)
        except Exception as exc:
            self.signals.failed.emit(self.token, f"{type(exc).__name__}: {exc}\n\n{traceback.format_exc()}")
            return
        self.signals.finished.emit(result)


def make_table(model: DataFrameModel) -> QTableView:
    view = QTableView()
    view.setModel(model)
    view.setAlternatingRowColors(True)
    view.setEditTriggers(QAbstractItemView.NoEditTriggers)
    view.horizontalHeader().setStretchLastSection(True)
    view.verticalHeader().setDefaultSectionSize(22)
    return view


def group(title: str, widget: QWidget) -> QGroupBox:
    box = QGroupBox(title)
    lay = QVBoxLayout(box)
    lay.setContentsMargins(4, 4, 4, 4)
    lay.addWidget(widget)
    return box


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Parquet 可视化查看器")
        self.resize(1400, 860)
        self.setAcceptDrops(True)

        self._pool = QThreadPool.globalInstance()
        self._token = 0
        self._task: LoadTask | None = None
        self._current_path: str | None = None
        self._result: LoadResult | None = None
        self._base_df = pd.DataFrame()

        self._build_toolbar()
        self._build_docks()
        self._build_central()
        self._build_statusbar()

    # ------------------------------------------------------------------ UI
    def _build_toolbar(self):
        tb = self.addToolBar("主工具栏")
        tb.setObjectName("main_toolbar")
        tb.setMovable(False)

        self.act_open = QAction("打开文件", self, shortcut=QKeySequence.Open, triggered=self.open_file_dialog)
        self.act_folder = QAction("打开文件夹", self, shortcut="Ctrl+Shift+O", triggered=self.open_folder_dialog)
        self.act_reload = QAction("重新加载", self, shortcut=QKeySequence.Refresh, triggered=self.reload)
        self.act_export = QAction("导出当前结果", self, shortcut="Ctrl+E", triggered=self.export_data)
        for act in (self.act_open, self.act_folder, self.act_reload, self.act_export):
            tb.addAction(act)
        tb.addSeparator()
        tb.addWidget(QLabel(" 最大加载行数: "))
        self.max_rows_spin = QSpinBox()
        self.max_rows_spin.setRange(0, 2_000_000_000)
        self.max_rows_spin.setSingleStep(100_000)
        self.max_rows_spin.setValue(DEFAULT_MAX_ROWS)
        self.max_rows_spin.setSpecialValueText("全部")
        self.max_rows_spin.setGroupSeparatorShown(True)
        self.max_rows_spin.setToolTip("大文件只读取前 N 行以节省内存；0 表示读取全部")
        tb.addWidget(self.max_rows_spin)

    def _build_docks(self):
        # 文件浏览
        self.fs_model = QFileSystemModel(self)
        self.fs_model.setNameFilters(NAME_FILTERS)
        self.fs_model.setNameFilterDisables(False)
        self.fs_model.setFilter(QDir.AllDirs | QDir.Files | QDir.NoDotAndDotDot)
        self.fs_model.setRootPath("")
        self.fs_tree = QTreeView()
        self.fs_tree.setModel(self.fs_model)
        for col in (2, 3):
            self.fs_tree.hideColumn(col)
        self.fs_tree.setColumnWidth(0, 240)
        self.fs_tree.activated.connect(self._on_tree_activated)
        self.fs_tree.clicked.connect(self._on_tree_activated)
        self.folder_label = QLabel("（未打开文件夹）")
        self.folder_label.setWordWrap(True)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.addWidget(self.folder_label)
        lay.addWidget(self.fs_tree)
        dock = QDockWidget("文件浏览", self)
        dock.setObjectName("dock_files")
        dock.setWidget(w)
        self.addDockWidget(Qt.LeftDockWidgetArea, dock)

        # 列显示控制
        self.col_list = QListWidget()
        self.col_list.itemChanged.connect(self._on_column_toggled)
        btn_all = QPushButton("全选", clicked=lambda: self._set_all_columns(True))
        btn_none = QPushButton("全不选", clicked=lambda: self._set_all_columns(False))
        self.col_filter = QLineEdit(placeholderText="过滤列名…")
        self.col_filter.textChanged.connect(self._filter_column_list)
        w2 = QWidget()
        lay2 = QVBoxLayout(w2)
        lay2.setContentsMargins(2, 2, 2, 2)
        lay2.addWidget(self.col_filter)
        lay2.addWidget(self.col_list)
        row = QHBoxLayout()
        row.addWidget(btn_all)
        row.addWidget(btn_none)
        lay2.addLayout(row)
        dock2 = QDockWidget("列显示", self)
        dock2.setObjectName("dock_columns")
        dock2.setWidget(w2)
        self.addDockWidget(Qt.LeftDockWidgetArea, dock2)

    def _build_central(self):
        self.tabs = QTabWidget()

        # 数据页
        self.search_edit = QLineEdit(placeholderText="全文搜索（任意列包含该文本，不区分大小写）")
        self.query_edit = QLineEdit(placeholderText="pandas 查询表达式，例如：age > 30 and city == '北京'（列名含空格用 `反引号`）")
        self.search_edit.returnPressed.connect(self.apply_filter)
        self.query_edit.returnPressed.connect(self.apply_filter)
        btn_apply = QPushButton("应用筛选", clicked=self.apply_filter)
        btn_clear = QPushButton("清除", clicked=self.clear_filter)
        frow = QHBoxLayout()
        frow.addWidget(self.search_edit, 2)
        frow.addWidget(self.query_edit, 3)
        frow.addWidget(btn_apply)
        frow.addWidget(btn_clear)

        self.data_model = DataFrameModel()
        self.data_view = make_table(self.data_model)
        self.data_view.horizontalHeader().setStretchLastSection(False)
        self.data_view.horizontalHeader().setDefaultSectionSize(140)
        self.data_view.horizontalHeader().setSortIndicator(-1, Qt.AscendingOrder)
        self.data_view.setSortingEnabled(True)
        self.data_view.doubleClicked.connect(self._show_cell)
        copy_act = QAction("复制", self.data_view, shortcut=QKeySequence.Copy, triggered=self.copy_selection)
        copy_act.setShortcutContext(Qt.WidgetWithChildrenShortcut)
        self.data_view.addAction(copy_act)
        self.data_info = QLabel("请打开一个 Parquet 文件（也可直接拖拽文件到窗口）")

        data_page = QWidget()
        dl = QVBoxLayout(data_page)
        dl.addLayout(frow)
        dl.addWidget(self.data_view, 1)
        dl.addWidget(self.data_info)
        self.tabs.addTab(data_page, "数据")

        # 结构页
        self.schema_model = DataFrameModel()
        self.leaf_model = DataFrameModel()
        sp = QSplitter(Qt.Vertical)
        sp.addWidget(group("Arrow 字段", make_table(self.schema_model)))
        sp.addWidget(group("Parquet 物理列", make_table(self.leaf_model)))
        self.tabs.addTab(sp, "结构")

        # 元数据页
        self.summary_model = DataFrameModel()
        self.rg_model = DataFrameModel()
        self.kv_model = DataFrameModel()
        sp2 = QSplitter(Qt.Vertical)
        sp2.addWidget(group("文件概览", make_table(self.summary_model)))
        sp2.addWidget(group("行组 (Row Groups)", make_table(self.rg_model)))
        sp2.addWidget(group("键值元数据", make_table(self.kv_model)))
        self.tabs.addTab(sp2, "元数据")

        # 统计页
        self.stats_model = DataFrameModel()
        self.stats_btn = QPushButton("计算列统计（基于当前筛选结果）", clicked=self.compute_stats)
        self.stats_info = QLabel("")
        stats_page = QWidget()
        sl = QVBoxLayout(stats_page)
        srow = QHBoxLayout()
        srow.addWidget(self.stats_btn)
        srow.addWidget(self.stats_info, 1)
        sl.addLayout(srow)
        sl.addWidget(make_table(self.stats_model), 1)
        self.tabs.addTab(stats_page, "统计")

        # 图表页
        self.chart_panel = ChartPanel()
        self.tabs.addTab(self.chart_panel, "图表")

        self.setCentralWidget(self.tabs)

    def _build_statusbar(self):
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setMaximumWidth(160)
        self.progress.hide()
        self.statusBar().addPermanentWidget(self.progress)

    # ------------------------------------------------------------- 文件操作
    def open_file_dialog(self):
        start = os.path.dirname(self._current_path) if self._current_path else ""
        path, _ = QFileDialog.getOpenFileName(
            self, "打开 Parquet 文件", start, "Parquet 文件 (*.parquet *.parq *.pq);;所有文件 (*)"
        )
        if path:
            self.open_file(path)

    def open_folder_dialog(self):
        path = QFileDialog.getExistingDirectory(self, "选择包含 Parquet 文件的文件夹")
        if path:
            self.set_folder(path)

    def set_folder(self, folder: str):
        folder = os.path.abspath(folder)
        idx = self.fs_model.setRootPath(folder)
        self.fs_tree.setRootIndex(idx)
        self.folder_label.setText(folder)

    def _on_tree_activated(self, index):
        path = self.fs_model.filePath(index)
        if loader.is_parquet_path(path) and os.path.abspath(path) != self._current_path:
            self.open_file(path)

    def reload(self):
        if self._current_path:
            self.open_file(self._current_path)

    def open_file(self, path: str, synchronous: bool = False):
        path = os.path.abspath(path)
        if not os.path.isfile(path):
            QMessageBox.warning(self, "文件不存在", path)
            return
        self._token += 1
        self._current_path = path
        max_rows = self.max_rows_spin.value() or None
        self.statusBar().showMessage(f"正在加载 {path} …")
        self.progress.show()
        task = LoadTask(self._token, path, max_rows)
        task.signals.finished.connect(self._on_loaded)
        task.signals.failed.connect(self._on_failed)
        self._task = task
        if synchronous:
            task.setAutoDelete(False)
            task.run()
        else:
            self._pool.start(task)

    def _on_failed(self, token: int, message: str):
        if token != self._token:
            return
        self.progress.hide()
        self.statusBar().showMessage("加载失败", 5000)
        box = QMessageBox(QMessageBox.Critical, "加载失败", message.split("\n\n")[0], parent=self)
        box.setDetailedText(message)
        box.exec()

    def _on_loaded(self, result: LoadResult):
        if result.token != self._token:
            return  # 已经有更新的加载请求，丢弃旧结果
        self.progress.hide()
        self._result = result
        self._base_df = result.df
        self.setWindowTitle(f"{os.path.basename(result.path)} - Parquet 可视化查看器")

        self.summary_model.set_dataframe(result.summary_df)
        self.schema_model.set_dataframe(result.schema_df)
        self.leaf_model.set_dataframe(result.leaf_df)
        self.rg_model.set_dataframe(result.row_groups_df)
        self.kv_model.set_dataframe(result.kv_df)

        self.col_list.blockSignals(True)
        self.col_list.clear()
        for i, col in enumerate(result.df.columns):
            item = QListWidgetItem(f"{col}  [{result.df.dtypes.iloc[i]}]")
            item.setData(Qt.UserRole, i)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked)
            self.col_list.addItem(item)
        self.col_list.blockSignals(False)
        self._filter_column_list(self.col_filter.text())

        self.search_edit.clear()
        self.query_edit.clear()
        self._set_view_df(result.df)
        self.data_view.resizeColumnsToContents()
        header = self.data_view.horizontalHeader()
        for i in range(header.count()):
            header.resizeSection(i, min(max(header.sectionSize(i), 60), 360))

        self.statusBar().showMessage(
            f"已加载 {result.path}  |  {len(result.df):,} 行 × {result.df.shape[1]} 列  |  "
            f"耗时 {result.elapsed:.2f} 秒"
        )

    # -------------------------------------------------------------- 筛选
    def _set_view_df(self, df: pd.DataFrame):
        self.data_view.horizontalHeader().setSortIndicator(-1, Qt.AscendingOrder)
        self.data_model.set_dataframe(df)
        self._apply_column_visibility()
        self.chart_panel.set_dataframe(df)
        self.stats_model.set_dataframe(pd.DataFrame())
        self.stats_info.setText("")
        text = f"显示 {len(df):,} / 已加载 {len(self._base_df):,} 行，{df.shape[1]} 列"
        if self._result is not None and self._result.truncated:
            text += (f"   ⚠ 文件共 {self._result.info.num_rows:,} 行，仅加载了前 {len(self._base_df):,} 行"
                     "（可在工具栏调整「最大加载行数」后重新加载）")
        text += "   |   双击单元格查看完整内容，Ctrl+C 复制选中区域"
        self.data_info.setText(text)

    def filtered(self, df: pd.DataFrame, search: str, query: str) -> pd.DataFrame:
        if query:
            df = df.query(query, engine="python")
        if search:
            needle = search.lower()
            mask = np.zeros(len(df), dtype=bool)
            for i in range(df.shape[1]):
                col = df.iloc[:, i]
                try:
                    m = col.astype(str).str.contains(search, case=False, regex=False, na=False)
                except (TypeError, ValueError):
                    m = col.map(lambda v: needle in format_value(v, max_len=None).lower())
                mask |= m.to_numpy(dtype=bool)
            df = df[mask]
        return df

    def apply_filter(self):
        if self._base_df.empty and self._result is None:
            return
        try:
            df = self.filtered(self._base_df, self.search_edit.text().strip(), self.query_edit.text().strip())
        except Exception as exc:
            QMessageBox.warning(self, "筛选表达式错误", f"{type(exc).__name__}: {exc}")
            return
        self._set_view_df(df)

    def clear_filter(self):
        self.search_edit.clear()
        self.query_edit.clear()
        self._set_view_df(self._base_df)

    # -------------------------------------------------------------- 列显示
    def _on_column_toggled(self, item: QListWidgetItem):
        pos = item.data(Qt.UserRole)
        self.data_view.setColumnHidden(pos, item.checkState() != Qt.Checked)

    def _apply_column_visibility(self):
        for r in range(self.col_list.count()):
            item = self.col_list.item(r)
            self.data_view.setColumnHidden(item.data(Qt.UserRole), item.checkState() != Qt.Checked)

    def _set_all_columns(self, checked: bool):
        self.col_list.blockSignals(True)
        for r in range(self.col_list.count()):
            item = self.col_list.item(r)
            if not item.isHidden():
                item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        self.col_list.blockSignals(False)
        self._apply_column_visibility()

    def _filter_column_list(self, text: str):
        text = text.lower()
        for r in range(self.col_list.count()):
            item = self.col_list.item(r)
            item.setHidden(bool(text) and text not in item.text().lower())

    def visible_positions(self) -> list[int]:
        return [i for i in range(self.data_model.columnCount()) if not self.data_view.isColumnHidden(i)]

    # -------------------------------------------------------------- 其它功能
    def compute_stats(self):
        df = self.data_model.dataframe()
        if df.empty and df.shape[1] == 0:
            return
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            t0 = time.perf_counter()
            stats = loader.column_stats(df)
            self.stats_model.set_dataframe(stats)
            self.stats_info.setText(f"基于 {len(df):,} 行计算，耗时 {time.perf_counter() - t0:.2f} 秒")
        finally:
            QGuiApplication.restoreOverrideCursor()

    def export_data(self):
        df = self.data_model.dataframe()
        if df.shape[1] == 0:
            QMessageBox.information(self, "导出", "当前没有可导出的数据")
            return
        df = df.iloc[:, self.visible_positions()]
        base = os.path.splitext(os.path.basename(self._current_path or "export"))[0]
        start = os.path.join(os.path.dirname(self._current_path or ""), f"{base}_export.csv")
        path, selected = QFileDialog.getSaveFileName(
            self, "导出当前结果（筛选、排序与可见列）", start, "CSV 文件 (*.csv);;Parquet 文件 (*.parquet)"
        )
        if not path:
            return
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            if path.lower().endswith(".parquet") or "Parquet" in selected and not path.lower().endswith(".csv"):
                if not path.lower().endswith(".parquet"):
                    path += ".parquet"
                df.to_parquet(path, index=False)
            else:
                df.to_csv(path, index=False, encoding="utf-8-sig")
        except Exception as exc:
            QGuiApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "导出失败", f"{type(exc).__name__}: {exc}")
            return
        QGuiApplication.restoreOverrideCursor()
        self.statusBar().showMessage(f"已导出 {len(df):,} 行到 {path}", 8000)

    def copy_selection(self):
        indexes = self.data_view.selectionModel().selectedIndexes() if self.data_view.selectionModel() else []
        if not indexes:
            return
        rows = sorted({i.row() for i in indexes})
        cols = sorted({i.column() for i in indexes if not self.data_view.isColumnHidden(i.column())})
        selected = {(i.row(), i.column()) for i in indexes}
        lines = []
        for r in rows:
            cells = []
            for c in cols:
                if (r, c) not in selected:
                    cells.append("")
                    continue
                text = format_value(self.data_model.raw_value(r, c), max_len=None)
                cells.append(text.replace("\t", " ").replace("\n", " "))
            lines.append("\t".join(cells))
        QGuiApplication.clipboard().setText("\n".join(lines))
        self.statusBar().showMessage(f"已复制 {len(rows)} 行 × {len(cols)} 列", 3000)

    def _show_cell(self, index):
        value = self.data_model.raw_value(index.row(), index.column())
        col = self.data_model.headerData(index.column(), Qt.Horizontal)
        dlg = QDialog(self)
        dlg.setWindowTitle(f"单元格内容 - {col} [行 {self.data_model.headerData(index.row(), Qt.Vertical)}]")
        dlg.resize(640, 420)
        edit = QPlainTextEdit(pretty_value(value))
        edit.setReadOnly(True)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel(f"Python 类型: {type(value).__name__}"))
        lay.addWidget(edit)
        dlg.exec()

    # -------------------------------------------------------------- 拖拽
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if os.path.isdir(path):
                self.set_folder(path)
            elif loader.is_parquet_path(path):
                self.set_folder(os.path.dirname(path))
                self.open_file(path)
                break
