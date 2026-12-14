from collections import Counter
from itertools import pairwise
from math import log2

FEATURE_NAMES = (
    "log2_size", "entropy", "unique_byte_fraction", "printable_fraction", "zero_fraction",
    "ascii_letter_fraction", "mean_byte", "std_byte", "adjacent_equal_fraction",
    "run_fraction", "high_bit_fraction", "newline_fraction",
)


def extract_features(data: bytes, total_size: int | None = None) -> tuple[float, ...]:
    """Analyze at most 1 MiB while preserving the exact whole-file size."""
    if total_size is not None and (type(total_size) is not int or total_size < len(data)):
        raise ValueError("invalid total size")
    sample = data[:1_048_576]
    n = len(sample)
    if not n:
        return (0.0,) * len(FEATURE_NAMES)
    counts = Counter(sample)
    entropy = -sum((count / n) * log2(count / n) for count in counts.values())
    mean = sum(value * count for value, count in counts.items()) / n
    variance = sum(((value - mean) ** 2) * count for value, count in counts.items()) / n
    repeats = sum(a == b for a, b in pairwise(sample))
    return (
        log2((len(data) if total_size is None else total_size) + 1), entropy, len(counts) / 256,
        sum(count for value, count in counts.items() if 32 <= value <= 126 or value in (9, 10, 13)) / n,
        counts[0] / n,
        sum(count for value, count in counts.items() if 65 <= value <= 90 or 97 <= value <= 122) / n,
        mean / 255, variance ** 0.5 / 255,
        repeats / max(1, n - 1), (n - repeats) / n,
        sum(count for value, count in counts.items() if value >= 128) / n,
        counts[10] / n,
    )
