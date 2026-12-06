# korz-memmap

Prints how much flash and RAM each module uses, as a table at the end of every firmware
build. It only adds text to the build log. It never changes the firmware and never fails the
build.

## Set up (once)

1. `config/west.yml` - add a project (same pattern as your other korz modules):

   ```yaml
   - name: korz-memmap
     remote: DanZ-M      # use the remote name you use for your other modules
     revision: main
   ```

2. In the `.conf` of the build you want measured (e.g. `korzdongle.conf`):

   ```
   CONFIG_KORZ_MEMMAP=y
   ```

3. Build as usual. In GitHub: Actions -> the run -> the build job -> the **West Build** step
   -> search the log for `KORZ MEMMAP`.

Remove the `.conf` line (or leave it off) and nothing is printed. It is off by default.

## Settings

Copy `memmap_config.h` to your `config/` folder to change it: the size of the chip's flash
and RAM (for the % columns), how many rows to show, and your own groups.

## How it is grouped

Automatically, from the path of each object file in the linker map:
`module: <name>` for every west module (korz-epaper, keyfx, lvgl, ...), `ZMK: <area>`,
`Zephyr: <area>` (e.g. bluetooth) and the C library. Your own `MEMMAP_GROUP` rules win.

Debug info is not counted. A `(padding, alignment, no file)` row holds what the linker placed that
belongs to no object file, so TOTAL matches the `Memory region` FLASH and RAM lines at the end of the
build log (those lines stay the authority).

## Test (on a computer)

`sh tests/run.sh` checks the script against a sample map. The CMake hook was written from
Zephyr's documented `extra_post_build_commands` mechanism but has not been run in a real
Zephyr build here.

## Look inside a group (optional)

To see what is inside one row, copy `memmap_config.h` to your `config/` folder and add, for example:

```c
#define MEMMAP_DETAIL("ZMK: behaviors")
#define MEMMAP_DETAIL_ROWS 15
```

The text is a regex matched against the group name in the table (use one line per group). After the
table the log shows that group's largest objects and sections, with flash and RAM. Variables show
their symbol name (for example `.bss.my_buffer`).
