#!/bin/bash
# Run ON THE PI after every Zynthian update (WebConf -> Software update):
#   bash /zynthian/config/local-patches/post-update.sh
# Re-applies the local fixes that an update can wipe. Safe to run any time.
set -u
LP=/zynthian/config/local-patches
UI=/zynthian/zynthian-ui
need_restart=0
has_symbol() { nm -D "$UI/zynlibs/zynseq/build/libzynseq.so" 2>/dev/null | grep -c " T getTransportState$" >/dev/null; }

# 1. zynseq: export getTransportState() unmangled (else add-chain MIDI channel screen freezes)
if has_symbol; then
    echo "zynseq: OK"
else
    echo "zynseq: patching + rebuilding (takes a few minutes)..."
    cd "$UI"
    git apply --check "$LP/zynseq-export-getTransportState.patch" 2>/dev/null \
        && git apply "$LP/zynseq-export-getTransportState.patch" \
        || echo "  patch already in source or does not apply - rebuilding anyway"
    zynlibs/zynseq/build.sh >/tmp/zynseq-build.log 2>&1 || { echo "  BUILD FAILED, see /tmp/zynseq-build.log"; exit 1; }
    has_symbol \
        && echo "  zynseq: fixed" || echo "  zynseq: STILL MISSING - check manually"
    need_restart=1
fi

# 2. FLkey ctrldev driver
DRV="$UI/zyngine/ctrldev_user/zynthian_ctrldev_flkey_61.py"
if cmp -s "$LP/zynthian_ctrldev_flkey_61.py" "$DRV"; then
    echo "FLkey driver: OK"
else
    mkdir -p "$(dirname "$DRV")"
    cp "$LP/zynthian_ctrldev_flkey_61.py" "$DRV"
    python3 -m py_compile "$DRV" && echo "FLkey driver: installed"
    need_restart=1
fi

if [ "$need_restart" = 1 ]; then
    echo "Changes made: reboot the Pi (or: systemctl restart zynthian)."
fi
