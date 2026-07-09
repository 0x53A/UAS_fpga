"""Output sine waves via onboard PWM audio — each switch enables a note."""

from amaranth import *
from amaranth_boards.nexys4ddr import Nexys4DDRPlatform

from sine_gen import SineGen
from pwm_dac import PwmDac

# C4 major scale + upper octave, 16 notes
# phase_inc = round(freq * 2^24 / 48828)
NOTES = [
    ("C4",  262,  89982),
    ("D4",  294, 100960),
    ("E4",  330, 113319),
    ("F4",  349, 119842),
    ("G4",  392, 134609),
    ("A4",  440, 151091),
    ("B4",  494, 169627),
    ("C5",  523, 179589),
    ("D5",  587, 201568),
    ("E5",  659, 226296),
    ("F5",  698, 239684),
    ("G5",  784, 269218),
    ("A5",  880, 302182),
    ("B5",  988, 339254),
    ("C6", 1047, 359521),
    ("D6", 1175, 403479),
]


class ToneOut(Elaboratable):
    def elaborate(self, platform):
        m = Module()

        audio = platform.request("audio")
        switches = [platform.request("switch", i) for i in range(16)]
        leds = [platform.request("led", i) for i in range(16)]

        # Enable amplifier (sd is PinsN: o=0 → physical HIGH → amp on)
        m.d.comb += audio.sd.o.eq(0)

        # Sample clock: 100 MHz / 2048 ≈ 48.8 kHz
        sample_counter = Signal(11)
        sample_tick = Signal()
        m.d.sync += sample_counter.eq(sample_counter + 1)
        m.d.comb += sample_tick.eq(sample_counter == 0)

        gens = []
        for i, (name, freq, phase_inc) in enumerate(NOTES):
            gen = SineGen()
            m.submodules[f"sine_{i}"] = gen
            m.d.comb += [
                gen.phase_inc.eq(phase_inc),
                gen.enable.eq(switches[i].i),
                gen.sample_req.eq(sample_tick),
                leds[i].o.eq(switches[i].i),
            ]
            gens.append(gen)

        # Count active switches
        active_count = Signal(5)
        count_sum = Signal(5)
        for i in range(16):
            count_next = Signal(5, name=f"cnt_{i}")
            m.d.comb += count_next.eq(count_sum + switches[i].i)
            count_sum = count_next
        m.d.comb += active_count.eq(count_sum)

        # Mix: sum all 24-bit signed sources into 28-bit accumulator
        mix = Signal(signed(28))
        for i, gen in enumerate(gens):
            raw = Signal(signed(24), name=f"s_{i}")
            mix_next = Signal(signed(28), name=f"mn_{i}")
            m.d.comb += [
                raw.eq(gen.sample_l),
                mix_next.eq(mix + raw),
            ]
            mix = mix_next

        # Dynamic gain via shift: map active_count to right-shift amount
        # N=1 → >>16 (full scale), N=2 → >>17, N=3-4 → >>18, N=5-8 → >>19, N=9-16 → >>20
        # Power-of-2 steps: volume rises ~1.5-2x going from 1 to 16 switches
        shift_amt = Signal(5)
        with m.Switch(active_count):
            with m.Case(0):
                m.d.comb += shift_amt.eq(20)
            with m.Case(1):
                m.d.comb += shift_amt.eq(16)
            with m.Case(2):
                m.d.comb += shift_amt.eq(17)
            with m.Case(3, 4):
                m.d.comb += shift_amt.eq(18)
            with m.Case(5, 6, 7, 8):
                m.d.comb += shift_amt.eq(19)
            with m.Default():
                m.d.comb += shift_amt.eq(20)

        mixed_8 = Signal(signed(8))
        m.d.comb += mixed_8.eq(mix >> shift_amt)

        m.submodules.pwm = pwm = PwmDac()
        m.d.comb += [
            pwm.sample.eq(mixed_8),
            pwm.sample_valid.eq(sample_tick),
            audio.pwm.o.eq(pwm.pwm_out),
        ]

        return m


if __name__ == "__main__":
    platform = Nexys4DDRPlatform(toolchain="Xray")
    platform.build(ToneOut(), do_program=False)
