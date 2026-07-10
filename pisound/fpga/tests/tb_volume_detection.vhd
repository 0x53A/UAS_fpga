-- GHDL testbench for volume_detection.vhd.
--
-- Three cases:
--   * silence            -> vol = 0 exactly
--   * sine, 30% of full scale -> vol in a band around the ideal mean:
--     mean|sin| = 2/pi, so vol ~ 0.3 * 2/pi * 65536 ~ 12500 (the 32-step
--     discrete mean is ~12480); accept 12000..13000
--   * constant -2^23 (NEG_MAX) -> vol clamps to 65535 (the one input
--     whose |x| has no positive counterpart; sum reaches bit 31)

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use ieee.math_real.all;

entity tb_volume_detection is
end entity tb_volume_detection;

architecture sim of tb_volume_detection is
    constant WINDOW : natural := 256;  -- must match the DUT
    constant PERIOD : natural := 32;   -- sine samples per period
    constant AMP    : real    := 0.3 * real(2**23 - 1);

    signal clk       : std_logic := '0';
    signal rst       : std_logic := '1';
    signal strobe    : std_logic := '0';
    signal in_sample : std_logic_vector(23 downto 0) := (others => '0');
    signal vol       : std_logic_vector(15 downto 0);

    signal done : boolean := false;
begin
    uut: entity work.volume_detection
        port map (
            clk       => clk,
            rst       => rst,
            strobe    => strobe,
            in_sample => in_sample,
            vol       => vol
        );

    clk <= not clk after 5 ns when not done else '0';

    stim: process
        -- one sample: strobe, then let the buffer read settle
        procedure pulse is
        begin
            wait until rising_edge(clk);
            strobe <= '1';
            wait until rising_edge(clk);
            strobe <= '0';
            wait until rising_edge(clk);
            wait until rising_edge(clk);
        end procedure;

        procedure feed(sample : integer; n : natural) is
        begin
            in_sample <= std_logic_vector(to_signed(sample, 24));
            for i in 1 to n loop
                pulse;
            end loop;
        end procedure;

        procedure check(lo, hi : integer; what : string) is
            variable v : integer;
        begin
            v := to_integer(unsigned(vol));
            assert v >= lo and v <= hi
                report what & ": got " & integer'image(v)
                     & ", expected " & integer'image(lo)
                     & ".." & integer'image(hi)
                severity failure;
        end procedure;
    begin
        wait for 20 ns;
        rst <= '0';

        feed(0, WINDOW);
        check(0, 0, "silence");

        -- two windows of sine so the window holds steady state only
        for k in 0 to 2 * WINDOW - 1 loop
            in_sample <= std_logic_vector(to_signed(integer(round(
                AMP * sin(MATH_2_PI * real(k mod PERIOD) / real(PERIOD)))),
                24));
            pulse;
        end loop;
        check(12000, 13000, "sine at 30% amplitude");

        feed(-(2**23), WINDOW);
        check(65535, 65535, "NEG_MAX clamps to max");

        report "=== volume_detection.vhd: all checks pass ===" severity note;
        done <= true;
        wait;
    end process;
end architecture sim;
