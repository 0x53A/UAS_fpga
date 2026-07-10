-- GHDL testbench for onepole.vhd: step response against golden values.
--
-- Golden sequence computed externally (Python, floor semantics):
--   k=2, x=1000000:  y = 250000, 437500, 578125, 683593, 762694, 822020
--   then x=-1000000: y = 366515, 24886
-- The negative steps specifically check arithmetic-shift rounding
-- toward minus infinity, where implementations tend to diverge.

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity tb_onepole is
end entity tb_onepole;

architecture sim of tb_onepole is
    signal clk        : std_logic := '0';
    signal rst        : std_logic := '1';
    signal strobe     : std_logic := '0';
    signal k          : std_logic_vector(3 downto 0) := "0010";
    signal in_sample  : std_logic_vector(23 downto 0);
    signal out_sample : std_logic_vector(23 downto 0);

    signal done : boolean := false;

    type int_vec is array (natural range <>) of integer;
    constant GOLDEN_POS : int_vec := (250000, 437500, 578125,
                                      683593, 762694, 822020);
    constant GOLDEN_NEG : int_vec := (366515, 24886);
begin
    uut: entity work.onepole
        port map (
            clk        => clk,
            rst        => rst,
            strobe     => strobe,
            k          => k,
            in_sample  => in_sample,
            out_sample => out_sample
        );

    clk <= not clk after 5 ns when not done else '0';

    stim: process
        procedure pulse_strobe is
        begin
            wait until rising_edge(clk);
            strobe <= '1';
            wait until rising_edge(clk);
            strobe <= '0';
            -- two clocks: the filter is internally two-stage pipelined
            wait until rising_edge(clk);
            wait until rising_edge(clk);
        end procedure;
    begin
        in_sample <= std_logic_vector(to_signed(1000000, 24));
        wait for 20 ns;
        rst <= '0';

        for i in GOLDEN_POS'range loop
            pulse_strobe;
            assert to_integer(signed(out_sample)) = GOLDEN_POS(i)
                report "step " & integer'image(i) & ": got "
                     & integer'image(to_integer(signed(out_sample)))
                     & ", expected " & integer'image(GOLDEN_POS(i))
                severity failure;
        end loop;

        in_sample <= std_logic_vector(to_signed(-1000000, 24));
        for i in GOLDEN_NEG'range loop
            pulse_strobe;
            assert to_integer(signed(out_sample)) = GOLDEN_NEG(i)
                report "neg step " & integer'image(i) & ": got "
                     & integer'image(to_integer(signed(out_sample)))
                     & ", expected " & integer'image(GOLDEN_NEG(i))
                severity failure;
        end loop;

        report "=== onepole.vhd: all golden values match ===" severity note;
        done <= true;
        wait;
    end process;
end architecture sim;
