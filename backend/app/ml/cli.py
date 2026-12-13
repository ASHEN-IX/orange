"""Operator CLI for model delivery: validate, parity-test and batch-run.

    python -m app.ml.cli validate <manifest-path-relative-to-model-repository>
    python -m app.ml.cli parity   <task_id>          (uses the task's configured manifest)
    python -m app.ml.cli batch    <task_id> [--batch-size N]

Exit code 0 only when the step passed. Nothing here activates a model: activation is the
per-task *_PROVIDER / *_MANIFEST settings.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

from app.ml.errors import ModelError
from app.ml.manifest import load_manifest, verify_artifact
from app.ml.registry import ModelRegistry
from app.settings import get_settings

DTYPES = {
    "FP32": np.float32,
    "FP64": np.float64,
    "FP16": np.float16,
    "INT64": np.int64,
    "INT32": np.int32,
    "INT16": np.int16,
    "INT8": np.int8,
    "UINT8": np.uint8,
    "BOOL": np.bool_,
}


def _manifest_path(settings, arg: str) -> Path:
    p = Path(arg)
    return p if p.is_absolute() else Path(settings.model_repository_path) / p


def cmd_validate(args: argparse.Namespace) -> int:
    settings = get_settings()
    manifest = load_manifest(_manifest_path(settings, args.manifest))
    verify_artifact(manifest, settings.model_repository_path)
    print(
        json.dumps(
            {
                "ok": True,
                "task_id": manifest.task_id,
                "model": manifest.model.model_dump(),
                "artifact_sha256": manifest.artifact.sha256,
                "test_cases": len(manifest.test_cases),
                "is_test_model": manifest.is_test_model,
            }
        )
    )
    return 0


def cmd_parity(args: argparse.Namespace) -> int:
    settings = get_settings()
    rt = ModelRegistry(settings).get(args.task_id)
    if rt.manifest is None:
        print(f"FAIL: {args.task_id} has no Triton manifest configured.", file=sys.stderr)
        return 1
    status = rt.status()
    if not status.ready:
        print(f"FAIL: not ready ({status.state}): {status.reason}", file=sys.stderr)
        return 1
    if not rt.manifest.test_cases:
        print("FAIL: manifest has no test_cases; parity cannot be established.", file=sys.stderr)
        return 1
    specs = {t.name: t for t in rt.manifest.inputs}
    failures = 0
    for case in rt.manifest.test_cases:
        inputs = {n: np.asarray(v, dtype=DTYPES[specs[n].datatype]) for n, v in case.inputs.items()}
        result = rt.provider.infer(inputs)
        for name, expected in case.expected_outputs.items():
            got = result.outputs[name]
            ok = np.allclose(got, np.asarray(expected), rtol=case.rtol, atol=case.atol)
            failures += not ok
            print(f"{'ok  ' if ok else 'FAIL'} {case.name}:{name}")
    print("PARITY PASSED" if not failures else f"PARITY FAILED ({failures})")
    return 1 if failures else 0


def cmd_batch(args: argparse.Namespace) -> int:
    from app.ml.batch import BatchRunner

    settings = get_settings()
    runner = BatchRunner(ModelRegistry(settings), settings)
    print(json.dumps(runner.run(args.task_id, args.batch_size), default=str))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.ml.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate")
    v.add_argument("manifest")
    v.set_defaults(fn=cmd_validate)
    p = sub.add_parser("parity")
    p.add_argument("task_id")
    p.set_defaults(fn=cmd_parity)
    b = sub.add_parser("batch")
    b.add_argument("task_id")
    b.add_argument("--batch-size", type=int, default=5000)
    b.set_defaults(fn=cmd_batch)
    args = parser.parse_args(argv)
    try:
        return args.fn(args)
    except ModelError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
