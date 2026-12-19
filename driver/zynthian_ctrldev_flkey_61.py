#!/usr/bin/python3
# -*- coding: utf-8 -*-
# ******************************************************************************
# Zynthian control device driver for Novation FLkey 61 (standalone / MIDI port)
#
# Uses the FLkey's normal MIDI port ("FLkey 61 IN 1"). The DAW port ("FLkey 61 IN 2")
# is handled by zynthian_ctrldev_flkey_61_daw, which this driver loads and which puts
# the FLkey in DAW mode: the buttons then arrive there, and the button map below only
# applies if DAW mode isn't active.
# Only MIDI channel 16 (the FLkey's buttons) is unrouted from chains, so keys,
# pads, wheels and knobs keep playing/controlling the synths as usual.
#
# Button map (CC on channel 16, value 127 = press, 0 = release):
#   Channel Rack Up   CC104 -> ARROW_UP
#   Channel Rack Down CC105 -> ARROW_DOWN
#   Mixer Left        CC52  -> BACK
#   Mixer Right       CC51  -> SELECT (hold >0.5s = bold select / options)
#   Preset Up         CC106 -> previous preset of active chain
#   Preset Down       CC107 -> next preset of active chain
#   Score Log         CC118 -> main MENU
#   Record            CC117 -> TOGGLE_RECORD (audio recorder)
#   Shift+Quantise    CC74  -> mixer screen
#   Shift+Metronome   CC75  -> tempo screen
#   Shift+Undo        CC76  -> ALL_NOTES_OFF (panic)
#   Shift+Redo        CC77  -> chain control screen (current synth's parameters)
# Knobs 1-4 (CC21-24, channel 1) -> the 4 on-screen controllers. On a synth's
# parameter page the value is set directly (the GUI's own ZYNPOT_ABS is ignored in
# the touch-only "select" mode and waits for pickup); elsewhere ZYNPOT_ABS is sent.
# Knobs 5-8 are left alone so they can be MIDI-learned to anything.
#
# Faders (FLkey "Fader Custom" mode: Shift + the Custom fader-mode button) send
# CC71-79 on channel 1, which would reach the synths. The driver installs a
# zynmidirouter filter map (same as the rule "MAP CH#0 CC#71:79 => CH#15 CC#81:89")
# so they are moved to channel 16 before routing, and re-installs it whenever
# Zynthian reloads its MIDI filter (snapshots carry their own, usually empty, rules).
# (CC74-77 on ch16 are already the Shift functions, hence 81-89.)
#   Faders 1-8   CC81-88 -> level of mixer strips 1-8 (chains in screen order)
#   Master fader CC89    -> main output level
# Fader buttons (toggle buttons, CC11-19 on channel 1; CC11 = Expression would
# silence synths) are remapped the same way to CC91-99 on channel 16:
#   Fader buttons 1-8 CC91-98 -> toggle mute of mixer strips 1-8
#   Master button     CC99    -> toggle mute of the main output
#
# Local addition (not part of upstream Zynthian). Backup copy kept in
# /zynthian/config/local-patches/.
# ******************************************************************************

import logging
from time import time

from zyngine.ctrldev.zynthian_ctrldev_base import zynthian_ctrldev_base
from zyncoder.zyncore import lib_zyncore
from zyngui import zynthian_gui_config


class zynthian_ctrldev_flkey_61(zynthian_ctrldev_base):

    dev_ids = ["FLkey 61 IN 1"]
    driver_name = "FLkey 61"
    driver_description = "Novation FLkey 61 (standalone): navigation buttons, presets, knobs 1-4 -> on-screen controls"

    # Unroute only MIDI channel 16 (bit 15) from chains: FLkey buttons live there.
    unroute_from_chains = 0b1000000000000000

    BUTTON_CH = 15          # MIDI channel 16 (0-based)
    KNOB_CH = 0             # MIDI channel 1
    SELECT_HOLD = 0.5       # seconds for a "bold" select

    BUTTON_CUIA = {
        104: "ARROW_UP",
        105: "ARROW_DOWN",
        52: "BACK",
        118: "MENU",
        117: "TOGGLE_RECORD",
        74: "SCREEN_MIXER",
        75: "TEMPO",
        76: "ALL_NOTES_OFF",
        77: "CHAIN_CONTROL",
    }
    # Shift functions also fire the shared button's CC right after; ignore those.
    SHIFT_COMPANION = {76: 118, 77: 117}

    def __init__(self, state_manager, idev_in, idev_out=None):
        super().__init__(state_manager, idev_in, idev_out)
        self.select_pressed_at = None
        self.suppress = {}          # ccnum -> suppress-until timestamp
        self._orig_init_midi_filter = None
        self._daw = None
        self._daw_retry_at = 0

    # The FLkey's second port ("FLkey 61 IN 2") is driven by the DAW-mode driver.
    # Saved states made before that driver existed record "no driver" for the
    # port, so it wouldn't load by itself: load it from here.
    DAW_DRIVER = "zynthian_ctrldev_flkey_61_daw"
    DAW_DEV_ID = "FLkey 61 IN 2"

    def get_daw(self):
        """The DAW-mode driver instance, loading it if needed (None if unavailable)"""
        mgr = self.state_manager.ctrldev_manager
        daw = self._daw
        if daw is not None and daw.enabled and mgr.drivers.get(daw.idev) is daw:
            return daw
        self._daw = None
        for drv in list(mgr.drivers.values()):
            if type(drv).__name__ == self.DAW_DRIVER:
                self._daw = drv
                return drv
        now = time()
        if now >= self._daw_retry_at:
            self._daw_retry_at = now + 3
            try:
                import zynautoconnect
                for izmip in range(zynautoconnect.max_num_devs):
                    if zynautoconnect.get_midi_in_devid(izmip) == self.DAW_DEV_ID:
                        mgr.load_driver(izmip, self.DAW_DRIVER)
                        self._daw = mgr.drivers.get(izmip)
                        break
            except Exception as e:
                logging.error(f"FLkey: can't load the DAW-mode driver: {e}")
        return self._daw

    def init(self):
        super().init()
        self.get_daw()
        self.apply_fader_map()
        # Re-apply after Zynthian rebuilds its MIDI filter (e.g. on snapshot load)
        sm = self.state_manager
        if self._orig_init_midi_filter is None:
            self._orig_init_midi_filter = sm.init_midi_filter

            def init_midi_filter_with_faders():
                self._orig_init_midi_filter()
                self.apply_fader_map()
            sm.init_midi_filter = init_midi_filter_with_faders

    def end(self):
        if self._orig_init_midi_filter is not None:
            self.state_manager.init_midi_filter = self._orig_init_midi_filter
            self._orig_init_midi_filter = None
        for i in range(9):
            lib_zyncore.del_midi_filter_cc_map(self.KNOB_CH, 71 + i)
            lib_zyncore.del_midi_filter_cc_map(self.KNOB_CH, 11 + i)
        super().end()

    def apply_fader_map(self):
        for i in range(9):
            lib_zyncore.set_midi_filter_cc_map(self.KNOB_CH, 71 + i, self.BUTTON_CH, self.FADER_FIRST + i)
            lib_zyncore.set_midi_filter_cc_map(self.KNOB_CH, 11 + i, self.BUTTON_CH, self.MUTE_FIRST + i)

    def midi_event(self, ev):
        if len(ev) < 3:
            return False
        evtype = (ev[0] >> 4) & 0x0F
        chan = ev[0] & 0x0F
        if evtype != 0xB:
            return False            # notes, pitch bend, aftertouch, clock: untouched
        ccnum = ev[1] & 0x7F
        ccval = ev[2] & 0x7F

        daw = self.get_daw()
        if chan == self.BUTTON_CH:
            if daw and daw.daw_mode and ccnum < self.FADER_FIRST:
                return True         # in DAW mode the buttons are handled on the DAW port
            try:
                self.handle_button(ccnum, ccval)
            except Exception as e:
                logging.error(f"FLkey button CC{ccnum}: {e}")
            return True

        if chan == self.KNOB_CH and 21 <= ccnum <= 24:
            # Absolute knob -> on-screen controller 0..3. Also still reaches the
            # synth as CC21-24 (normally unassigned CCs), which is harmless.
            try:
                if daw:
                    daw.handle_pot(ccnum - 21, ccval, display=False)
                elif not self.set_screen_param(ccnum - 21, ccval / 127.0):
                    self.state_manager.send_cuia("ZYNPOT_ABS", [ccnum - 21, ccval / 127.0])
            except Exception as e:
                logging.error(f"FLkey knob CC{ccnum}: {e}")
            return False

        return False

    FADER_FIRST = 81        # CC on ch16 after the MIDI filter remap (81-88 strips, 89 main)
    MUTE_FIRST = 91         # fader buttons after the remap (91-98 strips, 99 main)

    def handle_button(self, ccnum, ccval):
        if self.FADER_FIRST <= ccnum <= self.FADER_FIRST + 8:
            self.set_fader(ccnum - self.FADER_FIRST, ccval)
            return
        if self.MUTE_FIRST <= ccnum <= self.MUTE_FIRST + 8:
            # Toggle buttons: every message (127 or 0) is one press
            self.toggle_mute(ccnum - self.MUTE_FIRST)
            return
        now = time()
        if self.suppress.get(ccnum, 0) > now:
            return
        if ccnum == 51:             # Mixer Right = SELECT (short / bold)
            if ccval > 0:
                self.select_pressed_at = now
            elif self.select_pressed_at is not None:
                held = now - self.select_pressed_at
                self.select_pressed_at = None
                self.state_manager.send_cuia("ZYNSWITCH", [3, "B" if held >= self.SELECT_HOLD else "S"])
            return
        if ccval == 0:
            return
        if ccnum in self.SHIFT_COMPANION:
            self.suppress[self.SHIFT_COMPANION[ccnum]] = now + 0.3
        if ccnum in (106, 107):
            self.step_preset(-1 if ccnum == 106 else 1)
        elif ccnum in self.BUTTON_CUIA:
            self.state_manager.send_cuia(self.BUTTON_CUIA[ccnum])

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
                    logging.info(f"FLkey: preset {idx + 1}/{n} '{proc.preset_list[idx][2]}'")
                    self.state_manager.send_cuia("REFRESH_SCREEN")
                return

    def get_strip_chain(self, idx):
        """idx 0-7 = mixer strips in screen order (main excluded), 8 = main output"""
        chains = self.chain_manager.chains
        if idx == 8:
            chain = chains.get(0)
        else:
            strips = [c for cid, c in chains.items() if cid != 0 and c.zynmixer_proc]
            chain = strips[idx] if idx < len(strips) else None
        if chain and chain.zynmixer_proc:
            return chain
        return None

    def set_fader(self, idx, ccval):
        chain = self.get_strip_chain(idx)
        if chain:
            chain.zynmixer_proc.controllers_dict["level"].set_value(ccval / 127.0)

    def toggle_mute(self, idx):
        chain = self.get_strip_chain(idx)
        if chain:
            zctrl = chain.zynmixer_proc.controllers_dict["mute"]
            zctrl.set_value(0 if zctrl.value else 1)


    def set_screen_param(self, i, val):
        """Set on-screen controller i (0-3) of a synth parameter page directly.
        Returns False if the current screen isn't a parameter page."""
        zyngui = zynthian_gui_config.zyngui
        scr = zyngui.get_current_screen_obj()
        page = getattr(scr, "subscreen", scr)
        if type(page).__name__ != "zynthian_gui_control":
            return False
        ctrls = getattr(page, "zgui_controllers", None) or []
        if i >= len(ctrls) or not ctrls[i].zctrl:
            return True     # parameter page, but no control in that slot
        zctrl = ctrls[i].zctrl
        zctrl.set_value(zctrl.value_min + val * zctrl.value_range)
        return True
