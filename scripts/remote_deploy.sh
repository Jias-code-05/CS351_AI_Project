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
  local selected_manifest="${2:-$manifest}"
  docker run -d --name omni-api --restart unless-stopped \
    --publish "127.0.0.1:${port}:8000" \
    --mount type=bind,src=/srv/omni/models,dst=/models,readonly \
    --mount type=bind,src=/srv/omni/experiments,dst=/experiments,readonly \
    -e "OMNI_MODEL_MANIFEST=$selected_manifest" \
    -e "OMNI_DECODER_DIR=/models/decoders" \
    -e "OMNI_EXPERIMENT_DIR=/experiments" "$1"
}

smoke_dir=""
cleanup() {
  if [[ "$smoke_dir" == /tmp/* ]]; then rm -rf -- "$smoke_dir"; fi
}
trap cleanup EXIT

smoke_service() {
  curl --fail --silent --show-error "http://127.0.0.1:${port}/health" >/dev/null || return 1
  curl --fail --silent --show-error "http://127.0.0.1:${port}/ui" >/dev/null || return 1
  curl --fail --silent --show-error "http://127.0.0.1:${port}/api/v1/experiments" \
    | grep -q '"quality_gate"' || return 1
  smoke_dir="$(mktemp -d)" || return 1
  printf 'OmniCompress deployed archive smoke\n%.0s' {1..100} > "$smoke_dir/source.txt"
  curl --fail --silent --show-error -F "file=@$smoke_dir/source.txt" \
    "http://127.0.0.1:${port}/api/v1/recommend" | grep -q '"recommended_codec"' || return 1
  curl --fail --silent --show-error -F "file=@$smoke_dir/source.txt" -F 'codec=auto' \
    "http://127.0.0.1:${port}/api/v1/compress" -o "$smoke_dir/archive.omni" || return 1
  curl --fail --silent --show-error -F "file=@$smoke_dir/archive.omni" \
    "http://127.0.0.1:${port}/api/v1/verify" | grep -q '"valid":true' || return 1
  curl --fail --silent --show-error -F "file=@$smoke_dir/archive.omni" \
    "http://127.0.0.1:${port}/api/v1/decompress" -o "$smoke_dir/restored.txt" || return 1
  cmp "$smoke_dir/source.txt" "$smoke_dir/restored.txt"
}

docker image inspect "$image" >/dev/null 2>&1 || { echo 'transferred image absent on host' >&2; exit 2; }
old_image="$(docker inspect --format '{{.Config.Image}}' omni-api 2>/dev/null || true)"
old_manifest="$(docker inspect --format '{{range .Config.Env}}{{println .}}{{end}}' omni-api 2>/dev/null \
  | sed -n 's/^OMNI_MODEL_MANIFEST=//p' | head -n 1 || true)"
docker rm -f omni-api >/dev/null 2>&1 || true
start_container "$image" >/dev/null
for attempt in {1..20}; do
  if curl --fail --silent --show-error "http://127.0.0.1:${port}/ready" >/dev/null 2>&1; then
    if smoke_service; then
      echo "Deployed and smoke-tested $image"
      exit 0
    fi
    break
  fi
  sleep 2
done
echo 'new deployment failed readiness; restoring previous image' >&2
docker rm -f omni-api >/dev/null 2>&1 || true
if [[ -n "$old_image" && "$old_manifest" =~ ^/models/tabular-[0-9a-f]{64}\.json$ \
      && -f "/srv/omni/models/${old_manifest##*/}" ]]; then
  start_container "$old_image" "$old_manifest" >/dev/null
fi
exit 1
