# EC2 inference operations

Commands below have been exercised on the target instance unless explicitly
marked as pending qualification. Do not reboot the shared host or alter AWS
networking, IAM, teammate services, swap, images or volumes.

Connect:

```bash
ssh orange-hack-ubuntu
```

Inspect current build and backend:

```bash
tail -n 20 /home/ubuntu/triton-cpu-build/build.log
sudo docker ps
sudo docker stats --no-stream
free -m
df -h /
curl -fsS http://127.0.0.1:8000/api/v1/health
```

Validate the independent Compose configuration:

```bash
cd /home/ubuntu/orange
sudo docker compose -f docker-compose.triton-cpu.yml config --quiet
```

After a successful image build, the following commands require first-run
qualification; they are not recorded as passed:

```bash
sudo docker compose -f docker-compose.triton-cpu.yml up -d
curl -fsS http://127.0.0.1:8100/v2/health/live
curl -fsS http://127.0.0.1:8100/v2/health/ready
curl -fsS http://127.0.0.1:8102/metrics
python3 scripts/verify_fil.py --manifest model_repository/manifests/cxp_fil_synthetic_test.manifest.json
sudo docker logs --tail 100 cxp-triton
sudo docker compose -f docker-compose.triton-cpu.yml stop triton
sudo docker compose -f docker-compose.triton-cpu.yml start triton
```

Preserve the previous model version and environment configuration before an
update. Roll back by restoring the previous explicit load list and manifest,
then restart only the inference service. Leave FastAPI's Triton flag disabled
if validation fails. Restart policy is `unless-stopped`; test recovery before
calling the deployment qualified. Never use `--remove-orphans` or prune.

The backend environment file is mode 0600 and contains a fresh production
access token; do not print or commit it. Backend SQLite state is persisted at
`/home/ubuntu/cxp-backend-state`. Only our own service containers may be
reconfigured as part of this deployment.
