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
driver/zynthian_ctrldev_flkey_61.py         FLkey 61 control-device driver (buttons + knobs)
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

## FLkey 61 driver

`zynthian_ctrldev_flkey_61.py` attaches to the FLkey's normal MIDI port (`FLkey 61 IN 1`, not the FL Studio DAW port). Only **MIDI channel 16** is routed away from the synths, because that's where the FLkey's buttons send. Keys, pads, wheels and knobs keep playing the synths as usual.

| FLkey control | Zynthian action |
|---|---|
| Channel Rack ▲ / ▼ | up / down in the current list |
| Mixer ► | Select (hold ≥ 0.5 s = options / bold select) |
| Mixer ◄ | Back |
| Preset ▲ / ▼ | previous / next preset of the active chain |
| Score Log | main menu |
| Record | toggle audio recording (MIDI recording in ALT mode) |
| Shift + Quantise | mixer screen |
| Shift + Metronome | tempo screen |
| Shift + Undo | all notes off (panic) |
| Shift + Redo | current chain's controls |
| Knobs 1–4 | the 4 parameters shown on screen (on a synth's parameter page the value jumps to the knob position) |
| Knobs 5–8 | free for MIDI learn |
| Faders 1–8 | volume of mixer strips 1–8, chains in screen order (needs **Fader Custom** mode) |
| Master fader | main output volume (needs **Fader Custom** mode) |
| Fader buttons 1–8 | mute / unmute mixer strips 1–8 (needs **Fader Custom** mode) |
| Master fader button | mute / unmute the main output (needs **Fader Custom** mode) |

The knobs must be in **Pot Custom** mode, which is the factory default for standalone use. On a synth's parameter page the driver sets the 4 shown parameters directly, because Zynthian's own `ZYNPOT_ABS` handling is ignored while the page is in its touch-only "select" mode and otherwise waits for pickup. On other screens it sends `ZYNPOT_ABS`. For the faders, hold **Shift** and press the fader-mode button labelled **Custom**.

How the faders work: in Fader Custom mode they send CC 71–79 on channel 1, the same channel as the keys, so on their own they would reach the synths. The driver installs a router-level MIDI filter map, equivalent to `MAP CH#0 CC#71:79 => CH#15 CC#81:89`, which moves them to channel 16 before routing. CC 74–77 on channel 16 are already the Shift functions, hence 81–89. It sets the level through each chain's mixer `level` controller, so the on-screen mixer follows. Snapshots carry their own MIDI filter rules, usually empty, and reloading them rebuilds the filter. The driver therefore wraps `state_manager.init_midi_filter` and re-applies the map after every rebuild. A rule in the MIDI profile file alone would be lost on the next snapshot load.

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

The fader buttons are toggle buttons that send CC 11–19 on channel 1, alternating between 127 and 0. CC 11 is Expression, and a value of 0 can silence a synth, so the driver also remaps them to CC 91–99 on channel 16. It treats every message as one press, which toggles the strip's mixer `mute` controller. That keeps it in step with mutes set on the touchscreen.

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
