#!/bin/bash
# build.sh NAME LOCKFILE TORCH_VERSION [SOURCE_ONLY] [LIBRARY]   Builds the images NAME-control and NAME-enforcer.
# LOCKFILE: pip lock file with exact versions and hashes. TORCH_VERSION: such as 2.5.0, or none.
# SOURCE_ONLY: names of locked packages that PyPI offers only as source, separated by commas. They are
# checked against the lock file too, and built inside the image without network, by the locked setuptools.
# LIBRARY: the library itself, as URL@FULL_COMMIT. Its source at exactly that commit is installed the same
# way, without its dependencies, which are in the lock file. Git checks the content against the commit.
# Needs Docker, git, uv or pip, and the base image below. Fetches packages from PyPI only.
# It runs no model and no test. The enforcer is copied from the repository, unchanged.
set -euo pipefail
name="$1" lock="$(realpath "$2")" torch="$3"
here="$(cd "$(dirname "$0")" && pwd)"; repository="$(cd "$here/../../.." && pwd)"
base="buildpack-deps@sha256:f72a59dae9cb6862c944362ab93ec2d99cda8d2b8dbbabfb4b0b8a2ae832ebae"
box="$(mktemp -d)"; trap 'rm -rf "$box"' EXIT
mkdir "$box/wheels" "$box/sources" "$box/library"
if [ -n "${5:-}" ]; then
  commit="${5##*@}"
  [[ "$commit" =~ ^[0-9a-f]{40}$ ]] || { echo "LIBRARY needs a full commit" >&2; exit 1; }
  git init -q "$box/clone" && git -C "$box/clone" fetch -q --depth 1 "${5%@*}" "$commit"
  [ "$(git -C "$box/clone" rev-parse FETCH_HEAD)" = "$commit" ] || { echo "another commit arrived" >&2; exit 1; }
  git -C "$box/clone" archive "$commit" | tar -x -C "$box/library"
  echo "$5" > "$box/library-commit.txt"; rm -rf "$box/clone"
else
  echo none > "$box/library-commit.txt"
fi
python3 - "$lock" "$box" "${4:-}" <<'SPLIT'
import re, sys
lock, box, names = sys.argv[1], sys.argv[2], {n for n in sys.argv[3].split(",") if n}
entries = re.findall(r"(?m)^[A-Za-z0-9].*\n(?:[ \t]+.*\n?)*", open(lock).read())
own = [e for e in entries if re.split("[=<>]", e)[0] in names]
if len(own) != len(names):
    sys.exit("a package in SOURCE_ONLY is not in the lock file")
open(box + "/lock.txt", "w").write("".join(e for e in entries if e not in own))
open(box + "/sources.txt", "w").write("".join(own))
SPLIT
cp "$repository/enforce/enforce.py" "$repository/enforce/pklballcheck.py" "$box/"
get() { python3 -m pip download -q --no-deps --only-binary :all: --python-version 3.11 --implementation cp --abi cp311 --abi abi3 --abi none \
  --platform manylinux2014_x86_64 --platform manylinux_2_17_x86_64 --platform manylinux_2_28_x86_64 --platform manylinux_2_34_x86_64 --platform manylinux1_x86_64 --platform linux_x86_64 --platform any -d "$box/wheels" "$@"; }
get pip==25.0.1
[ ! -s "$box/lock.txt" ] || get --require-hashes -r "$box/lock.txt"
[ ! -s "$box/sources.txt" ] || python3 -m pip download -q --no-deps --no-binary :all: --no-build-isolation --require-hashes -r "$box/sources.txt" -d "$box/sources"
for target in control enforcer; do
  docker build --progress plain --network none --platform linux/amd64 --build-arg BASE="$base" --build-arg TORCH_VERSION="$torch" \
    --target "$target" -t "$name-$target" -f "$here/Dockerfile" "$box" > "$box/build.log" 2>&1 || { tail -n 40 "$box/build.log" >&2; exit 1; }
  echo "$name-$target $(docker image inspect "$name-$target" --format '{{.Id}}')"
done
