# Rebuilds the dataset from the committed raw snapshot (so the asserts in
# build_dataset.py run) and reruns the univariate regressions: the committed
# reports must come out again, so every number quoted from them is reproducible.
import subprocess
import sys
from io import BytesIO
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REPORTS = [ROOT / "report" / f"univariate_qr_{name}.csv" for name in ("h1_qoq", "h1_yoy", "h20_avg_annual")]


def run(script):
    subprocess.run([sys.executable, f"src/{script}"], cwd=ROOT, check=True, capture_output=True)


def test_reports_rebuild_from_raw_snapshot():
    saved = {path: path.read_bytes() for path in REPORTS}
    try:
        run("build_dataset.py")
        run("univariate_qr.py")
        for path, old in saved.items():
            # rtol: BLAS differences between machines can move the last digits
            pd.testing.assert_frame_equal(pd.read_csv(path), pd.read_csv(BytesIO(old)), rtol=1e-6)
    finally:
        for path, old in saved.items():  # leave the working tree as it was
            path.write_bytes(old)
