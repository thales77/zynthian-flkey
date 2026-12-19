#!/bin/bash
# Copy the FLkey driver, the zynseq patch and the helper tools to the Pi, then run the
# post-update check there. Run from this folder on the laptop:
#   ./deploy.sh [host]          (default host: root@zynthian.local)
set -euo pipefail
HOST="${1:-root@zynthian.local}"
cd "$(dirname "$0")"

ssh "$HOST" 'mkdir -p /zynthian/config/local-patches'
scp driver/zynthian_ctrldev_flkey_61.py driver/zynthian_ctrldev_flkey_61_daw.py \
    patches/zynseq-export-getTransportState.patch \
    post-update.sh tools/*.py \
    "$HOST":/zynthian/config/local-patches/
scp config/vncserver1-disable-engine-gui.conf "$HOST":/tmp/disable-engine-gui.conf
ssh "$HOST" 'mkdir -p /etc/systemd/system/vncserver1.service.d &&
  mv /tmp/disable-engine-gui.conf /etc/systemd/system/vncserver1.service.d/ &&
  systemctl daemon-reload &&
  bash /zynthian/config/local-patches/post-update.sh'
