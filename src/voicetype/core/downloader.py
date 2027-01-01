"""Fast multi-connection HTTP Range downloader and remote ZIP selective entry extractor."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import logging
import os
from pathlib import Path
import struct
import threading
import time
from typing import Callable, Iterable, Optional, Tuple
import urllib.request
import zlib

from voicetype.system.uninstall import format_size

log = logging.getLogger("voicetype.downloader")

USER_AGENT = "VoiceType/1.5"
ProgressCallback = Callable[[int, int, float], None]  # (done_bytes, total_bytes, speed_bps)


def format_progress_detail(done: int, total: int, speed_bps: float = 0.0) -> str:
    base = f"{format_size(done)} / {format_size(total)}" if total > 0 else format_size(done)
    if speed_bps >= 50_000:
        mb_s = speed_bps / (1024 * 1024)
        return f"{base}  •  {mb_s:.1f} MB/s"
    return base


def _probe_http_details(url: str, timeout: int = 15) -> Tuple[int, bool, str]:
    """Return (content_length, supports_range, final_url) via HEAD request."""
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        total = int(resp.headers.get("Content-Length") or 0)
        accept = str(resp.headers.get("Accept-Ranges") or "").lower()
        final_url = resp.geturl() if hasattr(resp, "geturl") else url
        return total, ("bytes" in accept and total > 0), (final_url or url)


def _probe_http(url: str, timeout: int = 15) -> Tuple[int, bool]:
    """Return (content_length, supports_range) via HEAD request."""
    total, supports_range, _final = _probe_http_details(url, timeout=timeout)
    return total, supports_range


def _download_single_stream(
    url: str,
    dest_path: Path,
    tmp_path: Path,
    *,
    expected_total: int = 0,
    on_progress: Optional[ProgressCallback] = None,
    timeout: int = 45,
) -> Path:
    t0 = time.monotonic()
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    done = 0
    last_emit = 0.0
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            hdr_total = int(resp.headers.get("Content-Length") or 0)
            total = hdr_total or expected_total
            with open(tmp_path, "wb") as out:
                while True:
                    chunk = resp.read(256 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
                    done += len(chunk)
                    now = time.monotonic()
                    if on_progress and (now - last_emit >= 0.15 or (total > 0 and done >= total)):
                        last_emit = now
                        speed = done / max(0.05, now - t0)
                        on_progress(done, total, speed)
        if total > 0 and done != total:
            raise RuntimeError(f"Incomplete download ({done} / {total} bytes)")
        if done == 0:
            raise RuntimeError("Downloaded 0 bytes")
        if on_progress:
            speed = done / max(0.05, time.monotonic() - t0)
            on_progress(done, total or done, speed)
        os.replace(tmp_path, dest_path)
        return dest_path
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _fetch_range_bytes(url: str, start: int, end: int, timeout: int = 30, retries: int = 3) -> bytes:
    last_err: Optional[Exception] = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": USER_AGENT, "Range": f"bytes={start}-{end}"},
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except Exception as exc:
            last_err = exc
            if attempt + 1 < retries:
                time.sleep(0.5 * (attempt + 1))
    raise RuntimeError(f"Range fetch failed ({start}-{end}): {last_err}")


class _RangeNotSupportedError(RuntimeError):
    """Raised when a server ignores the HTTP Range header and returns full 200 OK."""


def download_file_parallel(
    url: str,
    dest_path: Path,
    *,
    max_workers: int = 6,
    on_progress: Optional[ProgressCallback] = None,
    timeout: int = 45,
) -> Path:
    """Download a file using parallel HTTP Range streams when supported (3-5x faster on high-latency links)."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest_path.with_suffix(dest_path.suffix + ".part")

    total = 0
    supports_range = False
    resolved_url = url
    try:
        total, supports_range, resolved_url = _probe_http_details(url, timeout=15)
    except Exception:
        pass

    # Single-stream fallback for small files (< 4 MB) or servers without byte-range support
    if not supports_range or total < 4 * 1024 * 1024 or max_workers <= 1:
        return _download_single_stream(
            url,
            dest_path,
            tmp_path,
            expected_total=total,
            on_progress=on_progress,
            timeout=timeout,
        )

    t0 = time.monotonic()

    # Multi-stream parallel HTTP Range download
    chunk_size = max(1 * 1024 * 1024, (total + max_workers * 4 - 1) // (max_workers * 4))
    chunk_size = min(chunk_size, 8 * 1024 * 1024)
    ranges = []
    offset = 0
    while offset < total:
        end = min(total - 1, offset + chunk_size - 1)
        ranges.append((offset, end))
        offset = end + 1

    # Single shared file handle protected by write_lock avoids Windows concurrent handle/AV conflicts
    out_file = open(tmp_path, "wb")
    out_file.truncate(total)

    lock = threading.Lock()
    write_lock = threading.Lock()
    progress_state = {"done": 0, "last_emit": 0.0}

    def _download_slice(start: int, end: int) -> None:
        expected_len = end - start + 1
        last_err: Optional[Exception] = None
        for attempt in range(3):
            target_url = resolved_url if attempt == 0 else url
            written_this_attempt = 0
            try:
                req = urllib.request.Request(
                    target_url,
                    headers={"User-Agent": USER_AGENT, "Range": f"bytes={start}-{end}"},
                )
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    status = getattr(resp, "status", None)
                    if status is not None and status != 206:
                        raise _RangeNotSupportedError(f"Expected HTTP 206, got {status}")
                    pos = start
                    while True:
                        buf = resp.read(256 * 1024)
                        if not buf:
                            break
                        if written_this_attempt + len(buf) > expected_len:
                            raise _RangeNotSupportedError("Range slice exceeded expected byte count")
                        with write_lock:
                            out_file.seek(pos)
                            out_file.write(buf)
                        pos += len(buf)
                        written_this_attempt += len(buf)
                        with lock:
                            progress_state["done"] += len(buf)
                            done_now = progress_state["done"]
                            now = time.monotonic()
                            should_emit = on_progress is not None and (
                                now - progress_state["last_emit"] >= 0.15 or done_now >= total
                            )
                            if should_emit:
                                progress_state["last_emit"] = now
                        if should_emit and on_progress is not None:
                            speed = done_now / max(0.05, now - t0)
                            on_progress(min(done_now, total), total, speed)
                if written_this_attempt != expected_len:
                    raise RuntimeError(
                        f"Short range read ({written_this_attempt}/{expected_len} bytes)"
                    )
                return
            except _RangeNotSupportedError:
                raise
            except Exception as exc:
                if written_this_attempt:
                    with lock:
                        progress_state["done"] = max(0, progress_state["done"] - written_this_attempt)
                last_err = exc
                if attempt < 2:
                    time.sleep(0.5 * (attempt + 1))
        raise RuntimeError(f"Parallel chunk {start}-{end} failed: {last_err}")

    try:
        try:
            with ThreadPoolExecutor(max_workers=max_workers) as pool:
                futures = [pool.submit(_download_slice, s, e) for s, e in ranges]
                for fut in as_completed(futures):
                    fut.result()
        finally:
            out_file.close()

        actual_size = tmp_path.stat().st_size if tmp_path.exists() else 0
        if actual_size != total:
            raise RuntimeError(f"Parallel download size mismatch ({actual_size} != {total})")
        if on_progress:
            speed = total / max(0.05, time.monotonic() - t0)
            on_progress(total, total, speed)
        os.replace(tmp_path, dest_path)
        return dest_path
    except _RangeNotSupportedError:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        log.info("Server ignored HTTP Range for %s; falling back to single stream", dest_path.name)
        return _download_single_stream(
            url,
            dest_path,
            tmp_path,
            expected_total=total,
            on_progress=on_progress,
            timeout=timeout,
        )
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _parse_zip_central_directory(cd_bytes: bytes) -> list[dict]:
    """Parse ZIP central directory headers (supports ZIP32 and ZIP64 extra fields)."""
    entries: list[dict] = []
    pos = 0
    n = len(cd_bytes)
    while pos + 46 <= n and cd_bytes[pos : pos + 4] == b"PK\x01\x02":
        (
            comp_method,
            _mod_time,
            _mod_date,
            crc32,
            comp_size,
            uncomp_size,
            fn_len,
            ex_len,
            cm_len,
            _disk,
            _int_attr,
            _ext_attr,
            local_off,
        ) = struct.unpack("<HHHIIIHHHHHII", cd_bytes[pos + 10 : pos + 46])

        fn_start = pos + 46
        fn_end = fn_start + fn_len
        ex_end = fn_end + ex_len
        filename = cd_bytes[fn_start:fn_end].decode("utf-8", errors="ignore")
        extra = cd_bytes[fn_end:ex_end]

        # Handle ZIP64 extended information field (header ID 0x0001)
        if 0xFFFFFFFF in (comp_size, uncomp_size, local_off):
            ep = 0
            while ep + 4 <= len(extra):
                hid, hsz = struct.unpack("<HH", extra[ep : ep + 4])
                ep += 4
                if hid == 0x0001:
                    fpos = ep
                    if uncomp_size == 0xFFFFFFFF and fpos + 8 <= ep + hsz:
                        uncomp_size = struct.unpack("<Q", extra[fpos : fpos + 8])[0]
                        fpos += 8
                    if comp_size == 0xFFFFFFFF and fpos + 8 <= ep + hsz:
                        comp_size = struct.unpack("<Q", extra[fpos : fpos + 8])[0]
                        fpos += 8
                    if local_off == 0xFFFFFFFF and fpos + 8 <= ep + hsz:
                        local_off = struct.unpack("<Q", extra[fpos : fpos + 8])[0]
                    break
                ep += hsz

        entries.append(
            {
                "filename": filename,
                "basename": Path(filename).name.lower(),
                "comp_method": comp_method,
                "crc32": crc32,
                "comp_size": comp_size,
                "uncomp_size": uncomp_size,
                "local_off": local_off,
            }
        )
        pos = ex_end + cm_len
    return entries


def extract_remote_zip_entries(
    url: str,
    wanted_basenames: Iterable[str],
    dest_dir: Path,
    *,
    max_workers: int = 6,
    on_progress: Optional[ProgressCallback] = None,
) -> list[Path]:
    """Download & extract ONLY selected files from a remote .whl/.zip over HTTP Range requests.

    Skips hundreds of megabytes of unneeded files inside large PyPI wheels (e.g. nvidia-cudnn-cu12).
    """
    wanted = {w.lower() for w in wanted_basenames}
    total_remote, supports_range = _probe_http(url, timeout=15)
    if not supports_range or total_remote < 64:
        raise RuntimeError("Server does not support HTTP Range requests")

    # 1. Fetch tail (up to 65 KB) to locate EOCD / ZIP64 EOCD
    tail_len = min(total_remote, 65557)
    tail_start = total_remote - tail_len
    tail = _fetch_range_bytes(url, tail_start, total_remote - 1)

    eocd_pos = tail.rfind(b"PK\x05\x06")
    if eocd_pos < 0:
        raise RuntimeError("ZIP EOCD signature not found")

    cd_size, cd_offset = struct.unpack("<II", tail[eocd_pos + 12 : eocd_pos + 20])
    if cd_offset == 0xFFFFFFFF or cd_size == 0xFFFFFFFF:
        loc_pos = tail.rfind(b"PK\x06\x07", 0, eocd_pos)
        if loc_pos < 0:
            raise RuntimeError("ZIP64 EOCD locator missing")
        z64_off = struct.unpack("<Q", tail[loc_pos + 8 : loc_pos + 16])[0]
        z64_rec = _fetch_range_bytes(url, z64_off, z64_off + 55)
        cd_size, cd_offset = struct.unpack("<QQ", z64_rec[40:56])

    # 2. Fetch ZIP Central Directory only
    cd_bytes = _fetch_range_bytes(url, cd_offset, cd_offset + cd_size - 1)
    entries = _parse_zip_central_directory(cd_bytes)
    matched = [e for e in entries if e["basename"] in wanted]
    if not matched:
        raise RuntimeError(f"None of {sorted(wanted)} found inside remote archive")

    dest_dir.mkdir(parents=True, exist_ok=True)
    total_comp = sum(int(e["comp_size"]) for e in matched)
    done_comp = 0
    t0 = time.monotonic()
    extracted: list[Path] = []

    for entry in matched:
        # Read 30-byte Local File Header to get exact compressed payload offset
        lh = _fetch_range_bytes(url, entry["local_off"], entry["local_off"] + 29)
        if lh[:4] != b"PK\x03\x04":
            raise RuntimeError(f"Invalid ZIP local header for {entry['filename']}")
        l_fn_len, l_ex_len = struct.unpack("<HH", lh[26:30])
        data_start = entry["local_off"] + 30 + l_fn_len + l_ex_len
        comp_size = int(entry["comp_size"])
        data_end = data_start + comp_size - 1

        # Download compressed entry using parallel Range chunks for large DLLs
        chunk_sz = max(2 * 1024 * 1024, (comp_size + max_workers * 2 - 1) // (max_workers * 2))
        chunk_sz = min(chunk_sz, 8 * 1024 * 1024)
        slices = []
        pos = data_start
        while pos <= data_end:
            end = min(data_end, pos + chunk_sz - 1)
            slices.append((len(slices), pos, end))
            pos = end + 1

        part_blobs: list[Optional[bytes]] = [None] * len(slices)
        lock = threading.Lock()
        local_state = {"done": 0, "last_emit": 0.0}

        def _get_slice(idx: int, s: int, e: int) -> None:
            blob = _fetch_range_bytes(url, s, e, timeout=45, retries=3)
            part_blobs[idx] = blob
            with lock:
                local_state["done"] += len(blob)
                cur_total_done = done_comp + local_state["done"]
                now = time.monotonic()
                emit = on_progress is not None and (
                    now - local_state["last_emit"] >= 0.12 or cur_total_done >= total_comp
                )
                if emit:
                    local_state["last_emit"] = now
            if emit and on_progress is not None:
                speed = cur_total_done / max(0.05, now - t0)
                on_progress(min(cur_total_done, total_comp), total_comp, speed)

        workers = min(max_workers, len(slices))
        if workers <= 1:
            _get_slice(*slices[0])
        else:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futs = [pool.submit(_get_slice, idx, s, e) for idx, s, e in slices]
                for fut in as_completed(futs):
                    fut.result()

        done_comp += comp_size
        target = dest_dir / Path(entry["filename"]).name
        tmp_out = target.with_suffix(target.suffix + ".part")

        # Stream-inflate directly to disk and verify CRC32
        crc = 0
        comp_method = entry["comp_method"]
        if comp_method == 0:  # STORED
            with open(tmp_out, "wb") as out:
                for blob in part_blobs:
                    assert blob is not None
                    out.write(blob)
                    crc = zlib.crc32(blob, crc)
        elif comp_method == 8:  # DEFLATE
            decomp = zlib.decompressobj(-zlib.MAX_WBITS)
            with open(tmp_out, "wb") as out:
                for blob in part_blobs:
                    assert blob is not None
                    plain = decomp.decompress(blob)
                    if plain:
                        out.write(plain)
                        crc = zlib.crc32(plain, crc)
                tail_plain = decomp.flush()
                if tail_plain:
                    out.write(tail_plain)
                    crc = zlib.crc32(tail_plain, crc)
        else:
            raise RuntimeError(f"Unsupported ZIP compression method {comp_method}")

        if (crc & 0xFFFFFFFF) != (entry["crc32"] & 0xFFFFFFFF):
            tmp_out.unlink(missing_ok=True)
            raise RuntimeError(f"CRC mismatch while extracting {target.name}")

        os.replace(tmp_out, target)
        extracted.append(target)

    if on_progress:
        speed = total_comp / max(0.05, time.monotonic() - t0)
        on_progress(total_comp, total_comp, speed)

    return extracted
