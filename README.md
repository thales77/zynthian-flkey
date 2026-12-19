# Zynthian on a Raspberry Pi + Novation FLkey 61

A standalone hardware synth: [Zynthian](https://zynthian.org) running on a Raspberry Pi 5 (4 GB, originally a Pi 3 Model B with 1 GB), played and controlled from a Novation FLkey 61. This repo holds the custom FLkey driver, the local fixes, the settings that made it stable, and the diagnostic tools used along the way.

## Hardware

| Part | Notes |
|---|---|
| Raspberry Pi 5 (4 GB) | ZynthianOS 2610, `vangelis` branch. Official 27 W supply, no cooler. Was a Pi 3 Model B (1 GB) until 2026-12-02 |
| Waveshare PCM5122 I²S DAC HAT | Appears as card `IQaudIODAC`. Configured in Zynthian as **IQAudio DAC+**. |
| Freenove 5" DSI touchscreen | 800×480, auto-detected (`vc4-kms-v3d`); wiring layout `TOUCH_ONLY` |
| Novation FLkey 61 | USB to the Pi (MIDI only) |
| Focusrite Scarlett 18i8 Gen2 | **Not connected to the Pi.** Used standalone as a monitor mixer: DAC line out → front inputs 1/2 (LINE, pad off, low gain). |

### Why a DAC HAT instead of USB audio

With the Scarlett as the Pi's USB sound card, audio clicked whenever sound played. The Pi 3's USB controller (`dwc_otg`) also carries Ethernet, and that combination isn't reliable for USB audio. Moving the output to an I²S DAC removed the clicks completely, with JACK at 256 frames × 2 periods (~11 ms) on the Pi 3; 128 frames on the Pi 5.

### Scarlett 18i8 Gen2 without Focusrite Control

On every power-up the Scarlett reverts to the routing stored inside it. The Linux `scarlett2` driver can change the routing live, but it can't save it. The stored routing mixes Analogue 1+2 into both monitor outputs (mono), so the DAC goes into **inputs 1/2** and works with no computer attached.

### Moving from the Pi 3 to the Pi 5

The same SD card boots on both: the Zynthian image ships the Pi 5 kernel (`kernel_2712.img`) and `[pi5]` sections in `config.txt`. The swap was just moving the card, the DAC HAT and the screen (Pi 5 display cable, 22→15 pin). Snapshots, Wi-Fi, SSH and the local fixes all carried over.

Measured on the Pi 5 with no cooler under the DAC HAT: 51 °C idle and 68 °C peak while playing Pianoteq, SO-kl5, AVL drums, ZynAddSubFX and TAL Reverb together, with no throttling. Load stayed under one core. JACK runs at **128 frames × 2** (~5.3 ms) with zero XRUNs. On the Pi 3, 256 was the minimum, and loading or swapping sounds with about 200 MB free sometimes froze JACK.

## Repository layout

```
driver/zynthian_ctrldev_flkey_61.py         FLkey 61 driver, MIDI port (keys, Custom modes)
driver/zynthian_ctrldev_flkey_61_daw.py     FLkey 61 driver, DAW port (buttons, pads, faders, screen)
patches/zynseq-export-getTransportState.patch  fixes the "add chain" freeze
config/zynthian_envars.excerpt.sh           the relevant Zynthian settings
config/vncserver1-disable-engine-gui.conf   systemd drop-in: plugin GUIs off (saves RAM)
post-update.sh                              run on the Pi after every Zynthian update
deploy.sh                                   copy everything to the Pi from a laptop
tools/                                      MIDI / audio diagnostic scripts (JACK, python3-jack)
```

## Install / restore

From a computer that can reach the Pi over SSH:

```bash
./deploy.sh                      # default host root@zynthian.local
```

This copies the files to `/zynthian/config/local-patches/` on the Pi, installs the systemd drop-in, and runs `post-update.sh`. That script puts the driver in `zyngine/ctrldev_user/` and applies and builds the zynseq patch if it's missing. Reboot afterwards if it reports changes.

The soundcard, display and kernel settings live in `/zynthian/config/zynthian_envars.sh`; see `config/zynthian_envars.excerpt.sh`. After editing that file, run `touch /zynthian_update_sys && reboot` so Zynthian regenerates `config.txt`, `cmdline.txt` and `jack2.service`.

## After every Zynthian software update

A Zynthian update resets the UI source tree, so run:

```bash
ssh root@zynthian.local bash /zynthian/config/local-patches/post-update.sh
```

It checks, and fixes only if needed:
1. **zynseq `getTransportState()` export.** Upstream `zynseq.h` doesn't declare this function inside its `extern "C"` block, so the library exports it with a C++-mangled name. The add-chain → MIDI channel screen (`zynthian_gui_midi_chan.py`) then freezes, which means you can't create chains.
2. **The FLkey driver** in `zyngine/ctrldev_user/`.

## FLkey 61 drivers

The FLkey has two USB MIDI ports. FL Studio gets its tight integration by switching the keyboard into **DAW mode** on the second port; only then do Metronome, Undo, Redo, Quantise, Play, Stop and the pads report to the host. Two drivers do the same for Zynthian:

- `zynthian_ctrldev_flkey_61_daw.py` attaches to `FLkey 61 IN 2`, switches the FLkey to DAW mode (and back to standalone when Zynthian stops), and handles the buttons, pads, pots, faders, pad lights and the FLkey's screen.
- `zynthian_ctrldev_flkey_61.py` attaches to `FLkey 61 IN 1`. Keys, wheels and anything in a **Custom** mode arrive there and play the synths as usual. It also loads the DAW driver, because snapshots saved before that driver existed record "no driver" for the second port.

| FLkey control | Zynthian action |
|---|---|
| Channel Rack ▲ / ▼ | up / down in the current list |
| Mixer ► | Select (hold ≥ 0.5 s = options / bold select) |
| Mixer ◄ | Back |
| Shift + Mixer ◄ / ► | previous / next instrument (chain) |
| Preset ▲ / ▼ | previous / next preset of the active chain |
| Page ◄ / ► | arrow left / right |
| Shift + Page ◄ / ► | in the pattern editor: loop one bar shorter / longer (1 bar to 64 beats; won't shorten over notes) |
| Play / Stop | Play starts/stops the whole launcher row (all its patterns together), Stop stops every pattern and the audio player, in any pad mode. In the pattern editor they act on the pattern being edited only. Shift + Play = audio player play / stop. Hold Stop = all notes off |
| Record | in the pattern editor: record what you play into the pattern; hold 1 s = clear the pattern (Undo brings it back). Elsewhere: audio recording (MIDI recording in ALT mode) |
| Score Log | menu |
| Metronome | metronome on / off. Hold = count-in on / off (on by default): with Record armed in the pattern editor, Play gives one full bar of clicks before the pattern starts, even if the metronome is off |
| Undo / Redo | undo / redo in the pattern editor |
| Quantise | in the pattern editor: next quantisation setting. Elsewhere: mixer screen |
| Tap Tempo | tap tempo |
| Knobs 1–4 | on a synth's parameter page: the 4 parameters shown (the value jumps to the knob position). Elsewhere they act like Zynthian's encoders: knob 4 moves through lists (its position is the position in the list: fully left = first entry, fully right = last; fine-tune with Channel Rack ▲ / ▼), knob 1 on the mixer sets the selected strip's level |
| Faders 1–8, master | volume of mixer strips 1–8 in screen order, and the main output |
| Fader buttons 1–8 | mute / unmute strips 1–8. The button under the master fader switches them between mute and solo |

Pads, in the pad modes **Channel Rack**, **Instrument** and **Sequencer**:

| Pad | Press | Hold |
|---|---|---|
| Top row 1–8 | select instrument (chain) 1–8, same order as the faders | open its presets |
| Bottom 1 (blue) | menu | admin |
| Bottom 2 (green) | mixer | ALSA mixer |
| Bottom 3 (yellow) | instrument controls | presets |
| Bottom 4 (purple) | ZS3 | snapshots |
| Bottom 5 (orange) | launcher | pattern editor (piano roll) |
| Bottom 6 (cyan, bright while the metronome is on) | tempo screen | |
| Bottom 7 (white while ALT is on) | ALT mode | help |
| Bottom 8 (red) | all notes off | all sounds off |

Selecting an instrument while the pattern editor is open reopens the editor on that instrument's pattern in the same launcher row, so what you play is what is shown and recorded. If the loop is playing, the pattern left behind keeps looping and the new one starts in sync with Record still armed, so parts can be loop-recorded one after another.

In pad mode **Pattern** the pads are the launcher: 2 phrases × 8 chains. **Play** starts or stops all the patterns in the row of the pad touched last (top row until a pad is touched), **Stop** stops every pattern; both do the same in the other pad modes, outside the pattern editor. In **Custom**, **Scale Chord** and **User Chord** the pads play notes through the MIDI port as before.

The FLkey's screen shows the instrument or preset just selected, metronome and quantise changes, and the name and value of the parameter a knob or fader moves.

The driver selects the pot mode **Plugin** and fader mode **Mixer Volume** when it starts. Knobs 5–8 do nothing in the DAW pot modes; switch the pots to **Custom** to MIDI-learn them (knobs 1–4 keep working the same way there). Faders and fader buttons in **Fader Custom** mode are still handled as before (see below), so either fader mode works.

`tools/dawtest.py` tests the DAW driver without touching the keyboard: it injects messages as if they came from the FLkey's DAW port and prints what Zynthian sends back, with the screen text decoded. Example: `python3 dawtest.py bf4b7f bf4b00` presses Metronome.

### DAW-mode protocol (FLkey 61)

| Message | Meaning |
|---|---|
| `9F 0C 7F` / `9F 0C 00` to the DAW port | enter / leave DAW mode; the FLkey echoes `9F 0C 7F` / `8F 0C 40` |
| `BF 03 nn` | pad layout: 2 Channel Rack, 9 Instrument, 11 Sequencer, 12 Pattern, 3 Scale Chord, 4 User Chord, 5 Custom (sent by the FLkey when changed on the keyboard, and accepted from the host) |
| `BF 09 nn`, `BF 0A nn` | pot layout, fader layout |
| Pads | notes on channel 1 (with polyphonic aftertouch); first note of the top / bottom row: Channel Rack 96 / 112, Instrument 64 / 80, Sequencer 32 / 48, Pattern 0 / 16 |
| Pots, faders, fader buttons | `BF 15–1C`, `BF 35–3D`, `BF 25–2C` (button under the master fader `BF 2D`) |
| Buttons on channel 16 | Mixer ► 33, ◄ 34; Page ► 66, ◄ 67; Preset ▲ 6A, ▼ 6B; Play 73, Stop 74, Record 75, Score Log 76; Quantise 4A, Metronome 4B, Undo 4C, Redo 4D; Tap Tempo 41 |
| Buttons on channel 1 | Channel Rack ▲ 68, ▼ 69; Shift 6C |
| `F0 00 20 29 02 11 01 <type index colour…> F7` | lights: type 43 = pad RGB (index = pad note, then r g b, 0–127), 53 = button RGB (index = its CC), 40 / 42 = pad palette colour static / pulsing |
| `F0 00 20 29 02 11 09 <row> <text> F7` | temporary text, row 0 or 1 |
| `F0 00 20 29 02 11 07/08 <38+pot or 50+fader> <text> F7` | parameter name / value |

### Without DAW mode, and the Custom modes

If DAW mode isn't active, the MIDI-port driver falls back to the standalone button map: the navigation buttons, Preset, Score Log and Record as above, plus Shift + Quantise = mixer, Shift + Metronome = tempo screen, Shift + Undo = all notes off, Shift + Redo = instrument controls.

How the faders work in **Fader Custom** mode: they send CC 71–79 on channel 1, the same channel as the keys, so on their own they would reach the synths. The driver installs a router-level MIDI filter map, equivalent to `MAP CH#0 CC#71:79 => CH#15 CC#81:89`, which moves them to channel 16 before routing. CC 74–77 on channel 16 are already the Shift functions, hence 81–89. It sets the level through each chain's mixer `level` controller, so the on-screen mixer follows. Snapshots carry their own MIDI filter rules, usually empty, and reloading them rebuilds the filter. The driver therefore wraps `state_manager.init_midi_filter` and re-applies the map after every rebuild. A rule in the MIDI profile file alone would be lost on the next snapshot load.

### FLkey 61 standalone MIDI reference (measured)

| Control | Message |
|---|---|
| Keys | notes ch 1, channel aftertouch, pitch bend, CC1 mod wheel |
| Pads | notes ch 10 |
| Knobs 1–8 (Pot Custom) | CC 21–28 ch 1 |
| Faders 1–8 + master (Fader Custom only) | CC 71–79 ch 1; the default Mixer Volume mode sends nothing |
| Fader buttons 1–8 + master (Fader Custom) | CC 11–19 ch 1, toggles 127/0; the driver remaps them, since CC 11 = Expression |
| Play / Stop | MIDI Start `FA` / Stop `FC` |
| Record / Score Log | CC 117 / 118 ch 16 |
| Preset ▲ / ▼ | CC 106 / 107 ch 16 |
| Channel Rack ▲ / ▼ | CC 104 / 105 ch 16 |
| Mixer ◄ / ► | CC 52 / 51 ch 16 |
| Shift + Quantise / Metronome / Undo / Redo | CC 74 / 75 / 76 / 77 ch 16; Undo and Redo also send CC 118 / 117, which the driver ignores |
| Page ◄ ►, Shift, Settings, Octave, Scale, Fixed Chord, "…", Note Repeat | nothing (handled inside the FLkey) |

The FLkey also sends MIDI clock (`F8`) continuously; it can be turned off in its Settings menu.

In Fader Custom mode the fader buttons are toggle buttons that send CC 11–19 on channel 1, alternating between 127 and 0. CC 11 is Expression, and a value of 0 can silence a synth, so the driver also remaps them to CC 91–99 on channel 16. It treats every message as one press, which toggles the strip's mixer `mute` controller. That keeps it in step with mutes set on the touchscreen.

## Other settings

- **VNC off** (`ZYNTHIAN_VNCSERVER_ENABLED="0"`): the touchscreen is the UI; this frees RAM and CPU.
- **Plugin native GUIs off**: the `vncserver1` drop-in keeps the engine-GUI VNC from starting, so `jalv` runs headless. This matters on 1 GB of RAM.
- `usb-storage.quirks=1235:013f:i`: ignore the FLkey's mass-storage ("Easy Start") interface.

## Troubleshooting notes

- **Buttons stop working after unplugging and replugging the FLkey.** On replug, Zynthian applies the saved device state instead of autoloading drivers. If that state was saved before the driver existed, the FLkey comes back without it. Save a new snapshot, or run `systemctl restart zynthian`. You can test without touching the keyboard: `python3 tools/sendcc.py ZynMidiRouter:devN_in bf767f bf7600` sends Score Log, which should open the menu.
- **"Keys play but no sound"**: `tools/keytest.py` shows whether notes arrive and reach the synth; `tools/stagetest.py` measures the level at synth → effect → mixer.
- **Stray recordings**: the Record button starts an audio recording in `/zynthian/zynthian-my-data/capture/`. Stop one remotely with `oscsend localhost 1370 /cuia/stop_audio_record`.
- **Pianoteq** is too heavy for a Pi 3: its RPC server times out and JACK reports hundreds of XRUNs. On the Pi 5 it uses about 17 % of one core.
- **FLkey screen and lights go dark when holding Shift or pressing Settings.** This happens on a laptop too, so it's the FLkey itself. Try a firmware update or factory reset in Novation Components. Bootloader mode: hold Octave + and Octave − while plugging in.
- Over SSH, use `pkill -x name`, not `pkill -f pattern`, which can match and kill your own SSH session.

## License

GPL-3.0, same as Zynthian (the driver builds on `zynthian_ctrldev_base`). See `LICENSE`.
