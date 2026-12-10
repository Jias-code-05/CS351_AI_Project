"""Byte-exact compression primitives and the Omni archive format."""

from .archive import ArchiveInfo, pack, unpack
from .exceptions import ArchiveError, CodecError

__all__ = ["ArchiveError", "ArchiveInfo", "CodecError", "pack", "unpack"]
