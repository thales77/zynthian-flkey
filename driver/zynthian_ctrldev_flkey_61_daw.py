#!/usr/bin/python3
# -*- coding: utf-8 -*-
# ******************************************************************************
# Zynthian control device driver for Novation FLkey 61 - DAW port ("FLkey 61 IN 2")
#
# Puts the FLkey into its DAW mode, the way FL Studio does, so that the buttons
# that are silent in standalone use (Metronome, Undo, Redo, Quantise, Play, Stop,
# Page) and the pads, faders and fader buttons talk to Zynthian over the second
# USB MIDI port. Keys, wheels and the Custom pad/pot/fader modes still use the
# first port and are handled by zynthian_ctrldev_flkey_61 (which also loads this
# driver when a saved state doesn't).
#
# Buttons
#   Channel Rack Up/Down  list up / down
#   Mixer Right           select (hold = bold select / options)
#   Mixer Left            back
#   Shift + Mixer L/R     previous / next instrument (chain)
#   Preset Up/Down        previous / next preset of the active chain
#   Page Left/Right       arrow left / right
#   Play / Stop           play / stop (pattern editor: the pattern). Hold Stop = all notes off
#   Record                record (pattern editor: record into the pattern; hold 1 s: clear the pattern)
#   Score Log             menu
#   Metronome             metronome on / off; hold: count-in on / off
#   Shift + Page < / >    pattern editor: loop one bar shorter / longer
#   Undo / Redo           undo / redo in the pattern editor
#   Quantise              pattern editor: next quantisation setting; elsewhere: mixer
#   Tap Tempo             tap tempo
# Pads (pad modes Channel Rack, Instrument and Sequencer)
#   top row               select instrument 1-8 (hold = its presets)
#   bottom row            Menu | Mixer | Controls | ZS3 | Launcher | Tempo | Alt | Panic
#                         hold: Admin | ALSA mixer | Presets | Snapshots | Pattern editor
#                               | - | Help | All sounds off
# Pads (pad mode Pattern)  launcher: 2 phrases x 8 chains
# Pots 1-4 (DAW pot modes) the 4 on-screen controls on a parameter page; elsewhere
#                         they act like Zynthian's encoders (pot 4 scrolls lists)
# Faders 1-8 + master      mixer levels;  fader buttons = mute (or solo, toggled
#                         with the button under the master fader)
#
# Local addition (not part of upstream Zynthian). Backup copy kept in
# /zynthian/config/local-patches/.
# ******************************************************************************

import logging
from time import time, sleep
from threading import Timer, Thread

from zyngine.ctrldev.zynthian_ctrldev_base import zynthian_ctrldev_zynpad, zynthian_ctrldev_zynmixer
from zyncoder.zyncore import lib_zyncore
from zynlibs.zynseq import zynseq
from zyngui import zynthian_gui_config
from zyngine.zynthian_signal_manager import zynsigman

# Pad layouts (CC 3 on channel 16) and the first note of each pad row
LAYOUT_CHANNEL_RACK = 2
LAYOUT_INSTRUMENT = 9
LAYOUT_SEQUENCER = 11
LAYOUT_PATTERNS = 12
LAYOUT_NOTES = {
    LAYOUT_CHANNEL_RACK: (96, 112),
    LAYOUT_INSTRUMENT: (64, 80),
    LAYOUT_SEQUENCER: (32, 48),
    LAYOUT_PATTERNS: (0, 16),
}

# Buttons (CC numbers; channel 16 except Shift and Channel Rack Up/Down, channel 1)
CC_SHIFT = 0x6C
CC_RACK_UP = 0x68
CC_RACK_DOWN = 0x69
CC_MIXER_RIGHT = 0x33
CC_MIXER_LEFT = 0x34
CC_PRESET_UP = 0x6A
CC_PRESET_DOWN = 0x6B
CC_PAGE_RIGHT = 0x66
CC_PAGE_LEFT = 0x67
CC_PLAY = 0x73
CC_STOP = 0x74
CC_RECORD = 0x75
CC_SCORE_LOG = 0x76
CC_QUANTISE = 0x4A
CC_METRONOME = 0x4B
CC_UNDO = 0x4C
CC_REDO = 0x4D
CC_TAP_TEMPO = 0x41
CC_SOLO_MUTE = 0x2D
CC_FADER_BUTTON_FIRST = 0x25    # 0x25-0x2C
CC_POT_FIRST = 0x15             # 0x15-0x1C
CC_FADER_FIRST = 0x35           # 0x35-0x3C, master 0x3D
CC_PAD_LAYOUT = 0x03
CC_POT_LAYOUT = 0x09
CC_FADER_LAYOUT = 0x0A

HOLD_TIME = 0.5     # seconds for a "bold" press
CLEAR_HOLD_TIME = 1.0   # seconds to hold Record to clear the pattern
POT_STEP = 3        # pot travel (0-127 units) per list step

# 7-bit RGB colours
OFF = (0, 0, 0)
WHITE = (127, 127, 127)
DIM = (8, 8, 8)
RED = (127, 0, 0)
DIM_RED = (20, 0, 0)
GREEN = (0, 127, 0)
DIM_GREEN = (0, 16, 0)
YELLOW = (127, 100, 0)
DIM_YELLOW = (20, 16, 0)
ORANGE = (127, 40, 0)
BLUE = (0, 0, 127)
DIM_BLUE = (0, 0, 24)
CYAN = (0, 100, 127)
DIM_CYAN = (0, 16, 20)
PURPLE = (80, 0, 127)

# Bottom pad row: (short press, hold, colour)
PAD_ACTIONS = [
    ("MENU", "SCREEN_ADMIN", BLUE),
    ("SCREEN_AUDIO_MIXER", "SCREEN_ALSA_MIXER", GREEN),
    ("CHAIN_CONTROL", "BANK_PRESET", YELLOW),
    ("SCREEN_ZS3", "SCREEN_SNAPSHOT", PURPLE),
    ("SCREEN_LAUNCHER", "SCREEN_PATTERN_EDITOR", ORANGE),
    ("TEMPO", None, DIM_CYAN),
    ("TOGGLE_ALT_MODE", "HELP", DIM),
    ("ALL_NOTES_OFF", "ALL_SOUNDS_OFF", RED),
]
PAD_TEMPO = 5
PAD_ALT = 6

QUANTISE_DIVISORS = [0, 1, 2, 3, 4, 6, 8]


class zynthian_ctrldev_flkey_61_daw(zynthian_ctrldev_zynpad, zynthian_ctrldev_zynmixer):

    dev_ids = ["FLkey 61 IN 2"]
    driver_name = "FLkey 61 DAW"
    driver_description = "Novation FLkey 61 in DAW mode: transport, metronome, undo/redo, pads, faders"
    unroute_from_chains = True

    def __init__(self, state_manager, idev_in, idev_out=None):
        self.daw_mode = False           # True once the FLkey has acknowledged DAW mode
        self.shift = False
        self.pad_layout = LAYOUT_CHANNEL_RACK
        self.pressed = {}               # ("cc"|"pad", number) -> press timestamp
        self.suppress = {}              # ccnum -> ignore-until timestamp
        self.solo_mode = False          # fader buttons: False = mute, True = solo
        self.pot_last = [None] * 8
        self.pot_acc = [0] * 8
        self.pot_name = [None] * 8
        self.phrase_row = 0             # launcher row of the last pad touched
        self.count_in = True            # recording in the pattern editor starts after a bar of clicks
        self.counting = False           # a count-in is running
        super().__init__(state_manager, idev_in, idev_out)
        self.cols = 8
        self.rows = 2

    # --------------------------------------------------------------------------
    # Init / end
    # --------------------------------------------------------------------------

    def enter_daw_mode(self):
        self.send(0x9F, 0x0C, 0x7F)                             # enter DAW mode
        self.send(0xBF, CC_PAD_LAYOUT, LAYOUT_CHANNEL_RACK)
        self.send(0xBF, CC_POT_LAYOUT, 2)                       # "Plugin"
        self.send(0xBF, CC_FADER_LAYOUT, 1)                     # "Mixer Volume"

    def check_daw_mode(self, last=False):
        """The FLkey answers the DAW-mode request; if it hasn't (e.g. the MIDI
        output wasn't connected yet when the driver loaded), ask again."""
        if not self.enabled or self.daw_mode:
            return
        if last:
            logging.warning("FLkey 61 did not acknowledge DAW mode")
        self.enter_daw_mode()

    def init(self):
        self.enter_daw_mode()
        for delay in (2, 6, 15):
            timer = Timer(delay, self.check_daw_mode, [delay == 15])
            timer.daemon = True
            timer.start()
        super().init()
        zynsigman.register_queued(zynsigman.S_CHAIN_MAN, zynsigman.SS_SET_ACTIVE_CHAIN, self.update_leds)
        zynsigman.register_queued(zynsigman.S_GUI, zynsigman.SS_GUI_TOGGLE_ALT_MODE, self.update_leds)
        zynsigman.register_queued(zynsigman.S_STEPSEQ, zynsigman.SS_SEQ_METRO, self.update_leds)
        zynsigman.register_queued(zynsigman.S_STEPSEQ, zynsigman.SS_SEQ_TEMPO, self.send_tempo)
        self.send_tempo()

    def end(self):
        zynsigman.unregister(zynsigman.S_CHAIN_MAN, zynsigman.SS_SET_ACTIVE_CHAIN, self.update_leds)
        zynsigman.unregister(zynsigman.S_GUI, zynsigman.SS_GUI_TOGGLE_ALT_MODE, self.update_leds)
        zynsigman.unregister(zynsigman.S_STEPSEQ, zynsigman.SS_SEQ_METRO, self.update_leds)
        zynsigman.unregister(zynsigman.S_STEPSEQ, zynsigman.SS_SEQ_TEMPO, self.send_tempo)
        super().end()
        self.send(0x9F, 0x0C, 0x00)                             # back to standalone
        self.daw_mode = False

    # --------------------------------------------------------------------------
    # Output to the FLkey
    # --------------------------------------------------------------------------

    def send(self, *data):
        if self.idev_out:
            msg = bytes(data)
            lib_zyncore.dev_send_midi_event(self.idev_out, msg, len(msg))

    def sysex(self, *data):
        self.send(0xF0, 0x00, 0x20, 0x29, 0x02, 0x11, *data, 0xF7)

    def send_leds(self, leds):
        """leds - list of (target, index, (r, g, b)); target 0x40 = pad, 0x50 = button"""
        for i in range(0, len(leds), 8):
            data = []
            for target, index, rgb in leds[i:i + 8]:
                data += [target | 0x03, index, *rgb]
            self.sysex(0x01, *data)

    def notify(self, upper, lower=""):
        """Show two lines of text on the FLkey's screen for a moment"""
        try:
            self.sysex(0x09, 0x00, *self.text(upper))
            self.sysex(0x09, 0x01, *self.text(lower))
        except Exception as e:
            logging.debug(f"FLkey notify: {e}")

    @staticmethod
    def text(txt):
        return [c if 32 <= c < 127 else 63 for c in str(txt).encode("ascii", errors="replace")[:16]]

    def show_param(self, screen_index, name, value):
        """Name and value of a pot (0x38+n) or fader (0x50+n) on the FLkey's screen"""
        self.sysex(0x07, screen_index, *self.text(name))
        self.sysex(0x08, screen_index, *self.text(value))

    def send_tempo(self, *args, **kwargs):
        try:
            tempo = int(self.zynseq.get_tempo())
            self.sysex(0x0A, (tempo >> 7) & 0x7F, tempo & 0x7F)
        except Exception as e:
            logging.debug(f"FLkey tempo: {e}")

    # --------------------------------------------------------------------------
    # LEDs
    # --------------------------------------------------------------------------

    def refresh(self):
        super().refresh()       # launcher pads (only drawn in the Pattern pad mode)
        self.update_leds()

    def light_off(self):
        rows = LAYOUT_NOTES.get(self.pad_layout)
        if rows:
            self.send_leds([(0x40, first + col, OFF) for first in rows for col in range(8)])

    def update_leds(self, *args, **kwargs):
        if not self.idev_out:
            return
        try:
            leds = []
            for cc in (CC_RACK_UP, CC_RACK_DOWN, CC_PRESET_UP, CC_PRESET_DOWN):
                leds.append((0x50, cc, DIM))
            strips = self.get_strips()
            for i in range(8):
                on = DIM_GREEN
                if i >= len(strips):
                    on = OFF
                elif self.solo_mode:
                    on = YELLOW if self.strip_value(strips[i], "solo") else DIM_YELLOW
                elif self.strip_value(strips[i], "mute"):
                    on = RED
                leds.append((0x50, CC_FADER_BUTTON_FIRST + i, on))
            leds.append((0x50, CC_SOLO_MUTE, YELLOW if self.solo_mode else DIM))

            rows = LAYOUT_NOTES.get(self.pad_layout)
            zyngui = zynthian_gui_config.zyngui     # None while Zynthian is starting
            if rows and self.pad_layout != LAYOUT_PATTERNS:
                active = self.chain_manager.get_active_chain()
                for i in range(8):
                    if i >= len(strips):
                        colour = OFF
                    elif strips[i] is active:
                        colour = WHITE
                    else:
                        colour = DIM_BLUE
                    leds.append((0x40, rows[0] + i, colour))
                for i, (_, _, colour) in enumerate(PAD_ACTIONS):
                    if i == PAD_TEMPO and self.zynseq.zctrl_metro_mode.value:
                        colour = CYAN
                    elif i == PAD_ALT and zyngui and zyngui.get_alt_mode():
                        colour = WHITE
                    leds.append((0x40, rows[1] + i, colour))
            self.send_leds(leds)
        except Exception as e:
            logging.warning(f"FLkey LEDs: {e}")

    def update_mixer_strip(self, chan, symbol, value, mixbus=False):
        if symbol in ("mute", "solo"):
            self.update_leds()

    # Launcher pads (zynpad), only in the Pattern pad mode

    def update_pad(self, row, col, pad_info):
        if self.pad_layout != LAYOUT_PATTERNS or col >= self.cols or row >= self.rows:
            return
        index = LAYOUT_NOTES[LAYOUT_PATTERNS][row] + col
        mode = 0x40     # static, palette colour
        colour = 0
        try:
            state = pad_info["state"]
            group = pad_info["group"]
            if pad_info["repeat"] == 0 or group >= 16:
                pass
            elif state == zynseq.SEQ_STOPPED:
                colour = zynthian_gui_config.LAUNCHER_COLOUR[group]["launchpad"]
            elif state == zynseq.SEQ_PLAYING:
                colour = zynthian_gui_config.LAUNCHER_COLOUR[group]["launchpad"]
                mode = 0x42     # pulsing
            elif state in (zynseq.SEQ_STOPPING, zynseq.SEQ_STOPPING_SYNC):
                colour = zynthian_gui_config.LAUNCHER_STOPPING_COLOUR["launchpad"]
                mode = 0x42
            elif state == zynseq.SEQ_STARTING:
                colour = zynthian_gui_config.LAUNCHER_STARTING_COLOUR["launchpad"]
                mode = 0x42
        except Exception:
            pass
        self.sysex(0x01, mode, index, colour)

    def pad_off(self, col, row):
        if self.pad_layout == LAYOUT_PATTERNS:
            self.sysex(0x01, 0x40, LAYOUT_NOTES[LAYOUT_PATTERNS][row] + col, 0)

    # --------------------------------------------------------------------------
    # Chains / mixer strips
    # --------------------------------------------------------------------------

    def get_strips(self):
        """Chains with a mixer strip, in screen order, main output excluded"""
        return [c for cid, c in self.chain_manager.chains.items() if cid != 0 and c.zynmixer_proc]

    def get_strip(self, idx):
        """idx 0-7 = mixer strips in screen order, 8 = main output"""
        if idx == 8:
            chain = self.chain_manager.chains.get(0)
            return chain if chain and chain.zynmixer_proc else None
        strips = self.get_strips()
        return strips[idx] if idx < len(strips) else None

    @staticmethod
    def strip_value(chain, symbol):
        try:
            return chain.zynmixer_proc.controllers_dict[symbol].value
        except Exception:
            return 0

    @staticmethod
    def chain_label(chain):
        try:
            return chain.get_name() or f"Chain {chain.chain_id}"
        except Exception:
            return "Chain"

    def select_strip(self, idx, presets=False):
        chain = self.get_strip(idx)
        if not chain:
            return
        self.chain_manager.set_active_chain_by_id(chain.chain_id)
        self.notify(f"Instrument {idx + 1}", self.chain_label(chain))
        zyngui = zynthian_gui_config.zyngui
        if presets:
            self.state_manager.send_cuia("BANK_PRESET")
        elif zyngui.current_screen in ("control", "chain_control"):
            # Already looking at an instrument's controls: show the new one's
            self.state_manager.send_cuia("CHAIN_CONTROL")
        elif zyngui.current_screen in ("pattern_editor", "pated_cc"):
            # In the piano roll: reopen it on the new instrument's pattern (same
            # launcher row), so that is what gets shown, played and recorded
            if isinstance(chain.midi_chan, int) and chain.midi_chan < 16:
                scr = zyngui.get_current_screen_obj()
                get_state = self.zynseq.libseq.getPlayState
                stopped = (zynseq.SEQ_STOPPED, zynseq.SEQ_STOPPING, zynseq.SEQ_STOPPING_SYNC)
                try:
                    was_playing = get_state(self.zynseq.scene, scr.phrase, scr.sequence) not in stopped
                    is_playing = get_state(self.zynseq.scene, scr.phrase, chain.midi_chan) not in stopped
                except Exception:
                    was_playing = is_playing = False
                self.state_manager.send_cuia("SCREEN_ZYNPAD")
                self.state_manager.send_cuia("SCREEN_PATTERN_EDITOR")
                if was_playing and not is_playing:
                    # Loop recording: the pattern left behind keeps looping, so
                    # start the new one too (it joins in sync)
                    self.state_manager.send_cuia("TOGGLE_PLAY")
        self.update_leds()

    def step_strip(self, step):
        strips = self.get_strips()
        if not strips:
            return
        active = self.chain_manager.get_active_chain()
        try:
            idx = strips.index(active) + step
        except ValueError:
            idx = 0
        self.select_strip(max(0, min(len(strips) - 1, idx)))

    def set_fader(self, idx, ccval):
        chain = self.get_strip(idx)
        if chain:
            chain.zynmixer_proc.controllers_dict["level"].set_value(ccval / 127.0)
            name = "Main" if idx == 8 else self.chain_label(chain)
            self.show_param(0x50 + idx, name, f"{round(ccval * 100 / 127)}%")

    def toggle_strip(self, idx):
        chain = self.get_strip(idx)
        if chain:
            symbol = "solo" if self.solo_mode else "mute"
            zctrl = chain.zynmixer_proc.controllers_dict[symbol]
            zctrl.set_value(0 if zctrl.value else 1)
            self.update_leds()

    def step_preset(self, step):
        chain = self.chain_manager.get_active_chain()
        if not chain:
            return
        for proc in chain.get_processors():
            if getattr(proc, "preset_list", None):
                n = len(proc.preset_list)
                idx = max(0, min(n - 1, proc.preset_index + step))
                if idx != proc.preset_index:
                    proc.set_preset(idx)
                    self.state_manager.send_cuia("REFRESH_SCREEN")
                self.notify(f"Preset {idx + 1}/{n}", proc.preset_list[idx][2])
                return

    # --------------------------------------------------------------------------
    # Pots
    # --------------------------------------------------------------------------

    def handle_pot(self, i, ccval, display=True):
        """Pot i (0-7) moved to ccval (0-127). Also called by the MIDI-port driver
        for pots in Custom mode (display=False: the FLkey shows its own text then)."""
        if i > 3:
            return
        zyngui = zynthian_gui_config.zyngui
        scr = zyngui.get_current_screen_obj()
        last = self.pot_last[i]
        self.pot_last[i] = ccval

        # Parameter page: set the on-screen control directly (no pickup, works in
        # the touch-only "select" mode too)
        page = getattr(scr, "subscreen", scr)
        if type(page).__name__ == "zynthian_gui_control":
            ctrls = getattr(page, "zgui_controllers", None) or []
            if i < len(ctrls) and ctrls[i].zctrl:
                zctrl = ctrls[i].zctrl
                zctrl.set_value(zctrl.value_min + ccval / 127.0 * zctrl.value_range)
                if display:
                    try:
                        label = zctrl.get_value2label()
                        if label is None:
                            label = f"{zctrl.value:.4g}"
                        self.show_param(0x38 + i, zctrl.short_name, label)
                    except Exception:
                        pass
            return

        # Screens that take an absolute knob position
        scr_name = type(scr).__name__
        if getattr(scr, "param_editor_zctrl", None) \
                or scr_name in ("zynthian_gui_midi_cc_range", "zynthian_gui_midi_key_range") \
                or (scr_name == "zynthian_gui_mixer" and i == 0):
            self.state_manager.send_cuia("ZYNPOT_ABS", [i, ccval / 127.0])
            return

        # Lists and menus: pot 4's position is the position in the list (fully left =
        # first entry, fully right = last), since the pot can't turn endlessly
        # (plain lists keep their entries in list_data, grid menus in config)
        items = getattr(scr, "list_data", None) or getattr(scr, "config", None)
        if i == 3 and isinstance(items, (list, tuple)) and items and callable(getattr(scr, "select", None)):
            index = round(ccval / 127.0 * (len(items) - 1))
            if index != getattr(scr, "index", getattr(scr, "selected_node", None)):
                self.state_manager.send_cuia("SELECT", [index])
            return

        # Everything else: behave like a Zynthian encoder (relative steps)
        if last is None:
            return
        self.pot_acc[i] += ccval - last
        steps = int(self.pot_acc[i] / POT_STEP)
        if steps:
            self.pot_acc[i] -= steps * POT_STEP
            self.state_manager.send_cuia("ZYNPOT", [i, steps])

    # --------------------------------------------------------------------------
    # Buttons
    # --------------------------------------------------------------------------

    def get_pattern_editor(self):
        scr = zynthian_gui_config.zyngui.get_current_screen_obj()
        return scr if hasattr(scr, "undo_pattern") else None

    def launcher_active(self):
        """Pads are the launcher and Play/Stop aren't needed by the pattern editor"""
        return self.pad_layout == LAYOUT_PATTERNS and not self.get_pattern_editor()

    def clear_pattern(self):
        """Empty the pattern in the editor (Undo brings it back)"""
        pated = self.get_pattern_editor()
        if not pated:
            return
        libseq = self.zynseq.libseq
        pated.save_pattern_snapshot(now=True, force=False)
        libseq.clearPattern(pated.pattern)
        pated.save_pattern_snapshot(now=True, force=True)
        pated.redraw_pending = 3
        if libseq.getPlayState(self.zynseq.scene, pated.phrase, pated.sequence) != zynseq.SEQ_STOPPED:
            libseq.sendMidiCommand(0xB0 | pated.channel, 123, 0)    # all notes off
        self.notify("Pattern cleared", "Undo restores")

    def step_loop_length(self, step):
        """Make the pattern in the editor one bar longer or shorter (1 bar - 64 beats)"""
        pated = self.get_pattern_editor()
        libseq = self.zynseq.libseq
        bpb = getattr(pated, "bpb", 0) or 4
        beats = libseq.getBeatsInPattern(pated.pattern)
        bars = max(1, min(64 // bpb, beats // bpb + step))
        if bars * bpb == beats:
            self.notify("Loop length", self.bars_text(bars))
        elif libseq.getLastStep() >= libseq.getStepsPerBeat() * bars * bpb:
            # shortening would cut notes off, and that can't be undone
            self.notify("Bar has notes", "not shortened")
        else:
            pated.set_beats_in_pattern(bars * bpb)
            self.notify("Loop length", self.bars_text(bars))

    @staticmethod
    def bars_text(bars):
        return f"{bars} bar" + ("" if bars == 1 else "s")

    def wants_count_in(self):
        """Play pressed in the pattern editor, stopped, with Record armed"""
        pated = self.get_pattern_editor()
        return bool(pated and self.count_in and getattr(pated, "midi_record", False)
                    and pated.get_playback_status() == zynseq.SEQ_STOPPED)

    def run_count_in(self):
        """Give one full bar of metronome clicks, then start the pattern.
        A pattern starts on the sequencer's next bar line. With nothing else
        playing, restarting the metronome restarts the clock, so the bar begins
        at the key press; with other patterns looping, wait for their bar line."""
        libseq = self.zynseq.libseq
        zctrl = self.zynseq.zctrl_metro_mode
        metro_was = zctrl.value
        self.counting = True
        try:
            self.notify("Count-in", "1 bar")
            limit = time() + 20
            if metro_was:
                zctrl.set_value(0)
                sleep(0.06)
            if libseq.getTransportState() == 0:
                # clock stopped: it starts, on a bar line, with the metronome
                zctrl.set_value(metro_was or 2)
                sleep(0.1)
            else:
                zctrl.set_value(metro_was or 2)
                beat = libseq.getBeat()
                while self.counting and time() < limit:
                    last, beat = beat, libseq.getBeat()
                    if beat == 1 and last != 1:
                        break
                    sleep(0.005)
            pated = self.get_pattern_editor()
            if not self.counting or not pated:
                return
            self.state_manager.send_cuia("TOGGLE_PLAY")
            if not metro_was:
                # the click was only for the count-in: silence it once the pattern plays
                while self.counting and time() < limit:
                    if pated.get_playback_status() == zynseq.SEQ_PLAYING:
                        break
                    sleep(0.005)
        except Exception as e:
            logging.error(f"FLkey count-in: {e}")
        finally:
            if zctrl.value != metro_was:
                zctrl.set_value(metro_was)
            self.counting = False

    def handle_button(self, ccnum, ccval):
        now = time()
        cuia = self.state_manager.send_cuia

        if CC_FADER_BUTTON_FIRST <= ccnum < CC_FADER_BUTTON_FIRST + 8:
            if ccval:
                self.toggle_strip(ccnum - CC_FADER_BUTTON_FIRST)
            return
        if self.suppress.get(ccnum, 0) > now:
            return

        # Buttons with a hold function: decided on release
        if ccnum == CC_MIXER_RIGHT and not self.shift:
            if ccval:
                self.pressed[("cc", ccnum)] = now
            else:
                t0 = self.pressed.pop(("cc", ccnum), None)
                if t0 is not None:
                    cuia("ZYNSWITCH", [3, "B" if now - t0 >= HOLD_TIME else "S"])
            return
        if ccnum == CC_METRONOME:
            if ccval:
                self.pressed[("cc", ccnum)] = now
            elif ("cc", ccnum) in self.pressed:
                if now - self.pressed.pop(("cc", ccnum)) >= HOLD_TIME:
                    self.count_in = not self.count_in
                    self.notify("Count-in", "ON" if self.count_in else "OFF")
                else:
                    zctrl = self.zynseq.zctrl_metro_mode
                    zctrl.set_value(0 if zctrl.value else 2)
                    self.notify("Metronome", "ON" if zctrl.value else "OFF")
            return
        if ccnum == CC_RECORD and self.get_pattern_editor():
            if ccval:
                self.pressed[("cc", ccnum)] = now
            elif ("cc", ccnum) in self.pressed:
                if now - self.pressed.pop(("cc", ccnum)) >= CLEAR_HOLD_TIME:
                    self.clear_pattern()
                else:
                    cuia("TOGGLE_RECORD")
            return
        if ccnum == CC_STOP:
            if ccval:
                self.counting = False
                self.pressed[("cc", ccnum)] = now
                if self.launcher_active():
                    self.zynseq.libseq.stop()       # every pattern
                    self.notify("Launcher", "all stopped")
                else:
                    cuia("STOP")
            else:
                t0 = self.pressed.pop(("cc", ccnum), None)
                if t0 is not None and now - t0 >= HOLD_TIME:
                    cuia("ALL_NOTES_OFF")
                    self.notify("All notes off")
            return

        if ccval == 0:
            return

        if ccnum == CC_RACK_UP:
            cuia("ARROW_UP")
        elif ccnum == CC_RACK_DOWN:
            cuia("ARROW_DOWN")
        elif ccnum == CC_MIXER_RIGHT:           # with Shift
            self.step_strip(1)
        elif ccnum == CC_MIXER_LEFT:
            if self.shift:
                self.step_strip(-1)
            else:
                cuia("BACK")
        elif ccnum in (CC_PRESET_UP, CC_PRESET_DOWN):
            # The FLkey follows a Preset button with the matching Channel Rack
            # message (measured: bf6b7f bf697f in the same instant): ignore it
            self.suppress[CC_RACK_UP if ccnum == CC_PRESET_UP else CC_RACK_DOWN] = now + 0.05
            self.step_preset(-1 if ccnum == CC_PRESET_UP else 1)
        elif ccnum in (CC_PAGE_LEFT, CC_PAGE_RIGHT):
            if self.shift and self.get_pattern_editor():
                self.step_loop_length(-1 if ccnum == CC_PAGE_LEFT else 1)
            else:
                cuia("ARROW_LEFT" if ccnum == CC_PAGE_LEFT else "ARROW_RIGHT")
        elif ccnum == CC_PLAY:
            if self.launcher_active():
                # the phrase launcher starts/stops the whole row together
                phrase = min(self.phrase_row + self.scroll_v, max(0, self.zynseq.phrases - 1))
                self.zynseq.libseq.togglePlayState(self.zynseq.scene, phrase, zynseq.PHRASE_CHANNEL)
                self.notify("Launcher", f"row {phrase + 1}")
            elif self.counting:
                pass
            elif self.wants_count_in():
                Thread(target=self.run_count_in, daemon=True).start()
            else:
                cuia("TOGGLE_PLAY")
        elif ccnum == CC_RECORD:
            cuia("TOGGLE_RECORD")
        elif ccnum == CC_SCORE_LOG:
            cuia("MENU")
        elif ccnum == CC_TAP_TEMPO:
            cuia("TAP_TEMPO")
        elif ccnum in (CC_UNDO, CC_REDO):
            # On the FLkey these share a key with Score Log / Record, whose own
            # message can follow: ignore it
            self.suppress[CC_SCORE_LOG if ccnum == CC_UNDO else CC_RECORD] = now + 0.3
            pated = self.get_pattern_editor()
            if pated:
                if ccnum == CC_UNDO:
                    pated.undo_pattern()
                else:
                    pated.redo_pattern()
                self.notify("Undo" if ccnum == CC_UNDO else "Redo")
            else:
                self.notify("Undo" if ccnum == CC_UNDO else "Redo", "pattern editor")
        elif ccnum == CC_QUANTISE:
            pated = self.get_pattern_editor()
            if pated:
                qn = self.zynseq.libseq.getQuantizeNotes()
                try:
                    qn = QUANTISE_DIVISORS[(QUANTISE_DIVISORS.index(qn) + 1) % len(QUANTISE_DIVISORS)]
                except ValueError:
                    qn = 0
                self.zynseq.libseq.setQuantizeNotes(qn)
                self.notify("Quantise", "OFF" if qn == 0 else "1 step" if qn == 1 else f"1/{qn} step")
            else:
                cuia("SCREEN_MIXER")
        elif ccnum == CC_SOLO_MUTE:
            self.solo_mode = not self.solo_mode
            self.notify("Fader buttons", "SOLO" if self.solo_mode else "MUTE")
            self.update_leds()

    # --------------------------------------------------------------------------
    # Pads
    # --------------------------------------------------------------------------

    def handle_pad(self, note, pressed):
        for layout, rows in LAYOUT_NOTES.items():
            for row, first in enumerate(rows):
                if first <= note < first + 8:
                    col = note - first
                    break
            else:
                continue
            break
        else:
            return
        if layout != self.pad_layout:
            self.pad_layout = layout
            self.refresh()

        if layout == LAYOUT_PATTERNS:
            if pressed:
                self.phrase_row = row
                midi_chan = self.get_filtered_midi_chan_by_index(col + self.scroll_h)
                if midi_chan is not None:
                    self.zynseq.libseq.togglePlayState(self.zynseq.scene, row + self.scroll_v, midi_chan)
            return

        now = time()
        key = ("pad", note)
        if pressed:
            self.pressed[key] = now
            return
        t0 = self.pressed.pop(key, None)
        if t0 is None:
            return
        hold = now - t0 >= HOLD_TIME
        if row == 0:
            self.select_strip(col, presets=hold)
        else:
            short, bold, _ = PAD_ACTIONS[col]
            self.state_manager.send_cuia(bold if hold and bold else short)

    # --------------------------------------------------------------------------
    # MIDI input
    # --------------------------------------------------------------------------

    def midi_event(self, ev):
        try:
            if len(ev) < 3 or ev[0] >= 0xF0:
                return True
            evtype = ev[0] >> 4
            chan = ev[0] & 0x0F
            d1 = ev[1] & 0x7F
            d2 = ev[2] & 0x7F

            if evtype in (0x8, 0x9):
                if d1 == 0x0C and chan == 15:       # DAW mode on/off acknowledgement
                    self.daw_mode = evtype == 0x9 and d2 > 0
                    if self.daw_mode:
                        self.update_leds()
                else:                               # pads: notes on channel 1
                    self.handle_pad(d1, evtype == 0x9 and d2 > 0)
            elif evtype == 0xB:
                self.daw_mode = True
                if d1 == CC_SHIFT:
                    self.shift = d2 > 0
                elif chan == 15 and d1 == CC_PAD_LAYOUT:
                    if d2 != self.pad_layout:
                        self.pad_layout = d2
                        self.pressed.clear()
                        self.refresh()
                elif chan == 15 and d1 in (CC_POT_LAYOUT, CC_FADER_LAYOUT):
                    pass
                elif chan == 15 and CC_POT_FIRST <= d1 < CC_POT_FIRST + 8:
                    self.handle_pot(d1 - CC_POT_FIRST, d2)
                elif chan == 15 and CC_FADER_FIRST <= d1 <= CC_FADER_FIRST + 8:
                    self.set_fader(d1 - CC_FADER_FIRST, d2)
                else:
                    self.handle_button(d1, d2)
        except Exception as e:
            logging.error(f"FLkey DAW event {bytes(ev).hex()}: {e}")
        return True
