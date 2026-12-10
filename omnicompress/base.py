from abc import ABC, abstractmethod


class BaseCompressor(ABC):
    name: str
    levels: tuple[int, ...]

    @abstractmethod
    def compress(self, data: bytes, level: int | None = None) -> bytes: ...

    @abstractmethod
    def decompress(self, data: bytes, max_output: int) -> bytes: ...

    def validate_level(self, level: int | None) -> None:
        if level is not None and level not in self.levels:
            raise ValueError(f"unsupported {self.name} level: {level}")
