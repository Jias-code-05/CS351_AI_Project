"""Deterministic 32-bit arithmetic coding over integer frequency tables."""

from bisect import bisect_right

from .exceptions import CodecError

MASK = (1 << 32) - 1
HALF = 1 << 31
QUARTER = 1 << 30
THREE_QUARTERS = 3 << 30


class FrequencyTable:
    def __init__(self, frequencies: tuple[int, ...]):
        if len(frequencies) != 256 or any(type(n) is not int or n <= 0 for n in frequencies):
            raise ValueError("expected 256 positive integer frequencies")
        cumul = [0]
        for value in frequencies:
            cumul.append(cumul[-1] + value)
        if cumul[-1] >= 1 << 16:
            raise ValueError("frequency total too large")
        self.cumul = tuple(cumul)
        self.total = cumul[-1]

    def symbol(self, value: int) -> int:
        return bisect_right(self.cumul, value) - 1


class BitWriter:
    def __init__(self):
        self.output = bytearray()
        self.current = 0
        self.count = 0

    def write(self, bit: int):
        self.current = (self.current << 1) | bit
        self.count += 1
        if self.count == 8:
            self.output.append(self.current)
            self.current = self.count = 0

    def finish(self) -> bytes:
        if self.count:
            self.output.append(self.current << (8 - self.count))
        return bytes(self.output)


class BitReader:
    def __init__(self, data: bytes):
        self.data = data
        self.index = 0

    def read(self) -> int:
        byte_index, bit_index = divmod(self.index, 8)
        self.index += 1
        if byte_index >= len(self.data):
            return 0
        return (self.data[byte_index] >> (7 - bit_index)) & 1


class ArithmeticEncoder:
    def __init__(self):
        self.low = 0
        self.high = MASK
        self.pending = 0
        self.bits = BitWriter()

    def _emit(self, bit: int):
        self.bits.write(bit)
        for _ in range(self.pending):
            self.bits.write(bit ^ 1)
        self.pending = 0

    def write(self, table: FrequencyTable, symbol: int):
        width = self.high - self.low + 1
        old_low = self.low
        self.low = old_low + width * table.cumul[symbol] // table.total
        self.high = old_low + width * table.cumul[symbol + 1] // table.total - 1
        while True:
            if self.high < HALF:
                self._emit(0)
            elif self.low >= HALF:
                self._emit(1)
                self.low -= HALF
                self.high -= HALF
            elif self.low >= QUARTER and self.high < THREE_QUARTERS:
                self.pending += 1
                self.low -= QUARTER
                self.high -= QUARTER
            else:
                break
            self.low = (self.low << 1) & MASK
            self.high = ((self.high << 1) & MASK) | 1

    def finish(self) -> bytes:
        self.pending += 1
        self._emit(0 if self.low < QUARTER else 1)
        return self.bits.finish()


class ArithmeticDecoder:
    def __init__(self, data: bytes):
        self.bits = BitReader(data)
        self.low = 0
        self.high = MASK
        self.code = 0
        for _ in range(32):
            self.code = ((self.code << 1) & MASK) | self.bits.read()

    def read(self, table: FrequencyTable) -> int:
        width = self.high - self.low + 1
        value = ((self.code - self.low + 1) * table.total - 1) // width
        if not 0 <= value < table.total:
            raise CodecError("invalid arithmetic stream")
        symbol = table.symbol(value)
        old_low = self.low
        self.low = old_low + width * table.cumul[symbol] // table.total
        self.high = old_low + width * table.cumul[symbol + 1] // table.total - 1
        while True:
            if self.high < HALF:
                pass
            elif self.low >= HALF:
                self.low -= HALF
                self.high -= HALF
                self.code -= HALF
            elif self.low >= QUARTER and self.high < THREE_QUARTERS:
                self.low -= QUARTER
                self.high -= QUARTER
                self.code -= QUARTER
            else:
                break
            self.low = (self.low << 1) & MASK
            self.high = ((self.high << 1) & MASK) | 1
            self.code = ((self.code << 1) & MASK) | self.bits.read()
        return symbol
