/* !!! WRONG MCU (2026-11-26): the Hybrid's main MCU is an STM32L072RBT6 (STM32L0, Cortex-M0+), not STM32F0
 * (see analysis/firmware/hardware-id.md). This file targets STM32F0 and is wrong for the real board.
 * Do not flash anything built from it. */
/* Placeholder board layer so the firmware image links and is structurally valid.
 * TODO: replace with a USB FS device stack for the real MCU (STM32L072; 3 HID interfaces from our
 * captured descriptors) and the Topre matrix scanner. These stubs do nothing. */
#include "hhkb_board.h"

__attribute__((weak)) void board_usb_init(void) {}
__attribute__((weak)) void board_usb_send(uint8_t iface, const uint8_t *data, uint16_t len) {
    (void)iface;
    (void)data;
    (void)len;
}
__attribute__((weak)) void board_keyboard_send(const uint8_t *report8) { (void)report8; }
