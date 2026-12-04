#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Append the Umi USB console to a host log across USB disconnects."""
import argparse
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
import re
import sys
import threading
import time


JOURNAL_REQUESTS = {False: (b"J", b"UMI_JOURNAL/1 BEGIN"),
                    True: (b"A", b"UMI_JOURNAL/1 ALL BEGIN")}
JOURNAL_MARKERS = {marker for _, marker in JOURNAL_REQUESTS.values()}
JOURNAL_PREFIX = re.compile(rb"^\[\s*\d+\.\d+\]\s+\S+\s+(.*)")
MAX_SPLIT_LINE = 256 * 1024
DISPLAY_CONTROLS = bytes(value for value in range(32) if value not in (9, 10, 13)) + b"\x7f"


class JournalSplit:
    """Derive views from short-monotonic text; the raw log stays authoritative."""

    def __init__(self, kernel, system):
        self.kernel, self.system = kernel, system
        self.reset()

    def reset(self):
        self.pending = b""
        self.oversized = False
        self.in_journal = False
        self.destination = None

    def feed(self, data):
        parts = data.split(b"\n")
        for index, part in enumerate(parts):
            complete = index < len(parts) - 1
            if len(self.pending) + len(part) > MAX_SPLIT_LINE:
                self.pending = b""
                self.oversized = True
            if not self.oversized:
                self.pending += part
            if not complete:
                break
            if self.oversized:
                self.destination = None
            else:
                self.write_line(self.pending)
            self.pending = b""
            self.oversized = False

    def write_line(self, line):
        text = line.rstrip(b"\r")
        if text in JOURNAL_MARKERS:
            self.in_journal = True
            self.destination = None
            for output in (self.kernel, self.system):
                output.write(line + b"\n")
        elif self.in_journal:
            if match := JOURNAL_PREFIX.match(text):
                self.destination = self.kernel if match[1].startswith(b"kernel:") else self.system
            elif text.startswith(b"-- Boot "):
                self.destination = None
                for output in (self.kernel, self.system):
                    output.write(line + b"\n")
                return
            elif not text.startswith((b" ", b"\t")):
                self.destination = None
            if self.destination is not None:
                self.destination.write(line + b"\n")


def classify_port(port):
    identity = port.vid, port.pid, (port.serial_number or "").lower()
    if identity == (0x1D6B, 0x0104, "umi-acm"):
        return port.device, True  # older serial-login image
    if identity[:2] in {(0x1D6B, 0x0103), (0x1D6B, 0x0104)} and identity[2] == "umi-journal":
        return port.device, False
    if identity == (0x1D6B, 0x0104, "umi-ram-probe"):
        return port.device, False  # receive-only timed RAM probe, including UEFI pstore replay
    if identity in {(0x1D6B, 0x0103, "umi-log"), (0x1D6B, 0x0104, "umi-log")}:
        return port.device, False  # diagnostics only
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="raw receive log; USB events go to OUTPUT.events")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--interactive", action="store_true", help="accept legacy serial-login input; Ctrl+] exits")
    mode.add_argument("--display", action="store_true", help="show the receive-only stream in this terminal; Ctrl+C exits")
    parser.add_argument("--split-journal", action="store_true", help="also write OUTPUT.kernel and OUTPUT.system views")
    parser.add_argument("--all-boots", action="store_true", help="request all retained boots (requires updated debug image)")
    args = parser.parse_args()
    if args.interactive and not (sys.stdin.isatty() and sys.stdout.isatty()):
        parser.error("interactive mode requires a terminal")
    try:
        import serial
        from serial.tools import list_ports
        from serial.tools.miniterm import Console
    except ImportError:
        parser.exit(1, "Install pyserial with python -m pip install pyserial\n")

    def find_ports():
        return [(match, port.serial_number.lower())
                for port in list_ports.comports() if (match := classify_port(port))]

    console = Console() if args.interactive else None
    request, marker = JOURNAL_REQUESTS[args.all_boots]
    stop = threading.Event()
    connection_lock = threading.Lock()
    connection = None
    last_event = None

    def read_keys():
        while not stop.is_set():
            key = console.getkey()
            if key == "\x1d":
                stop.set()
                return
            if not key:
                continue
            with connection_lock:
                if connection is not None:
                    try:
                        connection.write(("\r" if key == "\n" else key).encode("utf-8", "replace"))
                    except serial.SerialException as error:
                        print(f"\nUSB input failed: {error}", file=sys.stderr, flush=True)

    with ExitStack() as files:
        raw = files.enter_context(args.output.open("ab", buffering=0))
        events = files.enter_context(Path(f"{args.output}.events").open("a", encoding="utf-8", buffering=1))
        split = None
        if args.split_journal:
            split = JournalSplit(*(files.enter_context(Path(f"{args.output}.{kind}").open("ab", buffering=0))
                                   for kind in ("kernel", "system")))

        def display(data):
            if console is not None:
                console.write_bytes(data)
            elif args.display:
                # Leave terminal control bytes in the raw file, not the live view.
                sys.stdout.buffer.write(data.translate(None, DISPLAY_CONTROLS))
                sys.stdout.buffer.flush()

        def event(message):
            nonlocal last_event
            if message == last_event:
                return
            last_event = message
            line = f"{datetime.now().astimezone().isoformat(timespec='seconds')} {message}"
            events.write(line + "\n")
            if console is not None or args.display:
                print(f"\n[{line}]", file=sys.stderr, flush=True)

        if console is not None:
            console.setup()
            threading.Thread(target=read_keys, daemon=True).start()
        try:
            event("Listening for Umi USB ACM (115200 8N1)")
            while not stop.is_set():
                ports = find_ports()
                if len(ports) != 1:
                    event("Waiting for Umi USB ACM" if not ports else "Multiple Umi ports present; waiting")
                    stop.wait(0.5)
                    continue
                ((port, accepts_input), identity), = ports
                journal = identity == "umi-journal"
                if args.all_boots and not journal:
                    event(f"{port} does not expose a Umi debug journal; waiting")
                    stop.wait(0.5)
                    continue
                link = None
                try:
                    link = serial.Serial(baudrate=115200, timeout=0.25, write_timeout=0.5)
                    link.port = port
                    link.rts = False
                    link.dtr = identity == "umi-ram-probe"
                    link.open()
                    if journal:
                        link.write(request)
                except serial.SerialException as error:
                    if link is not None:
                        link.close()
                    event(f"Cannot open {port}: {error}")
                    stop.wait(0.5)
                    continue
                with connection_lock:
                    connection = link if accepts_input else None
                purpose = ("all retained boots" if args.all_boots else "current boot journal") if journal else (
                    "legacy serial login" if accepts_input else "summary diagnostics only")
                event(f"Connected {port} ({purpose})")
                if split is not None:
                    split.reset()
                try:
                    check_port_at = time.monotonic() + 1
                    # A host may enumerate ACM before the debug reader opens it.
                    retry_at = time.monotonic() + 4
                    awaiting_journal = journal
                    retries = 0
                    marker_tail = b""
                    while not stop.is_set():
                        try:
                            if awaiting_journal and time.monotonic() >= retry_at:
                                link.write(request)
                                retries += 1
                                if retries == 3:
                                    hint = "; the installed image may only support current-boot capture" if args.all_boots else ""
                                    event(f"Waiting for journal response from {port}{hint}")
                                retry_at = time.monotonic() + 4
                            data = link.read(4096)
                        except serial.SerialException as error:
                            event(f"Disconnected {port}: {error}")
                            break
                        if data:
                            if awaiting_journal:
                                marker_tail += data
                                awaiting_journal = marker + b"\r\n" not in marker_tail
                                marker_tail = marker_tail[-(len(marker) + 1):]
                                if not awaiting_journal:
                                    event(f"Receiving {purpose} on {port}")
                            raw.write(data)
                            if split is not None:
                                split.feed(data)
                            display(data)
                        if time.monotonic() >= check_port_at:
                            if ((port, accepts_input), identity) not in find_ports():
                                event(f"Disconnected {port}")
                                break
                            check_port_at = time.monotonic() + 1
                finally:
                    with connection_lock:
                        connection = None
                        link.close()
                stop.wait(0.5)
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()
            event("Capture stopped")
            if console is not None:
                console.cleanup()


if __name__ == "__main__":
    main()
