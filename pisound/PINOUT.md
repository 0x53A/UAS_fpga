# PiSound Pinout for FPGA Interface

The Blokas PiSound is a Raspberry Pi HAT with a PCM1804 ADC and PCM5102A DAC,
communicating over I2S. This document describes the pinout for connecting it to
the Nexys 4 DDR (Artix-7) FPGA board.

## I2S Bus Configuration

The **PCM1804 ADC is the I2S bus master**. An on-board crystal oscillator
provides MCLK to the ADC, which generates BCK and LRCLK. The PCM5102A DAC is a
slave that follows those clocks. The host (RPi or FPGA) is therefore an **I2S
slave**.

- Format: standard I2S, normal polarity (`SND_SOC_DAIFMT_I2S | NB_NF`)
- Clock master: codec (`SND_SOC_DAIFMT_CBM_CFM`)
- Frame: 32 bits per channel (64 bits per frame)
- Resolution: 24-bit audio
- Supported sample rates: 48 kHz, 96 kHz, 192 kHz

Sources:
- [PiSound Audio Wiki](https://github.com/BlokasLabs/pisound-docs/wiki/audio):
  "ADC acts as the master of I2S line", "DAC acts as a slave on I2S line"
- [Kernel driver](https://github.com/BlokasLabs/pisound/blob/master/pisound-module/pisound.c):
  `dai_fmt = SND_SOC_DAIFMT_I2S | SND_SOC_DAIFMT_NB_NF | SND_SOC_DAIFMT_CBM_CFM`,
  `snd_soc_dai_set_bclk_ratio(cpu_dai, 32*2)`

## Clock Source

The PiSound has an on-board crystal oscillator providing MCLK to the PCM1804.
**GPIO 4 / GPCLK0 is NOT used** — it is marked green (available) in the
[official pinout diagram][pinout-img]. Neither the [kernel driver][driver] nor
the [device tree overlay][dt-overlay] configure GPCLK0.

The FPGA does not need to provide a master clock.

[pinout-img]: https://raw.githubusercontent.com/BlokasLabs/pisound-docs/master/docs/images/pisound-pins.png
[driver]: https://github.com/BlokasLabs/pisound/blob/master/pisound-module/pisound.c
[dt-overlay]: https://github.com/raspberrypi/linux/blob/rpi-6.6.y/arch/arm/boot/dts/overlays/pisound-overlay.dts

## RPi 40-Pin Header Pinout

From the [official pinout image][pinout-img], red = used by PiSound,
green = available, blue = HAT EEPROM, black = power supply pins. The table
below uses `P` for the black power pins.

```
          3.3V  [ 1] P  P  [ 2]  5V
    I2C   SDA   [ 3] G  P  [ 4]  5V
    I2C   SCL   [ 5] G  P  [ 6]  GND
   GPCLK0       [ 7] G  G  [ 8]  GPIO14       UART TX
          GND   [ 9] P  G  [10]  GPIO15       UART RX
  Button  GP17  [11] R  R  [12]  GPIO18  BCK
          GP27  [13] G  P  [14]  GND
          GP22  [15] G  G  [16]  GPIO23
          3.3V  [17] P  R  [18]  GPIO24       SPI Reset
 SPI MOSI GP10  [19] R  P  [20]  GND
 SPI MISO GP9   [21] R  R  [22]  GPIO25       Data Avail
 SPI SCLK GP11  [23] R  R  [24]  GPIO8        SPI CE0
          GND   [25] P  G  [26]  GPIO7
 EEPROM   ID0   [27] B  B  [28]  ID1          EEPROM
          GP5   [29] G  P  [30]  GND
          GP6   [31] G  R  [32]  GPIO12       ADC Reset
    OSR0  GP13  [33] R  P  [34]  GND
    LRCK  GP19  [35] R  R  [36]  GPIO16       OSR2
    OSR1  GP26  [37] R  R  [38]  GPIO20       ADC Data
          GND   [39] P  R  [40]  GPIO21       DAC Data
```

## I2S Signals

From the RPi I2S hardware pin assignment (GPIO 18-21 are the only pins that
carry I2S on the BCM283x — see [RPi I2S forum thread][rpi-i2s]).

| Signal   | GPIO | Pin | Direction (from FPGA) | Chip        |
|----------|------|-----|-----------------------|-------------|
| BCK      | 18   | 12  | Input                 | From PCM1804 |
| LRCK     | 19   | 35  | Input                 | From PCM1804 |
| ADC Data | 20   | 38  | Input                 | PCM1804 DOUT |
| DAC Data | 21   | 40  | Output                | PCM5102A DIN |

[rpi-i2s]: https://forums.raspberrypi.com/viewtopic.php?t=127150

## Control GPIOs

From the [device tree overlay][dt-overlay]:
`reset-gpios = <&gpio 12 GPIO_ACTIVE_HIGH>, <&gpio 24 GPIO_ACTIVE_HIGH>`,
`osr-gpios = <&gpio 13 GPIO_ACTIVE_HIGH>, <&gpio 26 GPIO_ACTIVE_HIGH>, <&gpio 16 GPIO_ACTIVE_HIGH>`.
The [driver][driver] drives both reset lines low before releasing them high.
The explicit `mdelay(1)` reset pulse is used for the SPI/MIDI controller
reset; the ADC reset is held low while OSR is configured, then released.

| Signal    | GPIO | Pin | Direction (from FPGA) | Notes                    |
|-----------|------|-----|-----------------------|--------------------------|
| ADC Reset | 12   | 32  | Output                | Active low               |
| SPI Reset | 24   | 18  | Output                | Active low, pulse >=1 ms; not needed for audio |
| OSR0      | 13   | 33  | Output                | Sample rate select       |
| OSR1      | 26   | 37  | Output                | Sample rate select       |
| OSR2      | 16   | 36  | Output                | Sample rate select       |
| Data Avl  | 25   | 22  | Input                 | SPI interrupt, not needed for audio |
| Button    | 17   | 11  | Input                 | Active low, has pull-up  |

### Sample Rate Selection

From [driver][driver] (`pisnd_hw_params()`):

| Rate     | OSR0 | OSR1 | OSR2 |
|----------|------|------|------|
| 48 kHz   | 1    | 0    | 0    |
| 96 kHz   | 1    | 0    | 1    |
| 192 kHz  | 1    | 1    | 1    |

## SPI / MIDI / I2C (not needed for audio)

| Function  | GPIO | Pin |
|-----------|------|-----|
| SPI CE0   | 8    | 24  |
| SPI MOSI  | 10   | 19  |
| SPI MISO  | 9    | 21  |
| SPI SCLK  | 11   | 23  |
| UART TX   | 14   | 8   |
| UART RX   | 15   | 10  |
| I2C SDA   | 2    | 3   |
| I2C SCL   | 3    | 5   |

SPI runs at 150 kHz for MIDI communication with the on-board MCU
([driver][driver]: `transfer.speed_hz = 150000`). The MCU sits on **CE0 only**
(`pisound_spi@0`, `reg = <0>` in the [overlay][dt-overlay], which disables
`spidev0` and re-enables `spidev1`); CE1 / GPIO7 / pin 26 is not used by the
PiSound and is marked green (available) in the official pinout image.

## Power

The PiSound draws <300 mA at 5.1 VDC
([specs][specs]).

| Pin(s)                  | Voltage |
|-------------------------|---------|
| 2, 4                    | 5V      |
| 1, 17                   | 3.3V    |
| 6, 9, 14, 20, 25, 30, 34, 39 | GND |

Both 5V and 3.3V must be supplied. The [community forum][forum-pinout] states:
"You must connect +5V and +3.3V pins as well, and as many GND pins as you can
manage."

**Both 3.3V pins (1 and 17) must be fed — they are NOT internally bridged on
the PiSound.** 

[specs]: https://blokas.io/pisound/docs/specs/
[forum-pinout]: https://community.blokas.io/t/pisound-pinout/5896

## Nexys 4 DDR Connection Notes

**Signal levels**: RPi GPIOs are 3.3V LVCMOS, matching the Nexys 4 DDR PMOD
connectors directly. No level shifting required.

**3.3V**: Available from PMOD VCC pins (pins 6 and 12 of each PMOD connector).

**5V**: Not available on PMOD connectors or any solderless header on the
Nexys 4 DDR. Options:
- USB Host connector on the Nexys board (USB_VDD, cut cable)
- Separate 5V supply (USB charger, bench PSU)

Grounds must be shared between the FPGA board and PiSound for signal integrity.

### Minimal Connection (audio only)

8 signals + power, wired to PMOD JA (resource defined in `fpga/resources.py`):

| PiSound Pin | Signal    | FPGA Direction | PMOD JA        | FPGA Ball |
|-------------|-----------|----------------|----------------|-----------|
| 12          | BCK       | In             | JA1            | C17       |
| 35          | LRCK      | In             | JA2            | D18       |
| 38          | ADC Data  | In             | JA3            | E18       |
| 40          | DAC Data  | Out            | JA4            | G17       |
| 32          | ADC Reset | Out            | JA7            | D17       |
| 33          | OSR0      | Out            | JA8            | E17       |
| 37          | OSR1      | Out            | JA9            | F18       |
| 36          | OSR2      | Out            | JA10           | G18       |
| 2 or 4      | 5V        | Power          | —              | —         |
| 1 **and** 17 | 3.3V     | Power          | JA6 and JA12 (VCC) | —     |
| 6,9,14,...  | GND       | Power          | JA5/JA11 (GND) | —         |

### I2S Module

`i2s.py` implements `I2SSlave`: since the PiSound's PCM1804 is the bus
master, the FPGA receives BCK/LRCLK and oversamples them from the 100 MHz
sync domain (2-FF synchronizers + edge detection). That leaves ample margin
at 48/96 kHz; 192 kHz (BCK 12.288 MHz, 40 ns half-period) is marginal with
~3-4 sync cycles of edge-detection latency. BCK is treated as a data input,
not a clock, so no extra clock constraints are needed.

## Bottom View (wiring perspective)

When wiring the PiSound to the FPGA you look at the **bottom (solder) side**
of the HAT, straight into the openings of the female header socket — so the
pinout is the **mirror image** of the usual Raspberry Pi top-view diagrams
(including the table above). Held with the header along the far edge and the
board body toward you, pin 1 sits at the **right** end of the **inner (odd)
row**; the even-numbered row is the one nearer the board edge.

![Minimal audio connections, PiSound bottom view](pinout_bottom.svg)

Sanity checks before powering up:

- The inner row runs 39 … 1 left to right in this orientation: its far-left
  pin is GND (39), its far-right pin is 3.3 V (pin 1). With the PiSound
  briefly on a powered Pi (or after connecting only power), a multimeter
  between those two ends must read ~3.3 V; if it reads 0 V on both, the board
  is likely rotated 180°.
- On most PCBs pin 1 additionally has a square solder pad on the bottom side.

## FPGA Side: PMOD JA Receptacle (front view)

The other end of the eight jumpers plugs into **Pmod connector JA** on the
Nexys 4 DDR. This diagram is the front view — looking straight into the female
receptacle at the board edge, component side up, with the "JA" silkscreen
behind the connector.

![PMOD JA front view](pinout_pmod_ja.svg)

Digilent's 2×6 host-connector numbering (from the [Pmod Interface
Specification 1.2.0][pmod-spec], Fig. 5): **pin 1 (JA1) is at the top-right**,
the top row runs 1…6 right-to-left, the bottom row 7…12 right-to-left, and the
GND (5/11) + VCC (6/12) pins sit at the **left** end of both rows. VCC is
3.3 V. This is mirrored relative to the male connector on a Pmod peripheral, so
don't read it off a Pmod board silkscreen.

Only ends JA1–JA4 (top) and JA7–JA10 (bottom) carry our signals; the ball
assignments (`C17`, `D18`, … shown on each pin) are exactly those in
`fpga/resources.py` and `fpga/build/top.xdc`. Take **3.3 V from JA6 (VCC)** to power
the PiSound's 3.3 V rail and **GND from JA5/JA11**; the PiSound's **5 V rail is
not available on any Pmod pin** and needs a separate supply (see below).

[pmod-spec]: https://digilent.com/reference/_media/reference/pmod/pmod-interface-specification-1_2_0.pdf
