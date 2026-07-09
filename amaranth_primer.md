# Amaranth Primer for VHDL Users

Side-by-side comparison of common VHDL patterns and their Amaranth (v0.3) equivalents.

---

## Full Example: Blinking LED

A complete module that toggles an LED once per second (assuming a 100 MHz clock).

**VHDL**
```vhdl
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity blinky is
    port (
        clk : in  std_logic;
        led : out std_logic
    );
end entity;

architecture rtl of blinky is
    constant MAX : natural := 50_000_000 - 1;
    signal counter : unsigned(25 downto 0) := (others => '0');
    signal toggle  : std_logic := '0';
begin
    process(clk)
    begin
        if rising_edge(clk) then
            if counter = MAX then
                counter <= (others => '0');
                toggle  <= not toggle;
            else
                counter <= counter + 1;
            end if;
        end if;
    end process;

    led <= toggle;
end architecture;
```

**Amaranth**
```python
from amaranth import *

class Blinky(Elaboratable):
    def elaborate(self, platform):
        m = Module()

        MAX = int(50e6) - 1
        counter = Signal(range(MAX + 1))
        toggle  = Signal()

        with m.If(counter == MAX):
            m.d.sync += counter.eq(0)
            m.d.sync += toggle.eq(~toggle)
        with m.Else():
            m.d.sync += counter.eq(counter + 1)

        # connect toggle to a platform LED resource
        led = platform.request("led", 0)
        m.d.comb += led.o.eq(toggle)

        return m
```

> In Amaranth, clk and reset are implicit — the `sync` domain handles both.
> `Signal(range(N))` automatically picks the minimum bit width needed.

---

## Signal Declaration

**VHDL**
```vhdl
signal counter : unsigned(7 downto 0);
signal flag    : std_logic;
signal offset  : signed(15 downto 0);
```

**Amaranth**
```python
from amaranth import *

counter = Signal(8)                  # unsigned, 8 bits
flag    = Signal()                   # unsigned, 1 bit
offset  = Signal(signed(16))        # signed, 16 bits
```

---

## Constants

**VHDL**
```vhdl
signal data : unsigned(7 downto 0) := x"AB";
constant MASK : unsigned(7 downto 0) := "11110000";
```

**Amaranth**
```python
data = Signal(8, reset=0xAB)        # reset value acts as initialiser
MASK = Const(0b11110000, unsigned(8))
```

---

## Combinational Assignment

**VHDL**
```vhdl
architecture rtl of adder is
    signal a, b : unsigned(7 downto 0);
    signal sum   : unsigned(8 downto 0);
begin
    sum <= a + b;
end architecture;
```

**Amaranth**
```python
class Adder(Elaboratable):
    def elaborate(self, platform):
        m = Module()
        a   = Signal(8)
        b   = Signal(8)
        sum = Signal(9)
        m.d.comb += sum.eq(a + b)
        return m
```

---

## Registered (Clocked) Logic

**VHDL**
```vhdl
process(clk)
begin
    if rising_edge(clk) then
        counter <= counter + 1;
    end if;
end process;
```

**Amaranth**
```python
counter = Signal(8)
m.d.sync += counter.eq(counter + 1)
```

---

## Synchronous Reset

**VHDL**
```vhdl
process(clk)
begin
    if rising_edge(clk) then
        if rst = '1' then
            counter <= (others => '0');
        else
            counter <= counter + 1;
        end if;
    end if;
end process;
```

**Amaranth**
```python
# The default "sync" domain already includes a reset signal.
# On reset, signals return to their reset= value (default 0).
counter = Signal(8)
m.d.sync += counter.eq(counter + 1)
```

---

## Conditional (if / elsif / else)

**VHDL**
```vhdl
process(clk)
begin
    if rising_edge(clk) then
        if timer = 0 then
            timer <= to_unsigned(10, 8);
        elsif timer > 5 then
            timer <= timer - 1;
        else
            timer <= (others => '0');
        end if;
    end if;
end process;
```

**Amaranth**
```python
timer = Signal(8)
with m.If(timer == 0):
    m.d.sync += timer.eq(10)
with m.Elif(timer > 5):
    m.d.sync += timer.eq(timer - 1)
with m.Else():
    m.d.sync += timer.eq(0)
```

---

## Multiplexer

**VHDL**
```vhdl
y <= a when sel = '1' else b;
```

**Amaranth**
```python
m.d.comb += y.eq(Mux(sel, a, b))   # sel=1 → a, sel=0 → b
```

---

## Bitwise Operators

**VHDL**
```vhdl
r <= a and b;
s <= a or  b;
t <= a xor b;
u <= not a;
```

**Amaranth**
```python
m.d.comb += [
    r.eq(a & b),
    s.eq(a | b),
    t.eq(a ^ b),
    u.eq(~a),
]
```

---

## Bit Slicing and Concatenation

**VHDL**
```vhdl
low_nibble  <= data(3 downto 0);
high_nibble <= data(7 downto 4);
word        <= high_nibble & low_nibble;
```

**Amaranth**
```python
m.d.comb += [
    low_nibble.eq(data[:4]),         # bits 0..3
    high_nibble.eq(data[4:8]),       # bits 4..7
    word.eq(Cat(low_nibble, high_nibble)),  # LSB first
]
```

> `Cat()` places its first argument at the LSBs, so `Cat(low, high)` produces `high & low` in VHDL terms.

---

## Replication

**VHDL**
```vhdl
-- sign-extend an 8-bit value to 16 bits
extended <= (15 downto 8 => data(7)) & data;
```

**Amaranth**
```python
extended = Signal(16)
m.d.comb += extended.eq(Cat(data, Repl(data[7], 8)))

# or use the built-in sign interpretation:
m.d.comb += extended.eq(data[:8].as_signed())
```

---

## Reduction Operators

**VHDL**
```vhdl
library ieee;
use ieee.std_logic_1164.all;
-- ...
all_set  <= and_reduce(data);
any_set  <= or_reduce(data);
parity   <= xor_reduce(data);
```

**Amaranth**
```python
m.d.comb += [
    all_set.eq(data.all()),
    any_set.eq(data.any()),
    parity.eq(data.xor()),
]
```

---

## Shift and Rotate

**VHDL**
```vhdl
shifted <= shift_left(data, 2);
rotated <= rotate_right(data, 1);
```

**Amaranth**
```python
m.d.comb += [
    shifted.eq(data.shift_left(2)),
    rotated.eq(data.rotate_right(1)),
]
```

---

## Case / Switch

**VHDL**
```vhdl
process(opcode)
begin
    case opcode is
        when "00"   => result <= a + b;
        when "01"   => result <= a - b;
        when "10"   => result <= a and b;
        when others => result <= (others => '0');
    end case;
end process;
```

**Amaranth**
```python
opcode = Signal(2)
with m.Switch(opcode):
    with m.Case(0b00):
        m.d.comb += result.eq(a + b)
    with m.Case(0b01):
        m.d.comb += result.eq(a - b)
    with m.Case(0b10):
        m.d.comb += result.eq(a & b)
    with m.Default():
        m.d.comb += result.eq(0)
```

---

## Finite State Machine

**VHDL**
```vhdl
type state_t is (IDLE, RUN, DONE);
signal state : state_t := IDLE;

process(clk)
begin
    if rising_edge(clk) then
        case state is
            when IDLE =>
                if start = '1' then
                    state <= RUN;
                end if;
            when RUN =>
                if finished = '1' then
                    state <= DONE;
                end if;
            when DONE =>
                state <= IDLE;
        end case;
    end if;
end process;
```

**Amaranth**
```python
with m.FSM():
    with m.State("IDLE"):
        with m.If(start):
            m.next = "RUN"
    with m.State("RUN"):
        with m.If(finished):
            m.next = "DONE"
    with m.State("DONE"):
        m.next = "IDLE"
```

---

## Quick Reference

| Concept              | VHDL                             | Amaranth                          |
|----------------------|----------------------------------|-----------------------------------|
| Signal               | `signal x : unsigned(7 downto 0)`| `x = Signal(8)`                   |
| Signed signal        | `signal x : signed(15 downto 0)` | `x = Signal(signed(16))`          |
| Combinational assign | `x <= a + b;`                    | `m.d.comb += x.eq(a + b)`        |
| Clocked assign       | `if rising_edge(clk) then ...`   | `m.d.sync += x.eq(...)`          |
| Bit select           | `x(3 downto 0)`                  | `x[:4]`                          |
| Concatenate          | `a & b`                          | `Cat(a, b)` (LSB first)          |
| Mux                  | `x when sel = '1' else y`        | `Mux(sel, x, y)`                 |
| If/else              | `if ... elsif ... else ... end if`| `m.If / m.Elif / m.Else`         |
| Case                 | `case x is when ...`             | `m.Switch / m.Case / m.Default`  |
| FSM                  | manual `type` + `case`           | `m.FSM` + `m.State` + `m.next`   |

---

## Full Example: Edge-Triggered Counter with 7-Segment Display

A button press (rising edge) increments a decimal counter (0–9, wrapping to 0).
The count is shown on a common-cathode 7-segment display. Active-high segments `a`
through `g`.

**VHDL**
```vhdl
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity btn_counter_7seg is
    port (
        clk  : in  std_logic;
        btn  : in  std_logic;
        seg  : out std_logic_vector(6 downto 0)  -- a b c d e f g
    );
end entity;

architecture rtl of btn_counter_7seg is
    signal btn_r   : std_logic := '0';
    signal btn_rr  : std_logic := '0';
    signal rising  : std_logic;
    signal count   : unsigned(3 downto 0) := (others => '0');
begin

    -- two-stage synchroniser + edge detect
    process(clk)
    begin
        if rising_edge(clk) then
            btn_r  <= btn;
            btn_rr <= btn_r;
        end if;
    end process;

    rising <= btn_r and (not btn_rr);

    -- decimal counter (0–9, wrap to 0)
    process(clk)
    begin
        if rising_edge(clk) then
            if rising = '1' then
                if count = 9 then
                    count <= (others => '0');
                else
                    count <= count + 1;
                end if;
            end if;
        end if;
    end process;

    -- 7-segment decoder (active-high, segments a-g)
    --   aaaa
    --  f    b
    --   gggg
    --  e    c
    --   dddd
    process(count)
    begin
        case count is
            when x"0"   => seg <= "1111110";
            when x"1"   => seg <= "0110000";
            when x"2"   => seg <= "1101101";
            when x"3"   => seg <= "1111001";
            when x"4"   => seg <= "0110011";
            when x"5"   => seg <= "1011011";
            when x"6"   => seg <= "1011111";
            when x"7"   => seg <= "1110000";
            when x"8"   => seg <= "1111111";
            when x"9"   => seg <= "1111011";
            when others => seg <= "0000000";
        end case;
    end process;

end architecture;
```

**Amaranth**
```python
from amaranth import *

class BtnCounter7Seg(Elaboratable):
    def elaborate(self, platform):
        m = Module()

        # --- edge detector (two-flip-flop synchroniser) ---
        btn   = platform.request("button", 0).i
        btn_r  = Signal()
        btn_rr = Signal()

        m.d.sync += btn_r.eq(btn)
        m.d.sync += btn_rr.eq(btn_r)

        rising = Signal()
        m.d.comb += rising.eq(btn_r & ~btn_rr)

        # --- decimal counter (0–9, wrap to 0) ---
        count = Signal(4)
        with m.If(rising):
            with m.If(count == 9):
                m.d.sync += count.eq(0)
            with m.Else():
                m.d.sync += count.eq(count + 1)

        # --- 7-segment decoder ---
        #   aaaa
        #  f    b
        #   gggg
        #  e    c
        #   dddd
        PATTERNS = [
            0b1111110,  # 0
            0b0110000,  # 1
            0b1101101,  # 2
            0b1111001,  # 3
            0b0110011,  # 4
            0b1011011,  # 5
            0b1011111,  # 6
            0b1110000,  # 7
            0b1111111,  # 8
            0b1111011,  # 9
        ]

        seg = Signal(7)
        with m.Switch(count):
            for i, pattern in enumerate(PATTERNS):
                with m.Case(i):
                    m.d.comb += seg.eq(pattern)

        # connect to platform 7-segment resource
        display = platform.request("seven_seg", 0)
        m.d.comb += display.segments.o.eq(seg)

        return m
```

> The Amaranth version uses a Python loop to generate the switch cases from a
> list, avoiding the repetitive `with m.Case(...)` blocks. This is one of the key
> advantages of an HDL embedded in a general-purpose language — you can use normal
> programming constructs to generate hardware.
