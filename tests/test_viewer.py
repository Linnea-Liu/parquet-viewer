import os
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from parquet_viewer import loader  # noqa: E402
from tools.make_sample import make_sample_frame  # noqa: E402


class LoaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.path = os.path.join(cls.tmp.name, "sample.parquet")
        make_sample_frame(1000).to_parquet(cls.path, index=False, row_group_size=250)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_info(self):
        info = loader.read_info(self.path)
        self.assertEqual(info.num_rows, 1000)
        self.assertEqual(info.num_columns, 9)
        self.assertEqual(info.num_row_groups, 4)

    def test_load_full_and_truncated(self):
        df, truncated = loader.load_dataframe(self.path)
        self.assertEqual(len(df), 1000)
        self.assertFalse(truncated)
        df, truncated = loader.load_dataframe(self.path, max_rows=300)
        self.assertEqual(len(df), 300)
        self.assertTrue(truncated)

    def test_frames(self):
        info = loader.read_info(self.path)
        self.assertEqual(len(loader.schema_frame(self.path)), 9)
        self.assertEqual(len(loader.row_groups_frame(self.path)), 4)
        self.assertGreaterEqual(len(loader.leaf_columns_frame(self.path)), 9)
        self.assertFalse(loader.summary_frame(info).empty)
        loader.key_value_frame(info)

    def test_stats(self):
        df, _ = loader.load_dataframe(self.path)
        stats = loader.column_stats(df)
        self.assertEqual(len(stats), df.shape[1])
        score = stats.set_index("列名").loc["score"]
        self.assertGreater(score["空值数"], 0)


class GuiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])
        cls.tmp = tempfile.TemporaryDirectory()
        cls.path = os.path.join(cls.tmp.name, "sample.parquet")
        make_sample_frame(2000).to_parquet(cls.path, index=False)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_window_load_filter_sort_chart(self):
        from PySide6.QtCore import Qt

        from parquet_viewer.charts import CHART_TYPES
        from parquet_viewer.main_window import MainWindow

        win = MainWindow()
        win.open_file(self.path, synchronous=True)
        self.assertEqual(win.data_model.rowCount(), 2000)
        self.assertEqual(win.data_model.columnCount(), 9)
        # 每个单元格都能渲染
        for c in range(win.data_model.columnCount()):
            win.data_model.data(win.data_model.index(0, c), Qt.DisplayRole)

        win.query_edit.setText("age > 50 and city == '北京'")
        win.apply_filter()
        df = win.data_model.dataframe()
        self.assertTrue(((df["age"] > 50) & (df["city"] == "北京")).all())

        win.clear_filter()
        win.search_edit.setText("user_19")
        win.apply_filter()
        self.assertTrue(win.data_model.dataframe()["name"].str.contains("user_19").all())
        win.clear_filter()

        for col in range(win.data_model.columnCount()):  # 包括列表列 tags
            win.data_model.sort(col, Qt.DescendingOrder)

        win.compute_stats()
        self.assertEqual(win.stats_model.rowCount(), 9)

        panel = win.chart_panel
        for kind in CHART_TYPES:
            panel.type_combo.setCurrentText(kind)
            for x_col in ("score", "city", "signup"):
                panel.x_combo.setCurrentText(x_col)
                panel.y_combo.setCurrentText("score")
                panel.plot()
                self.assertNotIn("Traceback", panel.msg.text())
        panel.type_combo.setCurrentText(CHART_TYPES[0])
        panel.x_combo.setCurrentText("score")
        panel.plot()
        self.assertTrue(panel.msg.text().startswith("直方图"))
        win.close()


if __name__ == "__main__":
    unittest.main()
