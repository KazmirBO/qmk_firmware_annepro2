RGB_MATRIX_ENABLE = yes
EXTRAKEY_ENABLE = yes
NKRO_ENABLE = yes
LTO_ENABLE = yes
OPT = z

# Defer both edges (noise-resistant): the W switch chattered with asym_eager_defer_pk, which reports a press at once.
DEBOUNCE_TYPE = sym_defer_pk

COMMAND_ENABLE = no
CONSOLE_ENABLE = no
# Mouse keys on FN2 (keymap.c), C18 only: the C15 has almost no RAM left (config.h). Over Bluetooth they need a
# patched BLE firmware (AP2_BLE_MOUSE in config.h, docs/07-port-qmk-i-narzedzia.md section 7).
ifeq ($(strip $(KEYBOARD)), annepro2/c18)
    MOUSEKEY_ENABLE = yes
else
    MOUSEKEY_ENABLE = no
endif
SPACE_CADET_ENABLE = no
GRAVE_ESC_ENABLE = no
MAGIC_ENABLE = no
BOOTMAGIC_ENABLE = no
VIA_ENABLE = no

AUDIO_ENABLE = no
MIDI_ENABLE = no
UNICODE_ENABLE = no
UCIS_ENABLE = no
UNICODEMAP_ENABLE = no
SLEEP_LED_ENABLE = no
RGBLIGHT_ENABLE = no
BACKLIGHT_ENABLE = no
LEADER_ENABLE = no
TAP_DANCE_ENABLE = no
COMBO_ENABLE = no
STENO_ENABLE = no
KEY_LOCK_ENABLE = no

