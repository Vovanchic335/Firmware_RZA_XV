# Firmware_RZA_XV

Firmware for RZ/A1H (R7S72100) based XV board.

## Hardware
- MCU: Renesas RZ/A1H (R7S72100)
- Core: ARM Cortex-A9 @ 400 MHz
- RAM: 128 KB internal + 4 MB external SDRAM
- Flash: 64 MB QSPI (XIP)

## Project Structure
```
├── src/           # Source files
├── include/       # Header files
├── lib/           # External libraries
├── config/        # Linker scripts, board configs
├── build/         # Build output (gitignored)
├── docs/          # Documentation
└── tests/         # Unit tests
```

## Building

### Prerequisites
- ARM GCC toolchain (`arm-none-eabi-gcc`)
- CMake 3.16+
- OpenOCD or J-Link for flashing

### Build Commands
```bash
mkdir build && cd build
cmake ..
make
```

### Output Files
- `Firmware_RZA_XV.elf` - ELF with debug info
- `Firmware_RZA_XV.bin` - Binary image
- `Firmware_RZA_XV.hex` - Intel HEX
- `Firmware_RZA_XV.map` - Linker map

## Flashing

### Using OpenOCD
```bash
openocd -f interface/jlink.cfg -f target/rza1h.cfg -c "program Firmware_RZA_XV.elf verify reset exit"
```

### Using J-Link
```bash
JLinkExe -device R7S72100 -if JTAG -speed 4000 -commanderScript flash.jlink
```

## Debugging
```bash
# Terminal 1: Start GDB server
openocd -f interface/jlink.cfg -f target/rza1h.cfg

# Terminal 2: Connect GDB
arm-none-eabi-gdb Firmware_RZA_XV.elf
(gdb) target remote localhost:3333
(gdb) load
(gdb) continue
```

## Peripheral Drivers
- GPIO
- Timer (MTU3a)
- Clock (CPG)
- UART (SCI)
- SPI (RSPI)
- I2C (RIIC)
- Ethernet (EtherC)
- USB 2.0 Host/Function
- SDHI / MMC
- ADC
- PWM

## License
Proprietary - All rights reserved.