library IEEE;
use IEEE.STD_LOGIC_1164.ALL;
use IEEE.NUMERIC_STD.ALL;

entity tb_i2s_slave is
end entity tb_i2s_slave;

architecture sim of tb_i2s_slave is

    signal clk           : std_logic := '0';
    signal rst           : std_logic := '1';
    signal bclk          : std_logic := '0';
    signal lrclk         : std_logic := '0';
    signal dout          : std_logic;
    signal din           : std_logic := '0';
    signal sample_out_l  : std_logic_vector(23 downto 0) := (others => '0');
    signal sample_out_r  : std_logic_vector(23 downto 0) := (others => '0');
    signal sample_in_l   : std_logic_vector(23 downto 0);
    signal sample_in_r   : std_logic_vector(23 downto 0);
    signal sample_valid  : std_logic;

    constant CLK_PERIOD  : time := 10 ns;   -- 100 MHz
    constant BCLK_PERIOD : time := 320 ns;  -- 3.125 MHz, ~48 kHz operation

    -- Amaranth-generated Verilog module
    component i2s_slave is
        port (
            clk           : in  std_logic;
            rst           : in  std_logic;
            bclk          : in  std_logic;
            lrclk         : in  std_logic;
            dout          : out std_logic;
            din           : in  std_logic;
            sample_out_l  : in  std_logic_vector(23 downto 0);
            sample_out_r  : in  std_logic_vector(23 downto 0);
            sample_in_l   : out std_logic_vector(23 downto 0);
            sample_in_r   : out std_logic_vector(23 downto 0);
            sample_valid  : out std_logic
        );
    end component;

begin

    uut: i2s_slave
        port map (
            clk          => clk,
            rst          => rst,
            bclk         => bclk,
            lrclk        => lrclk,
            dout         => dout,
            din          => din,
            sample_out_l => sample_out_l,
            sample_out_r => sample_out_r,
            sample_in_l  => sample_in_l,
            sample_in_r  => sample_in_r,
            sample_valid => sample_valid
        );

    -- Clock generation
    clk <= not clk after CLK_PERIOD / 2;

    -- I2S bus master model (the PiSound's PCM1804): free-running BCLK,
    -- LRCLK toggles every 32 BCLK periods together with a falling BCLK
    -- edge, low = left channel.
    master: process
    begin
        for b in 0 to 31 loop
            bclk <= '0';
            if b = 0 then
                lrclk <= not lrclk;
            end if;
            wait for BCLK_PERIOD / 2;
            bclk <= '1';
            wait for BCLK_PERIOD / 2;
        end loop;
    end process;

    -- Loopback: feed dout back to din (1 clock delay, models real wiring)
    process(clk)
    begin
        if rising_edge(clk) then
            din <= dout;
        end if;
    end process;

    -- Stimulus
    stim: process
    begin
        -- Hold reset for a few cycles
        rst <= '1';
        wait for CLK_PERIOD * 5;
        rst <= '0';

        -- Feed a known test pattern: L = 0x1A2B3C, R = 0x4D5E6F
        sample_out_l <= x"1A2B3C";
        sample_out_r <= x"4D5E6F";

        -- Wait for a few complete I2S frames
        -- Frame = 64 BCLK cycles = 64 * 32 clk = 2048 clk cycles
        -- 4 frames should be enough for the slave to sync + loopback settle
        wait for CLK_PERIOD * 2048 * 4;

        -- Check that loopback recovered the samples
        assert sample_in_l = x"1A2B3C"
            report "L channel mismatch: got 0x" & to_hstring(sample_in_l)
            severity error;

        assert sample_in_r = x"4D5E6F"
            report "R channel mismatch: got 0x" & to_hstring(sample_in_r)
            severity error;

        -- Test with different values
        sample_out_l <= x"FEDCBA";
        sample_out_r <= x"123456";
        wait for CLK_PERIOD * 2048 * 4;

        assert sample_in_l = x"FEDCBA"
            report "L channel mismatch (2nd): got 0x" & to_hstring(sample_in_l)
            severity error;

        assert sample_in_r = x"123456"
            report "R channel mismatch (2nd): got 0x" & to_hstring(sample_in_r)
            severity error;

        -- Test silence (all zeros)
        sample_out_l <= x"000000";
        sample_out_r <= x"000000";
        wait for CLK_PERIOD * 2048 * 4;

        assert sample_in_l = x"000000"
            report "L channel should be silent"
            severity error;

        report "=== All tests passed ===" severity note;
        wait;
    end process;

end architecture sim;
