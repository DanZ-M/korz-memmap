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
import argparse, bisect, collections, glob, os, re, sys

# input section line (the name can hold '/' : Zephyr puts the source file name into __noinit sections): one space/tab at the line start, only [ \t] between fields (a section
# header such as ".text 0xADDR 0xSIZE" must not swallow the line that follows it)
SEC = re.compile(r"^[ \t](\.\S+)[ \t]*(?:\n[ \t]+)?0x([0-9a-f]+)[ \t]+0x([0-9a-f]+)[ \t]+(\S+)", re.M)
# output section header: starts in column 0, e.g. "text 0x26000 0x7f000" or "datas 0x2000 0x40 load address 0xb0000"
# (Zephyr names most output sections WITHOUT a leading dot: text, rodata, datas, bss, noinit, ...)
HDR = re.compile(r"^([.\w][\w.\-$]*)[ \t]*(?:\n[ \t]+)?0x([0-9a-f]+)[ \t]+0x([0-9a-f]+)(?:[ \t]+load address 0x([0-9a-f]+))?", re.M)
RAM_BASE = 0x20000000  # nRF52840; everything at or above this address is RAM
OBJ = re.compile(r"\.(o|obj)\)?$|\.a\)$|\.obj\)$")


def where(hdr):
    """(in_flash, in_ram) for the input sections of one output section, from its header.
    Header address 0 = not loaded (debug info, comments): skipped. Inside a non-loaded section
    the input lines carry offsets that merely look like addresses, so the header decides."""
    addr, lma = hdr
    if addr == 0:
        return False, False
    if addr >= RAM_BASE:
        return bool(lma), True      # RAM; a load address means start-up values are kept in flash too
    return True, False


def read_config(path):
    cfg = {"MEMMAP_FLASH_KB": 792.0, "MEMMAP_RAM_KB": 256.0, "MEMMAP_ROWS": 0, "MEMMAP_DETAIL_ROWS": 15}
    rules = []
    cfg["details"] = []
    if not path or not os.path.exists(path):
        return cfg, rules
    for line in open(path, errors="replace"):
        m = re.match(r"\s*#define\s+(MEMMAP_\w+)\s+([0-9.]+)\s*(?:/\*.*)?$", line)
        if m and m.group(1) in cfg:
            cfg[m.group(1)] = float(m.group(2))
            continue
        m = re.match(r'\s*#define\s+MEMMAP_DETAIL\(\s*"(.*?)"\s*\)', line)
        if m:
            try:
                cfg["details"].append(re.compile(m.group(1)))
            except re.error as e:
                print(f"KORZ MEMMAP: bad detail pattern '{m.group(1)}': {e}")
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
    if "app.dir/" in p:
        comps = p.split("app.dir/", 1)[1].split("/")
        zmk_own = any(c == "zmk" and i + 1 < len(comps) and comps[i + 1] == "app" for i, c in enumerate(comps))
        if not zmk_own and "src" in comps and comps.index("src") > 0:
            return "module: " + comps[comps.index("src") - 1] + " (built into app)"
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
    det = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))
    heads = [(h.start(), (int(h.group(2), 16), h.group(4))) for h in HDR.finditer(txt)]
    starts = [p for p, _ in heads]
    for m in SEC.finditer(txt):
        size, path = int(m.group(3), 16), m.group(4)
        if size == 0 or not OBJ.search(path):
            continue
        i = bisect.bisect_right(starts, m.start()) - 1
        if i < 0:
            continue
        in_f, in_r = where(heads[i][1])
        if not (in_f or in_r):
            continue
        grp = next((n for n, r in rules if r.search(path)), None) or auto_group(path)
        if in_f:
            fl[grp] += size
        if in_r:
            rm[grp] += size
        if cfg["details"] and any(r.search(grp) for r in cfg["details"]):
            d = det[grp][(path.rsplit("/", 1)[-1], m.group(1))]
            d[0] += size if in_f else 0
            d[1] += size if in_r else 0
    # what the linker really placed (output sections) - the difference is padding/alignment and
    # data that belongs to no object file; it gets its own row so the table adds up
    flash_tot = ram_tot = 0
    for h in HDR.finditer(txt):
        addr, size = int(h.group(2), 16), int(h.group(3), 16)
        if addr == 0 or size == 0:
            continue
        if addr >= RAM_BASE:
            ram_tot += size
            if h.group(4):
                flash_tot += size
        else:
            flash_tot += size
    PAD = "(padding, alignment, no file)"
    if flash_tot or ram_tot:
        fl[PAD] = flash_tot - sum(fl.values())
        rm[PAD] = ram_tot - sum(rm.values())
    fkb, rkb = cfg["MEMMAP_FLASH_KB"], cfg["MEMMAP_RAM_KB"]
    rows = sorted(set(fl) | set(rm), key=lambda g: -(fl[g] + rm[g]))
    if cfg["MEMMAP_ROWS"]:
        rows = rows[: int(cfg["MEMMAP_ROWS"])]
    out = ["", "=== KORZ MEMMAP (" + os.path.basename(mp) + ") ===",
           f"{'group':40s} {'flash KB':>9s} {'% flash':>8s} {'RAM KB':>8s} {'% RAM':>7s}"]
    for g in rows:
        out.append(f"{g:40s} {fl[g]/1024:9.1f} {100*fl[g]/1024/fkb:7.1f}% {rm[g]/1024:8.1f} {100*rm[g]/1024/rkb:6.1f}%")
    tf, tr = sum(fl.values()), sum(rm.values())
    out.append(f"{'TOTAL':40s} {tf/1024:9.1f} {100*tf/1024/fkb:7.1f}% {tr/1024:8.1f} {100*tr/1024/rkb:6.1f}%")
    pf, pr = fl.get(PAD, 0), rm.get(PAD, 0)
    if (flash_tot and abs(pf) > 0.25 * flash_tot) or (ram_tot and abs(pr) > 0.25 * ram_tot):
        out.append("WARNING: more than 25% of the linker total is not attributed to a file - the table may be unreliable.")
        big = sorted(((int(h.group(3), 16), h.group(1), int(h.group(2), 16), h.group(4)) for h in HDR.finditer(txt)), reverse=True)[:12]
        out.append("  largest output sections seen (size, name, address, load address): " + "; ".join(
            f"{sz} {nm} 0x{ad:x}" + (f" lma 0x{lm}" if lm else "") for sz, nm, ad, lm in big))
    for grp in sorted(det, key=lambda g: -(fl[g] + rm[g])):
        items = sorted(det[grp].items(), key=lambda kv: -(kv[1][0] + kv[1][1]))
        n = int(cfg["MEMMAP_DETAIL_ROWS"]) or len(items)
        out.append("")
        out.append(f"--- detail: {grp} (largest {min(n, len(items))} of {len(items)} entries) ---")
        out.append(f"{'flash KB':>9s} {'RAM KB':>8s}  object  section")
        for (obj, sec), (f, r) in items[:n]:
            out.append(f"{f/1024:9.2f} {r/1024:8.2f}  {obj}  {sec}")
        out.append("--- end detail ---")
    out.append("(TOTAL should be close to the 'Memory region' FLASH/RAM lines at the end of the log.)")
    out.append("=== end KORZ MEMMAP ===")
    print("\n".join(out))


try:
    main()
except SystemExit:
    pass
except Exception as e:  # never break the firmware build
    print("KORZ MEMMAP: skipped (" + repr(e) + ")")
sys.exit(0)
