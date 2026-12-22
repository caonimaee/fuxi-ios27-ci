#!/usr/bin/env python3
"""CI-time, idempotent fix for the fuxi UEFI DRAM bank on 8 GiB hardware.

Mrioosts/uefi-fuxi Platforms/Xiaomi/fuxiPkg/MemoryMapLib declares DRAM bank 1
with a size taken from 12 GiB devices (0x200200000 -> end 0xac0200000). On an
8+256 Xiaomi 13 running V816 the high DDR bank physically ends at
0xa00000000, so that descriptor walks ~3 GiB past real RAM and the secondary
UEFI / DarwinBoot handoff dies very early (no USB, no serial).

This rewrites only the size field of the single DRAM bank 1 descriptor whose
base is 0x8C0000000, to 0x13FFFF000 (end 0x9fffff000, matching the last valid
System RAM byte 0x9ffffefff plus the 4 KiB alignment). It preserves file
bytes/newlines and is safe to run repeatedly.
"""
import re
import sys
from pathlib import Path

REL = Path("Platforms/Xiaomi/fuxiPkg/Library/MemoryMapLib/MemoryMapLib.c")
BASE = 0x8C0000000
TARGET_SIZE = 0x13FFFF000

PAT = re.compile(
    rb'(\{"DRAM bank 1",\s*0x8[Cc]0000000,\s*)0x[0-9A-Fa-f]+(\s*,)'
)


def main() -> int:
    uefi_root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("../uefi-fuxi")
    path = uefi_root / REL
    if not path.is_file():
        print(f"[fuxi-dram] ERROR: memory map not found: {path}", file=sys.stderr)
        return 2

    raw = path.read_bytes()
    matches = list(PAT.finditer(raw))
    if len(matches) != 1:
        print(
            f"[fuxi-dram] ERROR: expected exactly one DRAM bank 1 @0x8C0000000 "
            f"descriptor, found {len(matches)} in {path}",
            file=sys.stderr,
        )
        for i, line in enumerate(raw.splitlines(), 1):
            if b"DRAM bank 1" in line or b"0x8C0000000" in line.upper():
                print(f"  {i}: {line.decode('utf-8', 'replace').strip()}",
                      file=sys.stderr)
        return 3

    m = matches[0]
    current = m.group(0)
    if re.search(rb"0x13FFFF000\s*,", current):
        print("[fuxi-dram] already 0x13FFFF000; no change")
        return 0

    new_raw = PAT.sub(
        lambda mm: mm.group(1) + f"0x{TARGET_SIZE:X}".encode("ascii") + mm.group(2),
        raw,
        count=1,
    )

    # Post-write invariants.
    after = list(PAT.finditer(new_raw))
    assert len(after) == 1, "replacement changed match count"
    size = int(re.search(rb"0x[0-9A-Fa-f]+", after[0].group(0).split(b",")[2]).group(0), 16)
    end = BASE + size
    assert size == TARGET_SIZE, hex(size)
    assert end == 0x9FFFFF000, hex(end)

    path.write_bytes(new_raw)
    old_line = current.decode("utf-8", "replace").strip()
    new_line = after[0].group(0).decode("utf-8", "replace").strip()
    print(f"[fuxi-dram] {old_line}")
    print(f"[fuxi-dram] -> {new_line}")
    print(f"[fuxi-dram] bank end = 0x{end:X}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
