"""Chạy price_model_experiment.py trên Kaggle CPU (riêng tư, không internet), không tốn máy local.

    python launch.py push   # tạo/cập nhật dataset riêng tư từ output/kaggle_price/dataset, đẩy kernel
    python launch.py wait   # chờ kernel xong, tải results.json về output/kaggle_price/results

Cần KAGGLE_API_TOKEN trong .env gốc. Chạy export_table.py trước để có price_table.csv.
"""
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

from dotenv import dotenv_values

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
DATASET_DIR = ROOT / "output/kaggle_price/dataset"
RESULTS_DIR = ROOT / "output/kaggle_price/results"
POLL_SECONDS = 30

os.environ.setdefault("KAGGLE_API_TOKEN", dotenv_values(ROOT / ".env").get("KAGGLE_API_TOKEN", ""))
from kaggle.api.kaggle_api_extended import KaggleApi


class KaggleExperiment:
    """Một dataset riêng tư (bảng huấn luyện) + một kernel script đọc nó."""

    def __init__(self):
        self.api = KaggleApi()
        self.api.authenticate()
        user = self.api.get_config_value("username")
        self.dataset = f"{user}/housing-price-table"
        self.kernel = f"{user}/housing-price-model-experiment"

    def push(self) -> None:
        (DATASET_DIR / "dataset-metadata.json").write_text(json.dumps(
            {"title": "housing price table", "id": self.dataset, "licenses": [{"name": "other"}]}))
        if any(d.ref == self.dataset for d in self.api.dataset_list(mine=True)):
            self.api.dataset_create_version(str(DATASET_DIR), "update", quiet=True)
        else:
            self.api.dataset_create_new(str(DATASET_DIR), public=False, quiet=True)
        with tempfile.TemporaryDirectory() as folder:
            shutil.copy(HERE / "price_model_experiment.py", folder)
            (Path(folder) / "kernel-metadata.json").write_text(json.dumps({
                "id": self.kernel, "title": "housing price model experiment",
                "code_file": "price_model_experiment.py", "language": "python",
                "kernel_type": "script", "is_private": True, "enable_gpu": False,
                "enable_internet": False, "dataset_sources": [self.dataset]}))
            result = self.api.kernels_push(folder)
        print("Đã đẩy kernel", self.kernel, "phiên bản", result.version_number, result.error or "")

    def wait(self) -> None:
        while (status := self.api.kernels_status(self.kernel).status.name) in ("QUEUED", "RUNNING"):
            print(time.strftime("%H:%M:%S"), status, flush=True)
            time.sleep(POLL_SECONDS)
        print("Kết thúc:", status)
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        self.api.kernels_output(self.kernel, path=str(RESULTS_DIR))
        print("Đã tải về", RESULTS_DIR)


if __name__ == "__main__":
    getattr(KaggleExperiment(), sys.argv[1])()
