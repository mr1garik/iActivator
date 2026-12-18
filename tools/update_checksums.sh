#!/usr/bin/env bash
# Regenerate SHA256SUMS.txt on the current version's GitHub release so it covers EVERY
# downloadable file — Windows (built on GitHub) and macOS (built on Codemagic, attached
# later). Run it after attaching the macOS zip to the draft release:
#
#     tools/update_checksums.sh
#
# It downloads each .exe/.zip/.dmg asset from the release for the version in
# iactivator/__init__.py, hashes them, and replaces the SHA256SUMS.txt asset in place.
# Works on a draft or a published release. Needs the gh CLI logged in.
set -euo pipefail

OWNER=mr1garik
REPO=iActivator
VER="$(grep -oE '[0-9]+(\.[0-9]+){1,3}' iactivator/__init__.py | head -1)"
TAG="v${VER}"
echo "Release: ${TAG}"

# Find the release (drafts included) and its assets, via REST (GraphQL is blocked here).
read -r RELID ASSETS_JSON < <(gh api --paginate "repos/${OWNER}/${REPO}/releases" | python3 -c '
import sys, json
tag = sys.argv[1]
rels = json.load(sys.stdin)
for r in rels:
    if r["tag_name"] == tag:
        assets = [{"id": a["id"], "name": a["name"], "url": a["url"]} for a in r["assets"]]
        print(r["id"], json.dumps(assets))
        break
else:
    sys.exit("no release for tag " + tag)
' "${TAG}")

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
cd "$work"

# Download every hashable asset (skip the sums file itself).
echo "$ASSETS_JSON" | python3 -c 'import sys,json;[print(a["url"],a["name"]) for a in json.load(sys.stdin) if a["name"].lower().endswith((".exe",".zip",".dmg"))]' \
  | while read -r url name; do
      echo "  downloading ${name}…"
      gh api -H "Accept: application/octet-stream" "$url" > "$name"
    done

find . -maxdepth 1 -type f \( -name '*.exe' -o -name '*.zip' -o -name '*.dmg' \) -printf '%f\n' | sort | xargs sha256sum > SHA256SUMS.txt
echo "--- SHA256SUMS.txt ---"; cat SHA256SUMS.txt

# Replace the existing SHA256SUMS.txt asset (delete old, upload new).
OLD_ID="$(echo "$ASSETS_JSON" | python3 -c 'import sys,json;print(next((a["id"] for a in json.load(sys.stdin) if a["name"]=="SHA256SUMS.txt"), ""))')"
if [ -n "$OLD_ID" ]; then
  echo "  removing old SHA256SUMS.txt asset…"
  gh api -X DELETE "repos/${OWNER}/${REPO}/releases/assets/${OLD_ID}"
fi
echo "  uploading new SHA256SUMS.txt…"
curl -sS -X POST \
  -H "Authorization: token $(gh auth token)" \
  -H "Content-Type: text/plain" \
  --data-binary @SHA256SUMS.txt \
  "https://uploads.github.com/repos/${OWNER}/${REPO}/releases/${RELID}/assets?name=SHA256SUMS.txt" \
  | python3 -c 'import sys,json;d=json.load(sys.stdin);print("  uploaded:",d.get("name"),d.get("size"),"bytes")'
echo "Done."
