import math
import struct
import unittest

from omnicompress import pack, unpack
from omnicompress.exceptions import CodecError
from omnicompress.learned_audio import AudioModel, LearnedAudioCompressor, _wav_data_region
from omnicompress.registry import register_audio_model


def make_wav(samples: list[int]) -> bytes:
    raw = b"".join(struct.pack("<h", value) for value in samples)
    fmt = b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, 8000, 16000, 2, 16)
    note = b"JUNK" + struct.pack("<I", 3) + b"abc\0"
    audio = b"data" + struct.pack("<I", len(raw)) + raw
    body = b"WAVE" + fmt + note + audio
    return b"RIFF" + struct.pack("<I", len(body)) + body + b"trailer"


class AudioTests(unittest.TestCase):
    def test_trained_and_baseline_exact_wav(self):
        samples = [int(10000 * math.sin(i / 19)) for i in range(2000)]
        training = make_wav(samples)
        test = make_wav(samples[200:1200] + [0, -32768, 32767])
        for model in (AudioModel.persistence(), AudioModel.train([training], order=4)):
            loaded = AudioModel.deserialize(model.serialize())
            codec = LearnedAudioCompressor(loaded)
            self.assertEqual(codec.decompress(codec.compress(test), len(test)), test)
            name = register_audio_model(model.serialize())
            archive = pack(test, codec=name, raw_fallback=False)
            restored, info = unpack(archive)
            self.assertEqual(restored, test)
            self.assertEqual(info.model_sha256, model.sha256)

    def test_unsupported_wav_rejected(self):
        good = make_wav([1, 2, 3])
        bad = good.replace(struct.pack("<H", 16), struct.pack("<H", 8), 1)
        with self.assertRaises(CodecError):
            _wav_data_region(bad)


if __name__ == "__main__":
    unittest.main()
