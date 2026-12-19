#!/usr/bin/python3
# Test the FLkey DAW-mode driver without touching the keyboard: inject messages as if
# they came from the FLkey's DAW port and print what Zynthian sends back to it
# (LED and screen-text SysEx are decoded).
#
# Usage (on the Pi): python3 dawtest.py [hexmsg | sleep:SECONDS] ...
#   e.g. python3 dawtest.py bf4b7f bf4b00      (Metronome press / release)
import jack, time, sys, queue

c = jack.Client("flkdawtest")
src = dst = None
for p in c.get_ports(is_midi=True, is_physical=True):
    if any("FLkey 61 IN 2" in a for a in p.aliases):
        src = [x for x in c.get_all_connections(p) if x.name.startswith("ZynMidiRouter:dev")][0]
    if any("FLkey 61 OUT 2" in a for a in p.aliases):
        dst = [x for x in c.get_all_connections(p) if x.name.startswith("ZynMidiRouter:dev")][0]
print(f"inject -> {src.name}   listen <- {dst.name}")
out = c.midi_outports.register("out")
inp = c.midi_inports.register("in")
tx = queue.Queue()
rx = queue.Queue()


@c.set_process_callback
def proc(frames):
    out.clear_buffer()
    try:
        out.write_midi_event(0, tx.get_nowait())
    except queue.Empty:
        pass
    for off, data in inp.incoming_midi_events():
        rx.put(bytes(data))


def show(b):
    if b[:6] == bytes.fromhex("f00020290211"):
        cmd = b[6]
        if cmd == 0x09:
            return f"screen row {b[7]}: '{b[8:-1].decode()}'"
        if cmd in (0x07, 0x08):
            return f"{'name' if cmd == 7 else 'value'} #{b[7]:02x}: '{b[8:-1].decode()}'"
        if cmd == 0x0A:
            return f"tempo {(b[7] << 7) | b[8]}"
        if cmd == 0x01:
            return f"leds {b[7:-1].hex(' ')}"
    return b.hex()


def drain():
    while True:
        try:
            print("   <-", show(rx.get_nowait()), flush=True)
        except queue.Empty:
            return


c.activate()
c.connect(out, src)
c.connect(dst, inp)
time.sleep(0.3)
for a in sys.argv[1:]:
    if a.startswith("sleep:"):
        time.sleep(float(a[6:]))
    else:
        print("->", a, flush=True)
        tx.put(bytes.fromhex(a))
        time.sleep(0.25)
    drain()
time.sleep(0.8)
drain()
c.deactivate()
c.close()
