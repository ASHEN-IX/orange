#!/bin/bash
# EC2-only: package and qualify the completed r25.08 CPU build.
# Does not restart or replace the existing FastAPI service.
set -euo pipefail
repo_dir=$(cd "$(dirname "$0")/../.." && pwd)
artifact_dir=${TRITON_ARTIFACT_DIR:-/home/ubuntu/triton-cpu-build/artifacts}
evidence_dir=${TRITON_EVIDENCE_DIR:-/home/ubuntu/triton-cpu-build/evidence}
mkdir -p "$evidence_dir"
docker_cmd() { sudo -n env DOCKER_BUILDKIT=0 docker "$@"; }
exit_code=$(docker_cmd wait cxp-triton-compiler)
if [ "$exit_code" != 0 ]; then
    echo "Compiler exited $exit_code; runtime deployment skipped."
    exit 1
fi
free -m
df -h "$artifact_dir"
ps -eo comm,%cpu,%mem --sort=-%mem | head -8
for path in bin/tritonserver lib/libtritonserver.so backends/fil/libtriton_fil.so; do
    test -f "$artifact_dir/install/$path"
done
docker_cmd build --memory=1g --memory-swap=1g --cpu-period=100000 --cpu-quota=100000 \
    -f "$repo_dir/infrastructure/triton/Dockerfile.cpu-runtime" \
    -t cxp-triton-cpu:25.08 "$artifact_dir"
docker_cmd run --rm --network none --entrypoint /bin/sh cxp-triton-cpu:25.08 -c \
    'ldd /opt/tritonserver/bin/tritonserver; find /opt/tritonserver -type f -name "*.so*" -exec ldd {} \;' \
    > "$evidence_dir/runtime-libraries.txt" 2>&1
if grep -Ei 'not found|libcuda|libcudart|libcublas|libnvidia' "$evidence_dir/runtime-libraries.txt"; then
    echo 'Runtime dependency qualification failed.'
    exit 1
fi
cd "$repo_dir"
docker_cmd compose -f docker-compose.triton-cpu.yml config --quiet
docker_cmd compose -f docker-compose.triton-cpu.yml up -d --wait --wait-timeout 120 triton
python3 scripts/verify_fil.py --manifest model_repository/manifests/cxp_fil_synthetic_test.manifest.json \
    > "$evidence_dir/fil-verification.json"
curl -fsS --max-time 5 http://127.0.0.1:8102/metrics > "$evidence_dir/metrics.txt"
grep -q '^nv_cpu_' "$evidence_dir/metrics.txt"
docker_cmd inspect -f '{{.Id}} {{.Size}}' cxp-triton-cpu:25.08 > "$evidence_dir/image.txt"
docker_cmd stats --no-stream --format '{{.Name}} {{.MemUsage}} {{.CPUPerc}}' cxp-triton \
    > "$evidence_dir/resources.txt"
docker_cmd logs --tail 100 cxp-triton > "$evidence_dir/triton.log" 2>&1
printf 'Independent Triton FIL qualification passed. FastAPI activation remains separate.\n'
cat "$evidence_dir/fil-verification.json" "$evidence_dir/resources.txt"
