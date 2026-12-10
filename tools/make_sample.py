"""生成用于演示/测试的示例 Parquet 文件。用法：python tools/make_sample.py [输出路径] [行数]"""

from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd


def make_sample_frame(rows: int = 5000, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    cities = np.array(["北京", "上海", "广州", "深圳", "杭州", "成都"])
    df = pd.DataFrame(
        {
            "id": np.arange(rows, dtype="int64"),
            "name": [f"user_{i}" for i in range(rows)],
            "city": cities[rng.integers(0, len(cities), rows)],
            "age": rng.integers(18, 80, rows),
            "score": rng.normal(70, 12, rows).round(2),
            "active": rng.random(rows) > 0.3,
            "signup": pd.Timestamp("2024-01-01") + pd.to_timedelta(rng.integers(0, 700, rows), unit="D"),
            "tags": [["a", "b"][: i % 3] for i in range(rows)],
            "note": [None if i % 7 == 0 else f"备注 {i}" for i in range(rows)],
        }
    )
    df.loc[df.sample(frac=0.05, random_state=seed).index, "score"] = np.nan
    return df


def main(argv: list[str]) -> None:
    out = argv[1] if len(argv) > 1 else os.path.join("samples", "sample.parquet")
    rows = int(argv[2]) if len(argv) > 2 else 5000
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    make_sample_frame(rows).to_parquet(out, index=False, row_group_size=max(1, rows // 4))
    print(f"已生成 {out}（{rows} 行）")


if __name__ == "__main__":
    main(sys.argv)
