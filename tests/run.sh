#!/bin/sh
# Host test: python3 tests/run.sh  (from the module folder)
cd "$(dirname "$0")/.." || exit 1
out=$(python3 memmap.py --map tests/sample.map --config memmap_config.h) || exit 1
fail=0
chk() { echo "$out" | grep -E "$1" >/dev/null && echo "ok   $2" || { echo "FAIL $2"; fail=1; }; }
chk '^module: korz-epaper +15\.0 ' "epaper flash 15.0 KB (first entry of a section is counted)"
chk '^module: lvgl +0\.0 +0\.0% +16\.0 ' "lvgl RAM 16.0 KB"
chk '^module: keyfx +4\.0 .* 0\.8 ' "keyfx 4.0 flash / 0.8 RAM"
chk '^Zephyr: subsys/bluetooth +12\.0 ' "bluetooth 12.0 KB"
chk '^ZMK: behaviors +1\.0 ' "ZMK behaviors 1.0 KB"
chk '^ZMK: combos +0\.0 ' "debug info (non-loaded sections) is not counted as flash"
chk '^\(padding, alignment, no file\) +[0-9.]+ ' "padding row exists"
chk '^module: korz-keys \(built into app\) +1\.0 ' "module compiled into the app is grouped by its folder"
chk '^Zephyr: kernel/arch/core +1\.5 .* 2\.0 ' "__noinit section with / in its name is counted (2.0 KB RAM)"
chk '^TOTAL +38\.0 .* 19\.0 ' "TOTAL = linker output sections (38.0 KB flash, 19.0 KB RAM)"
python3 memmap.py --dir /nonexistent >/dev/null && echo "ok   missing map does not fail" || { echo "FAIL missing map"; fail=1; }
exit $fail
