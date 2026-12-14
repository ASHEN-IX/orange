# Triton CPU deployment

Target: EC2 `i-02c6fa7a6a4d52a89`, Ubuntu x86_64, accessed with
`ssh orange-hack-ubuntu`. The previous Amazon Linux compiler was interrupted;
its exported container failed extraction with `unexpected EOF` and is not used.

Current qualification: **pending**. The CPU build is running. No successful
Triton health or FIL inference result has been recorded yet. FastAPI responds
on `127.0.0.1:8000`; production model providers remain unchanged.

The intended architecture is FastAPI -> internal Docker network -> Triton
2.60.0 / release r25.08 -> FIL CPU models. Host inference and metrics bindings
are restricted to `127.0.0.1:8100` and `127.0.0.1:8102`.

## Build

Source and logs live under `/home/ubuntu/triton-cpu-build` on EC2.
The server source is cloned from NVIDIA's r25.08 branch. Generated CMake
configuration enables HTTP, logging, statistics, general and CPU metrics;
it disables GPU, GPU metrics, gRPC, TensorRT, ensemble, and cloud storage.
FIL builds directly with `TRITON_FIL_DOCKER_BUILD=OFF`, GPU off and tests off.
No Docker socket is mounted into the compiler.

The Ubuntu 24.04 buildbase includes CMake 4.0.3, ccache, Ninja and Boost 1.80.
The compiler uses one build job, a 2 GiB memory limit with no container swap,
and a 1.5 CPU limit. Artifacts are bind-mounted to
`/home/ubuntu/triton-cpu-build/artifacts`, so they survive container removal.
The detached orchestration script is `build-and-compile.sh`; output goes to
`build.log`. Do not launch a second compiler while it is running.

After successful compilation, `infrastructure/triton/Dockerfile.cpu-runtime`
is the candidate runtime packaging file. It copies only server binaries,
runtime libraries and FIL, excluding compiler tools. Its dependency closure
must be checked with `ldd` before deployment. Runtime image size, startup
memory, CPU use and inference benchmark results remain pending.

## Deployment configuration

`docker-compose.triton-cpu.yml` defines an independent inference service,
non-root UID/GID 10001, read-only root and model repository, dropped
capabilities, no new privileges, explicit model loading, internal networking
and readiness checks. Its configuration has passed `docker compose config`.
The candidate 768 MiB runtime limit must be qualified with actual measurements.
This file has not yet passed a live deployment test.

The existing production Compose file is separate and is not used to launch
this CPU build. In particular, its default GPU image is not the CPU runtime.
Do not restart the entire application stack to bring up this service.

## Failure diagnosis

Inspect the failing command and the end of `build.log`. A completed buildbase
image is not a completed server. A running server container is not proof that
FIL has loaded a model. Use live, ready, model-ready and real inference checks.
Do not delete old images, volumes, teammate processes, or model artifacts.
