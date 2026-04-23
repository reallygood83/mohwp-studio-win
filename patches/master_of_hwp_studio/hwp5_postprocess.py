"""HWP 5.0 binary post-processing for Studio save output.

Problem: the rhwp editor writes tables with anchor flags that Hanword desktop
mis-interprets on open. Nested tables (a table placed inside a cell of another
table) get lifted out of their parent cell, and top-level tables sometimes
fail to stay within their page area.

Fix: after the editor exports .hwp bytes, walk each `BodyText/SectionN`
stream, find `HWPTAG_CTRL_HEADER` records for tables (chid='tbl '), and OR
safe-default bits into the `flags` UINT32:

- For every table: bit 13 `restrict_in_page` ("쪽 영역 안으로 제한")
- For tables whose record level > 1 (nested in a cell): also bit 0 `inline`
  ("글자처럼 취급") — required so Hanword keeps them inside the parent cell

Architecture: read all streams/storages via olefile, modify the section
streams in memory, then rewrite the entire CFBF via pywin32 IStorage
(`pythoncom.StgCreateDocfile`). The size of recompressed section streams is
no longer constrained to match the original, so standard zlib compression is
used. Trade-off: file size may grow by a sector or two due to CFBF padding,
which is inconsequential for HWP readers.

All error paths fall through to returning the original input unchanged.
"""

from __future__ import annotations

import os
import sys
import tempfile
import zlib
from io import BytesIO

import olefile

HWPTAG_BEGIN = 0x010
HWPTAG_CTRL_HEADER = HWPTAG_BEGIN + 55  # 0x47
TABLE_CHID_ON_DISK = b" lbt"  # LE bytes of UINT32 'tbl '
INLINE_BIT = 1 << 0  # CommonControlFlags bit 0: 글자처럼 취급 (nested tables)
RESTRICT_IN_PAGE_BIT = 1 << 13  # bit 13: 쪽 영역 안으로 제한 (all tables)


def fix_table_flags(raw_bytes: bytes) -> bytes:
    """Return `raw_bytes` with safe-default table flags applied.

    Sets `restrict_in_page` on every table, and additionally `inline` on
    nested tables. Fail-safe: any exception returns the original bytes.
    """
    try:
        result = _apply(raw_bytes)
        changed = result is not raw_bytes and result != raw_bytes
        print(
            f"[hwp5_postprocess] input={len(raw_bytes)}B changed={changed} output={len(result)}B",
            file=sys.stderr, flush=True,
        )
        return result
    except Exception as exc:
        print(f"[hwp5_postprocess] exception: {exc!r}", file=sys.stderr, flush=True)
        return raw_bytes


def _apply(raw: bytes) -> bytes:
    if not raw or not olefile.isOleFile(data=raw):
        return raw

    # Phase 1: read everything via olefile.
    streams: list[tuple[tuple[str, ...], bytes]] = []
    storage_paths: list[tuple[str, ...]] = []
    with olefile.OleFileIO(BytesIO(raw)) as ole:
        for entry in ole.listdir(streams=True, storages=True):
            path = tuple(entry)
            entry_type = ole.get_type(entry)
            if entry_type == olefile.STGTY_STREAM:
                streams.append((path, ole.openstream(entry).read()))
            elif entry_type == olefile.STGTY_STORAGE:
                storage_paths.append(path)

    # Phase 2: modify the BodyText/SectionN streams in memory.
    any_changed = False
    new_streams: list[tuple[tuple[str, ...], bytes]] = []
    for path, data in streams:
        if len(path) == 2 and path[0] == "BodyText" and path[1].startswith("Section"):
            modified = _rewrite_section(data)
            if modified is not None and modified != data:
                new_streams.append((path, modified))
                any_changed = True
                continue
        new_streams.append((path, data))

    if not any_changed:
        return raw

    # Phase 3: rewrite the compound file via Windows IStorage.
    return _rewrite_compound(new_streams, storage_paths)


def _rewrite_section(compressed: bytes) -> bytes | None:
    """Decompress, flip table flags, recompress (not size-constrained)."""
    try:
        decompressed = zlib.decompress(compressed, wbits=-15)
    except zlib.error:
        return None

    modified, changed = _flip_table_flags(bytearray(decompressed))
    if not changed:
        return None

    # Recompress with zlib default level 6 to match rhwp editor output style.
    # wbits=-15 = raw DEFLATE (no zlib/gzip wrapper), matching HWP5 convention.
    compressor = zlib.compressobj(6, zlib.DEFLATED, -15)
    return compressor.compress(bytes(modified)) + compressor.flush(zlib.Z_FINISH)


def _flip_table_flags(data: bytearray) -> tuple[bytearray, bool]:
    """Walk records; OR safe-default bits into every table CTRL_HEADER's flags.

    For all tables: set `restrict_in_page` (bit 13).
    For nested tables (record level > 1): additionally set `inline` (bit 0).
    """
    offset = 0
    changed = False
    length = len(data)
    while offset + 4 <= length:
        header = int.from_bytes(data[offset : offset + 4], "little")
        tag = header & 0x3FF
        level = (header >> 10) & 0x3FF
        size = (header >> 20) & 0xFFF
        payload_start = offset + 4
        if size == 0xFFF:
            if payload_start + 4 > length:
                break
            size = int.from_bytes(data[payload_start : payload_start + 4], "little")
            payload_start += 4
        payload_end = payload_start + size
        if payload_end > length:
            break

        if (
            tag == HWPTAG_CTRL_HEADER
            and size >= 8
            and data[payload_start : payload_start + 4] == TABLE_CHID_ON_DISK
        ):
            flags_off = payload_start + 4
            flags = int.from_bytes(data[flags_off : flags_off + 4], "little")
            new_flags = flags | RESTRICT_IN_PAGE_BIT
            if level > 1:
                new_flags |= INLINE_BIT
            if new_flags != flags:
                data[flags_off : flags_off + 4] = new_flags.to_bytes(4, "little")
                changed = True

        offset = payload_end

    return data, changed


def _rewrite_compound(
    streams: list[tuple[tuple[str, ...], bytes]],
    storage_paths: list[tuple[str, ...]],
) -> bytes:
    """Build a new CFBF file with the given stream/storage tree via pywin32 COM."""
    import pythoncom
    import win32com.storagecon as sc

    flags = sc.STGM_CREATE | sc.STGM_READWRITE | sc.STGM_SHARE_EXCLUSIVE
    fd, tmp_path = tempfile.mkstemp(suffix=".hwp")
    os.close(fd)
    try:
        root = pythoncom.StgCreateDocfile(tmp_path, flags, 0)
        try:
            # Create storages in ascending depth order.
            storage_map: dict[tuple[str, ...], object] = {(): root}
            for path in sorted(storage_paths, key=len):
                parent = storage_map[path[:-1]]
                sub = parent.CreateStorage(
                    path[-1],
                    sc.STGM_CREATE | sc.STGM_READWRITE | sc.STGM_SHARE_EXCLUSIVE,
                    0, 0,
                )
                storage_map[path] = sub

            # Write streams.
            for path, data in streams:
                parent = storage_map[path[:-1]]
                stm = parent.CreateStream(
                    path[-1],
                    sc.STGM_CREATE | sc.STGM_READWRITE | sc.STGM_SHARE_EXCLUSIVE,
                    0, 0,
                )
                stm.Write(data)
                del stm

            root.Commit(0)
            # Release sub-storage handles before root.
            for k in list(storage_map):
                if k:
                    del storage_map[k]
        finally:
            del root

        with open(tmp_path, "rb") as f:
            return f.read()
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
