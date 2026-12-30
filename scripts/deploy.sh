#!/usr/bin/env bash
set -euo pipefail

HOST="seras"
DRY_RUN=0

while [ "$#" -gt 0 ]; do
  case "$1" in
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    --host)
      if [ "$#" -lt 2 ] || [ -z "$2" ]; then
        echo "--host requires a non-empty SSH host name" >&2
        exit 2
      fi
      HOST="$2"
      shift 2
      ;;
    -h|--help)
      echo "Usage: $0 [--dry-run] [--host <ssh-host>]"
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 2
      ;;
  esac
done

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

python3 scripts/build_docs.py --check
python3 scripts/cassette_ctl.py build
python3 scripts/cassette_ctl.py validate

if [ -n "$(find site -type l)" ]; then
  echo "Refusing to deploy: symlinks found under site/" >&2
  exit 1
fi

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

MANIFEST="$TMP_DIR/website.sha256"
TARBALL="$TMP_DIR/site.tar.gz"

(
  cd "$ROOT"
  find site -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > "$MANIFEST"
)
tar -C "$ROOT" --owner=0 --group=0 -czf "$TARBALL" site

echo "Manifest ($HOST):"
cat "$MANIFEST"

if [ "$DRY_RUN" -eq 1 ]; then
  echo "Dry run complete; no remote changes made."
  exit 0
fi

REMOTE_STAGE="$(ssh -o BatchMode=yes "$HOST" 'mktemp -d /opt/fifi/stage-XXXXXXXX')"
cleanup_remote_stage() {
  ssh -o BatchMode=yes "$HOST" bash -s -- "$REMOTE_STAGE" <<'CLEAN' >/dev/null 2>&1 || true
rm -rf -- "$1"
CLEAN
}
trap 'rm -rf "$TMP_DIR"; cleanup_remote_stage' EXIT

scp -q "$TARBALL" "$HOST:$REMOTE_STAGE/site.tar.gz"
scp -q "$MANIFEST" "$HOST:$REMOTE_STAGE/website.sha256"

ssh -o BatchMode=yes "$HOST" bash -s -- "$REMOTE_STAGE" <<'SH'
set -euo pipefail
STAGE="$1"
cd "$STAGE"
tar -xzf site.tar.gz
if [ -n "$(find site -type l)" ]; then
  echo "Refusing extracted archive containing symlinks" >&2
  exit 1
fi
find site -type d -exec chmod 0755 {} +
find site -type f -exec chmod 0644 {} +
sha256sum -c website.sha256

BACKUP="$(mktemp -d /opt/fifi/backup-XXXXXXXX)"
if [ -f /opt/fifi/website.sha256 ]; then
  cp -p /opt/fifi/website.sha256 "$BACKUP/website.sha256"
fi

rollback() {
  echo "Rolling back /opt/fifi/site from $BACKUP" >&2
  if [ -d "$BACKUP/site" ]; then
    rm -rf /opt/fifi/site.failed
    if [ -d /opt/fifi/site ]; then
      mv /opt/fifi/site /opt/fifi/site.failed
    fi
    mv "$BACKUP/site" /opt/fifi/site
    rm -rf /opt/fifi/site.failed
    if [ -f "$BACKUP/website.sha256" ]; then
      cp -p "$BACKUP/website.sha256" /opt/fifi/website.sha256
    fi
    docker restart fifi-fifi-static-1 >/dev/null
  fi
}
trap rollback ERR

if [ -d /opt/fifi/site ]; then
  mv /opt/fifi/site "$BACKUP/site"
fi
mv "$STAGE/site" /opt/fifi/site
cp -p "$STAGE/website.sha256" /opt/fifi/website.sha256
chmod 0644 /opt/fifi/website.sha256

# Restart the static container so its bind mount points at the new /opt/fifi/site inode.
docker restart fifi-fifi-static-1 >/dev/null

ready=0
for _ in $(seq 1 20); do
  if docker exec seras-caddy-1 wget -qO- http://fifi-static:8080/ >/dev/null 2>&1; then
    ready=1
    break
  fi
  sleep 0.25
done
test "$ready" -eq 1

check_hash() {
  local url_path="$1"
  local file_path="$2"
  local got expected
  got="$(docker exec seras-caddy-1 wget -qO- "http://fifi-static:8080${url_path}" | sha256sum | awk '{print $1}')"
  expected="$(sha256sum "$file_path" | awk '{print $1}')"
  test "$got" = "$expected"
}

while read -r _hash rel_path; do
  sub="${rel_path#site/}"
  case "$sub" in
    index.html) url_path="/" ;;
    */index.html) url_path="/${sub%/index.html}/" ;;
    *) url_path="/$sub" ;;
  esac
  check_hash "$url_path" "/opt/fifi/site/$sub"
done < /opt/fifi/website.sha256

trap - ERR
echo "Deployed OK (backup: $BACKUP)"

ls -1dt /opt/fifi/backup-* 2>/dev/null | tail -n +6 | xargs -r rm -rf
SH

echo "Verifying public HTTPS endpoints..."
for url in \
  https://fifillm.com/ \
  https://fifillm.com/docs/ \
  https://fifillm.com/docs/getting-started/ \
  https://fifillm.com/docs/api/ \
  https://fifillm.com/docs/docs.css \
  https://fifillm.com/docs/docs.js \
  https://fifillm.com/docs/openapi.yaml \
  https://fifillm.com/docs/openapi.json \
  https://fifillm.com/docs/search-index.json \
  https://fifillm.com/docs/reference/http-api/ \
  https://fifillm.com/docs/reference/configuration/ \
  https://fifillm.com/docs/explanation/architecture/ \
  https://fifillm.com/analytics.js \
  https://fifillm.com/theme.js \
  https://fifillm.com/tools/ \
  https://fifillm.com/tools/vram-calculator/ \
  https://fifillm.com/tools/vram-calculator.js \
  https://fifillm.com/tools/gguf-inspector/ \
  https://fifillm.com/tools/gguf-inspector.js \
  https://fifillm.com/tools/tokens-per-second/ \
  https://fifillm.com/tools/tokens-per-second.js \
  https://fifillm.com/guides/ \
  https://fifillm.com/guides/cuda-oom-and-vram/ \
  https://fifillm.com/guides/kv-cache-and-prefix-reuse/ \
  https://fifillm.com/guides/gguf-and-quantization/ \
  https://fifillm.com/guides/local-openai-coding-clients/ \
  https://fifillm.com/guides/run-llms-on-mac-apple-silicon/ \
  https://fifillm.com/guides/run-llms-on-linux-nvidia-gpu/ \
  https://fifillm.com/guides/private-local-ai-and-si/ \
  https://fifillm.com/guides/supported-models-and-backends/ \
  https://fifillm.com/cassettes/ \
  https://fifillm.com/cassettes/catalog.json \
  https://fifillm.com/about/ \
  https://fifillm.com/contact/ \
  https://fifillm.com/privacy/ \
  https://fifillm.com/robots.txt \
  https://fifillm.com/sitemap.xml \
  https://fifillm.com/llms.txt \
  https://fifillm.com/.well-known/security.txt \
  https://fifillm.com/og-card.png \
  https://seras.tv/; do
  code="$(curl -sS -o /dev/null -w '%{http_code}' --max-time 10 "$url")"
  echo "$code $url"
  test "$code" -eq 200
done

notfound_headers="$TMP_DIR/notfound.headers"
notfound_body="$TMP_DIR/notfound.body"
nf_code="$(curl -sS -D "$notfound_headers" -o "$notfound_body" -w '%{http_code}' --max-time 10 https://fifillm.com/does-not-exist-check)"
echo "$nf_code https://fifillm.com/does-not-exist-check"
test "$nf_code" -eq 404
grep -qi '^x-robots-tag:.*noindex' "$notfound_headers"
grep -q 'Page not found' "$notfound_body"
