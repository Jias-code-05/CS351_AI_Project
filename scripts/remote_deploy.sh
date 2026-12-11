#!/usr/bin/env bash
set -euo pipefail

image="${1:?image required}"
port="${2:?port required}"
manifest="${3:?model manifest required}"
[[ "$image" =~ ^ghcr\.io/[a-z0-9._/-]+:[0-9a-f]{40}$ ]] || { echo 'invalid image reference' >&2; exit 2; }
[[ "$port" =~ ^[0-9]{2,5}$ ]] || { echo 'invalid port' >&2; exit 2; }
[[ "$manifest" =~ ^/models/tabular-[0-9a-f]{64}\.json$ ]] || { echo 'invalid model manifest' >&2; exit 2; }
[[ -f "/srv/omni/models/${manifest##*/}" ]] || { echo 'approved model manifest absent on host' >&2; exit 2; }

start_container() {
  docker run -d --name omni-api --restart unless-stopped \
    --publish "127.0.0.1:${port}:8000" \
    --mount type=bind,src=/srv/omni/models,dst=/models,readonly \
    -e "OMNI_MODEL_MANIFEST=$manifest" \
    -e "OMNI_DECODER_DIR=/models/decoders" "$1"
}

docker pull "$image"
old_image="$(docker inspect --format '{{.Config.Image}}' omni-api 2>/dev/null || true)"
docker rm -f omni-api >/dev/null 2>&1 || true
start_container "$image" >/dev/null
for attempt in {1..20}; do
  if curl --fail --silent --show-error "http://127.0.0.1:${port}/ready" >/dev/null 2>&1; then
    curl --fail --silent --show-error "http://127.0.0.1:${port}/health" >/dev/null
    echo "Deployed and smoke-tested $image"
    exit 0
  fi
  sleep 2
done
echo 'new deployment failed readiness; restoring previous image' >&2
docker rm -f omni-api >/dev/null 2>&1 || true
if [[ -n "$old_image" ]]; then
  start_container "$old_image" >/dev/null
fi
exit 1
