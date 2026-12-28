"""Spec-compliant TIStream / TOStream tokenizer and parser for OpenToonz .tnz and .tpl files.

Implements OpenToonz's non-standard XML-like streaming format (tstream.cpp):
- Optional TABc / TNZC LZ4-compressed container detection
- C-style backslash escapes (\\\", \\', \\\\) in quoted attributes and strings
- Unescaped &, <, > in text content
- Quoted strings immediately adjacent to subsequent tokens without whitespace
- Bare attributes without '='
- Tag/attribute names starting with digits
- TFilePath quoted string parsing preserving backslashes
- Pointer deduplication DAG table (id='N' / <tag id='N'/>)
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional, Union


class TStreamError(ValueError):
    """Raised when a TIStream input violates OpenToonz stream syntax."""


@dataclass
class TTag:
    """Represents a parsed OpenToonz stream tag."""

    name: str
    attrs: dict[str, str] = field(default_factory=dict)
    is_begin: bool = True
    is_end: bool = False

    @property
    def is_self_closing(self) -> bool:
        return self.is_begin and self.is_end

    def get_int_attr(self, key: str, default: Optional[int] = None) -> Optional[int]:
        val = self.attrs.get(key)
        if val is None:
            return default
        return int(val)


@dataclass
class TNode:
    """Generic tree node produced by parse_tstream()."""

    tag: str
    attrs: dict[str, str] = field(default_factory=dict)
    children: list[Union["TNode", str]] = field(default_factory=list)
    self_closing: bool = False


def decompress_tstream_container(data: bytes) -> str:
    """Decode plaintext or legacy TABc/TNZC LZ4-compressed TIStream bytes to str."""
    if not data:
        return ""

    # Strip UTF-8 BOM if present
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]

    magic = data[:4]
    if magic in (b"TABc", b"TNZC"):
        try:
            import lz4.frame  # type: ignore[import-not-found]
        except ImportError as exc:
            raise TStreamError(
                f"Stream uses legacy compressed header {magic!r}; "
                "install the optional 'lz4' package to decompress it."
            ) from exc

        if magic == b"TABc":
            if len(data) < 16:
                raise TStreamError("Truncated TABc header")
            endian_marker = struct.unpack_from("<I", data, 4)[0]
            if endian_marker == 0x0A0B0C0D:
                fmt = "<II"
            elif endian_marker == 0x0D0C0B0A:
                fmt = ">II"
            else:
                raise TStreamError(f"Invalid TABc endian marker: 0x{endian_marker:08x}")
            _out_len, in_len = struct.unpack_from(fmt, data, 8)
            if in_len > 100_000_000:
                raise TStreamError(f"TABc compressed length exceeds limit: {in_len}")
            payload = data[16 : 16 + in_len]
        else:
            # TNZC: 4B magic + size_t out_len + size_t in_len (assume 8B or 4B)
            if len(data) < 20:
                raise TStreamError("Truncated TNZC header")
            _out_len, in_len = struct.unpack_from("<QQ", data, 4)
            if 20 + in_len <= len(data):
                payload = data[20 : 20 + in_len]
            else:
                _out_len32, in_len32 = struct.unpack_from("<II", data, 4)
                payload = data[12 : 12 + in_len32]

        decompressed = lz4.frame.decompress(payload)
        return decompressed.decode("utf-8", errors="replace")

    return data.decode("utf-8", errors="replace")


def _is_ident_start(ch: str) -> bool:
    return ch.isalnum()


def _is_ident_char(ch: str) -> bool:
    return ch.isalnum() or ch in "_.-"


def _is_unquoted_string_char(ch: str) -> bool:
    return ch.isalnum() or ch in "_&#;%"


class TStreamReader:
    """Cursor-based TIStream reader faithfully matching OpenToonz tstream.cpp."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.length = len(text)
        self.pos = 0
        self.version: tuple[int, int] = (0, 0)
        self.persist_table: dict[int, Any] = {}
        self.tag_stack: list[str] = []
        self._peeked_tag: Optional[tuple[TTag, int]] = None

    @classmethod
    def from_bytes(cls, data: bytes) -> "TStreamReader":
        return cls(decompress_tstream_container(data))

    @classmethod
    def from_path(cls, path: Union[str, Path]) -> "TStreamReader":
        return cls.from_bytes(Path(path).read_bytes())

    def _invalidate_peek(self) -> None:
        self._peeked_tag = None

    def _skip_ws(self) -> None:
        text = self.text
        n = self.length
        p = self.pos
        while p < n and text[p].isspace():
            p += 1
        self.pos = p

    def _skip_ws_and_comments(self) -> None:
        text = self.text
        n = self.length
        while True:
            self._skip_ws()
            if self.pos + 3 < n and text[self.pos : self.pos + 4] == "<!--":
                end = text.find("-->", self.pos + 4)
                if end == -1:
                    self.pos = n
                    return
                self.pos = end + 3
            else:
                return

    def _try_parse_tag_at(self, start_pos: int) -> Optional[tuple[TTag, int]]:
        """Attempt to parse a tag starting at start_pos (which must point to '<').

        Returns (TTag, new_pos) if valid tag syntax, or None if '<' is literal text.
        """
        text = self.text
        n = self.length
        p = start_pos
        if p >= n or text[p] != "<":
            return None
        p += 1

        # Skip optional whitespace after '<'
        while p < n and text[p].isspace():
            p += 1
        if p >= n:
            return None

        is_end = False
        if text[p] == "/":
            is_end = True
            p += 1
            while p < n and text[p].isspace():
                p += 1

        if p >= n or not _is_ident_start(text[p]):
            return None

        # Parse tag name
        name_start = p
        while p < n and _is_ident_char(text[p]):
            p += 1
        name = text[name_start:p]

        if is_end:
            while p < n and text[p].isspace():
                p += 1
            if p >= n or text[p] != ">":
                return None
            return TTag(name=name, attrs={}, is_begin=False, is_end=True), p + 1

        # Parse attributes until '>' or '/>'
        attrs: dict[str, str] = {}
        self_closing = False
        while p < n:
            while p < n and text[p].isspace():
                p += 1
            if p >= n:
                raise TStreamError(f"Unterminated tag <{name}> at offset {start_pos}")

            ch = text[p]
            if ch == ">":
                p += 1
                break
            if ch == "/":
                p += 1
                while p < n and text[p].isspace():
                    p += 1
                if p >= n or text[p] != ">":
                    raise TStreamError(f"Expected '>' after '/' in <{name}> at offset {p}")
                self_closing = True
                p += 1
                break

            if not _is_ident_start(ch):
                # Likely literal '<' in text, not a real tag
                return None

            attr_start = p
            while p < n and _is_ident_char(text[p]):
                p += 1
            attr_name = text[attr_start:p]

            while p < n and text[p].isspace():
                p += 1

            if p < n and text[p] == "=":
                p += 1
                while p < n and text[p].isspace():
                    p += 1
                if p >= n or text[p] not in ('"', "'"):
                    raise TStreamError(
                        f"Expected quoted attribute value for {attr_name} in <{name}> at offset {p}"
                    )
                quote = text[p]
                p += 1
                buf: list[str] = []
                while p < n:
                    c = text[p]
                    if c == "\\":
                        p += 1
                        if p >= n:
                            raise TStreamError(f"Unterminated escape in attribute {attr_name}")
                        esc = text[p]
                        if esc in ('"', "'", "\\"):
                            buf.append(esc)
                        else:
                            # Be tolerant on unknown escapes in attributes
                            buf.append("\\")
                            buf.append(esc)
                        p += 1
                    elif c == quote:
                        p += 1
                        break
                    else:
                        buf.append(c)
                        p += 1
                else:
                    raise TStreamError(f"Unterminated quoted attribute {attr_name} in <{name}>")
                attrs[attr_name] = "".join(buf)
            else:
                # Bare attribute without '=' (allowed by OpenToonz matchTag)
                attrs[attr_name] = ""

        return TTag(name=name, attrs=attrs, is_begin=True, is_end=self_closing), p

    def peek_tag(self) -> Optional[TTag]:
        """Peek at the next tag if one immediately follows whitespace/comments."""
        self._skip_ws_and_comments()
        if self._peeked_tag is not None:
            return self._peeked_tag[0]
        if self.pos < self.length and self.text[self.pos] == "<":
            parsed = self._try_parse_tag_at(self.pos)
            if parsed is not None:
                self._peeked_tag = parsed
                return parsed[0]
        return None

    def eos(self) -> bool:
        """Return True if at EOF or if the next token is a closing tag </...>."""
        self._skip_ws_and_comments()
        if self.pos >= self.length:
            return True
        tag = self.peek_tag()
        if tag is not None and not tag.is_begin and tag.is_end:
            return True
        return False

    def is_next_tag(self) -> bool:
        """Return True if the next token is a begin or self-closing tag."""
        tag = self.peek_tag()
        return tag is not None and tag.is_begin

    def match_tag(self) -> Optional[TTag]:
        """Consume and return the next begin/self-closing tag, or None if not a begin tag."""
        tag = self.peek_tag()
        if tag is None or not tag.is_begin:
            return None
        assert self._peeked_tag is not None
        self.pos = self._peeked_tag[1]
        self._invalidate_peek()
        if not tag.is_self_closing:
            self.tag_stack.append(tag.name)
        return tag

    def match_end_tag(self) -> str:
        """Consume and return the name of the next closing tag </name>."""
        tag = self.peek_tag()
        if tag is None or tag.is_begin or not tag.is_end:
            snippet = self.text[self.pos : self.pos + 40]
            raise TStreamError(f"Expected end tag at offset {self.pos}, found {snippet!r}")
        assert self._peeked_tag is not None
        self.pos = self._peeked_tag[1]
        self._invalidate_peek()
        if self.tag_stack and self.tag_stack[-1] == tag.name:
            self.tag_stack.pop()
        elif tag.name in self.tag_stack:
            # Recover gracefully if an inner tag was unclosed
            while self.tag_stack and self.tag_stack[-1] != tag.name:
                self.tag_stack.pop()
            if self.tag_stack:
                self.tag_stack.pop()
        return tag.name

    def skip_current_tag(self) -> None:
        """Skip all remaining content of the currently open tag and consume its end tag."""
        depth = 1
        text = self.text
        n = self.length
        while depth > 0:
            self._skip_ws_and_comments()
            if self.pos >= n:
                return
            if text[self.pos] == '"':
                # Skip quoted string so '<' or '>' inside quotes doesn't confuse tag depth
                self.read_string()
                continue
            tag = self.peek_tag()
            if tag is not None:
                assert self._peeked_tag is not None
                self.pos = self._peeked_tag[1]
                self._invalidate_peek()
                if tag.is_self_closing:
                    continue
                if tag.is_begin:
                    depth += 1
                    self.tag_stack.append(tag.name)
                else:
                    depth -= 1
                    if self.tag_stack and self.tag_stack[-1] == tag.name:
                        self.tag_stack.pop()
            else:
                self.pos += 1
                self._invalidate_peek()

    def read_string(self) -> str:
        """Read a TIStream string token (quoted or unquoted).

        Quoted strings unescape \\\", \\', \\\\ (keeping other \\x) and do NOT require
        trailing whitespace, handling OpenToonz's adjacent token quirk like
        '"|-1464902653_15724-0"color_0'.
        """
        self._skip_ws_and_comments()
        self._invalidate_peek()
        text = self.text
        n = self.length
        if self.pos >= n:
            return ""

        if text[self.pos] == '"':
            self.pos += 1
            buf: list[str] = []
            while self.pos < n:
                c = text[self.pos]
                if c == "\\":
                    if self.pos + 1 < n:
                        nxt = text[self.pos + 1]
                        if nxt in ('"', "'", "\\"):
                            buf.append(nxt)
                        else:
                            buf.append("\\")
                            buf.append(nxt)
                        self.pos += 2
                    else:
                        buf.append("\\")
                        self.pos += 1
                elif c == '"':
                    self.pos += 1
                    break
                else:
                    buf.append(c)
                    self.pos += 1
            return "".join(buf)

        # Unquoted string: if a valid tag starts here, don't consume it
        if text[self.pos] == "<" and self._try_parse_tag_at(self.pos) is not None:
            return ""

        # First char is always consumed, then greedy [A-Za-z0-9_&#;%]
        # (also allow '.' or '-' when part of a numeric token or identifier if needed?
        # Follow OpenToonz tstream.cpp:950-965 strictly, plus check for numeric/token safety.)
        start = self.pos
        self.pos += 1
        while self.pos < n and _is_unquoted_string_char(text[self.pos]):
            self.pos += 1
        return text[start : self.pos]

    def read_token(self) -> str:
        """Read a general whitespace/tag-delimited or quoted token (handles floats/negatives/paths)."""
        self._skip_ws_and_comments()
        self._invalidate_peek()
        text = self.text
        n = self.length
        if self.pos >= n:
            return ""
        if text[self.pos] == '"':
            return self.read_string()
        if text[self.pos] == "<" and self._try_parse_tag_at(self.pos) is not None:
            return ""
        start = self.pos
        while self.pos < n and not text[self.pos].isspace():
            if text[self.pos] == "<" and self._try_parse_tag_at(self.pos) is not None:
                break
            if text[self.pos] == '"':
                break
            self.pos += 1
        return text[start : self.pos]

    def read_filepath(self) -> str:
        """Read a TFilePath token, preserving backslashes inside quoted paths."""
        self._skip_ws_and_comments()
        self._invalidate_peek()
        text = self.text
        n = self.length
        if self.pos >= n:
            return ""
        if text[self.pos] == '"':
            self.pos += 1
            buf: list[str] = []
            escape_next = False
            while self.pos < n:
                c = text[self.pos]
                self.pos += 1
                if escape_next:
                    buf.append(c)
                    escape_next = False
                elif c == "\\":
                    # Preserve backslash unless it's escaping a quote
                    if self.pos < n and text[self.pos] == '"':
                        escape_next = True
                    else:
                        buf.append(c)
                elif c == '"':
                    break
                else:
                    buf.append(c)
            return "".join(buf)
        return self.read_token()

    def read_int(self) -> int:
        tok = self.read_token()
        if not tok:
            raise TStreamError(f"Expected integer at offset {self.pos}")
        return int(tok)

    def read_float(self) -> float:
        tok = self.read_token()
        if not tok:
            raise TStreamError(f"Expected float at offset {self.pos}")
        return float(tok)

    def read_pixel32(self) -> tuple[int, int, int, int]:
        r = self.read_int()
        g = self.read_int()
        b = self.read_int()
        a = self.read_int()
        return (r, g, b, a)

    def read_all_tokens(self) -> list[str]:
        """Read all tokens until eos() (end tag or EOF), skipping any unexpected child tags."""
        tokens: list[str] = []
        while not self.eos():
            if self.is_next_tag():
                tag = self.match_tag()
                if tag is not None and not tag.is_self_closing:
                    self.skip_current_tag()
                continue
            tok = self.read_token()
            if not tok:
                break
            tokens.append(tok)
        return tokens

    def read_text_content(self) -> str:
        """Read all raw text until the next tag or EOF, trimmed."""
        self._skip_ws_and_comments()
        self._invalidate_peek()
        start = self.pos
        text = self.text
        n = self.length
        while self.pos < n:
            if text[self.pos] == "<" and self._try_parse_tag_at(self.pos) is not None:
                break
            self.pos += 1
        return text[start : self.pos].strip()

    def resolve_persist(self, tag: TTag) -> tuple[Optional[int], Optional[Any], bool]:
        """Inspect a TPersist tag's 'id' attribute.

        Returns (persist_id, existing_object_or_None, is_reference).
        """
        pid = tag.get_int_attr("id")
        if pid is None:
            return None, None, False
        if tag.is_self_closing and pid in self.persist_table:
            return pid, self.persist_table[pid], True
        return pid, self.persist_table.get(pid), tag.is_self_closing

    def register_persist(self, persist_id: Optional[int], obj: Any) -> None:
        if persist_id is not None:
            self.persist_table[persist_id] = obj


def parse_tstream(source: Union[str, bytes, Path]) -> TNode:
    """Parse an OpenToonz TIStream document into a generic TNode tree."""
    if isinstance(source, Path):
        reader = TStreamReader.from_path(source)
    elif isinstance(source, bytes):
        reader = TStreamReader.from_bytes(source)
    else:
        reader = TStreamReader(source)

    root_tag = reader.match_tag()
    if root_tag is None:
        raise TStreamError("No root tag found in TIStream")
    return _parse_node(reader, root_tag)


def _parse_node(reader: TStreamReader, tag: TTag) -> TNode:
    node = TNode(tag=tag.name, attrs=dict(tag.attrs), self_closing=tag.is_self_closing)
    if tag.is_self_closing:
        return node

    while not reader.eos():
        if reader.is_next_tag():
            child_tag = reader.match_tag()
            assert child_tag is not None
            node.children.append(_parse_node(reader, child_tag))
        else:
            tok = reader.read_token()
            if tok:
                node.children.append(tok)
    reader.match_end_tag()
    return node
