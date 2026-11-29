#!/usr/bin/python3
# Listen for 120 s and report what arrives from the FLkey and what reaches the synth.
# Shows: notes/CCs on FLkey IN 1 (MIDI) and IN 2 (DAW), what Zynthian routes to the
# first chain (ZynMidiRouter:ch0_out) and the peak audio level of the synth.
#
# Usage (on the Pi):  python3 keytest.py [SYNTH_AUDIO_PORT]   then play; read /tmp/keytest.log
# Default synth port: Obxd-01:lv2_audio_out_1  (see `jack_lsp` for yours)
#
# Note: MIDI port names (system:midi_capture_3/4) depend on plug order; check `jack_lsp -A`.
import jack, sys, time

SYNTH = sys.argv[1] if len(sys.argv) > 1 else "Obxd-01:lv2_audio_out_1"
c = jack.Client("keytest")
fl = c.midi_inports.register("fl")
fl2 = c.midi_inports.register("fl2")
r0 = c.midi_inports.register("r0")
a = c.inports.register("synth")
stats = {"fl": [], "fl2": [], "r0": [], "peak": 0.0}


@c.set_process_callback
def proc(n):
    for name, port in (("fl", fl), ("fl2", fl2), ("r0", r0)):
        for t, d in port.incoming_midi_events():
            b = bytes(d)
            if b and b[0] < 0xF0 and len(stats[name]) < 40:
                stats[name].append(b.hex())
    m = float(abs(a.get_array()).max())
    if m > stats["peak"]:
        stats["peak"] = m


with c:
    c.connect("system:midi_capture_3", fl)
    c.connect("system:midi_capture_4", fl2)
    c.connect("ZynMidiRouter:ch0_out", r0)
    c.connect(SYNTH, a)
    end = time.time() + 120
    while time.time() < end:
        time.sleep(1)
        with open("/tmp/keytest.log", "w") as f:
            f.write(f"FLkey IN1: {stats['fl']}\n"
                    f"FLkey IN2 (DAW): {stats['fl2']}\n"
                    f"Router ch1 -> synth: {stats['r0']}\n"
                    f"Synth peak: {stats['peak']:.4f}\n")
