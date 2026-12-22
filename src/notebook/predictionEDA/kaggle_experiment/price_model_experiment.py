"""So sánh mô hình dự đoán giá/m² trên bảng huấn luyện của Prediction Server (chạy trên Kaggle CPU).

Giữ đúng quy tắc của server: chia test = crc32(listing_id) % 5 == 0, điền median + luật ngoại lai
chỉ trên train, target log(giá/m²), chọn theo CV R² với luật hòa "top - 1 độ lệch chuẩn".
FINAL = False: 5 mô hình x 3 bộ cột + tinh chỉnh 3 họ tốt nhất (lần chạy 1, khoảng 14 phút).
FINAL = True: kiểm cấu hình đã chốt của server (tham số FINAL_PARAMS, bộ 11 cột, không tinh chỉnh).
Kết quả ghi vào /kaggle/working/results.json; chạy local để thử: SMOKE=1 DATA=<csv> OUT=<json>.
"""
import glob
import io
import json
import os
import platform
import time
import zlib
from importlib.metadata import version

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import (
    ExtraTreesRegressor,
    HistGradientBoostingRegressor,
    RandomForestRegressor,
)
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import KFold, RandomizedSearchCV, cross_validate
from sklearn.pipeline import Pipeline
from xgboost import XGBRegressor

SMOKE = os.environ.get("SMOKE") == "1"
FINAL = True
# Tham số tinh chỉnh ở lần chạy 1 (RandomizedSearchCV 20 lần, CV 5 fold)
FINAL_PARAMS = {
    "extra_trees": {"n_estimators": 400, "min_samples_leaf": 2, "max_depth": 20, "max_features": 1.0},
    "xgboost": {"n_estimators": 1200, "learning_rate": 0.03, "max_depth": 8, "subsample": 0.85,
                "colsample_bytree": 0.6, "min_child_weight": 3},
    "lightgbm": {"n_estimators": 800, "learning_rate": 0.03, "num_leaves": 63, "min_child_samples": 10,
                 "colsample_bytree": 0.6},
}
SEED, FOLDS, JOBS = 42, 5, os.cpu_count() or 4
OUT = os.environ.get("OUT", "/kaggle/working/results.json")
SOURCE = os.environ.get("DATA") or glob.glob("/kaggle/input/**/price_table.csv", recursive=True)[0]

TYPES = {0: "Căn hộ chung cư", 2: "Nhà riêng", 3: "Biệt thự, liền kề", 4: "Nhà mặt phố",
         7: "Bán đất", 9: "Kho, nhà xưởng"}
DISTRICTS = ["Bình Chánh", "Bình Tân", "Bình Thạnh", "Cần Giờ", "Củ Chi", "Gò Vấp", "Hóc Môn",
             "Nhà Bè", "Phú Nhuận", "Quận 1", "Quận 10", "Quận 11", "Quận 12", "Quận 2", "Quận 3",
             "Quận 4", "Quận 5", "Quận 6", "Quận 7", "Quận 8", "Quận 9", "Thủ Đức", "Tân Bình", "Tân Phú"]
BASE = ["loại nhà đất", "địa chỉ", "diện tích", "mặt tiền", "phòng ngủ", "tọa độ x", "tọa độ y",
        "số tầng", "cách trung tâm"]
SCHOOL = ["trường học 1 km", "trường học 3 km"]
OTHER_POI = ["bệnh viện 1 km", "bệnh viện 3 km", "chợ 1 km", "chợ 3 km"]
FEATURE_SETS = {"": BASE, "+school": BASE + SCHOOL, "+poi": BASE + SCHOOL + OTHER_POI}
if FINAL:
    FEATURE_SETS = {"+school": FEATURE_SETS["+school"]}  # server chỉ dùng bộ 11 cột
ALL = BASE + SCHOOL + OTHER_POI
FILL = ["số tầng", "phòng ngủ", "mặt tiền"]
SIMPLICITY = ["extra_trees", "random_forest", "hist_gb", "lightgbm", "xgboost"]
TARGET = "giá/m2"


def estimator(name, **params):
    base = {
        "extra_trees": lambda: ExtraTreesRegressor(n_estimators=200, n_jobs=JOBS, random_state=SEED),
        "random_forest": lambda: RandomForestRegressor(n_estimators=200, n_jobs=JOBS, random_state=SEED),
        "hist_gb": lambda: HistGradientBoostingRegressor(max_iter=300, learning_rate=0.08, random_state=SEED),
        "xgboost": lambda: XGBRegressor(n_estimators=400, learning_rate=0.05, max_depth=6, subsample=0.8,
                                        colsample_bytree=0.8, n_jobs=JOBS, random_state=SEED),
        "lightgbm": lambda: LGBMRegressor(n_estimators=400, learning_rate=0.05, num_leaves=31,
                                          n_jobs=JOBS, random_state=SEED, verbose=-1),
    }[name]()
    return base.set_params(**{**(FINAL_PARAMS.get(name, {}) if FINAL else {}), **params})


def pipeline(name, features, **params):
    return Pipeline([("select", ColumnTransformer([("keep", "passthrough", features)])),
                     ("imputer", SimpleImputer(strategy="median")), ("model", estimator(name, **params))])


SEARCH = {
    "extra_trees": {"model__n_estimators": [200, 400], "model__max_features": [0.5, 0.7, 1.0],
                    "model__min_samples_leaf": [1, 2, 3], "model__max_depth": [None, 20, 30]},
    "random_forest": {"model__n_estimators": [200, 400], "model__max_features": [0.3, 0.5, 0.7, 1.0],
                      "model__min_samples_leaf": [1, 2, 3], "model__max_depth": [None, 20, 30]},
    "hist_gb": {"model__max_iter": [300, 600, 1000], "model__learning_rate": [0.03, 0.05, 0.08],
                "model__max_leaf_nodes": [31, 63, 127], "model__min_samples_leaf": [10, 20, 40],
                "model__l2_regularization": [0.0, 0.1, 1.0]},
    "xgboost": {"model__n_estimators": [400, 800, 1200], "model__learning_rate": [0.03, 0.05, 0.08],
                "model__max_depth": [5, 6, 8, 10], "model__subsample": [0.7, 0.85, 1.0],
                "model__colsample_bytree": [0.6, 0.8, 1.0], "model__min_child_weight": [1, 3, 5]},
    "lightgbm": {"model__n_estimators": [400, 800, 1200], "model__learning_rate": [0.03, 0.05, 0.08],
                 "model__num_leaves": [31, 63, 127], "model__min_child_samples": [10, 20, 40],
                 "model__subsample": [0.7, 1.0], "model__subsample_freq": [1],
                 "model__colsample_bytree": [0.6, 0.8, 1.0]},
}


def trim(train):
    """Như PriceModelTrainer.trim: điền median của train rồi áp luật ngoại lai của backend."""
    filled = train.fillna(train[FILL].median())
    keep = ((filled["phòng ngủ"] < 11) & (filled["mặt tiền"] <= 30) & (filled[TARGET] <= 500)
            & filled["diện tích"].between(15, 500))
    return filled[keep]


def scores(actual, predicted):
    ape = np.abs(predicted - actual) / actual
    return {"r2_log": r2_score(np.log(actual), np.log(predicted)), "r2": r2_score(actual, predicted),
            "mae": mean_absolute_error(actual, predicted),
            "rmse": float(np.sqrt(mean_squared_error(actual, predicted))),
            "mape": float(ape.mean()), "median_ape": float(np.median(ape)),
            "within_10": float((ape <= 0.10).mean()), "within_20": float((ape <= 0.20).mean())}


def size_mb(model):
    buffer = io.BytesIO()
    joblib.dump(model, buffer, compress=0)
    return buffer.tell() / 1e6


def evaluate(name, features, train, test, params=None, folds=None):
    pipe = pipeline(name, features, **(params or {}))
    y = np.log(train[TARGET])
    cv = cross_validate(pipe, train, y, cv=folds, scoring={"r2": "r2", "rmse": "neg_root_mean_squared_error"})
    started = time.perf_counter()
    pipe.fit(train, y)
    fit_s = time.perf_counter() - started
    started = time.perf_counter()
    predicted = np.exp(pipe.predict(test))
    predict_ms = (time.perf_counter() - started) / len(test) * 1000
    return pipe, {"cv_r2_mean": float(cv["test_r2"].mean()), "cv_r2_std": float(cv["test_r2"].std()),
                  "cv_rmse_log": float(-cv["test_rmse"].mean()), "fit_s": fit_s,
                  "predict_ms_per_row": predict_ms, "size_mb": size_mb(pipe),
                  "test": scores(test[TARGET].to_numpy(), predicted)}


def pick(rows):
    """Luật của server: cao nhất theo CV R²; trong vòng 1 độ lệch chuẩn -> đơn giản nhất, ít cột nhất."""
    top = max(rows, key=lambda r: r["cv_r2_mean"])
    tied = [r for r in rows if r["cv_r2_mean"] >= top["cv_r2_mean"] - top["cv_r2_std"]]
    return min(tied, key=lambda r: (SIMPLICITY.index(r["model"]), r["n_features"])), top, tied


def tree_interval(pipe, test):
    """Độ phủ của khoảng p10-p90 theo từng cây (cách chatbot hiển thị khoảng tham khảo)."""
    matrix = pipe[:-1].transform(test)
    per_tree = np.exp(np.stack([tree.predict(matrix) for tree in pipe[-1].estimators_]))
    low, high = np.percentile(per_tree, [10, 90], axis=0)
    actual = test[TARGET].to_numpy()
    return {"coverage": float(((actual >= low) & (actual <= high)).mean()),
            "median_width_ratio": float(np.median(high / low))}


def groups(test, predicted, column, labels):
    frame = test.assign(ape=np.abs(predicted - test[TARGET]) / test[TARGET])
    out = []
    for code, part in frame.groupby(column):
        out.append({"name": labels(code), "n": len(part), "median_ape": float(part["ape"].median()),
                    "mape": float(part["ape"].mean()), "median_price": float(part[TARGET].median())})
    return sorted(out, key=lambda r: -r["n"])


def describe(table, train, test):
    numeric = ["diện tích", TARGET, "mặt tiền", "phòng ngủ", "số tầng", "cách trung tâm", *SCHOOL, *OTHER_POI]
    return {
        "rows": len(table), "train_raw": int((~table["is_test"]).sum()), "train_after_trim": len(train),
        "test": len(test), "posted_min": str(table["posted"].min()), "posted_max": str(table["posted"].max()),
        "by_type": [{"name": TYPES.get(c, str(c)), "n": int(n),
                     "median_price": float(table.loc[table["loại nhà đất"] == c, TARGET].median())}
                    for c, n in table["loại nhà đất"].value_counts().items()],
        "by_district": [{"name": DISTRICTS[c], "n": int(n),
                         "median_price": float(table.loc[table["địa chỉ"] == c, TARGET].median())}
                        for c, n in table["địa chỉ"].value_counts().items()],
        "by_month": {str(k): int(v) for k, v in
                     pd.to_datetime(table["posted"]).dt.to_period("M").value_counts().sort_index().items()},
        "missing_pct": {c: float(table[c].isna().mean() * 100) for c in FILL},
        "numeric": {c: {q: float(v) for q, v in
                        table[c].describe(percentiles=[0.05, 0.25, 0.5, 0.75, 0.95]).items()}
                    for c in numeric},
        "price_hist": np.histogram(np.log10(table[TARGET]), bins=40)[0].tolist(),
        "price_hist_edges": np.histogram(np.log10(table[TARGET]), bins=40)[1].tolist(),
    }


def main():
    started_all = time.perf_counter()
    table = pd.read_csv(SOURCE)
    if SMOKE:
        table = table.sample(1500, random_state=SEED)
    table["is_test"] = table["listing_id"].map(lambda i: zlib.crc32(str(i).encode()) % 5 == 0)
    train = trim(table[~table["is_test"]]).reset_index(drop=True)
    test = table[table["is_test"]].reset_index(drop=True)
    folds = KFold(FOLDS, shuffle=True, random_state=SEED)
    result = {"data": describe(table, train, test),
              "env": {"python": platform.python_version(), "cpus": JOBS,
                      **{lib: version(lib) for lib in ("scikit-learn", "xgboost", "lightgbm", "numpy", "pandas")}}}

    # Baseline: median giá/m² của train theo (quận, loại), thiếu nhóm thì median quận
    by_group = train.groupby(["địa chỉ", "loại nhà đất"])[TARGET].median()
    by_district = train.groupby("địa chỉ")[TARGET].median()
    baseline = np.array([by_group.get((d, t), by_district.get(d, train[TARGET].median()))
                         for d, t in zip(test["địa chỉ"], test["loại nhà đất"])])
    result["baseline"] = scores(test[TARGET].to_numpy(), baseline)

    # 1. Ứng viên mặc định của server × 3 bộ đặc trưng
    rows = []
    for model in SIMPLICITY:
        for suffix, features in FEATURE_SETS.items():
            _, row = evaluate(model, features, train, test, folds=folds)
            rows.append({"name": model + suffix, "model": model, "features": suffix,
                         "n_features": len(features), "tuned": False, **row})
            print(f"{model + suffix:24s} CV {row['cv_r2_mean']:.4f}±{row['cv_r2_std']:.4f} "
                  f"test MAPE {row['test']['mape']:.4f}", flush=True)
    # Luật server hiện tại chỉ xét 2 bộ cột ("" và "+school"); in thêm kết quả nếu xét cả "+poi"
    server_rows = [r for r in rows if r["features"] != "+poi"]
    winner, top, tied = pick(server_rows)
    winner_all, _, _ = pick(rows)
    result["default_candidates"] = rows
    result["pick_server_rule"] = {"winner": winner["name"], "top": top["name"], "tied": [r["name"] for r in tied]}
    result["pick_with_poi"] = winner_all["name"]

    # 2. Tinh chỉnh 3 họ mô hình có CV cao nhất (mỗi họ lấy bộ cột tốt nhất của nó)
    best_per_model = {}
    for row in rows:
        if row["model"] not in best_per_model or row["cv_r2_mean"] > best_per_model[row["model"]]["cv_r2_mean"]:
            best_per_model[row["model"]] = row
    top_models = sorted(best_per_model.values(), key=lambda r: -r["cv_r2_mean"])[:3]
    if "extra_trees" not in [r["model"] for r in top_models]:
        top_models.append(best_per_model["extra_trees"])
    tuned_rows = []
    for row in ([] if FINAL else top_models):
        features = FEATURE_SETS[row["features"]]
        search = RandomizedSearchCV(pipeline(row["model"], features), SEARCH[row["model"]],
                                    n_iter=3 if SMOKE else 20, cv=folds, scoring="r2",
                                    random_state=SEED, n_jobs=1)
        search.fit(train, np.log(train[TARGET]))
        params = {k.removeprefix("model__"): v for k, v in search.best_params_.items()}
        _, tuned = evaluate(row["model"], features, train, test, params=params, folds=folds)
        tuned_rows.append({"name": row["name"] + " (tuned)", "model": row["model"], "features": row["features"],
                           "n_features": len(features), "tuned": True,
                           "params": params, **tuned})
        print(f"tuned {row['name']:18s} CV {tuned['cv_r2_mean']:.4f} test MAPE {tuned['test']['mape']:.4f}",
              flush=True)
    result["tuned_candidates"] = tuned_rows
    final, final_top, final_tied = pick(rows + tuned_rows)
    result["pick_all"] = {"winner": final["name"], "top": final_top["name"],
                          "tied": [r["name"] for r in final_tied]}

    # 3. Phân tích sâu mô hình thắng theo luật server (cái sẽ được triển khai)
    chosen = next(r for r in rows if r["name"] == winner["name"])
    pipe = pipeline(chosen["model"], FEATURE_SETS[chosen["features"]]).fit(train, np.log(train[TARGET]))
    predicted = np.exp(pipe.predict(test))
    result["winner_detail"] = {
        "name": chosen["name"],
        "by_type": groups(test, predicted, "loại nhà đất", lambda c: TYPES.get(c, str(c))),
        "by_district": groups(test, predicted, "địa chỉ", lambda c: DISTRICTS[c]),
        "by_distance": groups(test.assign(band=pd.cut(test["cách trung tâm"], [0, 5, 10, 15, 100],
                                                      labels=["0–5 km", "5–10 km", "10–15 km", "> 15 km"])),
                              predicted, "band", str),
        "interval": tree_interval(pipe, test) if chosen["model"] in ("extra_trees", "random_forest") else None,
        "train_rmse_log": float(np.sqrt(mean_squared_error(np.log(train[TARGET]), pipe.predict(train)))),
        "cv_rmse_log": chosen["cv_rmse_log"],
        "importance": dict(zip(FEATURE_SETS[chosen["features"]],
                               map(float, getattr(pipe[-1], "feature_importances_", [])))),
        "scatter": [[float(a), float(p)] for a, p in
                    zip(test[TARGET].to_numpy()[:: max(1, len(test) // 800)],
                        predicted[:: max(1, len(test) // 800)])],
    }

    # 4. Kiểm tra độ bền: chia theo thời gian (20% tin đăng muộn nhất làm test)
    cutoff = pd.to_datetime(table["posted"]).quantile(0.8).normalize()
    posted = pd.to_datetime(table["posted"])
    time_train = trim(table[posted < cutoff]).reset_index(drop=True)
    time_test = table[posted >= cutoff].reset_index(drop=True)
    time_rows = []
    names = [winner["name"], top["name"], "extra_trees", "extra_trees+school", "xgboost+school", "lightgbm+school"]
    for name in dict.fromkeys(n for n in names if any(r["name"] == n for r in rows)):
        row = next(r for r in rows if r["name"] == name)
        fitted = pipeline(row["model"], FEATURE_SETS[row["features"]]).fit(time_train, np.log(time_train[TARGET]))
        time_rows.append({"name": name, **scores(time_test[TARGET].to_numpy(), np.exp(fitted.predict(time_test)))})
    result["time_split"] = {"cutoff": str(cutoff.date()), "train": len(time_train), "test": len(time_test),
                            "test_from": str(posted[posted >= cutoff].min().date()),
                            "test_to": str(posted.max().date()), "rows": time_rows}
    result["runtime_s"] = time.perf_counter() - started_all
    with open(OUT, "w", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=1, default=str)
    print("winner (server rule):", winner["name"], "| top:", top["name"], "| all incl tuned:", final["name"])
    print(f"done in {result['runtime_s']:.0f}s")


if __name__ == "__main__":
    main()
