library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity top is
    port (
        \clk100_0__io\ : in  std_logic;
        \rst_0__io\    : in  std_logic;
        \led_0__io\    : out std_logic
    );
end entity top;

architecture rtl of top is
    constant HALF_PERIOD : unsigned(25 downto 0) := to_unsigned(49_999_999, 26);

    signal counter : unsigned(25 downto 0) := (others => '0');
    signal led     : std_logic := '0';
begin
    process(\clk100_0__io\)
    begin
        if rising_edge(\clk100_0__io\) then
            if \rst_0__io\ = '0' then
                counter <= (others => '0');
                led <= '0';
            elsif counter = HALF_PERIOD then
                counter <= (others => '0');
                led <= not led;
            else
                counter <= counter + 1;
            end if;
        end if;
    end process;

    \led_0__io\ <= led;
end architecture rtl;
