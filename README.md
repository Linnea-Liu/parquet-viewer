# Parquet Viewer

A desktop application for browsing, inspecting, and visualizing local `.parquet` / `.parq` / `.pq` files, built with PySide6, pyarrow, pandas, and matplotlib.

## Features

- **File Browser**: Left-hand directory tree filtered to Parquet files—click to open, or drag and drop files and folders directly into the window.
 ![image](https://github.com/Linnea-Liu/parquet-viewer/blob/main/png/home_page.png)
- **Data Table**: Virtualized Qt table model that renders only visible cells for smooth scrolling over millions of rows; click column headers to sort; double-click any cell to inspect its full contents (nested/list values are formatted as JSON); `Ctrl+C` copies the selection as tab-separated text ready for Excel.
   ![image](https://github.com/Linnea-Liu/parquet-viewer/blob/main/png/browser.png)
- **Filtering**: Supports full-text search across all columns as well as pandas query expressions (e.g. `age > 30 and city == 'Beijing'`).
- **Column Visibility**: Show/hide columns with checkboxes and filter the column list by name.
- **Schema**: Inspect both Arrow fields (types, nullability, field metadata) and Parquet physical leaf columns (physical/logical types, encodings, compression codecs, compressed/uncompressed sizes).
-    ![image](https://github.com/Linnea-Liu/parquet-viewer/blob/main/png/structure.png)
- **Metadata**: View file summary, per-row-group row counts, sizes, compression ratios, and key-value metadata.
![image](https://github.com/Linnea-Liu/parquet-viewer/blob/main/png/metadata.png)
- **Statistics**: Compute per-column null counts, null rates, unique counts, min/max, mean, standard deviation, median, and most frequent values.
  ![image](https://github.com/Linnea-Liu/parquet-viewer/blob/main/png/statistic.png)
- **Charts**: Plot histograms, value-count bar charts, line charts, scatter plots, and box plots with interactive pan/zoom/save controls and automatic downsampling for large datasets.
  ![image](https://github.com/Linnea-Liu/parquet-viewer/blob/main/png/graph.png)
- **Export**: Export the current view (filtered, sorted, visible columns only) to CSV (UTF-8 with BOM for Excel) or Parquet.
- **Large Files**: Configurable max row limit in the toolbar (default 1,000,000; `0` loads all rows) using streaming batch reads on a background thread so the UI stays responsive.

## Running from Source

```powershell
pip install -r requirements.txt
python main.py                      # Launch and choose a file
python main.py D:\data\file.parquet # Open a file directly
python main.py D:\data              # Open with a folder as the browser root
```

## Building a Standalone Windows App

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1 -Shortcut -Associate
```

- **Output**: `dist\ParquetViewer\ParquetViewer.exe` (the entire `dist\ParquetViewer` folder is portable and runs without Python installed)
- **`-Shortcut`**: Creates a `Parquet Viewer` desktop shortcut
- **`-Associate`**: Registers "Open with Parquet Viewer" for `.parquet`, `.parq`, and `.pq` files (current user only, no admin required)

## Sample Data & Tests

```powershell
python tools\make_sample.py samples\sample.parquet 100000
python -m unittest discover -s tests -v
```

## Project Structure

| File | Description |
| --- | --- |
| `main.py` | Application entry point |
| `parquet_viewer/app.py` | Qt application setup, icon resources, CLI argument handling |
| `parquet_viewer/loader.py` | Parquet reading, metadata extraction, and column statistics (GUI-independent) |
| `parquet_viewer/models.py` | `QAbstractTableModel` wrapper for pandas DataFrames, value formatting, and sorting |
| `parquet_viewer/charts.py` | Matplotlib chart panel |
| `parquet_viewer/main_window.py` | Main window, docks, filtering, stats, and export |
| `tools/make_sample.py` | Sample Parquet file generator |
| `tools/make_icon.py` | Application icon generator (`assets/icon.ico` / `assets/icon.png`) |
| `tests/test_viewer.py` | Loader unit tests and offscreen GUI smoke tests |

## License

Licensed under the [MIT License](LICENSE).
