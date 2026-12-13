#!/bin/sh
# Starts Triton with explicit model control: only models named in TRITON_LOAD_MODELS are loaded.
# HTTP (8000) and metrics (8002) are reachable only on the internal Docker network.
set -eu
: "${TRITON_LOAD_MODELS:?TRITON_LOAD_MODELS must list the models to load (comma separated)}"
args=""
for m in $(echo "$TRITON_LOAD_MODELS" | tr ',' ' '); do
  args="$args --load-model=$m"
done
# shellcheck disable=SC2086
exec tritonserver \
  --model-repository=/models \
  --model-control-mode=explicit $args \
  --allow-http=true --allow-grpc=false --allow-metrics=true \
  --http-port=8000 --metrics-port=8002 \
  --strict-readiness=true --log-format=default --log-verbose=0
