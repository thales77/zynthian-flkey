#!/usr/bin/python3
# Count for 20 s what Zynthian sends back to the FLkey (its OUT 1 / OUT 2 ports).
# Useful to rule out the Pi changing the FLkey's lights/screen.
#
# Usage (on the Pi): python3 outtest.py
import collections, jack, time

c = jack.Client("outtest")
a = c.midi_inports.register("o1")
b = c.midi_inports.register("o2")
cnt = collections.Counter()
sample = {}


@c.set_process_callback
def proc(n):
    for name, p in (("OUT1", a), ("OUT2", b)):
        for t, d in p.incoming_midi_events():
            x = bytes(d)
            k = (name, x[:1].hex())
            cnt[k] += 1
            sample.setdefault(k, x[:12].hex())


with c:
    c.connect("ZynMidiRouter:dev0_out", a)
    c.connect("ZynMidiRouter:dev1_out", b)
    time.sleep(20)

print(dict(cnt))
print(sample)
