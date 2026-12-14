"""Versioned neural codec with a deterministic four-byte, per-file predictor."""
from .neural_text import TOTAL, CumulativeTable, NeuralTextCompressor


class AdaptivePredictor:
    ORDER = 4
    CONTEXT_LIMIT = 16_384
    CONTEXT_MASK = (1 << (ORDER * 8)) - 1

    def __init__(self, predictor):
        self.neural = predictor
        self.counts = {}
        self.position = 0
        self.context = 0

    def observe(self, symbol):
        if self.position >= self.ORDER:
            row = self.counts.get(self.context)
            if row is None:
                if len(self.counts) == self.CONTEXT_LIMIT:
                    self.counts.clear()
                row = self.counts[self.context] = {}
            row[symbol] = row.get(symbol, 0) + 1
        self.context = ((self.context << 8) | symbol) & self.CONTEXT_MASK
        self.position += 1
        self.neural.observe(symbol)

    def table(self):
        base = self.neural.table()
        if self.position < self.ORDER:
            return base
        counts = self.counts.get(self.context)
        if counts is None:
            return base
        observations = sum(counts.values())
        pseudo_count = 2 * len(counts)
        denominator = observations + pseudo_count
        running = 0
        cdf = [0]
        for symbol in range(256):
            running += counts.get(symbol, 0)
            index = symbol + 1
            mass = ((base.cumul[index] - index) * pseudo_count
                    + running * (TOTAL - 256))
            cdf.append(index + mass // denominator)
        return CumulativeTable(cdf)


class AdaptiveNeuralTextCompressor(NeuralTextCompressor):
    payload_magic = b"ONA1"
    model_version = "adaptive-1"

    def __init__(self, artifact):
        super().__init__(artifact)
        self.model_id = "text-neural-adaptive"
        self.name = f"text_neural_adaptive_{self.model_sha256[:16]}"

    def predictor(self):
        return AdaptivePredictor(self.model.predictor())
