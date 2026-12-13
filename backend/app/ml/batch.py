"""Batch path: bounded reads from Parquet via DuckDB -> inference -> versioned, atomically
published prediction artifacts with national and geographic aggregates.

Layout: <prediction_store>/<task>/runs/<run_id>/{predictions.parquet,aggregates.json,run.json}
        <prediction_store>/<task>/LATEST   (run id; replaced atomically)
"""

from __future__ import annotations

import json
import os
import shutil
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import numpy as np

from app.ml.errors import InvalidInputError, ManifestError, ModelUnavailableError
from app.ml.online import FeatureStore
from app.ml.registry import ModelRegistry
from app.ml.tasks import interpret_churn, interpret_typology, to_feature_vector
from app.settings import Settings

DEFAULT_BATCH_SIZE = 5_000
MAX_BATCH_SIZE = 50_000


def _read_schema(path: Path) -> list[str]:
    con = duckdb.connect(":memory:")
    try:
        return [
            r[0]
            for r in con.execute("DESCRIBE SELECT * FROM read_parquet(?)", [str(path)]).fetchall()
        ]
    finally:
        con.close()


def validate_feature_dataset(
    store: FeatureStore, task_id: str, feature_names: tuple[str, ...], data_version: str | None
) -> dict[str, Any]:
    path = store.path(task_id)
    if not path.exists():
        raise ModelUnavailableError(f"Feature dataset not found: {path}")
    columns = _read_schema(path)
    missing = [c for c in ("entity_id", *feature_names) if c not in columns]
    if missing:
        raise InvalidInputError(f"Feature dataset is missing required columns: {missing}")
    meta = store.meta(task_id)
    if meta is None:
        raise InvalidInputError("features.meta.json is missing (data_version is required).")
    if data_version is not None and meta.get("data_version") != data_version:
        raise InvalidInputError(
            f"Feature data_version '{meta.get('data_version')}' != manifest data_version "
            f"'{data_version}'. Re-run the feature export for this model."
        )
    return {"columns": columns, "meta": meta}


def _atomic_write(path: Path, text: str) -> None:
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


class BatchRunner:
    def __init__(self, registry: ModelRegistry, settings: Settings) -> None:
        self.registry = registry
        self.settings = settings
        self.store = FeatureStore(settings.feature_store_path)
        self.out_root = Path(settings.prediction_store_path)

    def run(self, task_id: str, batch_size: int = DEFAULT_BATCH_SIZE) -> dict[str, Any]:
        if task_id not in ("churn_prediction", "contact_typology", "integration_test"):
            raise InvalidInputError(f"Batch inference is not defined for task {task_id}.")
        if not 1 <= batch_size <= MAX_BATCH_SIZE:
            raise InvalidInputError(f"batch_size must be within 1..{MAX_BATCH_SIZE}.")
        rt = self.registry.get(task_id)
        status = rt.status()
        if not status.ready:
            raise ModelUnavailableError(
                f"{task_id} is not ready ({status.state}): {status.reason}. "
                "Batch will not fall back to another provider."
            )
        data_version = rt.manifest.data_version if rt.manifest else None
        info = validate_feature_dataset(self.store, task_id, rt.feature_names, data_version)
        columns = info["columns"]
        task_dir = self.out_root / task_id
        run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]
        staging = task_dir / "staging" / run_id
        staging.mkdir(parents=True, exist_ok=True)
        try:
            summary = self._execute(rt, task_id, columns, staging, batch_size, info["meta"])
            (staging / "run.json").write_text(
                json.dumps({"run_id": run_id, **summary["run"]}, indent=2), encoding="utf-8"
            )
            (staging / "aggregates.json").write_text(
                json.dumps(summary["aggregates"], indent=2), encoding="utf-8"
            )
            (task_dir / "runs").mkdir(parents=True, exist_ok=True)
            final = task_dir / "runs" / run_id
            os.rename(staging, final)  # atomic on the same filesystem
            _atomic_write(task_dir / "LATEST", run_id)
        except Exception:
            shutil.rmtree(staging, ignore_errors=True)
            raise
        return {"run_id": run_id, **summary["run"]}

    def _execute(self, rt, task_id, columns, staging, batch_size, meta) -> dict[str, Any]:
        has_gov = "governorate" in columns
        has_prod = "product" in columns
        feature_cols = ", ".join(f'"{c}"' for c in rt.feature_names)
        extra = (", governorate" if has_gov else "") + (", product" if has_prod else "")
        db = duckdb.connect(str(staging / "work.duckdb"))
        db.execute(
            "CREATE TABLE preds (entity_id VARCHAR, governorate VARCHAR, product VARCHAR, "
            "score DOUBLE, predicted_class VARCHAR, confidence DOUBLE)"
        )
        src = duckdb.connect(":memory:")
        cur = src.execute(
            f"SELECT entity_id, {feature_cols}{extra} FROM read_parquet(?) ORDER BY entity_id",
            [str(self.store.path(task_id))],
        )
        names = [d[0] for d in cur.description]
        total = batches = 0
        score_type = None
        model_id = model_version = None
        while True:
            rows = cur.fetchmany(batch_size)
            if not rows:
                break
            batches += 1
            records = [dict(zip(names, r, strict=True)) for r in rows]
            matrix = np.vstack(
                [
                    to_feature_vector(
                        rt.feature_names, {k: rec[k] for k in rt.feature_names}, rt.feature_datatype
                    )
                    for rec in records
                ]
            )
            result = rt.provider.infer({rt.feature_tensor: matrix})
            model_id, model_version = result.model_id, result.model_version
            out = []
            for i, rec in enumerate(records):
                score = cls = conf = None
                if task_id == "contact_typology":
                    t = interpret_typology(result, rt.manifest, i, 1)
                    cls, conf = t["predicted_label"], t["confidence"]
                elif task_id == "churn_prediction":
                    t = interpret_churn(result, rt.manifest, i)
                    score, score_type = t["score"], t["score_type"]
                else:
                    score = float(result.outputs["score"][i, 0])
                    score_type = "test_output"
                out.append(
                    (rec["entity_id"], rec.get("governorate"), rec.get("product"), score, cls, conf)
                )
            db.executemany("INSERT INTO preds VALUES (?,?,?,?,?,?)", out)
            total += len(records)
        src.close()
        if total == 0:
            db.close()
            raise InvalidInputError("Feature dataset contains no rows.")
        db.execute(
            f"COPY (SELECT * FROM preds ORDER BY score DESC NULLS LAST, entity_id) "
            f"TO '{staging / 'predictions.parquet'}' (FORMAT PARQUET)"
        )
        aggregates = self._aggregates(db, task_id)
        db.close()
        (staging / "work.duckdb").unlink(missing_ok=True)
        run = {
            "task_id": task_id,
            "source": rt.source,
            "model_id": model_id,
            "model_version": model_version,
            "data_version": meta.get("data_version"),
            "score_type": score_type,
            "row_count": total,
            "batch_size": batch_size,
            "batch_count": batches,
            "created_at": datetime.now(UTC).isoformat(),
            "is_test_model": task_id == "integration_test",
            "schema_version": "1.0",
        }
        return {"run": run, "aggregates": aggregates}

    @staticmethod
    def _aggregates(db: duckdb.DuckDBPyConnection, task_id: str) -> dict[str, Any]:
        def rows(sql: str) -> list[dict[str, Any]]:
            cur = db.execute(sql)
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]

        if task_id == "contact_typology":
            sel = "count(*) AS n, avg(confidence) AS mean_confidence"
            return {
                "national": rows(
                    f"SELECT predicted_class, {sel} FROM preds GROUP BY 1 ORDER BY 2 DESC"
                ),
                "by_governorate": rows(
                    f"SELECT governorate, predicted_class, {sel} FROM preds "
                    "WHERE governorate IS NOT NULL GROUP BY 1, 2 ORDER BY 1, 3 DESC"
                ),
            }
        agg = (
            "count(*) AS n, avg(score) AS mean_score, min(score) AS min_score, "
            "max(score) AS max_score, quantile_cont(score, 0.9) AS p90_score"
        )
        return {
            "national": rows(f"SELECT {agg} FROM preds")[0],
            "by_governorate": rows(
                f"SELECT governorate, {agg} FROM preds WHERE governorate IS NOT NULL "
                "GROUP BY 1 ORDER BY 1"
            ),
            "by_product": rows(
                f"SELECT product, {agg} FROM preds WHERE product IS NOT NULL GROUP BY 1 ORDER BY 1"
            ),
        }

    # ---- read side -------------------------------------------------------------------------
    def latest_run_id(self, task_id: str) -> str | None:
        pointer = self.out_root / task_id / "LATEST"
        return pointer.read_text(encoding="utf-8").strip() if pointer.exists() else None

    def latest(self, task_id: str) -> dict[str, Any] | None:
        run_id = self.latest_run_id(task_id)
        if not run_id:
            return None
        run_dir = self.out_root / task_id / "runs" / run_id
        if not (run_dir / "run.json").exists():
            raise ManifestError(f"LATEST points to a missing run: {run_id}")
        return {
            "run": json.loads((run_dir / "run.json").read_text(encoding="utf-8")),
            "aggregates": json.loads((run_dir / "aggregates.json").read_text(encoding="utf-8")),
            "path": run_dir,
        }

    def rankings(
        self,
        task_id: str,
        limit: int = 50,
        offset: int = 0,
        governorate: str | None = None,
        product: str | None = None,
    ) -> dict[str, Any] | None:
        latest = self.latest(task_id)
        if latest is None:
            return None
        conds, params = [], [str(latest["path"] / "predictions.parquet")]
        if governorate:
            conds.append("governorate = ?")
            params.append(governorate)
        if product:
            conds.append("product = ?")
            params.append(product)
        where = ("WHERE " + " AND ".join(conds)) if conds else ""
        con = duckdb.connect(":memory:")
        try:
            total = con.execute(f"SELECT count(*) FROM read_parquet(?) {where}", params).fetchone()[
                0
            ]
            cur = con.execute(
                f"SELECT * FROM read_parquet(?) {where} ORDER BY score DESC NULLS LAST, entity_id "
                "LIMIT ? OFFSET ?",
                [*params, limit, offset],
            )
            cols = [d[0] for d in cur.description]
            items = [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]
        finally:
            con.close()
        return {
            "run": latest["run"],
            "aggregates": latest["aggregates"],
            "total": total,
            "items": items,
        }
