/* !!! WRONG MCU (2026-11-26): the Hybrid's main MCU is an STM32L072RBT6 (STM32L0, Cortex-M0+), not STM32F0
 * (see analysis/firmware/hardware-id.md). This file targets STM32F0 and is wrong for the real board.
 * Do not flash anything built from it. */
/* openhhkb application linker script for STM32F072CB (a best guess of 2026-11-17, not the Hybrid's MCU).
 * Flash 128 KB: 0x08000000 Bank 1 = PFU's updater (64 KB), application at 0x08010000 = Bank 2 (64 KB).
 * RAM 16 KB at 0x20000000.
 * Real part (2026-11-26): STM32L072RBT6 -- same 128 KB flash and Bank 2 at 0x08010000, but 20 KB RAM
 * and 6 KB data EEPROM at 0x08080000. An L0 port would set RAM LENGTH = 20K (initial SP 0x20005000; PFU's
 * updater checks that the initial SP is in (0x20000000, 0x20005000] and 8-aligned). */

MEMORY
{
    FLASH (rx)  : ORIGIN = 0x08010000, LENGTH = 64K
    RAM   (rwx) : ORIGIN = 0x20000000, LENGTH = 16K
}

_estack = ORIGIN(RAM) + LENGTH(RAM);

SECTIONS
{
    .isr_vector : {
        KEEP(*(.isr_vector))
    } > FLASH

    .text : {
        *(.text*)
        *(.rodata*)
        . = ALIGN(4);
        _etext = .;
    } > FLASH

    .data : AT(_etext) {
        . = ALIGN(4);
        _sdata = .;
        *(.data*)
        . = ALIGN(4);
        _edata = .;
    } > RAM

    .bss : {
        . = ALIGN(4);
        _sbss = .;
        *(.bss*)
        *(COMMON)
        . = ALIGN(4);
        _ebss = .;
    } > RAM

    /* min heap/stack guard */
    ._user_heap_stack : {
        . = ALIGN(8);
        . = . + 0x400; /* heap */
        . = . + 0x800; /* stack */
    } > RAM
}
