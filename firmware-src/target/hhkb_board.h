/* Hardware abstraction the Hybrid firmware needs from the board layer.
 * Implemented per-target. A stub (board_stub.c) lets the image link while the real
 * USB FS device stack and the Topre matrix scanner are still TODO. */
#ifndef HHKB_BOARD_H
#define HHKB_BOARD_H

#include <stdint.h>
#include <stddef.h>

/* USB: the vendor config channel is interface 2 (0xFF00/0x01, 64-byte reports). */
void board_usb_init(void);
void board_usb_send(uint8_t iface, const uint8_t *data, uint16_t len);
/* Called by the board layer when an output report arrives from the host. */
void app_on_output_report(uint8_t iface, const uint8_t *data, uint16_t len);

/* HID keyboard report (interface 0) once matrix scanning exists. TODO: the Topre electrostatic-capacitive
 * matrix is read through analog sensing (row strobes, column multiplexers, op-amp and the ADC), not as a
 * GPIO switch matrix. */
void board_keyboard_send(const uint8_t *report8);

/* Hand over to PFU's updater in Bank 1 (0x08000000), which receives E1-E3. On the real board this is what
 * stock A2.49's E0 handler does: write the data-EEPROM words 0x08080360 = 0, 0x08080370 = 0 and
 * 0x08081350 = 1, then a system reset; Bank 1 then stays in its updater. (The STM32F0 implementation in
 * flash_stm32f0.c jumps to Bank 1 instead, which is not that.) */
void board_enter_bootloader(void);

/* Self-flash primitives (currently STM32F0 -- wrong MCU, real part is STM32L072), used only if we ever
 * flash without the bootloader. */
int board_flash_unlock(void);
int board_flash_erase_page(uint32_t addr);
int board_flash_write(uint32_t addr, const uint8_t *data, uint32_t len);
void board_flash_lock(void);

#endif
