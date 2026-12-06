#!/usr/bin/env python3
"""
korz-memmap: flash and RAM use per module, from the linker map.

In the build:  python3 memmap.py --dir <build>/zephyr --config memmap_config.h
By hand:       python3 memmap.py --map path/to/zmk.map [--config memmap_config.h]

It finds the .map file in --dir (zmk.map or zephyr.map), reads every input-section line
"  .text.func  0xADDR  0xSIZE  path/lib.a(file.o)" and adds the size to a group chosen from
the path: your MEMMAP_GROUP rules first, then automatic grouping:
  modules/<name>/...        -> "module: <name>"          (korz-epaper, keyfx, lvgl, ...)
  app/...                   -> "ZMK: <area>"
  zephyr/<lib>__<a>__<b>.a  -> "Zephyr: <a>/<b>"          (subsys/bluetooth, drivers, ...)
  toolchain libs            -> "C library / compiler runtime"
Flash = .text .rodata .data(initial values) ; RAM = .bss .noinit .data.
Never fails the build: any problem prints one line and exits 0.
"""
import argparse, collections, glob, os, re, sys

# one space/tab at the line start; only [ \t] (never a newline) between fields, so a section
# header such as ".text 0xADDR 0xSIZE" cannot swallow the line that follows it
SEC = re.compile(r"^[ \t](\.[\w.\-$]+)[ \t]*(?:\n[ \t]+)?0x([0-9a-f]+)[ \t]+0x([0-9a-f]+)[ \t]+(\S+)", re.M)
OBJ = re.compile(r"\.(o|obj)\)?$|\.a\)$|\.obj\)$")


def kind(sec):
    if sec.startswith((".bss", ".noinit", ".stack")) or ".bss" in sec or ".noinit" in sec:
        return "ram"
    if sec.startswith(".data") or ".data." in sec:
        return "both"
    return "flash"


def read_config(path):
    cfg = {"MEMMAP_FLASH_KB": 792.0, "MEMMAP_RAM_KB": 256.0, "MEMMAP_ROWS": 0}
    rules = []
    if not path or not os.path.exists(path):
        return cfg, rules
    for line in open(path, errors="replace"):
        m = re.match(r"\s*#define\s+(MEMMAP_\w+)\s+([0-9.]+)\s*(?:/\*.*)?$", line)
        if m and m.group(1) in cfg:
            cfg[m.group(1)] = float(m.group(2))
            continue
        m = re.match(r'\s*#define\s+MEMMAP_GROUP\(\s*"(.*?)"\s*,\s*"(.*?)"\s*\)', line)
        if m:
            try:
                rules.append((m.group(1), re.compile(m.group(2))))
            except re.error as e:
                print(f"KORZ MEMMAP: bad pattern '{m.group(2)}': {e}")
    return cfg, rules


ZMK_AREAS = [("behaviors", r"behavior"), ("combos", r"combo"), ("keymap/layers", r"keymap|layer"),
             ("Bluetooth/split", r"ble|split|bt_"), ("USB/HID", r"hid|usb|endpoint"),
             ("display/LVGL glue", r"display|widget|status_screen"), ("events/sensors", r"event|sensor|input")]


def auto_group(path):
    p = path.replace("\\", "/")
    m = re.search(r"(?:^|/)modules/([^/]+)/", p)
    if m:
        return "module: " + m.group(1)
    if p.startswith("app/") or "/app.dir/" in p or "libapp.a" in p:
        for name, rx in ZMK_AREAS:
            if re.search(rx, os.path.basename(p), re.I):
                return "ZMK: " + name
        return "ZMK: core"
    m = re.search(r"lib([\w\-]+?)\.a\(", p)
    if m and "__" in m.group(1):
        parts = m.group(1).split("__")
        return "Zephyr: " + "/".join(parts[:2])
    if "libzephyr.a" in p or p.startswith("zephyr/"):
        return "Zephyr: kernel/arch/core"
    if re.search(r"libc|libgcc|newlib|picolibc|libm\.a|libnosys", p):
        return "C library / compiler runtime"
    return "other"


def find_map(args):
    if args.map:
        return args.map
    for name in ("zmk.map", "zephyr.map"):
        f = os.path.join(args.dir, name)
        if os.path.exists(f):
            return f
    c = sorted(glob.glob(os.path.join(args.dir, "*.map")), key=os.path.getmtime)
    return c[-1] if c else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--map")
    ap.add_argument("--dir", default=".")
    ap.add_argument("--config")
    args = ap.parse_args()
    mp = find_map(args)
    if not mp:
        print("KORZ MEMMAP: no .map file found in " + args.dir)
        return
    cfg, rules = read_config(args.config)
    txt = open(mp, errors="replace").read()
    i = txt.find("Linker script and memory map")
    txt = txt[i:] if i >= 0 else txt
    fl, rm = collections.Counter(), collections.Counter()
    for m in SEC.finditer(txt):
        sec, size, path = m.group(1), int(m.group(3), 16), m.group(4)
        if size == 0 or not OBJ.search(path):
            continue
        grp = next((n for n, r in rules if r.search(path)), None) or auto_group(path)
        k = kind(sec)
        if k in ("flash", "both"):
            fl[grp] += size
        if k in ("ram", "both"):
            rm[grp] += size
    fkb, rkb = cfg["MEMMAP_FLASH_KB"], cfg["MEMMAP_RAM_KB"]
    rows = sorted(set(fl) | set(rm), key=lambda g: -(fl[g] + rm[g]))
    if cfg["MEMMAP_ROWS"]:
        rows = rows[: int(cfg["MEMMAP_ROWS"])]
    out = ["", "=== KORZ MEMMAP (" + os.path.basename(mp) + ") ===",
           f"{'group':40s} {'flash KB':>9s} {'% flash':>8s} {'RAM KB':>8s} {'% RAM':>7s}"]
    for g in rows:
        out.append(f"{g:40s} {fl[g]/1024:9.1f} {100*fl[g]/1024/fkb:7.1f}% {rm[g]/1024:8.1f} {100*rm[g]/1024/rkb:6.1f}%")
    tf, tr = sum(fl.values()), sum(rm.values())
    out.append(f"{'TOTAL (all rows)':40s} {tf/1024:9.1f} {100*tf/1024/fkb:7.1f}% {tr/1024:8.1f} {100*tr/1024/rkb:6.1f}%")
    out.append("(RAM = static data only. The 'Memory region' lines at the end of the log are the authority for totals.)")
    out.append("=== end KORZ MEMMAP ===")
    print("\n".join(out))


try:
    main()
except SystemExit:
    pass
except Exception as e:  # never break the firmware build
    print("KORZ MEMMAP: skipped (" + repr(e) + ")")
sys.exit(0)
