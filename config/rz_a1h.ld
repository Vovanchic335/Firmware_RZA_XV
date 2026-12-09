/* Linker script for Renesas RZ/A1H (R7S72100) */
/* Memory map: 4MB external RAM at 0x20000000, 128KB internal RAM at 0x00000000 */

MEMORY
{
    /* Internal RAM (128 KB) */
    IRAM (rwx) : ORIGIN = 0x00000000, LENGTH = 128K
    
    /* External SDRAM (4 MB) */
    SDRAM (rwx) : ORIGIN = 0x20000000, LENGTH = 4M
    
    /* QSPI Flash (64 MB) - for XIP */
    QSPI_FLASH (rx) : ORIGIN = 0x18000000, LENGTH = 64M
}

ENTRY(Reset_Handler)

SECTIONS
{
    /* Vector table and startup code in internal RAM */
    .vectors : {
        KEEP(*(.vectors))
    } > IRAM

    /* Text section (code) */
    .text : {
        *(.text*)
        *(.rodata*)
        *(.glue_7)
        *(.glue_7t)
    } > IRAM

    /* Read-only data */
    .rodata : {
        *(.rodata*)
    } > IRAM

    /* Data section (initialized data) - LMA in flash, VMA in RAM */
    .data : {
        _sdata = .;
        *(.data*)
        _edata = .;
    } > IRAM AT > QSPI_FLASH

    /* BSS section (zero-initialized data) */
    .bss : {
        _sbss = .;
        *(.bss*)
        *(COMMON)
        _ebss = .;
    } > IRAM

    /* Heap in SDRAM */
    .heap : {
        _heap_start = .;
        . = . + 1M;
        _heap_end = .;
    } > SDRAM

    /* Stack in internal RAM (top-down) */
    .stack : {
        _stack_top = ORIGIN(IRAM) + LENGTH(IRAM);
        _stack_bottom = _stack_top - 16K;
    } > IRAM

    /* Peripheral registers - device specific */
    .peripheral : {
        _peripheral_start = 0xFC000000;
        _peripheral_end = 0xFFFFFFFF;
    } > IRAM

    /* Discard sections */
    /DISCARD/ : {
        *(.eh_frame*)
        *(.comment*)
        *(.note*)
    }
}

PROVIDE(_sidata = LOADADDR(.data));
PROVIDE(_sdata = ADDR(.data));
PROVIDE(_edata = ADDR(.data) + SIZEOF(.data));
PROVIDE(_sbss = ADDR(.bss));
PROVIDE(_ebss = ADDR(.bss) + SIZEOF(.bss));
PROVIDE(_stack_top = ORIGIN(IRAM) + LENGTH(IRAM));
PROVIDE(_heap_start = ADDR(.heap));
PROVIDE(_heap_end = ADDR(.heap) + SIZEOF(.heap));