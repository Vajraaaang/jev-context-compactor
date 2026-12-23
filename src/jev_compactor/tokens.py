"""Pinned, local-only tokenizer. Never call the downloading registry."""

import gzip
import zlib
from base64 import b64decode
from functools import cache
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
from importlib.resources import files

import tiktoken

MODE = "o200k_base/tiktoken-0.14.0"
RANKS_SHA256 = "446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d"

# o200k_base from tiktoken_ext.openai_public, MIT. See NOTICE.
_UPPER = r"[\p{Lu}\p{Lt}\p{Lm}\p{Lo}\p{M}]"
_LOWER = r"[\p{Ll}\p{Lm}\p{Lo}\p{M}]"
_SUFFIX = r"(?i:'s|'t|'re|'ve|'m|'ll|'d)?"
_PATTERN = "|".join(
    (
        rf"[^\r\n\p{{L}}\p{{N}}]?{_UPPER}*{_LOWER}+{_SUFFIX}",
        rf"[^\r\n\p{{L}}\p{{N}}]?{_UPPER}+{_LOWER}*{_SUFFIX}",
        r"\p{N}{1,3}",
        r" ?[^\s\p{L}\p{N}]+[\r\n/]*",
        r"\s*[\r\n]+",
        r"\s+(?!\S)",
        r"\s+",
    )
)


class TokenizerError(RuntimeError):
    """The offline vocabulary is missing or does not match the lock."""


@cache
def _encoding() -> tiktoken.Encoding:
    try:
        if tiktoken.__version__ != "0.14.0" or version("puretiktoken") != "0.2.1":
            raise ValueError
        data = files("puretiktoken").joinpath("data", "o200k_base.tiktoken.gz")
        raw = gzip.decompress(data.read_bytes())
        if sha256(raw).hexdigest() != RANKS_SHA256:
            raise ValueError
    except (OSError, ImportError, PackageNotFoundError, EOFError, ValueError, zlib.error) as exc:
        raise TokenizerError(
            "Missing or invalid local o200k_base. Reinstall locked dependencies."
        ) from exc
    ranks = {b64decode(piece): int(rank) for piece, rank in map(bytes.split, raw.splitlines())}
    return tiktoken.Encoding(
        "o200k_base", pat_str=_PATTERN, mergeable_ranks=ranks, special_tokens={}
    )


def count_tokens(text: str) -> int:
    """Count ordinary UTF-8 text with no special-token interpretation or normalization."""
    return len(_encoding().encode_ordinary(text))
