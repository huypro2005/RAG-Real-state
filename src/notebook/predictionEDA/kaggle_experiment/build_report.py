"""Dựng báo cáo HTML (một file, không cần internet) từ kết quả hai lần chạy trên Kaggle.

    .venv/Scripts/python.exe src/notebook/predictionEDA/kaggle_experiment/build_report.py

Đọc output/kaggle_price/results/: results_run1.json (so sánh + tinh chỉnh), results_run2_final.json
(tham số chốt, 9 và 11 cột), results_run3_final.json (cấu hình triển khai: chỉ 11 cột).
Ghi docs/reports/bao-cao-mo-hinh-du-doan-gia.html.
"""
import html
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
RESULTS = ROOT / "output/kaggle_price/results"
OUTPUT = ROOT / "docs/reports/bao-cao-mo-hinh-du-doan-gia.html"
CURRENT, CHOSEN = "extra_trees", "extra_trees+school"  # run 1 = cấu hình cũ (run 7), run 3 = cấu hình chốt
NAMES = {"extra_trees": "Extra Trees", "random_forest": "Random Forest", "hist_gb": "HistGradientBoosting",
         "lightgbm": "LightGBM", "xgboost": "XGBoost"}


def label(row: dict) -> str:
    extra = {"": "9 cột", "+school": "+ trường học", "+poi": "+ trường, bệnh viện, chợ"}[row["features"]]
    return f"{NAMES[row['model']]} · {extra}" + (" · tinh chỉnh" if row.get("tuned") else "")


def num(value: float, digits: int = 1) -> str:
    """Số kiểu Việt Nam: 12.345,6."""
    text = f"{value:,.{digits}f}"
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


def pct(value: float, digits: int = 1) -> str:
    return num(value * 100, digits) + "%"


def day(iso: str) -> str:
    """2026-07-09 -> 09/07."""
    return f"{iso[8:10]}/{iso[5:7]}"


def esc(text) -> str:
    return html.escape(str(text))


class Svg:
    """Biểu đồ SVG nhỏ: thanh ngang, cột histogram, chấm phân tán. Mỗi dấu có data-tip để hover."""

    WIDTH = 720

    @classmethod
    def hbars(cls, items: list[tuple[str, float, str]], fmt, highlight=(), errors=None, start=0.0,
              width: int = WIDTH, label_w: int = 250) -> str:
        """items = (nhãn, giá trị, chú thích hover). `start` > 0 khi so các giá trị sát nhau.
        Biểu đồ nửa khổ dùng `width` nhỏ để chữ không bị thu nhỏ khi hiển thị."""
        row, right = 26, 64
        errors = errors or {}
        top = max(v + errors.get(n, 0) for n, v, _ in items)
        span = (top - start) or 1
        plot = width - label_w - right
        parts = []
        for i, (name, value, tip) in enumerate(items):
            y = i * row
            bar = max(2, (value - start) / span * plot)
            end = bar  # chữ số đặt sau cả thanh lẫn vạch sai số để không chồng lên nhau
            css = "mark" if not highlight or name in highlight else "mark dim"
            parts.append(f'<text class="lab" x="{label_w - 8}" y="{y + 17}" text-anchor="end">{esc(name)}</text>'
                         f'<rect class="{css}" x="{label_w}" y="{y + 5}" width="{bar:.1f}" height="16" rx="4" '
                         f'data-tip="{esc(tip)}"/>')
            if name in errors:
                lo = (value - errors[name] - start) / span * plot
                end = (value + errors[name] - start) / span * plot
                parts.append(f'<line class="err" x1="{label_w + lo:.1f}" x2="{label_w + end:.1f}" '
                             f'y1="{y + 13}" y2="{y + 13}"/>')
            parts.append(f'<text class="val" x="{label_w + end + 6:.1f}" y="{y + 17}">{esc(fmt(value))}</text>')
        height = len(items) * row + 6
        return f'<svg viewBox="0 0 {width} {height}" role="img">{"".join(parts)}</svg>'

    @classmethod
    def histogram(cls, counts: list[int], edges: list[float]) -> str:
        """Phân bố giá/m² (trục x thang log10, nhãn là triệu/m²)."""
        height, left, bottom = 200, 40, 30
        plot_w, plot_h = cls.WIDTH - left - 10, height - bottom - 10
        bar_w = plot_w / len(counts)
        top = max(counts)
        parts = [(f'<line class="axis" x1="{left}" x2="{cls.WIDTH - 10}" y1="{height - bottom}" '
                 f'y2="{height - bottom}"/>')]
        for i, count in enumerate(counts):
            h = count / top * plot_h
            tip = f"{num(10 ** edges[i], 0)}–{num(10 ** edges[i + 1], 0)} triệu/m²: {num(count, 0)} tin"
            parts.append(f'<rect class="mark" x="{left + i * bar_w + 1:.1f}" y="{height - bottom - h:.1f}" '
                         f'width="{bar_w - 2:.1f}" height="{max(h, 1):.1f}" rx="2" data-tip="{esc(tip)}"/>')
        for tick in (10, 30, 100, 300, 1000):
            x = left + (math.log10(tick) - edges[0]) / (edges[-1] - edges[0]) * plot_w
            if left <= x <= cls.WIDTH - 10:
                parts.append(f'<text class="lab" x="{x:.1f}" y="{height - 10}" text-anchor="middle">{tick}</text>')
        return f'<svg viewBox="0 0 {cls.WIDTH} {height}" role="img">{"".join(parts)}</svg>'

    @classmethod
    def scatter(cls, points: list[list[float]]) -> str:
        """Thực tế (x) và dự đoán (y), cả hai thang log; đường chéo = dự đoán đúng."""
        size, pad = 420, 44
        low = math.log10(min(min(p) for p in points))
        high = math.log10(max(max(p) for p in points))

        def at(value):
            return pad + (math.log10(value) - low) / (high - low) * (size - pad - 10)

        parts = [f'<line class="axis" x1="{pad}" y1="{size - pad}" x2="{size - 10}" y2="{size - pad}"/>',
                 f'<line class="axis" x1="{pad}" y1="10" x2="{pad}" y2="{size - pad}"/>',
                 (f'<line class="ref" x1="{at(10 ** low):.1f}" y1="{size - at(10 ** low):.1f}" '
                 f'x2="{at(10 ** high):.1f}" y2="{size - at(10 ** high):.1f}"/>')]
        for actual, predicted in points:
            tip = f"Thực tế {num(actual)} · dự đoán {num(predicted)} triệu/m²"
            parts.append(f'<circle class="dot" cx="{at(actual):.1f}" cy="{size - at(predicted):.1f}" r="3.5" '
                         f'data-tip="{esc(tip)}"/>')
        for tick in (10, 30, 100, 300, 1000):
            if low <= math.log10(tick) <= high:
                parts.append(f'<text class="lab" x="{at(tick):.1f}" y="{size - pad + 16}" '
                             f'text-anchor="middle">{tick}</text>'
                             f'<text class="lab" x="{pad - 6}" y="{size - at(tick) + 4:.1f}" '
                             f'text-anchor="end">{tick}</text>')
        parts.append(f'<text class="lab" x="{size / 2}" y="{size - 6}" text-anchor="middle">'
                     f'giá/m² thực tế (triệu)</text>'
                     f'<text class="lab" x="12" y="{size / 2}" text-anchor="middle" '
                     f'transform="rotate(-90 12 {size / 2})">dự đoán (triệu)</text>')
        return f'<svg viewBox="0 0 {size} {size}" class="square" role="img">{"".join(parts)}</svg>'


def table(headers: list[str], rows: list[list], highlight_first: set = frozenset()) -> str:
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = "".join(
        f'<tr class="{"hi" if r[0] in highlight_first else ""}">' + "".join(f"<td>{esc(c)}</td>" for c in r)
        + "</tr>" for r in rows)
    return f'<div class="tbl"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def metric_row(name: str, m: dict) -> list:
    return [name, num(m["r2_log"], 3), num(m["r2"], 3), num(m["mae"]), pct(m["mape"]), pct(m["median_ape"]),
            pct(m["within_10"], 0), pct(m["within_20"], 0)]


METRIC_HEAD = ["Mô hình", "R² (log)", "R² (giá thật)", "MAE (tr/m²)", "MAPE", "Median APE", "Lệch ≤ 10%",
               "Lệch ≤ 20%"]


def build() -> str:
    run1 = json.loads((RESULTS / "results_run1.json").read_text("utf-8"))
    run2 = json.loads((RESULTS / "results_run2_final.json").read_text("utf-8"))
    run3 = json.loads((RESULTS / "results_run3_final.json").read_text("utf-8"))
    data, detail = run3["data"], run3["winner_detail"]
    current = next(r for r in run1["default_candidates"] if r["name"] == CURRENT)
    chosen = next(r for r in run3["default_candidates"] if r["name"] == CHOSEN)
    all_run1 = run1["default_candidates"] + run1["tuned_candidates"]
    final = run2["default_candidates"]
    nine = next(r for r in final if r["name"] == "extra_trees")

    kpis = [("Tin dùng để học", num(data["rows"], 0), (f"{num(data['train_after_trim'], 0)} train · "
                                                     f"{num(data['test'], 0)} test")),
            ("Thời gian đăng", f"{day(data['posted_min'])} → {day(data['posted_max'])}", data["posted_max"][:4]),
            ("Mô hình chốt", "Extra Trees", "400 cây · lá ≥ 2 · sâu ≤ 20 · 11 cột"),
            ("R² (log) trên test", num(chosen["test"]["r2_log"], 3), f"CV {num(chosen['cv_r2_mean'], 4)}"),
            ("Median APE", pct(chosen["test"]["median_ape"]), "một nửa số tin lệch ít hơn"),
            ("MAPE", pct(chosen["test"]["mape"]), f"baseline {pct(run2['baseline']['mape'])}")]
    kpi_html = "".join(f'<div class="kpi"><div class="k">{esc(k)}</div><div class="v">{esc(v)}</div>'
                       f'<div class="s">{esc(s)}</div></div>' for k, v, s in kpis)

    by_type = [(t["name"], t["n"], f"{num(t['n'], 0)} tin · median {num(t['median_price'])} tr/m²")
               for t in data["by_type"]]
    by_district = [(d["name"], d["n"], f"{num(d['n'], 0)} tin · median {num(d['median_price'])} tr/m²")
                   for d in data["by_district"]]
    months = [(m, n, f"{num(n, 0)} tin") for m, n in data["by_month"].items()]
    numeric = [[c, num(s["count"], 0), num(s["5%"]), num(s["25%"]), num(s["50%"]), num(s["75%"]), num(s["95%"])]
               for c, s in data["numeric"].items()]
    missing = ", ".join(f"{c} {num(v)}%" for c, v in data["missing_pct"].items())

    ranked = sorted(all_run1, key=lambda r: -r["cv_r2_mean"])
    cv_items = [(label(r), r["cv_r2_mean"], (f"CV R² {num(r['cv_r2_mean'], 4)} ± {num(r['cv_r2_std'], 4)} · "
                 f"test MAPE {pct(r['test']['mape'])}")) for r in ranked]
    cv_chart = Svg.hbars(cv_items, lambda v: num(v, 4), highlight={label(ranked[0])},
                         errors={label(r): r["cv_r2_std"] for r in ranked}, start=0.83,
                         label_w=330)
    run1_rows = [[label(r), num(r["cv_r2_mean"], 4), num(r["cv_r2_std"], 4), num(r["test"]["r2_log"], 3),
                  num(r["test"]["mae"]), pct(r["test"]["mape"]), pct(r["test"]["median_ape"]),
                  num(r["fit_s"]), num(r["size_mb"], 0)] for r in ranked]
    tuned_rows = [[label(r), ", ".join(f"{k}={v}" for k, v in r["params"].items())]
                  for r in run1["tuned_candidates"]]
    final_sorted = sorted(final, key=lambda r: -r["cv_r2_mean"])
    top = final_sorted[0]
    threshold = top["cv_r2_mean"] - top["cv_r2_std"]
    final_rows = [[label(r), num(r["cv_r2_mean"], 4), num(r["cv_r2_std"], 4),
                   "hòa" if r["cv_r2_mean"] >= threshold else "", num(r["test"]["r2_log"], 3),
                   num(r["test"]["mae"]), pct(r["test"]["mape"]), pct(r["test"]["median_ape"]),
                   num(r["size_mb"], 0)] for r in final_sorted]

    compare = [metric_row("Baseline: median quận × loại", run2["baseline"]),
               metric_row("Đang chạy (run 7): Extra Trees 200 cây", current["test"]),
               metric_row("Chốt: Extra Trees tinh chỉnh", chosen["test"])]
    extra_compare = [["Kích thước file (MB)", num(current["size_mb"], 0), num(chosen["size_mb"], 0)],
                     ["Huấn luyện (giây, Kaggle 4 nhân)", num(current["fit_s"]), num(chosen["fit_s"])],
                     ["Dự đoán (ms/tin)", num(current["predict_ms_per_row"], 3),
                      num(chosen["predict_ms_per_row"], 3)],
                     ["CV R² (log)", num(current["cv_r2_mean"], 4), num(chosen["cv_r2_mean"], 4)],
                     ["RMSE log trên train / CV", (f"{num(run1['winner_detail']['train_rmse_log'], 3)} / "
                      f"{num(current['cv_rmse_log'], 3)}"),
                      f"{num(detail['train_rmse_log'], 3)} / {num(chosen['cv_rmse_log'], 3)}"],
                     ["Khoảng p10–p90 phủ giá thật", pct(run1["winner_detail"]["interval"]["coverage"]),
                      pct(detail["interval"]["coverage"])],
                     ["Độ rộng khoảng (cao/thấp, trung vị)",
                      num(run1["winner_detail"]["interval"]["median_width_ratio"], 2),
                      num(detail["interval"]["median_width_ratio"], 2)]]

    def ape_items(groups, minimum=1):
        return [(g["name"], g["median_ape"], (f"{num(g['n'], 0)} tin test · Median APE {pct(g['median_ape'])} · "
                 f"MAPE {pct(g['mape'])}")) for g in sorted(groups, key=lambda g: g["median_ape"])
                if g["n"] >= minimum]

    importance = sorted(detail["importance"].items(), key=lambda kv: -kv[1])
    time_split = run3["time_split"]
    labels = {r["name"]: label(r) for r in final + run3["default_candidates"]}
    time_rows = [metric_row(labels[r["name"]], r) for r in time_split["rows"]]
    env = run2["env"]

    sections = f"""
<header><h1>Báo cáo mô hình dự đoán giá/m²</h1>
<p class="sub">TP.HCM cũ · dữ liệu <code>housing_dev</code> (bảng huấn luyện của Prediction Server) · chạy trên Kaggle CPU
{env['cpus']} nhân, scikit-learn {env['scikit-learn']}, XGBoost {env['xgboost']}, LightGBM {env['lightgbm']} ·
22/12/2026</p></header>
<section class="kpis">{kpi_html}</section>

<section><h2>Kết luận</h2>
<ul>
<li><b>Chốt Extra Trees, target log(giá/m²), tham số tinh chỉnh</b> (400 cây, <code>min_samples_leaf=2</code>,
<code>max_depth=20</code>), <b>11 cột có số trường học 1 km/3 km</b>. Trên CV nó cao nhất; bản 9 cột chỉ hòa
(kém {num(chosen['cv_r2_mean'] - nine['cv_r2_mean'], 4)}) và kém hơn chút ở mọi chỉ số test, trong khi lúc dự đoán
backend vẫn đếm trường để hiển thị. Vì vậy server chỉ dùng bộ 11 cột.</li>
<li><b>Không có mô hình nào tốt hơn hẳn.</b> Các mô hình cây đứng đầu chênh nhau dưới 0,005 R² (log) trên CV và dưới
1 điểm % MAPE trên test. LightGBM và XGBoost tinh chỉnh nhỉnh hơn một chút trên test nhưng thua trên CV, và không có
khoảng giá theo từng cây mà chatbot đang dùng.</li>
<li><b>So với mô hình đang chạy (run 7)</b>: trên test gần như bằng nhau, không tốt hơn: R² (log)
{num(current['test']['r2_log'], 3)} → {num(chosen['test']['r2_log'], 3)}, nhưng Median APE
{pct(current['test']['median_ape'])} → {pct(chosen['test']['median_ape'])} và MAPE {pct(current['test']['mape'])} →
{pct(chosen['test']['mape'])} gần như không đổi (trong mức nhiễu của 3.001 tin test). Lý do vẫn đổi: CV tốt hơn khoảng 1 độ
lệch chuẩn (luật chọn đã định trước, không chọn theo test), file nhỏ hơn
{num((1 - chosen['size_mb'] / current['size_mb']) * 100, 0)}%, bớt học thuộc dữ liệu train (RMSE log trên train
{num(run1['winner_detail']['train_rmse_log'], 3)} → {num(detail['train_rmse_log'], 3)}) và khoảng tham khảo hẹp
hơn.</li>
<li><b>So với baseline</b> (median giá/m² theo quận × loại): MAPE {pct(run2['baseline']['mape'])} →
{pct(chosen['test']['mape'])}, Median APE {pct(run2['baseline']['median_ape'])} →
{pct(chosen['test']['median_ape'])}.</li>
<li><b>Biến tiện ích gần như không giúp</b>: thêm trường học, bệnh viện, chợ chỉ đổi CV R² ở chữ số thứ ba.</li>
</ul></section>

<section><h2>1. Dữ liệu chạy</h2>
<p>{num(data['rows'], 0)} tin bán sau làm sạch (cùng <code>TrainingTableCleaner</code> với server: bỏ chung cư mini,
shophouse, đất nền dự án, tin pháp lý HĐMB hoặc không rõ, tọa độ ngoài TP.HCM, dòng trùng). Test cố định:
<code>crc32(listing_id) % 5 == 0</code> → {num(data['test'], 0)} tin. Train {num(data['train_raw'], 0)} tin, còn
{num(data['train_after_trim'], 0)} sau luật ngoại lai (diện tích 15–500 m², giá/m² ≤ 500 triệu, phòng ngủ ≤ 10,
mặt tiền ≤ 30 m). Ô thiếu: {missing}.</p>
<div class="grid2">
<figure><figcaption>Số tin theo loại nhà</figcaption>{Svg.hbars(by_type, lambda v: num(v, 0), width=460, label_w=140)}</figure>
<figure><figcaption>Số tin theo tháng đăng</figcaption>{Svg.hbars(months, lambda v: num(v, 0), width=460, label_w=140)}</figure>
</div>
<figure><figcaption>Phân bố giá/m² (triệu đồng, thang log)</figcaption>
{Svg.histogram(data['price_hist'], data['price_hist_edges'])}</figure>
<figure><figcaption>Số tin theo quận/huyện</figcaption>{Svg.hbars(by_district, lambda v: num(v, 0))}</figure>
<details><summary>Thống kê các cột số</summary>
{table(["Cột", "Số ô có dữ liệu", "p5", "p25", "Trung vị", "p75", "p95"], numeric)}</details>
</section>

<section><h2>2. Lần chạy 1: so sánh 15 cấu hình và tinh chỉnh</h2>
<p>5 mô hình × 3 bộ cột (9 cột; + trường học 1/3 km; + trường, bệnh viện, chợ 1/3 km), CV 5 fold trên train. Sau đó
<code>RandomizedSearchCV</code> 20 lần cho 3 họ mô hình có CV cao nhất. Thanh = CV R² (log), vạch = ± 1 độ lệch chuẩn;
trục bắt đầu từ 0,83 để thấy khác biệt.</p>
<figure>{cv_chart}</figure>
<details><summary>Bảng đầy đủ</summary>
{table(["Cấu hình", "CV R²", "± std", "Test R² log", "MAE", "MAPE", "Median APE", "Fit (s)", "MB"], run1_rows)}
{table(["Cấu hình tinh chỉnh", "Tham số tốt nhất"], tuned_rows)}</details>
</section>

<section><h2>3. Lần chạy 2: tham số chốt, 9 cột và 11 cột</h2>
<p>ExtraTrees, XGBoost, LightGBM dùng tham số tinh chỉnh; RF, HistGB giữ mặc định. Luật hòa của server: CV R² cao nhất
({esc(label(top))}: {num(top['cv_r2_mean'], 4)} ± {num(top['cv_r2_std'], 4)}); mọi cấu hình ≥ {num(threshold, 4)} là
hòa. Luật cũ sẽ chọn bản 9 cột (ít cột hơn); đã đổi thành <b>luôn dùng 11 cột</b> vì bản có trường học cao hơn trên
CV, nhỉnh hơn ở mọi chỉ số test và số trường vẫn được đếm lúc dự đoán. Lần chạy 3 kiểm lại đúng cấu hình triển khai
(chỉ bộ 11 cột) cho các phần 4–6.</p>
{table(["Cấu hình", "CV R²", "± std", "Hòa?", "Test R² log", "MAE", "MAPE", "Median APE", "MB"], final_rows,
       {label(chosen)})}
</section>

<section><h2>4. Mô hình chốt so với mô hình đang chạy</h2>
{table(METRIC_HEAD, compare, {"Chốt: Extra Trees tinh chỉnh"})}
{table(["Chỉ số", "Đang chạy (run 7)", "Chốt"], extra_compare)}
<p class="note">Khoảng tham khảo là phân vị 10–90 dự đoán của các cây, phủ khoảng
{pct(detail['interval']['coverage'], 0)} giá thật chứ không phải 80%. Đây không phải khoảng tin cậy; chatbot đã ghi rõ
điều này.</p>
</section>

<section><h2>5. Mô hình chốt sai ở đâu</h2>
<div class="grid2">
<figure><figcaption>Median APE theo loại nhà</figcaption>
{Svg.hbars(ape_items(detail['by_type']), pct, width=460, label_w=140)}</figure>
<figure><figcaption>Median APE theo khoảng cách tới trung tâm</figcaption>
{Svg.hbars(ape_items(detail['by_distance']), pct, width=460, label_w=140)}</figure>
</div>
<figure><figcaption>Median APE theo quận/huyện (quận có ≥ 30 tin test)</figcaption>
{Svg.hbars(ape_items(detail['by_district'], 30), pct)}</figure>
<div class="grid2">
<figure><figcaption>Dự đoán so với thực tế (mẫu {len(detail['scatter'])} tin test, thang log)</figcaption>
{Svg.scatter(detail['scatter'])}</figure>
<figure><figcaption>Độ quan trọng đặc trưng (impurity, tổng = 1)</figcaption>
{Svg.hbars([(k, v, pct(v)) for k, v in importance], pct, width=460, label_w=140)}</figure>
</div>
</section>

<section><h2>6. Kiểm tra độ bền: chia theo thời gian</h2>
<p>Train là tin đăng trước {time_split['cutoff']} ({num(time_split['train'], 0)} tin sau lọc), test là
{num(time_split['test'], 0)} tin đăng {time_split['test_from']} → {time_split['test_to']}. Kết quả gần với cách chia
cố định, nên số đo ở trên không bị lạc quan nhiều. Test chỉ gồm 4 ngày nên chưa đo được biến động giá dài hạn.</p>
{table(METRIC_HEAD, time_rows)}
</section>

<section><h2>Hạn chế</h2>
<ul>
<li>Giá rao, không phải giá giao dịch; một nguồn (batdongsan.com.vn), 5 tháng dữ liệu.</li>
<li>Yếu với nhà mặt phố và đất (Median APE khoảng 20%), rất yếu với kho xưởng (ít mẫu).</li>
<li>Tham số được chọn bằng chính CV dùng để so sánh nên điểm CV sau tinh chỉnh hơi lạc quan; test (chưa từng dùng để
chọn) cho thấy mức cải thiện thật gần bằng 0.</li>
</ul></section>
"""
    return TEMPLATE.replace("{{BODY}}", sections)


TEMPLATE = """<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Báo cáo mô hình dự đoán giá</title>
<style>
.viz-root{color-scheme:light;--surface-0:#f7f7f5;--surface-1:#fff;--text-primary:#191919;--text-secondary:#666;
--grid:#e4e4e4;--series-1:#257de0;--muted:#b9c3cf;--hi-row:#eaf3fe}
@media (prefers-color-scheme:dark){.viz-root{color-scheme:dark;--surface-0:#111;--surface-1:#191919;
--text-primary:#efefef;--text-secondary:#9c9c9c;--grid:#333;--series-1:#338ced;--muted:#4a5562;--hi-row:#16263a}}
*{box-sizing:border-box}body{margin:0}
.viz-root{background:var(--surface-0);color:var(--text-primary);font:15px/1.55 system-ui,-apple-system,"Segoe UI",
sans-serif;padding:32px 20px}
main{max-width:980px;margin:auto}h1{font-size:26px;margin:0 0 4px}h2{font-size:19px;margin:0 0 10px}
.sub,.note,figcaption,.s{color:var(--text-secondary)}.sub{font-size:13px}
section{background:var(--surface-1);border-radius:12px;padding:20px 22px;margin:16px 0}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;background:none;padding:0}
.kpi{background:var(--surface-1);border-radius:12px;padding:14px 16px}.kpi .k{font-size:12px;color:var(--text-secondary)}
.kpi .v{font-size:22px;font-weight:600;margin:2px 0}.kpi .s{font-size:12px}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:16px}
figure{margin:14px 0}figcaption{font-size:13px;margin-bottom:6px}svg{width:100%;height:auto;display:block}
svg.square{max-width:420px}
.lab{font-size:12px;fill:var(--text-secondary)}.val{font-size:12px;fill:var(--text-primary)}
.mark{fill:var(--series-1)}.mark.dim{fill:var(--muted)}
.mark:hover,.dot:hover{opacity:.75}.err{stroke:var(--text-primary);stroke-width:1.5}
.axis{stroke:var(--grid)}.ref{stroke:var(--text-secondary);stroke-dasharray:4 4}
.dot{fill:var(--series-1);fill-opacity:.45;stroke:var(--surface-1);stroke-width:1}
.tbl{overflow-x:auto;margin:10px 0}table{border-collapse:collapse;width:100%;font-size:13px}
th,td{padding:6px 8px;border-bottom:1px solid var(--grid);text-align:right;white-space:nowrap}
th:first-child,td:first-child{text-align:left}th{color:var(--text-secondary);font-weight:500}
tr.hi td{background:var(--hi-row);font-weight:600}code{font-size:13px}summary{cursor:pointer;margin:8px 0}
#tip{position:fixed;pointer-events:none;background:var(--surface-1);color:var(--text-primary);border:1px solid var(--grid);
border-radius:8px;padding:6px 10px;font-size:12px;box-shadow:0 4px 14px rgba(0,0,0,.15);display:none;max-width:320px}
</style></head>
<body class="viz-root"><main>{{BODY}}</main><div id="tip"></div>
<script>
const tip = document.getElementById("tip");
document.addEventListener("mousemove", e => {
  const t = e.target.closest("[data-tip]");
  if (!t) { tip.style.display = "none"; return; }
  tip.textContent = t.dataset.tip; tip.style.display = "block";
  tip.style.left = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8) + "px";
  tip.style.top = (e.clientY + 14) + "px";
});
</script></body></html>
"""


if __name__ == "__main__":
    OUTPUT.write_text(build(), encoding="utf-8")
    print("Đã ghi", OUTPUT)
