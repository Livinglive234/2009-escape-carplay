#!/bin/bash
# Make the writable /data partition (label ESCAPI-DATA) in free space after the root partition.
# Run once on the Pi, before turning on the read-only root:
#   sudo pi/image/setup-data.sh /dev/nvme0n1 2048     (size in MiB)
# Raspberry Pi OS grows the root partition to fill the disk on first boot, so on an SD card or
# NVMe drive that has already booted, shrink the root first (or flash, then add the partition
# from another machine before the first boot).
set -euo pipefail
DISK=${1:?usage: setup-data.sh DISK [SIZE_MIB]}
SIZE_MIB=${2:-2048}

if blkid -L ESCAPI-DATA >/dev/null 2>&1; then
    echo "ESCAPI-DATA already exists: $(blkid -L ESCAPI-DATA)"; exit 0
fi
# The last free region: start and size in MiB
read -r START FREE < <(parted -sm "$DISK" unit MiB print free |
    awk -F: '$5=="free;" {s=$2; z=$4} END {gsub("MiB","",s); gsub("MiB","",z); print int(s)+1, int(z)}')
if [ -z "${FREE:-}" ] || [ "$FREE" -lt 64 ]; then echo "no free space on $DISK"; exit 1; fi
END=$(( START + (SIZE_MIB < FREE - 1 ? SIZE_MIB : FREE - 1) ))
parted -s "$DISK" mkpart primary ext4 "${START}MiB" "${END}MiB"
partprobe "$DISK"; sleep 1
PART=$(lsblk -lnpo NAME "$DISK" | tail -1)
mkfs.ext4 -q -L ESCAPI-DATA "$PART"
mkdir -p /data && mount /data
systemd-tmpfiles --create /etc/tmpfiles.d/escapi.conf
echo "/data is $PART"
