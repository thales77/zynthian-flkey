#!/usr/bin/python3
# Inject MIDI messages into a JACK MIDI port, as if a FLkey button had been pressed.
# Lets you test the FLkey driver without touching the keyboard.
#
# Usage (on the Pi): python3 sendcc.py ZynMidiRouter:devN_in bf767f bf7600
#   N = the router input the FLkey is connected to (see `jack_lsp -c`)
#   bf767f / bf7600 = CC118 (Score Log -> menu) press / release on MIDI channel 16
import jack, time, sys

dst = sys.argv[1]
msgs = [bytes.fromhex(x) for x in sys.argv[2:]]
c = jack.Client("flktest")
p = c.midi_outports.register("out")
q = list(msgs)
gap = [0]


@c.set_process_callback
def proc(frames):
    p.clear_buffer()
    gap[0] += 1
    if q and gap[0] % 20 == 0:
        p.write_midi_event(0, q.pop(0))


c.activate()
c.connect(p, dst)
time.sleep(2.5)
c.deactivate()
c.close()
