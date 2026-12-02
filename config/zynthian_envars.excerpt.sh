# Relevant lines from /zynthian/config/zynthian_envars.sh on the Pi (not the full file).
# After editing that file: `touch /zynthian_update_sys && reboot`
# (regenerates /boot/firmware/config.txt, cmdline.txt and /etc/systemd/system/jack2.service).

# Waveshare PCM5122 DAC HAT -> appears as card "IQaudIODAC"
export SOUNDCARD_NAME="IQAudio DAC+"
export SOUNDCARD_CONFIG="dtoverlay=iqaudio-dacplus"
export SOUNDCARD_MIXER=""
export JACKD_OPTIONS="-P 70 -s -S -d alsa -d hw:IQaudIODAC -r 48000 -p 128 -n 2 -o 2 -X raw"

# Freenove 5" DSI touchscreen: auto-detected by vc4-kms-v3d
export DISPLAY_NAME="Generic HDMI Display"
export DISPLAY_CONFIG="dtoverlay=vc4-kms-v3d"
export ZYNTHIAN_WIRING_LAYOUT="TOUCH_ONLY"

# Kernel command line additions (cmdline.txt is regenerated, so put them here).
# Ignore the FLkey's mass-storage ("Easy Start") interface.
export ZYNTHIAN_CUSTOM_BOOT_CMDLINE="usb-storage.quirks=1235:013f:i"

# Touchscreen is the UI now; VNC off saves RAM/CPU.
export ZYNTHIAN_VNCSERVER_ENABLED="0"

# Needed so the FLkey driver is re-attached after unplug/replug (state stores the driver).
export ZYNTHIAN_UI_RESTORE_LAST_STATE="1"
