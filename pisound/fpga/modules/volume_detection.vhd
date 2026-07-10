-- Volume detection over 256 samples in a ringbuffer
--
-- Implementation notes:
--  * Signed Ints have the unfortunate attribute
--    that they have one more possible value in the negative direction than in the positive one,
--    potentially overflowing on the ABS operation.
--    To handle this, the incoming value is extended by one bit.
--
--  * Memory Access in HDLs has a delay, which means the Ringbuffer
--      would typically have to implement a state machine for READ operations.
--      Because our data source is the audio stream,
--      we can be pretty sure that there is a significant delay between operations, anyway.
--
--  * Instead of reading all values, every cycle, we have one 'sum' register,
--      add to it when a new sample is added, and subtract from it when a sample overflows out of the buffer.
--
--  * Unlike an actual Ringbuffer, which has two pointers, head and tail, we initialize the buffer with zero,
--      and then circle around it with a single pointer, reading the value, subtracting it from 'sum',
--       and writing the new one in it's place.
--
-- The following was also used as reference: https://vhdlwhiz.com/ring-buffer-fifo/


library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity volume_detection is
    port (
        -- clock (100 MHz)
        clk       : in  std_logic;
        -- reset
        rst       : in  std_logic;
        -- strobe: new data available
        strobe    : in  std_logic;
        in_sample : in  std_logic_vector(23 downto 0);
        vol       : out std_logic_vector(15 downto 0)
    );
end entity volume_detection;

architecture rtl of volume_detection is
    constant WINDOW : natural := 256;

    type ram_t is array (0 to WINDOW - 1) of unsigned(23 downto 0);
    subtype index_type is natural range ram_t'range;   -- 0 to WINDOW-1

    -- initialize all values to zero ('others': all elements not otherwise already assigned),
    --   once for each 24 bit signal in the array, then for each single bit inside the signal
    signal ram : ram_t := (others => (others => '0'));

    -- next write pointer
    signal ptr : index_type := 0;

    -- value at ptr, only valid one cycle **after** ptr was moved!
    signal value_at_ptr  : unsigned(23 downto 0) := (others => '0');

    -- Running sum of values in the buffer, updated each write
    signal sum : unsigned(31 downto 0) := (others => '0');

    -- used for abs(in_sample)
    signal abs_ext : signed(24 downto 0);
    signal abs_in  : unsigned(23 downto 0);

  -- see https://vhdlwhiz.com/ring-buffer-fifo/
    procedure incr(signal index : inout index_type) is
    begin
        if index = index_type'high then
            index <= index_type'low;
        else
            index <= index + 1;
        end if;
    end procedure;
begin
    -- calc |x|, taking care of the potential overflow
    abs_ext <= abs(resize(signed(in_sample), 25));
    abs_in  <= unsigned(abs_ext(23 downto 0));

    process (clk)
    begin
        if rising_edge(clk) then
            value_at_ptr <= ram(ptr);
            if strobe = '1' then
                ram(ptr) <= abs_in;
                sum <= sum + abs_in - value_at_ptr;
                incr(ptr);
            end if;
        end if;
    end process;

    -- if, and only if, all input values are at their most negative value, then sum becomes 10000....
    process (sum)
    begin
        if sum(31) = '1' then
            -- set to MAX (all 1s)
            vol <= (others => '1');
        else
            vol <= std_logic_vector(sum(30 downto 15));
        end if;
    end process;

end architecture rtl;
