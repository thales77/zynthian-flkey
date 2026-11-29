#!/usr/bin/python3
# Play three test notes straight into a synth and measure the peak level at each audio
# stage (synth -> effect -> main mixer bus). Use it when "the keys play but I hear nothing".
#
# Usage (on the Pi): python3 stagetest.py
# Edit TAPS / SYNTH_MIDI_IN for your chain (see `jack_lsp`).
import jack, time

SYNTH_MIDI_IN = "Obxd-01:lv2_events_in"
TAPS = {
    "1 synth": "Obxd-01:lv2_audio_out_1",
    "2 reverb": "Tal-Reverb-01:lv2_audio_out_1",
    "3 mixer-bus": "zynmixer_bus:output_00a",
}

c = jack.Client("stagetest")
out = c.midi_outports.register("out")
ports = {k: c.inports.register(k.split()[1]) for k in TAPS}
peak = {k: 0.0 for k in TAPS}
queue = []


@c.set_process_callback
def proc(n):
    out.clear_buffer()
    while queue:
        out.write_midi_event(0, queue.pop(0))
    for k, p in ports.items():
        m = float(abs(p.get_array()).max())
        if m > peak[k]:
            peak[k] = m


with c:
    c.connect(out, SYNTH_MIDI_IN)
    for k, src in TAPS.items():
        c.connect(src, ports[k])
    time.sleep(0.3)
    for note in (60, 64, 67):
        queue.append(bytes([0x90, note, 100])); time.sleep(0.6)
        queue.append(bytes([0x80, note, 0])); time.sleep(0.2)
    time.sleep(1)

for k in sorted(peak):
    print(f"{k}: {peak[k]:.4f}")
