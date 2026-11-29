#!/usr/bin/python3
# Log for 60 s everything the FLkey sends: its USB-HID keyboard events (navigation mode)
# and all MIDI except clock/active-sensing on both of its ports. Writes /tmp/shifttest.log.
#
# Usage (on the Pi): python3 shifttest.py [/dev/input/eventN]
# Find the HID device with: grep -A5 -i flkey /proc/bus/input/devices
import jack, os, struct, sys, threading, time

HID = sys.argv[1] if len(sys.argv) > 1 else "/dev/input/event2"
log = open("/tmp/shifttest.log", "w", buffering=1)


def hid():
    fd = os.open(HID, os.O_RDONLY)
    while True:
        d = os.read(fd, 24)                      # struct input_event on 64-bit
        sec, usec, typ, code, val = struct.unpack("llHHi", d)
        if typ == 1:
            log.write(f"{time.strftime('%H:%M:%S')} HID key code={code} value={val}\n")


threading.Thread(target=hid, daemon=True).start()
c = jack.Client("shifttest")
p1 = c.midi_inports.register("in1")
p2 = c.midi_inports.register("in2")
evs = []


@c.set_process_callback
def proc(n):
    for name, p in (("IN1", p1), ("IN2", p2)):
        for t, d in p.incoming_midi_events():
            b = bytes(d)
            if b and b[0] not in (0xF8, 0xFE):
                evs.append((name, b.hex()))


with c:
    c.connect("system:midi_capture_3", p1)
    c.connect("system:midi_capture_4", p2)
    end = time.time() + 60
    while time.time() < end:
        time.sleep(0.2)
        while evs:
            n, h = evs.pop(0)
            log.write(f"{time.strftime('%H:%M:%S')} MIDI {n} {h}\n")
