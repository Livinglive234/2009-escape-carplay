#!/bin/bash -e
# Build the native parts inside the image (slow under emulation; on a Pi it's minutes).
/opt/escapi/src/pi/image/build-components.sh /var/tmp/escapi-build
rm -rf /var/tmp/escapi-build
# Read-only root with the overlay file system; /data stays writable (fstab).
raspi-config nonint do_overlayfs 0 || echo "overlayfs: enable after first boot with raspi-config"
