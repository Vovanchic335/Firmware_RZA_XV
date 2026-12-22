C:\Python27\python ../esp-idf/components/esptool_py/esptool/esptool.py --port com1 --no-stub write_flash --flash_mode dio --flash_freq 40m --flash_size detect 0x1000 bootloader.bin 0x10000 lavr_esp32_921600_issue33973m.bin 0x8000 partitions_singleapp.bin



