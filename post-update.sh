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

# 2. FLkey ctrldev drivers (MIDI port + DAW port). Zynthian up to 2612.2 loads user drivers
#    from zyngine/ctrldev_user, newer versions from zynthian-my-data/ctrldev: keep both.
for DIR in "$UI/zyngine/ctrldev_user" /zynthian/zynthian-my-data/ctrldev; do
    for NAME in zynthian_ctrldev_flkey_61 zynthian_ctrldev_flkey_61_daw; do
        DRV="$DIR/$NAME.py"
        if cmp -s "$LP/$NAME.py" "$DRV"; then
            echo "$DRV: OK"
        else
            mkdir -p "$DIR"
            cp "$LP/$NAME.py" "$DRV" && python3 -m py_compile "$DRV" \
                && echo "$DRV: installed" || { echo "$DRV: INSTALL FAILED"; exit 1; }
            need_restart=1
        fi
    done
done

if [ "$need_restart" = 1 ]; then
    echo "Changes made: reboot the Pi (or: systemctl restart zynthian)."
fi
