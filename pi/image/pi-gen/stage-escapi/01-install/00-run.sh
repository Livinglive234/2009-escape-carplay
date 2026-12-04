#!/bin/bash -e
# Files from the repo (ESCAPI_REPO points at a checkout; pass it through build-docker.sh's env).
: "${ESCAPI_REPO:?set ESCAPI_REPO to the 2009-escape-carplay checkout}"
"${ESCAPI_REPO}/pi/image/install.sh" "${ROOTFS_DIR}"
# The repo itself, for build-components.sh in the next step and for updates on the Pi
rsync -a --delete --exclude .git --exclude 'build*' "${ESCAPI_REPO}/" "${ROOTFS_DIR}/opt/escapi/src/"
on_chroot <<'CHROOT'
systemctl enable getty@tty1.service
usermod -aG video,render,input,dialout,audio escapi
CHROOT
