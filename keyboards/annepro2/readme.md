# Anne Pro 2 rev. C15 and C18 QMK firmware

An ANSI-layout 60% keyboard featuring Bluetooth support and per-key RGB lighting.

* Keyboard Maintainer: [bwisn](https://github.com/bwisn)
* Hardware Supported: Anne Pro 2, [C15](c15/) and [C18](c18/) versions
* Hardware Availability: [annepro.net](https://www.annepro.net/), [Hexcore](https://www.hexcore.xyz/annepro2)

## How to compile

After setting up your build environment, you can compile the Anne Pro 2 C18 default keymap by using:

    make annepro2/c18:default

If you want to compile the Anne Pro 2 C15 default keymap use:

    make annepro2/c15:default

## Host-side tests

    bash keyboards/annepro2/tests/run.sh

builds the keyboard's source files for the host against fake hardware and runs the checks in `tests/` (it needs Linux on x86-64 with bash, gcc and python3; see `tests/README.md`). They cover the logic only: the two other MCUs and the hardware are faked, so a test on the keyboard is still needed. The same script runs in CI (`.github/workflows/annepro2.yml`, on every push to `master`, every pull request and by hand, with `AP2_TEST_WERROR=1`).

## Bluetooth and battery options

Define these in the `config.h` of your keymap (`keymaps/kazmir_bo/config.h` is an example). To try one without a keymap of your own, pass it on the command line, for example `make annepro2/c18:default EXTRAFLAGS=-DAP2_BT_SWITCH`.

| Option | Effect |
|---|---|
| `AP2_BLE_SLOT_TAP_HOLD` | The Bluetooth keys `KC_AP2_BT1` to `KC_AP2_BT4` work as in the stock firmware: a short press connects to the paired device, holding the key for `AP2_BLE_SLOT_HOLD_MS` starts pairing. The keystrokes keep going where they went (a USB host keeps working while nothing has paired); when the new host connects and no USB host is in use, they move to Bluetooth by themselves. The stock firmware waits 5 s; the default here is 500 ms, set `AP2_BLE_SLOT_HOLD_MS` to 5000 for the stock timing. Without the option the first press starts pairing and a second press on the same slot connects. |
| `AP2_BT_SWITCH` | Follows the Bluetooth switch on the bottom of the keyboard, as the stock firmware does: `AP2_BT_SWITCH_PIN` (default `C10`, read with a pull-down) high selects USB, low selects Bluetooth. Unlike the stock firmware, which applies the level at every reading, only a change of the switch, stable for `AP2_BT_SWITCH_DEBOUNCE_MS` (50), selects the output, so `KC_AP2_USB` and the Bluetooth keys still work in between. Checked on a C18: off selects USB, on selects Bluetooth. On a board without the switch the pin reads low and the keyboard would type over Bluetooth, so leave the option off unless your keyboard has the switch. |
| `AP2_BLE_CONNECT_TIMEOUT_MS`, `AP2_BLE_PAIR_TIMEOUT_MS` | The Bluetooth MCU reports neither the end of its advertising nor a disconnect. When a short press of a slot key moved the keystrokes from a USB host to Bluetooth and no host has connected after `AP2_BLE_CONNECT_TIMEOUT_MS` (default 6000, 0 turns it off), they go back to the USB host; another press before a host has connected starts that time again, and holding a slot key meanwhile gives them back to the USB host at once. Turning the Bluetooth switch on meanwhile cancels the way back: the keystrokes stay on Bluetooth. The pairing state started by holding a slot key expires after `AP2_BLE_PAIR_TIMEOUT_MS` (default 60000), so that a later connection does not move the keystrokes by itself. Both are at most 65535. |
| `AP2_BLE_UNPAIR_HOLD_MS` | How long `KC_AP2_BT_UNPAIR` has to be held before it deletes the bonds (default 3000, at most 65535); 0 acts on the press. |
| `AP2_BLE_HANDSHAKE_TRIES`, `AP2_BLE_HANDSHAKE_SLOW_MS` | How many quick wake-up and version requests, the wake-up frame sent at start included, are sent while the Bluetooth MCU has not reported its version (default 24, at most 255); after them the request is repeated every `AP2_BLE_HANDSHAKE_SLOW_MS` (default 5000, at most 65535) until it answers, so a Bluetooth MCU that starts late is still reached; one that restarts later reports its version by itself, and gets the serial number and the battery level again. `annepro2_ble_is_ready()` and `annepro2_ble_version()` expose the result. A frame from the Bluetooth MCU that stops arriving is dropped after `AP2_BLE_RX_TIMEOUT_MS` (default 100); a frame that lost a byte is recognised by the sync byte of the next one, and frames the Bluetooth MCU only forwards are skipped. |
| `AP2_BLE_BATTERY` | C18 only. Reads the battery on PA7 and sends it to the Bluetooth MCU, so that the host can show the battery level; enables the `KC_AP2_BATT` key. Tuning: `AP2_BATTERY_INTERVAL_MS` (60000), `AP2_BATTERY_SHOW_MS` (3000), `AP2_BATTERY_SCALE_NUM` (at most 1048832) and `AP2_BATTERY_SCALE_DEN` (calibration, default 1:1). `AP2_BATTERY_EMPTY_MV` (3200) is the voltage below which 0 % is shown; readings between it and 3.6 V are stretched, the curve above 3.6 V is unchanged, and 3400 or more turns the correction off. The Bluetooth MCU only lowers the level it reports until it restarts, so the highest of the last `AP2_BATTERY_HISTORY` readings (default 5, at most 255) is sent, which keeps a short voltage drop off the host. After start the readings are taken every `AP2_BATTERY_FILL_MS` (2000) and the first level is sent once the history is full; a new connection, and every version report of the Bluetooth MCU (it has restarted, its level starts at 100 % again), get the current level again. |
| `AP2_BLE_SERIAL` | C18 only. Sends the UDID of the stock device record (flash `0x3E00`) to the Bluetooth MCU as its DIS Serial Number, as 32 upper-case hex digits, after every version report of the Bluetooth MCU. Without it the host sees the default serial `0123456789ABCDEF0123456789ABCDEF`; the stock firmware tries the same, but the Bluetooth MCU rejects its frame. Nothing is sent if the record is blank. |
| `AP2_BLE_MOUSE` | Sends mouse reports (mouse keys) to the Bluetooth MCU as `60 04` frames: buttons, x, y, wheel, pan. The stock BLE 2.05 has no mouse report and drops them, so over Bluetooth the mouse works only with a BLE firmware patched by `tools/ble_mouse_patch.py` (`docs/07-port-qmk-i-narzedzia.md` §7). Needs 8-bit mouse reports (no `MOUSE_EXTENDED_REPORT` or `WHEEL_EXTENDED_REPORT`). |
| `AP2_AWAKE_SCAN_MS`, `AP2_IDLE_SCAN_MS`, `AP2_IDLE_AFTER_MS` | The wait after each matrix scan when no USB host is on, or a sleeping one while the keystrokes go to Bluetooth (see the paragraph on scanning below): `AP2_AWAKE_SCAN_MS` (default 1, 0 scans at full speed) while a key was pressed or released within the last `AP2_IDLE_AFTER_MS` (default 10000), a key is held or the LEDs are lit, `AP2_IDLE_SCAN_MS` (default 10) otherwise; `AP2_IDLE_SCAN_MS` 0 turns both waits off. |

`KC_AP2_BATT` shows the battery level on the number row for a few seconds (one key per 10 %, green from 50 %, yellow from 20 %, red below); pressing it again hides the indicator. It shows the level sent to the host, on the curve of the Bluetooth MCU (100 % from 4.15 V, linear between the steps); before the first level is sent (about 10 s after start, or 8 s after the Bluetooth MCU answers if it answers later than 2 s after start) it shows the highest reading so far. The keys are written one at a time as the LED UART has room. It does nothing unless `AP2_BLE_BATTERY` is defined.

`KC_AP2_BT_UNPAIR` deletes the bonds of all four slots, not only of the current one, after being held for `AP2_BLE_UNPAIR_HOLD_MS`; the key blinks red when it has acted. It also ends the link to a connected host: the Bluetooth MCU deletes the bonds only once that link is gone. Pairing a slot again replaces only the bond of that slot.

After a disconnect the Bluetooth MCU does not advertise on its own: the next key press makes it advertise again (5 s for its bonded hosts, 60 s without bonds), and a short press of a slot key reconnects that slot.

Keys typed while no Bluetooth host is connected are queued by the Bluetooth MCU; whether they reach a host that connects later, also after the keystrokes went back to USB, has not been established.

The keyboard builds with `NO_USB_STARTUP_CHECK`, so a sleeping USB host (for example one that only charges the keyboard) no longer stops typing over Bluetooth. While the keystrokes go to USB and a host that had configured the keyboard sleeps, the keyboard powers down as before (LEDs off with `RGB_MATRIX_SLEEP`, a scan every 17 ms). Every key keeps working: a report that presses something wakes the host (if it allows remote wakeup) and is lost, as in QMK, while a key that sends nothing, such as Fn, a layer key or a Bluetooth slot, wakes nothing, so a slot key switches to Bluetooth while the host sleeps on. The keyboard cannot tell a sleeping host from an unplugged cable, so a host that does not resume within `AP2_USB_WAKE_TIMEOUT_MS` (2000) of such a report, also one that does not allow remote wakeup, is taken as gone: the power down ends until the USB bus changes state, and a host that pairs over Bluetooth then gets the keystrokes. The wakeup is still signalled for every key that presses something, and every 500 ms while such a key is held, so a host that missed a signal can still be woken from the keyboard (provided the USB peripheral ends its resume request by itself, which has not been established). A sleeping USB host still counts as in use otherwise, so pairing a phone while it sleeps does not take the keystrokes away from it. The same holds for a cable that is pulled after a host had configured the keyboard, if the USB peripheral reports that as a suspend (not established): until a key that presses something has gone to USB for `AP2_USB_WAKE_TIMEOUT_MS`, or the cable is plugged in again, a newly paired host does not get the keystrokes by itself, and a short press of a slot key that finds no host falls back to USB after `AP2_BLE_CONNECT_TIMEOUT_MS`. A short press of the slot key again, or the Bluetooth switch, moves them to Bluetooth. A USB host that wakes up while the keystrokes go to Bluetooth no longer drops the keys and modifiers held on Bluetooth.

With `RGB_MATRIX_ENABLE` the driver sends a row to the LED MCU only when its colours change, and only when the whole message fits in the LED UART queue, keeping `AP2_LED_TX_RESERVE` (48) bytes free for short commands; the other rows follow as the UART frees up. The matrix scan therefore never waits for the LED UART. A row that ends a frame as it was last sent is not sent again, also when an indicator paints over the effect in every frame. A static effect sends nothing after its first frame apart from one row every `AP2_LED_REFRESH_MS` (200) while the LEDs are on, which repairs a lost message; an animated one updates every row with each frame, 25 times per second with the 40 ms `led_flush_limit` of this keyboard. The LED MCU is switched off whenever rgb_matrix shows nothing: disabled, dark while the USB host sleeps (`RGB_MATRIX_SLEEP`) or past `RGB_MATRIX_TIMEOUT`. While it is on, the keyboard sends it the manual-mode command (`30 01`) every `AP2_LED_CHECK_MS` (1000), which the LED MCU answers with its status; an LED MCU that restarted reports its matrix off and is set up again: switched on, in manual mode, with every row, the sticky keys and the layer colour of the keymap. The first check after start (or after the LEDs are first lit) repeats that whole setup once instead, so that an LED MCU that started late ends up set up too. A status cannot tell a restarted LED MCU whose matrix a sticky key (the Caps Lock indicator, the battery indicator) switched on from a working one, because it then shows only the sticky keys: after a restart followed by such a key before the next check, only the sticky keys stay lit until the LEDs are next switched on (or, if it was only the battery indicator, until the indicator goes out); after a restart while the LEDs are dark, the LEDs come back when they are switched on, but the Caps Lock indicator stays off until Caps Lock changes. The LED MCU must run the open Shine firmware (OpenAnnePro/AnnePro2-Shine, flashed with `annepro2_tools` to the LED target); with the stock LED firmware no LED command of this keyboard code has an effect.

The LED keys (`KC_AP_LED_*`, `KC_AP_RGB_TOG`) clear the mask so that their effect shows, then call `layer_state_set_kb()`, so a layer colour set in `layer_state_set_user()` stays while its layer is held.

`KC_AP_LED_NEXT_INTENSITY` (`FN2` + `7` in `kazmir_bo`) steps the dimmer of the LED MCU: each press takes 30 off every colour channel of what the LED MCU receives (7 steps; the eighth press gives full brightness again), on top of the rgb_matrix brightness of `KC_AP_RGB_VAD` and `KC_AP_RGB_VAI`, so mixed colours also change hue. After the press the keyboard sends every row and the sticky keys again, so the whole board, the Caps Lock key included, changes at once. The level is not stored: the LED MCU forgets it when it restarts or loses power, and the battery indicator, if it is showing, keeps its level until it disappears.

In `kazmir_bo`, `QK_BOOT` (`FN2` + `Esc`) puts all three MCUs into IAP only after `Esc`, pressed on `FN2`, has been held for 1 s (`BOOT_HOLD_MS` in `keymap.c`); only `Esc` has to stay down for the second, `FN2` may be released; a short press does nothing. Holding `Esc` while plugging in the cable is unchanged.

With no USB host in use (on battery, on a charger, or a sleeping USB host while the keystrokes go to Bluetooth) the keyboard waits `AP2_AWAKE_SCAN_MS` (1) millisecond after each scan, so that the MCU sleeps between scans (`wait_us()` of the matrix polls a timer and does not sleep); 0 scans at full speed. With no key pressed or released for `AP2_IDLE_AFTER_MS` (10000), no key held and the LEDs dark, it scans every `AP2_IDLE_SCAN_MS` (10) milliseconds instead; the first key after the pause is seen at most that much later. Set `AP2_IDLE_SCAN_MS` to 0 to turn both waits off. While a USB host is on, or asleep with the keystrokes going to USB, neither wait applies.

For a Caps Lock indicator use `leds.caps_lock` in `led_update_user()`: on Bluetooth it carries the state of the Bluetooth host. It starts off on every Bluetooth connection, until the host sends its state. The `ble_capslock` variable is no longer exported.

## Installing

### Get AnnePro2 Tools

If you want the executable instead of compiling it yourself, [download it here](https://ci.codetector.org/job/OpenAnnePro/job/AnnePro2-Tools/job/master/).
Windows and Linux versions are available. Otherwise, follow the steps below:

1. Install the latest stable `rust` toolchain using [rustup](https://rustup.rs/)
1. Also install [Visual Studio Community edition](https://visualstudio.microsoft.com/downloads/)
including the C/C++ module to prevent errors while compiling
1. Download or Clone the [AnnePro2-Tools](https://github.com/OpenAnnePro/AnnePro2-Tools) project.
1. Compile the tool using
   ```bash
   cargo build --release
   ```
   The compiled tool should be in `./target/release/annepro2_tools` (below it is called `annepro2_tools`)

### Flashing the firmware

1. Put the keyboard into DFU/IAP mode by unplugging the keyboard, then holding ESC while plugging it back in.
1. Run annepro2_tools with the firmware you just built.  
   **Use the file of your revision (c15 or c18) and keymap.** `make annepro2/c18:<keymap>:flash` runs the same command (`PROGRAM_CMD` in `c18/rules.mk`).
   ```bash
   annepro2_tools --boot annepro2_c18_default.bin
   ```

If the tool can't find the keyboard please double check you have the keyboard in IAP mode.

The lighting also needs the open Shine firmware on the LED MCU (see the paragraph on `RGB_MATRIX_ENABLE` above); this build does not produce it. Build it from OpenAnnePro/AnnePro2-Shine and flash it with `annepro2_tools` to the LED target; the option that selects the target is described in the AnnePro2-Tools documentation.


See the [build environment setup](https://docs.qmk.fm/#/getting_started_build_tools) and the [make instructions](https://docs.qmk.fm/#/getting_started_make_guide) for more information. Brand new to QMK? Start with our [Complete Newbs Guide](https://docs.qmk.fm/#/newbs).
