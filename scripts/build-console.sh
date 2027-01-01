#!/usr/bin/env bash
# Run from the repository root. Do not start services until a build succeeds.
set -euo pipefail

ubuntu_build() (
  set -e
  export DEBIAN_FRONTEND=noninteractive
  local suite mirror work
  suite="$(. /etc/os-release; echo "$VERSION_CODENAME")"
  case "$suite" in jammy|noble) ;; *) echo "Unsupported Ubuntu suite: $suite" >&2; exit 1 ;; esac
  mirror="${OUTLANDER_UBUNTU_MIRROR:-https://mirror.arvancloud.ir/ubuntu}"
  [[ "$mirror" =~ ^https?://[a-zA-Z0-9./:_-]+$ ]] || exit 1
  command -v debootstrap >/dev/null || apt-get install -y --no-install-recommends debootstrap
  work="$(mktemp -d)"
  trap 'if ! findmnt -rn -o TARGET | grep "^$work/" >/dev/null; then rm -rf -- "$work"; fi' EXIT
  printf 'timeout = 15\ntries = 2\n' > "$work/wgetrc"
  WGETRC="$work/wgetrc" timeout -k 15 900 debootstrap --keyring=/usr/share/keyrings/ubuntu-archive-keyring.gpg --variant=minbase \
    --include=ca-certificates --components=main,universe "$suite" "$work/root" "$mirror"
  for pocket in "$suite" "$suite-updates" "$suite-security"; do
    echo "deb $mirror $pocket main universe"
  done > "$work/root/etc/apt/sources.list"
  mkdir "$work/context"
  tar --one-file-system --exclude='./var/cache/apt/archives/*.deb' --exclude='./etc/machine-id' \
    --exclude='./var/lib/apt/lists/*' -C "$work/root" -cf "$work/context/base.tar" .
  {
    echo 'FROM scratch'
    echo 'ADD base.tar /'
    echo 'RUN export DEBIAN_FRONTEND=noninteractive && apt-get -o APT::Update::Error-Mode=any update && apt-get -y upgrade && apt-get install -y --no-install-recommends python3 python3-cffi-backend nftables iptables ca-certificates certbot python3-certbot-dns-cloudflare openssh-client sshpass openssl && certbot plugins --text | grep -q dns-cloudflare && rm -rf /var/lib/apt/lists/*'
    sed -n '/^WORKDIR /,$p' console/Dockerfile
  } > "$work/context/Dockerfile"
  timeout -k 15 600 docker build --network=host -t outlander-console:latest "$work/context"
)

for image in public.ecr.aws/docker/library/python:3.12-slim-trixie python:3.12-slim-trixie; do
  echo "Trying console base $image"
  if docker image inspect "$image" >/dev/null 2>&1 || timeout -k 10 120 docker pull "$image"; then
    if timeout -k 15 600 docker compose build --build-arg "PYTHON_IMAGE=$image" console; then
      exit 0
    fi
  fi
  echo "Console build unavailable via $image" >&2
done

echo "Building console from signed Ubuntu packages without a registry" >&2
ubuntu_build
