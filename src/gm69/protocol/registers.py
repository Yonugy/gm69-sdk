"""GM69 zone-bit (register) map.

This is the ONLY file that should know register addresses. If your firmware
revision differs, fix it here and every layer above keeps working.

NOTE: Verify addresses/bit positions against the GM69 user manual for your
firmware. Frames below were cross-checked against published example frames.
"""

# 0x0000 - main flag byte
REG_FLAGS = 0x0000
FLAG_LED_BIT = 7            # 1 = LED on successful read
FLAG_BUZZER_BIT = 6         # 1 = buzzer enabled, 0 = mute
FLAG_LIGHTING_SHIFT = 4     # 2 bits, see LightingMode
FLAG_AIMING_SHIFT = 2       # 2 bits, see AimingMode
FLAG_MODE_SHIFT = 0         # 2 bits, see ScanMode

# 0x0002 - command trigger (only effective in ScanMode.COMMAND)
REG_TRIGGER = 0x0002
TRIGGER_START = 0x01

# 0x0006 - single read timeout in 100 ms units (0 = unlimited)
REG_READ_TIME = 0x0006

# 0x00D9 - restore defaults
REG_RESTORE = 0x00D9
RESTORE_FACTORY = 0x50
