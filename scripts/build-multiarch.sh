#!/usr/bin/env bash
set -euo pipefail
# Build multi-arch images for amd64 + arm64 (Raspberry Pi). Requires `docker buildx` and
# a registry to push to -- this script documents the command, it does not push anywhere
# by default (no registry credentials exist in this environment).
docker buildx build --platform linux/amd64,linux/arm64 -t garagedeployer:latest . "$@"
docker buildx build --platform linux/amd64,linux/arm64 -t garagedeployer-frontend:latest ./frontend "$@"
echo "Add --push and a registry tag (e.g. -t youruser/garagedeployer:latest) to publish."
