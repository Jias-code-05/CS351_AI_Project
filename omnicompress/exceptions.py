class CodecError(ValueError):
    """A codec cannot safely encode or decode the supplied bytes."""


class ArchiveError(ValueError):
    """An archive is malformed, unsupported or corrupt."""
