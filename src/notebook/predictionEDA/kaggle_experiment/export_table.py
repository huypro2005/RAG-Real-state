"""Xuất bảng huấn luyện của Prediction Server ra CSV để so sánh mô hình trên Kaggle.

Bảng giống hệt PriceModelTrainer.load_table (cùng mã hóa, cùng TrainingTableCleaner), thêm cột
`posted` (để chia theo thời gian) và số bệnh viện, chợ trong 1 km/3 km (để thử thêm đặc trưng).
Cần Postgres đang chạy; đọc DATABASE_URL từ src/web/prediction_server/.env. Chạy ở gốc repo:

    .venv/Scripts/python.exe src/notebook/predictionEDA/kaggle_experiment/export_table.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import psycopg
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[4]
OUTPUT = ROOT / "output/kaggle_price/dataset/price_table.csv"
sys.path[:0] = [str(ROOT), str(ROOT / "src/web/housing-backend")]

from app.services.prediction.schools import SchoolCounter
from app.services.prediction.training_table import TrainingTableCleaner

from src.notebook.predictionEDA.db_to_training.build_training_csv import (
    TrainingCsvBuilder,
)

# Đếm một loại POI trong 1 km và 3 km cho cả lô điểm (như SchoolCounter, khác loại POI)
POI_SQL = """
SELECT t.i,
  count(p.id) FILTER (WHERE ST_DWithin(p.geom, t.pt, 1000)),
  count(p.id)
FROM (SELECT i, ST_SetSRID(ST_MakePoint(lon, lat), 4326)::geography pt
      FROM unnest(%(i)s::int[], %(lon)s::float8[], %(lat)s::float8[]) u(i, lon, lat)) t
LEFT JOIN pois p ON p.poi_type = %(kind)s AND p.geom IS NOT NULL AND ST_DWithin(p.geom, t.pt, 3000)
GROUP BY t.i ORDER BY t.i
"""
OTHER_POIS = {"benh_vien": "bệnh viện", "cho": "chợ"}


def main() -> None:
    dsn = dotenv_values(ROOT / "src/web/prediction_server/.env")["DATABASE_URL"]
    builder = TrainingCsvBuilder(dsn, Path(), scale_coordinates=False)
    table, report = builder.convert(builder.read_listings(), keep_listing_id=True, keep_posted_at=True)
    print(report)
    ids = table.pop("listing_id")
    # Ngày đăng tách ra trước khi làm sạch để việc bỏ dòng trùng giống hệt server
    posted = pd.Series(pd.to_datetime(table.pop("ngày đăng")).dt.date.values, index=ids.values)
    table = table.astype(float).assign(listing_id=ids)
    table = TrainingTableCleaner(SchoolCounter(dsn)).clean(table)
    table["posted"] = table["listing_id"].map(posted)
    table[["loại nhà đất", "địa chỉ"]] = table[["loại nhà đất", "địa chỉ"]].astype(int)

    with psycopg.connect(dsn) as conn:
        for kind, name in OTHER_POIS.items():
            rows = conn.execute(POI_SQL, {"kind": kind, "i": list(range(len(table))),
                                          "lon": table["tọa độ y"].tolist(),
                                          "lat": table["tọa độ x"].tolist()}).fetchall()
            counts = np.array([(near, far) for _, near, far in rows])
            table[f"{name} 1 km"], table[f"{name} 3 km"] = counts[:, 0], counts[:, 1]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(OUTPUT, index=False)
    print(f"{len(table)} dòng -> {OUTPUT}")


if __name__ == "__main__":
    main()
