# alaskeyboard - split keyboard firmware (KMK / CircuitPython)
#
# Schematic: alaskeyboard.kicad_sch "Split keyboard" (Raspberry Pi Pico per half,
# 6x6 matrix = 36 keys, SK6803 MINI-E per-key RGB, EC11 encoder, TRRS split,
# SSD1306 OLED on J1, Pimoroni Trackball breakout on J3).
#
# Install (both halves):
#   1. Flash CircuitPython 9.x for Raspberry Pi Pico.
#   2. Copy the 'kmk/' folder from github.com/KMKfw/kmk_firmware into lib/ on
#      CIRCUITPY. The trackball module also needs 'adafruit_pixelbuf' (from the
#      Adafruit CircuitPython bundle).
#   3. Copy this file as main.py onto CIRCUITPY.
#   4. EE-hands: rename the left half's CIRCUITPY drive to CIRCUITPYL and the
#      right half's to CIRCUITPYR, or hard-set SPLIT_SIDE below. The USB-connected
#      half is treated as the target (left) by default.
#   5. Optional libs on CIRCUITPY/lib for the OLED: adafruit_ssd1306.mpy,
#      adafruit_display_text/, adafruit_register/, adafruit_bus_device/.
#
# CONFIRMED FROM SCHEMATIC:
#   Col1..Col6  -> GP1..GP6   (Pico pins 2,4,5,6,7,9)
#   Row1..Row6  -> GP7..GP12  (Pico pins 10,11,12,14,15,16)
#   LED chain   -> GP18 through the SN74AHCT1G125 buffer (36x SK6803 MINI-E)
#   Trackball   -> J3 1x5 on I2C1 (Pimoroni Trackball, addr 0x0A)
#   OLED        -> J1 1x4 on I2C0 (SSD1306, addr 0x3C)
#   Split       -> J2 MJ-4PP-9 TRRS jack, UART (VCC/GND/TX/RX)
#
# NOTE ON THE SCHEMATIC LABELS: the schematic puts "SCL2" on GP14 and "SDA2" on
# GP15 (and "SCL" on GP16, "SDA" on GP17), but on the RP2040 GP14=I2C1-SDA,
# GP15=I2C1-SCL, GP16=I2C0-SDA, GP17=I2C0-SCL. Wire the breakout modules' SDA
# to GP14/GP16 and SCL to GP15/GP17 as this code assumes, or the hardware I2C
# peripherals will not work.
#
# ASSUMED (ENCA/ENCB and RX/TX have no visible Pico pin labels in the PDF):
#   Encoder A/B/button -> GP26/GP27/GP28
#   Split UART         -> TX=GP0 (right half), TX=GP13 (left half)
#                         straight-through TRRS: GP0<->GP0, GP13<->GP13
# Adjust these constants if your wiring differs.

import board

from kmk.kmk_keyboard import KMKKeyboard
from kmk.keys import KC
from kmk.scanners import DiodeOrientation
from kmk.modules.split import Split, SplitSide, SplitType
from kmk.modules.encoder import EncoderHandler
from kmk.modules.mouse import Mouse
from kmk.extensions.RGB import RGB

# ----------------------------- configuration ------------------------------

SPLIT_SIDE = None  # None = EE hands (drive name ...L/...R + USB = target)
# SPLIT_SIDE = SplitSide.LEFT  # <- hard-set if not renaming the drives

COL_PINS = (
    board.GP1, board.GP2, board.GP3,
    board.GP4, board.GP5, board.GP6,
)
ROW_PINS = (
    board.GP7, board.GP8, board.GP9,
    board.GP10, board.GP11, board.GP12,
)

UART_PIN_TX_RIGHT = board.GP0    # right half transmit (assumed)
UART_PIN_TX_LEFT = board.GP13    # left half transmit (assumed)

ENCA_PIN = board.GP26            # assumed
ENCB_PIN = board.GP27            # assumed
ENC_BTN_PIN = board.GP28         # assumed

LED_DATA_PIN = board.GP18        # confirmed (through SN74AHCT1G125)
NUM_LEDS = 36

TRACKBALL_SDA = board.GP14       # hardware I2C1 SDA (schematic label "SCL2")
TRACKBALL_SCL = board.GP15       # hardware I2C1 SCL (schematic label "SDA2")
TRACKBALL_ADDRESS = 0x0A

OLED_SDA = board.GP16            # hardware I2C0 SDA (schematic label "SCL")
OLED_SCL = board.GP17            # hardware I2C0 SCL (schematic label "SDA")
OLED_ADDRESS = 0x3C

# ------------------------------- keyboard ---------------------------------

keyboard = KMKKeyboard()
keyboard.col_pins = COL_PINS
keyboard.row_pins = ROW_PINS
keyboard.diode_orientation = DiodeOrientation.COL2ROW

keyboard.modules.append(Mouse())

# ------------------------------- split ------------------------------------

# With the default uart_flip, the target (USB) half transmits on data_pin2 and
# listens on data_pin, the remote half the other way around. A straight-through
# TRRS cable therefore pairs GP0<->GP0 and GP13<->GP13.
split = Split(
    split_side=SPLIT_SIDE,
    split_type=SplitType.UART,
    split_target_left=True,
    uart_interval=20,
    data_pin=UART_PIN_TX_RIGHT,
    data_pin2=UART_PIN_TX_LEFT,
)
keyboard.modules.append(split)

# ------------------------------ encoder -----------------------------------
# map[layer][encoder] = (counter-clockwise, clockwise, button press)

encoder_handler = EncoderHandler()
encoder_handler.pins = ((ENCA_PIN, ENCB_PIN, ENC_BTN_PIN, False),)
encoder_handler.map = (
    ((KC.VOLD, KC.VOLU, KC.MUTE),),          # layer 0: volume
    ((KC.MW_LEFT, KC.MW_RIGHT, KC.MBTN3),),  # layer 1: scroll wheel
    ((KC.LEFT, KC.RIGHT, KC.ENT),),          # layer 2: navigation
)
keyboard.modules.append(encoder_handler)

# ------------------------------- RGB --------------------------------------

rgb = RGB(
    pixel_pin=LED_DATA_PIN,
    num_pixels=NUM_LEDS,
    val_default=60,
    val_limit=100,
)
keyboard.extensions.append(rgb)



def _i2c_bus(scl, sda):
    import busio
    return busio.I2C(scl, sda)


def _i2c_has(bus, address):
    while not bus.try_lock():
        pass
    try:
        return address in bus.scan()
    finally:
        bus.unlock()


try:
    from kmk.modules.pimoroni_trackball import (
        PointingHandler,
        ScrollHandler,
        Trackball,
        TrackballMode,
    )

    tb_i2c = _i2c_bus(TRACKBALL_SCL, TRACKBALL_SDA)
    if _i2c_has(tb_i2c, TRACKBALL_ADDRESS):
        keyboard.modules.append(
            Trackball(
                tb_i2c,
                mode=TrackballMode.MOUSE_MODE,
                handlers=[PointingHandler(), ScrollHandler()],
            )
        )
    else:
        from kmk.keys import make_key
        make_key(names=('TB_MODE',))  
except Exception as e:
    print('trackball not attached:', e)
    from kmk.keys import make_key
    make_key(names=('TB_MODE',))



try:
    import displayio
    import terminalio
    import adafruit_ssd1306
    from adafruit_display_text import label

    oled_i2c = _i2c_bus(OLED_SCL, OLED_SDA)
    if _i2c_has(oled_i2c, OLED_ADDRESS):
        displayio.release_displays()
        oled = adafruit_ssd1306.SSD1306_I2C(128, 32, oled_i2c, addr=OLED_ADDRESS)

        title = label.Label(terminalio.FONT, text='alaskeyboard', x=0, y=4)
        layer_text = label.Label(terminalio.FONT, text='layer 0', x=0, y=16)

        root = displayio.Group()
        root.append(title)
        root.append(layer_text)
        oled.root_group = root

        class OledLayerStatus:
            def during_bootup(self, keyboard):
                return

            def before_matrix_scan(self, keyboard):
                return

            def after_matrix_scan(self, keyboard):
                layer = keyboard.active_layers[0]
                if layer_text.text != f'layer {layer}':
                    layer_text.text = f'layer {layer}'
                return

            def before_hid_send(self, keyboard):
                return

            def after_hid_send(self, keyboard):
                return

            def on_powersave_enable(self, keyboard):
                return

            def on_powersave_disable(self, keyboard):
                return

        keyboard.modules.append(OledLayerStatus())
except Exception as e:
    print('oled not attached:', e)



keyboard.keymap = [

    [
        KC.ESC,   KC.Q,     KC.W,    KC.E,     KC.R,    KC.T,
        KC.Y,     KC.U,     KC.I,    KC.O,     KC.P,    KC.BSPC,

        KC.TAB,   KC.A,     KC.S,    KC.D,     KC.F,    KC.G,
        KC.H,     KC.J,     KC.K,    KC.L,     KC.SCLN, KC.QUOT,

        KC.LSFT,  KC.Z,     KC.X,    KC.C,     KC.V,    KC.B,
        KC.N,     KC.M,     KC.COMM, KC.DOT,   KC.SLSH, KC.RSFT,

        KC.LCTL,  KC.LALT,  KC.LGUI, KC.MO(1), KC.SPC,  KC.ENT,
        KC.ENT,   KC.MO(2), KC.RGUI, KC.RALT,  KC.BSLS, KC.RCTL,

        KC.F1,    KC.F2,    KC.F3,   KC.F4,    KC.F5,   KC.F6,
        KC.F7,    KC.F8,    KC.F9,   KC.F10,   KC.F11,  KC.F12,

        KC.GRV,   KC.N1,    KC.N2,   KC.N3,    KC.N4,   KC.N5,
        KC.N6,    KC.N7,    KC.N8,   KC.N9,    KC.N0,   KC.DEL,
    ],

    [
        KC.TILD,  KC.EXLM,  KC.AT,   KC.HASH,  KC.DLR,  KC.PERC,
        KC.CIRC,  KC.AMPR,  KC.ASTR, KC.LPRN,  KC.RPRN, KC.DEL,

        KC.TRNS,  KC.LBRC,  KC.RBRC, KC.MINS,  KC.EQL,  KC.UNDS,
        KC.PLUS,  KC.LCBR,  KC.RCBR, KC.SCLN,  KC.COLN, KC.DQUO,

        KC.LSFT,  KC.PIPE,  KC.BSLS, KC.LABK,  KC.RABK, KC.QUES,
        KC.TRNS,  KC.TRNS,  KC.LT,   KC.GT,    KC.SLSH, KC.RSFT,

        KC.TRNS,  KC.TRNS,  KC.TRNS, KC.TRNS,  KC.TRNS, KC.ENT,
        KC.ENT,   KC.TRNS,  KC.TRNS, KC.TRNS,  KC.TRNS, KC.RCTL,

        KC.F13,   KC.F14,   KC.F15,  KC.F16,   KC.F17,  KC.F18,
        KC.F19,   KC.F20,   KC.F21,  KC.F22,   KC.F23,  KC.F24,

        KC.TRNS,  KC.TRNS,  KC.TRNS, KC.TRNS,  KC.TRNS, KC.TRNS,
        KC.TRNS,  KC.TRNS,  KC.TRNS, KC.TRNS,  KC.TRNS, KC.TRNS,
    ],

    [
        KC.PWR,   KC.SLEP,  KC.TRNS, KC.TRNS,  KC.TRNS, KC.TRNS,
        KC.TRNS,  KC.TRNS,  KC.TRNS, KC.TRNS,  KC.TRNS, KC.TRNS,

        KC.TRNS,  KC.MW_LEFT, KC.MW_UP, KC.MW_DOWN, KC.MW_RIGHT, KC.TRNS,
        KC.TRNS,  KC.HOME,  KC.PGUP, KC.PGDN,  KC.END,  KC.DEL,

        KC.LSFT,  KC.MBTN1, KC.MBTN2, KC.MBTN3, KC.TRNS, KC.TRNS,
        KC.TRNS,  KC.LEFT,  KC.UP,   KC.DOWN,  KC.RIGHT, KC.RSFT,

        KC.TRNS,  KC.TRNS,  KC.TRNS, KC.TRNS,  KC.TRNS, KC.ENT,
        KC.ENT,   KC.TRNS,  KC.TRNS, KC.TRNS,  KC.TRNS, KC.RCTL,

        KC.RGB_TOG, KC.RGB_HUI, KC.RGB_HUD, KC.RGB_SAI, KC.RGB_SAD, KC.RGB_VAI,
        KC.RGB_VAD, KC.TRNS,  KC.TRNS, KC.TRNS,  KC.TRNS, KC.TRNS,

        KC.TB_MODE, KC.TRNS, KC.TRNS, KC.TRNS,  KC.TRNS, KC.TRNS,
        KC.TRNS,  KC.TRNS,  KC.TRNS, KC.TRNS,  KC.TRNS, KC.TRNS,
    ],
]

if __name__ == '__main__':
    keyboard.go()