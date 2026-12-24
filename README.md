# Novation FLkey 61 driver for Zynthian

Control a [Zynthian](https://zynthian.org) synth from a Novation FLkey 61 the way the keyboard controls FL Studio: transport, metronome, undo and redo, recording into the piano roll, instrument selection from the pads, the mixer on the faders, and feedback on the FLkey's own screen and pad lights.

The FLkey only reports most of its buttons and pads to a host that switches it into **DAW mode**, which is what FL Studio does. This driver does the same for Zynthian.

The repo also holds the rest of one working setup (a Raspberry Pi 5 with a DAC HAT and a touchscreen): a fix for a Zynthian freeze, the settings that made it stable, and the MIDI and audio diagnostic tools used along the way.

## What you can do from the keyboard

- **Navigate Zynthian** without the touchscreen: lists, select, back, menu, and shortcut pads for the mixer, presets, snapshots, launcher and piano roll.
- **Pick an instrument** with the top row of pads, and step through its presets with Preset ▲ ▼.
- **Mix** with the nine faders and the mute / solo buttons under them.
- **Tweak the sound** with knobs 1–4, which follow the four parameters on screen.
- **Start and stop patterns**: Play starts a whole launcher row together; in Pattern pad mode each pad starts one pattern.
- **Record into the piano roll** with Record, a one-bar count-in, Undo / Redo, hold-to-clear, and loop length on Shift + Page.
- **See what happened** on the FLkey's screen: the instrument or preset selected, the parameter and value a knob or fader is moving, metronome and count-in state.

## Requirements

| | Tested with |
|---|---|
| Keyboard | Novation FLkey 61. The driver attaches to ports named `FLkey 61 IN 1` and `FLkey 61 IN 2`; other FLkey sizes are untested |
| Zynthian | ZynthianOS 2610, `vangelis` branch |
| Computer | Raspberry Pi 5 (4 GB); earlier versions ran on a Pi 3 Model B |
| Zynthian UI | touchscreen with the on-screen V5 keypad (wiring layout `TOUCH_ONLY`) |

You need SSH access to the Zynthian as `root`.

## Install

From a computer that can reach the Zynthian over SSH:

```bash
git clone https://github.com/thales77/zynthian-flkey.git
cd zynthian-flkey
./deploy.sh                      # default host: root@zynthian.local
ssh root@zynthian.local systemctl restart zynthian
```

`deploy.sh` copies everything to `/zynthian/config/local-patches/` on the Pi and runs `post-update.sh` there, which:

1. installs the two drivers into both folders Zynthian may load them from (see [After a Zynthian update](#after-a-zynthian-update));
2. applies and builds the zynseq patch if it is missing (see [After a Zynthian update](#after-a-zynthian-update));
3. reports whether a restart is needed.

It also installs a systemd drop-in that keeps plugin native GUIs from starting (`config/vncserver1-disable-engine-gui.conf`). That saves RAM on a small Pi; remove those lines from `deploy.sh` if you use the plugin GUIs over VNC.

Zynthian loads the drivers automatically when the FLkey is plugged in. If the keyboard was connected before the driver existed, save a new snapshot afterwards so the driver is stored with it (see [Troubleshooting](#troubleshooting)).

### After a Zynthian update

A Zynthian software update resets the UI source tree, which removes the driver and the patch. Put them back with:

```bash
ssh root@zynthian.local bash /zynthian/config/local-patches/post-update.sh
```

The script checks two things and changes only what is missing:

- **zynseq `getTransportState()` export.** Upstream `zynseq.h` does not declare this function inside its `extern "C"` block, so the library exports it with a C++-mangled name. The add-chain → MIDI channel screen then freezes, which means you cannot create chains.
- **The FLkey drivers.** Zynthian up to 2612.2 loads user drivers from `zynthian-ui/zyngine/ctrldev_user/`. Newer versions load them from `zynthian-my-data/ctrldev/`, which updates leave alone. The script keeps a copy in both.

## Controls

### Buttons

| FLkey control | Press | Hold / with Shift |
|---|---|---|
| Channel Rack ▲ / ▼ | up / down in the current list | |
| Mixer ► | select | hold 0.5 s = options (bold select); Shift = next instrument |
| Mixer ◄ | back | Shift = previous instrument |
| Preset ▲ / ▼ | previous / next preset of the active instrument | |
| Page ◄ / ► | arrow left / right | Shift, in the piano roll = loop one bar shorter / longer |
| Play | start or stop the whole launcher row; in the piano roll, the pattern being edited | Shift = audio player play / stop |
| Stop | stop every pattern and the audio player; in the piano roll, the pattern being edited | hold 0.5 s = all notes off |
| Record | in the piano roll: record what you play. Elsewhere: audio recording (MIDI recording in ALT mode) | in the piano roll, hold 1 s = clear the pattern |
| Metronome | metronome on / off | hold 0.5 s = count-in on / off |
| Undo / Redo | undo / redo in the piano roll | |
| Quantise | in the piano roll: next quantisation setting. Elsewhere: mixer screen | |
| Tap Tempo | tap tempo | |
| Score Log | menu | |

### Pads

The pad mode button on the FLkey chooses what the pads do.

In **Channel Rack**, **Instrument** and **Sequencer** modes the pads are shortcuts:

| Pad | Press | Hold |
|---|---|---|
| Top row 1–8 | select instrument (chain) 1–8, in the same order as the faders | open its presets |
| Bottom 1 (blue) | menu | admin |
| Bottom 2 (green) | mixer | ALSA mixer |
| Bottom 3 (yellow) | instrument controls | presets |
| Bottom 4 (purple) | ZS3 | snapshots |
| Bottom 5 (orange) | launcher | piano roll (pattern editor) |
| Bottom 6 (cyan, bright while the metronome is on) | tempo screen | |
| Bottom 7 (white while ALT is on) | ALT mode | help |
| Bottom 8 (red) | all notes off | all sounds off |

In **Pattern** mode the pads are the launcher: two rows of eight, one pad per pattern, lit in the pattern's colour and pulsing while it plays. A pad starts or stops its pattern.

In **Custom**, **Scale Chord** and **User Chord** modes the pads play notes, as they do without the driver.

### Knobs and faders

| Control | Action |
|---|---|
| Knobs 1–4 | on an instrument's parameter page: the four parameters shown (the value jumps to the knob position). Elsewhere they act like Zynthian's four encoders: knob 4 moves through lists, with its position as the position in the list (fully left = first entry, fully right = last), and knob 1 on the mixer sets the selected strip's level |
| Knobs 5–8 | nothing in the DAW pot modes. Switch the pots to **Custom** to MIDI-learn them; knobs 1–4 keep working there |
| Faders 1–8 | level of mixer strips 1–8, in screen order |
| Master fader | main output level |
| Fader buttons 1–8 | mute / unmute strips 1–8. The button under the master fader switches them between mute and solo |

The driver selects the pot mode **Plugin** and the fader mode **Mixer Volume** when it starts.

## Playing and recording patterns

### Starting patterns together

Zynthian's launcher is a grid: one column per instrument, one row per phrase. **Play** starts every pattern in a row at the next bar line, and pressing it again stops the row. This works in any pad mode and on any screen except the piano roll.

The row is the one whose pad you touched last in Pattern mode; until you touch one, it is the top row. To switch sections, touch a pad in the other row and press Play: the new row takes over on the bar line and the old one stops. **Stop** stops everything.

### Recording a loop

1. Select the instrument with a top-row pad, then hold bottom pad 5 to open its pattern in the piano roll.
2. Set the length with Shift + Page ◄ / ► (one bar per press, from 1 bar up to 64 beats). It will not shorten a loop over bars that contain notes.
3. Press **Record**, then **Play**. You get one full bar of metronome clicks, even if the metronome is off, and then the pattern loops and records what you play.
4. To add the next part, press another top-row pad. The piano roll switches to that instrument's pattern in the same row, the pattern you left keeps looping, and Record stays armed.
5. **Undo** takes back the last change, and holding **Record** for one second clears the pattern (Undo brings it back).

If the pattern is not playing, Record enters notes one step at a time instead.

Count-in is on by default; hold Metronome to turn it off. When nothing else is playing the count-in is exactly one bar. When other patterns are already looping, it waits for their next bar line.

## How it works

The FLkey has two USB MIDI ports, and there is one driver for each:

- `zynthian_ctrldev_flkey_61_daw.py` attaches to `FLkey 61 IN 2`. It switches the FLkey to DAW mode, and back to standalone when Zynthian stops, and handles the buttons, pads, pots, faders, pad lights and screen.
- `zynthian_ctrldev_flkey_61.py` attaches to `FLkey 61 IN 1`, where the keys, wheels and anything in a Custom mode arrive. It also loads the DAW driver, because snapshots saved before that driver existed record "no driver" for the second port.

### DAW-mode protocol (FLkey 61, measured)

| Message | Meaning |
|---|---|
| `9F 0C 7F` / `9F 0C 00` to the DAW port | enter / leave DAW mode; the FLkey echoes `9F 0C 7F` / `8F 0C 40` |
| `BF 03 nn` | pad layout: 2 Channel Rack, 9 Instrument, 11 Sequencer, 12 Pattern, 3 Scale Chord, 4 User Chord, 5 Custom. Sent by the FLkey when changed on the keyboard, and accepted from the host |
| `BF 09 nn`, `BF 0A nn` | pot layout, fader layout |
| Pads | notes on channel 1, with polyphonic aftertouch. First note of the top / bottom row: Channel Rack 96 / 112, Instrument 64 / 80, Sequencer 32 / 48, Pattern 0 / 16 |
| Pots, faders, fader buttons | `BF 15–1C`, `BF 35–3D`, `BF 25–2C` (button under the master fader `BF 2D`) |
| Buttons on channel 16 | Mixer ► 33, ◄ 34; Page ► 66, ◄ 67; Preset ▲ 6A, ▼ 6B; Play 73, Stop 74, Record 75, Score Log 76; Quantise 4A, Metronome 4B, Undo 4C, Redo 4D; Tap Tempo 41 |
| Buttons on channel 1 | Channel Rack ▲ 68, ▼ 69; Shift 6C |
| `F0 00 20 29 02 11 01 <type index colour…> F7` | lights: type 43 = pad RGB (index = pad note, then r g b, 0–127), 53 = button RGB (index = its CC), 40 / 42 = pad palette colour static / pulsing |
| `F0 00 20 29 02 11 09 <row> <text> F7` | temporary text, row 0 or 1 |
| `F0 00 20 29 02 11 07/08 <38+pot or 50+fader> <text> F7` | parameter name / value |

Two quirks worth knowing if you write your own driver:

- Each Preset button also sends the matching Channel Rack message on channel 16 in the same instant (`BF 6B 7F` then `BF 69 7F`). The driver ignores the second one.
- Shift is reported on its own (`B0 6C 7F` / `B0 6C 00`) and the other buttons keep sending their normal messages while it is held.

### Without DAW mode, and the Custom modes

If DAW mode is not active, the MIDI-port driver falls back to the standalone button map: the navigation buttons, Preset, Score Log and Record as above, plus Shift + Quantise = mixer, Shift + Metronome = tempo screen, Shift + Undo = all notes off, Shift + Redo = instrument controls.

Faders in **Fader Custom** mode send CC 71–79 on channel 1, the same channel as the keys, so on their own they would reach the synths. The driver installs a router-level MIDI filter map, equivalent to `MAP CH#0 CC#71:79 => CH#15 CC#81:89`, which moves them to channel 16 before routing. It then sets the level through each chain's mixer `level` controller, so the on-screen mixer follows. Snapshots carry their own MIDI filter rules and reloading one rebuilds the filter, so the driver wraps `state_manager.init_midi_filter` and re-applies the map after every rebuild.

The fader buttons in that mode are toggles that send CC 11–19 on channel 1, alternating 127 and 0. CC 11 is Expression, and a value of 0 can silence a synth, so the driver remaps them to CC 91–99 on channel 16 and treats every message as one press that toggles the strip's `mute` controller.

### FLkey 61 standalone MIDI reference (measured)

| Control | Message |
|---|---|
| Keys | notes ch 1, channel aftertouch, pitch bend, CC 1 mod wheel |
| Pads | notes ch 10 |
| Knobs 1–8 (Pot Custom) | CC 21–28 ch 1 |
| Faders 1–8 + master (Fader Custom only) | CC 71–79 ch 1; the default Mixer Volume mode sends nothing |
| Fader buttons 1–8 + master (Fader Custom) | CC 11–19 ch 1, toggling 127 / 0 |
| Play / Stop | MIDI Start `FA` / Stop `FC` |
| Record / Score Log | CC 117 / 118 ch 16 |
| Preset ▲ / ▼ | CC 106 / 107 ch 16 |
| Channel Rack ▲ / ▼ | CC 104 / 105 ch 16 |
| Mixer ◄ / ► | CC 52 / 51 ch 16 |
| Shift + Quantise / Metronome / Undo / Redo | CC 74 / 75 / 76 / 77 ch 16; Undo and Redo also send CC 118 / 117, which the driver ignores |
| Page ◄ ►, Shift, Settings, Octave, Scale, Fixed Chord, "…", Note Repeat | nothing (handled inside the FLkey) |

The FLkey also sends MIDI clock (`F8`) continuously; it can be turned off in its Settings menu.

## Diagnostic tools

All of these run on the Pi with `python3` and need `python3-jack`. `deploy.sh` copies them to `/zynthian/config/local-patches/`.

| Tool | What it does |
|---|---|
| `tools/dawtest.py` | tests the DAW driver without touching the keyboard: injects messages as if they came from the FLkey's DAW port and prints what Zynthian sends back, with lights and screen text decoded. `python3 dawtest.py bf4b7f bf4b00` presses Metronome |
| `tools/sendcc.py` | injects MIDI messages into any JACK MIDI port |
| `tools/keytest.py` | reports what arrives from the FLkey, what Zynthian routes to the first chain, and the synth's peak audio level |
| `tools/stagetest.py` | plays test notes into a synth and measures the level at synth → effect → mixer, for "the keys play but I hear nothing" |
| `tools/outtest.py` | counts what Zynthian sends back to the FLkey |
| `tools/shifttest.py` | logs everything the FLkey sends, including its USB-HID keyboard events |

## Troubleshooting

- **Buttons stop working after unplugging and replugging the FLkey.** On replug, Zynthian applies the saved device state instead of autoloading drivers. If that state was saved before the driver existed, the FLkey comes back without it. Save a new snapshot, or run `systemctl restart zynthian`.
- **Stray recordings.** Outside the piano roll, Record starts an audio recording in `/zynthian/zynthian-my-data/capture/`. Stop one remotely with `oscsend localhost 1370 /cuia/stop_audio_record`.
- **FLkey screen and lights go dark when holding Shift or pressing Settings.** This happens on a laptop too, so it is the FLkey itself. Try a firmware update or factory reset in Novation Components. Bootloader mode: hold Octave + and Octave − while plugging in.
- **Can't add a chain; the MIDI channel screen freezes.** The zynseq patch is missing: run `post-update.sh`.
- Over SSH, use `pkill -x name`, not `pkill -f pattern`, which can match and kill your own SSH session.

## The hardware this was built on

| Part | Notes |
|---|---|
| Raspberry Pi 5 (4 GB) | official 27 W supply, no cooler. Was a Pi 3 Model B (1 GB) until December 2026 |
| Waveshare PCM5122 I²S DAC HAT | appears as card `IQaudIODAC`; configured in Zynthian as **IQAudio DAC+** |
| Freenove 5" DSI touchscreen | 800×480, auto-detected (`vc4-kms-v3d`) |
| Novation FLkey 61 | USB to the Pi, MIDI only |
| Focusrite Scarlett 18i8 Gen2 | not connected to the Pi; used standalone as a monitor mixer, DAC line out → front inputs 1/2 |

The soundcard, display and kernel settings live in `/zynthian/config/zynthian_envars.sh`; the relevant lines are in `config/zynthian_envars.excerpt.sh`. After editing that file, run `touch /zynthian_update_sys && reboot` so Zynthian regenerates `config.txt`, `cmdline.txt` and `jack2.service`.

**Why a DAC HAT instead of USB audio.** With the Scarlett as the Pi 3's USB sound card, audio clicked whenever sound played. The Pi 3's USB controller (`dwc_otg`) also carries Ethernet, and that combination is not reliable for USB audio. An I²S DAC removed the clicks completely.

**Scarlett 18i8 Gen2 without Focusrite Control.** On every power-up the Scarlett reverts to the routing stored inside it. The Linux `scarlett2` driver can change the routing live but cannot save it. The stored routing mixes Analogue 1+2 into both monitor outputs, so the DAC goes into inputs 1/2 and works with no computer attached.

**Moving from the Pi 3 to the Pi 5.** The same SD card boots on both: the Zynthian image ships the Pi 5 kernel and `[pi5]` sections in `config.txt`. The swap was moving the card, the DAC HAT and the screen (Pi 5 display cable, 22 → 15 pin).

**Performance.** On the Pi 5 with no cooler under the DAC HAT: 51 °C idle and 68 °C peak while playing Pianoteq, SO-kl5, AVL drums, ZynAddSubFX and TAL Reverb together, with no throttling and load under one core. JACK runs at 128 frames × 2 (about 5.3 ms) with zero XRUNs. On the Pi 3, 256 frames was the minimum, Pianoteq was too heavy, and loading sounds with about 200 MB free sometimes froze JACK.

**Other settings.**

- VNC off (`ZYNTHIAN_VNCSERVER_ENABLED="0"`): the touchscreen is the UI, and this frees RAM and CPU.
- `usb-storage.quirks=1235:013f:i`: ignore the FLkey's mass-storage ("Easy Start") interface.

## Repository layout

```
driver/zynthian_ctrldev_flkey_61.py            driver for the MIDI port (keys, Custom modes)
driver/zynthian_ctrldev_flkey_61_daw.py        driver for the DAW port (buttons, pads, faders, screen)
patches/zynseq-export-getTransportState.patch  fixes the "add chain" freeze
config/zynthian_envars.excerpt.sh              the relevant Zynthian settings
config/vncserver1-disable-engine-gui.conf      systemd drop-in: plugin GUIs off
post-update.sh                                 run on the Pi after every Zynthian update
deploy.sh                                      copy everything to the Pi from another computer
tools/                                         MIDI and audio diagnostic scripts
```

## License

GPL-3.0, the same as Zynthian; the drivers build on `zynthian_ctrldev_base`. See `LICENSE`.

This project is not affiliated with Novation, Image-Line or the Zynthian project.
