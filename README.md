# Parquet 可视化查看器

用来浏览和可视化本地 `.parquet` / `.parq` / `.pq` 文件的桌面程序，基于 PySide6、pyarrow、pandas 和 matplotlib。

## 功能

- **文件浏览**：左侧目录树只显示 Parquet 文件，单击即可打开；也可以把文件或文件夹拖到窗口里。
- **数据表格**：只渲染可见单元格，几百万行的表也能流畅滚动；点击表头排序；双击单元格查看完整内容（嵌套/列表类型显示为格式化 JSON）；`Ctrl+C` 复制选中区域（制表符分隔，可直接粘贴到 Excel）。
- **筛选**：支持全文搜索，也支持 pandas 查询表达式，例如 `age > 30 and city == '北京'`。
- **列显示**：勾选或取消勾选来显示/隐藏列，并可按列名过滤。
- **结构**：显示 Arrow 字段（类型、是否可空）和 Parquet 物理列（物理/逻辑类型、编码、压缩、大小）。
- **元数据**：显示文件概览、各行组的行数/大小/压缩比、键值元数据。
- **统计**：每列的空值数、唯一值数、最小/最大值、均值、标准差、中位数、最常见值。
- **图表**：直方图、值计数柱状图、折线图、散点图、箱线图，带缩放/平移/保存工具栏；点数过多时自动降采样。
- **导出**：把当前结果（已筛选、已排序、仅可见列）导出为 CSV（UTF-8 BOM，Excel 打开不乱码）或 Parquet。
- **大文件**：工具栏的「最大加载行数」（默认 100 万，0 表示全部）限制只按批读取前 N 行；读取在后台线程进行，界面不会卡住。

## 运行

```powershell
pip install -r requirements.txt
python main.py                      # 打开后再选择文件
python main.py D:\data\xxx.parquet  # 直接打开文件
python main.py D:\data              # 以该目录作为文件浏览根目录
```

## 打包为本地应用（Windows）

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1 -Shortcut -Associate
```

- 产物位置：`dist\ParquetViewer\ParquetViewer.exe`（可整个 `dist\ParquetViewer` 目录复制到任意位置直接运行，无需安装 Python）
- `-Shortcut`：在桌面创建快捷方式「Parquet Viewer」
- `-Associate`：为 `.parquet` / `.parq` / `.pq` 注册右键「打开方式」（仅当前用户，无需管理员权限）


## 示例数据与测试

```powershell
python tools\make_sample.py samples\sample.parquet 100000
python -m unittest discover -s tests -v
```

## 代码结构

| 文件 | 说明 |
| --- | --- |
| `main.py` | 程序入口 |
| `parquet_viewer/loader.py` | Parquet 读取、元数据、列统计（不依赖 GUI） |
| `parquet_viewer/models.py` | DataFrame → Qt 表格模型、值格式化、排序 |
| `parquet_viewer/charts.py` | matplotlib 图表面板 |
| `parquet_viewer/main_window.py` | 主窗口与各功能页 |
| `tools/make_sample.py` | 示例数据生成 |
| `tests/test_viewer.py` | 读取逻辑测试 + 界面冒烟测试（offscreen） |

## 开源协议

本项目基于 [MIT License](LICENSE) 开源。

