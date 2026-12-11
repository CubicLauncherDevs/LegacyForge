import datetime
import struct
import zlib
from dataclasses import dataclass

from .net import Cache

EOCD = b"PK\x05\x06"
CENTRAL = b"PK\x01\x02"
LOCAL = b"PK\x03\x04"
MAX_MEMBER_BYTES = 32 * 1024 * 1024
MAX_ENTRIES = 100_000
EOCD_SEARCH_BYTES = 128 * 1024


class RemoteZipError(RuntimeError):
    pass


@dataclass(frozen=True)
class ZipEntry:
    name: str
    method: int
    compressed_size: int
    uncompressed_size: int
    crc32: int
    local_offset: int
    date: int
    time: int

    @property
    def is_dir(self) -> bool:
        return self.name.endswith("/")

    @property
    def timestamp(self) -> datetime.datetime | None:
        return _dos_datetime(self.date, self.time)


class RemoteZip:
    def __init__(self, url: str, cache: Cache, key: str | None = None):
        self.url = url
        self.cache = cache
        self.key = key
        self.entries: dict[str, ZipEntry] = {}
        self.total_size = 0
        self._load_directory()

    def _load_directory(self) -> None:
        tail, total = self.cache.get_tail(self.url, EOCD_SEARCH_BYTES, key=self.key)
        self.total_size = total
        eocd = _find_eocd(tail)
        if eocd is None:
            raise RemoteZipError(f"{self.url}: end of central directory not found")
        _, _, _, _, count, cd_size, cd_offset, _ = struct.unpack("<4s4H2LH", eocd)
        if count == 0xFFFF or cd_size == 0xFFFFFFFF or cd_offset == 0xFFFFFFFF:
            raise RemoteZipError(f"{self.url}: ZIP64 archives are not supported")
        if count > MAX_ENTRIES:
            raise RemoteZipError(f"{self.url}: too many entries ({count})")
        directory, _ = self.cache.get_range(
            self.url, cd_offset, cd_offset + cd_size - 1, key=self.key
        )
        self.entries = _parse_central_directory(directory, count)
        if not self.entries:
            raise RemoteZipError(f"{self.url}: empty central directory")

    def names(self) -> list[str]:
        return list(self.entries)

    def read(self, name: str, *, limit: int = MAX_MEMBER_BYTES) -> bytes:
        entry = self.entries.get(name)
        if entry is None:
            raise KeyError(name)
        if entry.uncompressed_size > limit:
            raise RemoteZipError(f"{self.url}:{name} is {entry.uncompressed_size} bytes")
        header, _ = self.cache.get_range(
            self.url, entry.local_offset, entry.local_offset + 29, key=self.key
        )
        if header[:4] != LOCAL:
            raise RemoteZipError(f"{self.url}:{name}: invalid local header")
        name_length, extra_length = struct.unpack("<HH", header[26:30])
        data_offset = entry.local_offset + 30 + name_length + extra_length
        data, _ = self.cache.get_range(
            self.url, data_offset, data_offset + entry.compressed_size - 1, key=self.key
        )
        if entry.method == 0:
            if len(data) > limit:
                raise RemoteZipError(f"{self.url}:{name} exceeds {limit} bytes")
            content = data
        elif entry.method == 8:
            decompressor = zlib.decompressobj(-15)
            try:
                content = decompressor.decompress(data, limit + 1)
            except zlib.error as error:
                raise RemoteZipError(f"{self.url}:{name}: invalid deflate data") from error
            if len(content) > limit:
                raise RemoteZipError(f"{self.url}:{name} exceeds {limit} uncompressed bytes")
            if not decompressor.eof or decompressor.unconsumed_tail:
                raise RemoteZipError(f"{self.url}:{name}: truncated or oversized deflate stream")
        else:
            raise RemoteZipError(f"{self.url}:{name}: unsupported compression method {entry.method}")
        if len(content) != entry.uncompressed_size:
            raise RemoteZipError(f"{self.url}:{name}: unexpected size")
        if zlib.crc32(content) & 0xFFFFFFFF != entry.crc32:
            raise RemoteZipError(f"{self.url}:{name}: CRC mismatch")
        return content

    def latest_timestamp(self) -> datetime.datetime | None:
        stamps = [entry.timestamp for entry in self.entries.values() if entry.timestamp]
        return max(stamps) if stamps else None

    def has_meta_inf(self) -> bool:
        return any(name.upper().startswith("META-INF/") for name in self.entries)


def _find_eocd(tail: bytes) -> bytes | None:
    index = tail.rfind(EOCD)
    while index != -1:
        if index + 22 <= len(tail):
            comment_length = struct.unpack("<H", tail[index + 20:index + 22])[0]
            if index + 22 + comment_length <= len(tail):
                return tail[index:index + 22]
        index = tail.rfind(EOCD, 0, index)
    return None


def _parse_central_directory(data: bytes, count: int) -> dict[str, ZipEntry]:
    entries: dict[str, ZipEntry] = {}
    offset = 0
    for _ in range(count):
        if offset + 46 > len(data) or data[offset:offset + 4] != CENTRAL:
            raise RemoteZipError("invalid central directory")
        fields = struct.unpack("<4s6H3L5H2L", data[offset:offset + 46])
        method = fields[4]
        crc32 = fields[7]
        compressed_size = fields[8]
        uncompressed_size = fields[9]
        name_length = fields[10]
        extra_length = fields[11]
        comment_length = fields[12]
        local_offset = fields[16]
        name_end = offset + 46 + name_length
        name = data[offset + 46:name_end].decode("utf-8", errors="replace")
        if compressed_size == 0xFFFFFFFF or uncompressed_size == 0xFFFFFFFF or local_offset == 0xFFFFFFFF:
            raise RemoteZipError("ZIP64 entries are not supported")
        entries[name] = ZipEntry(
            name=name,
            method=method,
            compressed_size=compressed_size,
            uncompressed_size=uncompressed_size,
            crc32=crc32,
            local_offset=local_offset,
            date=fields[6],
            time=fields[5],
        )
        offset = name_end + extra_length + comment_length
    return entries


def _dos_datetime(date: int, time: int) -> datetime.datetime | None:
    year = 1980 + ((date >> 9) & 0x7F)
    month = (date >> 5) & 0x0F
    day = date & 0x1F
    hour = (time >> 11) & 0x1F
    minute = (time >> 5) & 0x3F
    second = (time & 0x1F) * 2
    try:
        return datetime.datetime(year, month, day, hour, minute, second, tzinfo=datetime.timezone.utc)
    except ValueError:
        return None
