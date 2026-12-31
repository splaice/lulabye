#!/usr/bin/env bash
# Single source of truth for LulaBye and Arch package versions.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)
version=$(<"$root/VERSION")
pkgrel=$(<"$root/PKGREL")
if [[ ! $version =~ ^[0-9]+\.[0-9]+\.[0-9]+([.+-][0-9A-Za-z.-]+)?$ ]]; then
  echo "Invalid VERSION: $version" >&2
  exit 1
fi
if [[ ! $pkgrel =~ ^[1-9][0-9]*(\.[0-9]+)?$ ]]; then
  echo "Invalid PKGREL: $pkgrel" >&2
  exit 1
fi
case "${1:---version}" in
  --version|version) printf '%s\n' "$version" ;;
  --pkgver) printf '%s\n' "$version" ;;
  --pkgrel) printf '%s\n' "$pkgrel" ;;
  --pkgversion|--package-version) printf '%s-%s\n' "$version" "$pkgrel" ;;
  --tag|--release-tag) printf 'v%s\n' "$version" ;;
  --archive|--archive-name) printf 'lulabye-%s-%s-x86_64\n' "$version" "$pkgrel" ;;
  --check)
    printf 'VERSION=%s PKGREL=%s PKGVERSION=%s-%s TAG=v%s\n' "$version" "$pkgrel" "$version" "$pkgrel" "$version"
    ;;
  *)
    echo "usage: $0 [--version|--pkgver|--pkgrel|--pkgversion|--tag|--archive|--check]" >&2
    exit 2
    ;;
esac
