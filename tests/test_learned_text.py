import json
import os
import unittest

from omnicompress import ArchiveError, pack, unpack
from omnicompress.archive import MAGIC, PREFIX, VERSION
from omnicompress.entropy import ArithmeticDecoder, ArithmeticEncoder, FrequencyTable
from omnicompress.exceptions import CodecError
from omnicompress.learned_text import TextModel
from omnicompress.registry import register_text_model


class LearnedTextTests(unittest.TestCase):
    def test_arithmetic_coder_round_trip(self):
        table = FrequencyTable((1,) * 256)
        for data in (b"", b"abc" * 300, bytes(range(256)), os.urandom(1024)):
            encoder = ArithmeticEncoder()
            for symbol in data:
                encoder.write(table, symbol)
            decoder = ArithmeticDecoder(encoder.finish())
            self.assertEqual(bytes(decoder.read(table) for _ in data), data)

    def test_trained_zero_order_and_bigram_models(self):
        training = [b"hello world\n" * 30, b"hello compression\n" * 20]
        for mode in ("zero", "bigram"):
            model = TextModel.train(training, mode=mode)
            loaded = TextModel.deserialize(model.serialize())
            self.assertEqual(model.sha256, loaded.sha256)
            for sample in (b"", b"hello world", bytes(range(256)), os.urandom(512)):
                with self.subTest(mode=mode, length=len(sample)):
                    payload = loaded.compress(sample)
                    self.assertEqual(loaded.decompress(payload, len(sample)), sample)
                    self.assertEqual(payload, loaded.compress(sample))

    def test_corruption_and_output_limit(self):
        model = TextModel.train([b"a" * 100], mode="bigram")
        payload = model.compress(b"test" * 100)
        with self.assertRaises(CodecError):
            model.decompress(payload, 10)
        with self.assertRaises(CodecError):
            model.decompress(payload + b"x", 1000)

    def test_archive_is_bound_to_exact_decoder_artifact(self):
        model = TextModel.train([b"abracadabra" * 200], mode="bigram")
        codec = register_text_model(model.serialize())
        data = b"abracadabra" * 100
        archive = pack(data, codec=codec, raw_fallback=False)
        result, info = unpack(archive)
        self.assertEqual(result, data)
        self.assertEqual(info.model_sha256, model.sha256)
        header_size = PREFIX.unpack_from(archive)[2]
        header = json.loads(archive[PREFIX.size:PREFIX.size + header_size])
        header["model_sha256"] = "0" * 64
        encoded = json.dumps(header, separators=(",", ":"), sort_keys=True).encode()
        forged = PREFIX.pack(MAGIC, VERSION, len(encoded)) + encoded + archive[PREFIX.size + header_size:]
        with self.assertRaises(ArchiveError):
            unpack(forged)

    def test_old_decoder_remains_usable_after_new_model_registration(self):
        first = TextModel.train([b"AAAA BBBB"], mode="zero")
        second = TextModel.train([b"CCCC DDDD"], mode="zero")
        first_codec = register_text_model(first.serialize())
        old_archive = pack(b"AAAA", codec=first_codec, raw_fallback=False)
        second_codec = register_text_model(second.serialize())
        self.assertNotEqual(first_codec, second_codec)
        self.assertEqual(unpack(old_archive)[0], b"AAAA")


if __name__ == "__main__":
    unittest.main()
