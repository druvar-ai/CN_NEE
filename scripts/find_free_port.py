#!/usr/bin/env python3
"""Print the first bindable TCP port on 127.0.0.1 within the given range.

Uses an actual socket.bind() rather than connect_ex() so Windows reserved or
inaccessible ports (e.g., WinError 10013 from Hyper-V/WinNAT) are skipped cleanly.
"""

from __future__ import annotations

import socket
import sys


def find_free_port(host: str = "127.0.0.1", start: int = 8000, end: int = 8019) -> int | None:
    for port in range(start, end + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind((host, port))
                return port
            except OSError:
                continue
    return None


def main() -> int:
    start = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    end = int(sys.argv[2]) if len(sys.argv) > 2 else 8019
    port = find_free_port(start=start, end=end)
    if port is None:
        return 1
    print(port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
