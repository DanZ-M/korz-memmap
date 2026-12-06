/*
 * korz-memmap configuration.  Copy this file to your config/ folder (next to your .conf)
 * to change it; the copy in config/ is used instead of this one.
 * Only the lines that start with #define are read.
 */

/* Size of the memory the application may use, in KB. Used only for the % columns.
 * nice!nano v2 with the UF2 bootloader: 792 KB flash, 256 KB RAM. */
#define MEMMAP_FLASH_KB 792
#define MEMMAP_RAM_KB   256

/* Show only the biggest N rows (0 = show all). */
#define MEMMAP_ROWS 0

/* Look inside a group: list its largest objects and sections (symbol names for variables).
 * The text is a Python regex matched against the group name shown in the table; use as many
 * lines as you like. MEMMAP_DETAIL_ROWS = how many entries per group (0 = all).
 *
 * #define MEMMAP_DETAIL("ZMK: behaviors")
 */
#define MEMMAP_DETAIL_ROWS 15

/*
 * Your own groups (optional). The first rule whose pattern matches the object file's path
 * wins, and your rules are checked BEFORE the automatic grouping. Pattern = Python regex.
 * Example: put the e-paper driver and the rest of the e-paper module on separate rows:
 *
 * #define MEMMAP_GROUP("e-paper driver", "korz-epaper.*(epd_fast_core|korz_ssd1681_fast)")
 * #define MEMMAP_GROUP("e-paper icons",  "korz-epaper.*(epd_icons|fonts)")
 */
