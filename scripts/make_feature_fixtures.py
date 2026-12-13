"""Write small deterministic feature datasets (Parquet + meta) for batch/online tests.

All fixtures are SYNTHETIC and labelled so. Usage:
  python scripts/make_feature_fixtures.py --out data/processed/features [--rows 200]
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.data.provider import get_dataset  # noqa: E402
from app.ml.online import churn_features_from_customer  # noqa: E402
from app.ml.tasks import CONTACT_FEATURES, CHURN_FEATURES  # noqa: E402
from app.settings import get_settings  # noqa: E402


def write(
    out: Path, task: str, columns: list[tuple[str, str]], rows: list[tuple], meta: dict
) -> None:
    folder = out / task
    folder.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(":memory:")
    con.execute(f"CREATE TABLE t ({', '.join(f'{n} {t}' for n, t in columns)})")
    con.executemany(f"INSERT INTO t VALUES ({','.join('?' * len(columns))})", rows)
    con.execute(f"COPY t TO '{folder / 'features.parquet'}' (FORMAT PARQUET)")
    (folder / "features.meta.json").write_text(
        json.dumps(meta, indent=2), encoding="utf-8"
    )
    print(f"{task}: {len(rows)} rows -> {folder}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "data/processed/features"))
    ap.add_argument("--rows", type=int, default=200)
    ap.add_argument("--data-version", default="synthetic-fixture-v1")
    args = ap.parse_args()
    out = Path(args.out)
    meta = {
        "data_version": args.data_version,
        "synthetic": True,
        "generator": "make_feature_fixtures",
    }

    settings = get_settings()
    dataset = get_dataset(settings)
    rows = []
    for c in dataset.customers[: args.rows]:
        f = churn_features_from_customer(c)
        if any(f[k] is None for k in CHURN_FEATURES):
            continue
        rows.append(
            (
                c["customer_id"],
                c["governorate"],
                c["product"],
                *[f[k] for k in CHURN_FEATURES],
            )
        )
    cols = [
        ("entity_id", "VARCHAR"),
        ("governorate", "VARCHAR"),
        ("product", "VARCHAR"),
    ]
    cols += [(k, "DOUBLE") for k in CHURN_FEATURES]
    write(out, "churn_prediction", cols, rows, meta)

    rng = random.Random(20240601)
    govs = sorted({c["governorate"] for c in dataset.customers})
    crows = []
    for i in range(args.rows):
        crows.append(
            (
                f"CONTACT-{i:06d}",
                rng.choice(govs),
                rng.choice(["Mobile", "Maxbox"]),
                float(rng.randint(0, 23)),
                float(rng.randint(15, 1800)),
                float(rng.randint(0, 6)),
                float(rng.randint(1, 120)),
                float(rng.randint(0, 3)),
                float(rng.randint(0, 3)),
            )
        )
    ccols = [
        ("entity_id", "VARCHAR"),
        ("governorate", "VARCHAR"),
        ("product", "VARCHAR"),
    ]
    ccols += [(k, "DOUBLE") for k in CONTACT_FEATURES]
    write(out, "contact_typology", ccols, crows, meta)

    trows = [
        (f"T-{i:03d}", None, None, float(i), float(i + 1), float(i + 2), float(i + 3))
        for i in range(8)
    ]
    tcols = [
        ("entity_id", "VARCHAR"),
        ("governorate", "VARCHAR"),
        ("product", "VARCHAR"),
    ]
    tcols += [(f"f{i}", "DOUBLE") for i in range(4)]
    write(
        out, "integration_test", tcols, trows, {**meta, "data_version": "test-fixture"}
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
