-- One-pole lowpass, y += (x - y) >> k.  Cutoff ~ fs / (2*pi*2^k).
--
-- VHDL on purpose: proof that the module system is HDL-agnostic. The
-- port convention matches AudioModuleBase (see common.py); the config
-- register lives in the Amaranth wrapper (onepole.py), which feeds the
-- shift amount in via the `k` port.

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity onepole is
    port (
        clk        : in  std_logic;
        rst        : in  std_logic;
        strobe     : in  std_logic;
        k          : in  std_logic_vector(3 downto 0);
        in_sample  : in  std_logic_vector(23 downto 0);
        out_sample : out std_logic_vector(23 downto 0)
    );
end entity onepole;

architecture rtl of onepole is
    signal y      : signed(23 downto 0) := (others => '0');
    signal diff_r : signed(23 downto 0) := (others => '0');
    signal step2  : std_logic := '0';
begin
    -- Split over two clocks (subtract, then shift+add) to keep the
    -- combinational path short; the strobe period is ~2000 clocks, so
    -- sample-level behavior is unchanged.
    process (clk)
    begin
        if rising_edge(clk) then
            if rst = '1' then
                y      <= (others => '0');
                diff_r <= (others => '0');
                step2  <= '0';
            elsif strobe = '1' then
                diff_r <= signed(in_sample) - y;
                step2  <= '1';
            elsif step2 = '1' then
                y     <= y + shift_right(diff_r, to_integer(unsigned(k)));
                step2 <= '0';
            end if;
        end if;
    end process;

    out_sample <= std_logic_vector(y);
end architecture rtl;
