#!/usr/bin/env bash
set -euo pipefail

# Automated scheme-full installer for Overleaf Toolkit.
# Usage: bash /mnt/d/Academy/move2sever/environment/install_texlive_full.sh

OVERLEAF_TOOLKIT_DIR="${OVERLEAF_TOOLKIT_DIR:-$HOME/my_overleaf/overleaf-toolkit}"

if [ ! -d "$OVERLEAF_TOOLKIT_DIR" ]; then
  echo "Overleaf toolkit not found at: $OVERLEAF_TOOLKIT_DIR"
  echo "Set OVERLEAF_TOOLKIT_DIR to the correct path and retry."
  exit 1
fi

cd "$OVERLEAF_TOOLKIT_DIR"

if [ ! -f config/version ]; then
  echo "Missing config/version. Run 'bin/init' first."
  exit 1
fi

VER="$(cat config/version)"
BASE_IMAGE="sharelatex/sharelatex:${VER}"
# Overleaf Toolkit expects OVERLEAF_IMAGE_NAME without a tag, and applies config/version as the tag.
IMAGE_REPO="sharelatex-custom"
IMAGE="${IMAGE_REPO}:${VER}"

MIRRORS=(
  "https://mirrors.tuna.tsinghua.edu.cn/CTAN/systems/texlive/tlnet"
  "https://mirrors.ustc.edu.cn/CTAN/systems/texlive/tlnet"
  "https://mirrors.aliyun.com/CTAN/systems/texlive/tlnet"
  "https://mirrors.sjtug.sjtu.edu.cn/CTAN/systems/texlive/tlnet"
)

echo "Using base image: $BASE_IMAGE"
echo "Target image: $IMAGE"

success=0
for mirror in "${MIRRORS[@]}"; do
  echo "Trying CTAN mirror: $mirror"
  cat > Dockerfile.texlive <<EOF
ARG BASE_IMAGE
FROM \${BASE_IMAGE}
RUN tlmgr option repository ${mirror} \\
 && tlmgr option docfiles 0 \\
 && tlmgr option srcfiles 0 \\
 && tlmgr option autobackup 0 \\
 && tlmgr update --self \\
 && tlmgr install scheme-full \\
 && tlmgr path add
EOF

  if docker build -f Dockerfile.texlive --build-arg BASE_IMAGE="$BASE_IMAGE" -t "$IMAGE" .; then
    success=1
    break
  fi
done

if [ "$success" -ne 1 ]; then
  echo "All mirrors failed. Please check network access and try again."
  exit 1
fi

if grep -q '^OVERLEAF_IMAGE_NAME=' config/overleaf.rc; then
  sed -i "s|^OVERLEAF_IMAGE_NAME=.*|OVERLEAF_IMAGE_NAME=${IMAGE_REPO}|" config/overleaf.rc
else
  echo "OVERLEAF_IMAGE_NAME=${IMAGE_REPO}" >> config/overleaf.rc
fi

# Community Edition doesn't support sibling containers; silence the warning.
if grep -q '^SIBLING_CONTAINERS_ENABLED=' config/overleaf.rc; then
  sed -i 's|^SIBLING_CONTAINERS_ENABLED=.*|SIBLING_CONTAINERS_ENABLED=false|' config/overleaf.rc
else
  echo "SIBLING_CONTAINERS_ENABLED=false" >> config/overleaf.rc
fi

bin/stop || true
bin/up -d

echo "Done. Verify with:"
echo "  docker exec -it sharelatex bash -lc \"kpsewhich ctexart.cls\""
