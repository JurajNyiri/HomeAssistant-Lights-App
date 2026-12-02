from homeassistant.util import dt as dt_util


def getPowerCommand(power: int) -> bytes:
    return bytes((0x01, 0x01, 0x01, power))


def getLightStateCommand():
    now = dt_util.now()
    return bytes((0x00, 0x00, 0x03, now.hour, now.minute, now.second))


def getModeStateCommand():
    return bytearray.fromhex("02 00 00".replace(" ", ""))


def getModeCommand(mode):
    return bytes.fromhex("05 01 02 03") + transformModeToHex(mode)


def getBrightnessCommand(brightness):
    if 10 <= brightness < 100:
        return bytes((0x03, 0x01, 0x01, brightness))
    raise ValueError(
        "Invalid brightness. Brightness has to be larger than 10 and smaller than 100."
    )


def convert_device_brightness_to_ha(brightness: int) -> int:
    """Convert device brightness (10-99) to Home Assistant brightness (0-255)."""
    clamped = max(10, min(99, brightness))
    return round((clamped - 10) / (99 - 10) * 255)


def convert_ha_brightness_to_device(brightness: int) -> int:
    """Convert Home Assistant brightness (0-255) to device brightness (10-99)."""
    normalized = max(0, min(255, brightness))
    scaled = round(normalized / 255 * (99 - 10)) + 10
    return max(10, min(99, scaled))


def transformModeFromHex(hexByte):
    binary_representation = bin(hexByte)[2:][-7:].zfill(7)
    if binary_representation == "0000000":
        binary_representation = "1111111"
    bits_array = [int(bit) for bit in binary_representation]
    return {
        "stay_on": bits_array[0] == 1,
        "fast_twinkling": bits_array[1] == 1,
        "fade_away": bits_array[2] == 1,
        "twinkling_in_phase": bits_array[3] == 1,
        "fade_away_in_phase": bits_array[4] == 1,
        "phasing": bits_array[5] == 1,
        "wave": bits_array[6] == 1,
    }


def transformModeToHex(currentMode):
    binaryStr = ""
    for value in currentMode.values():
        binaryStr += "1" if value else "0"
    if binaryStr == "0000000":
        binaryStr = "1000000"
    hex_byte = bytearray([int(binaryStr, 2)])
    return hex_byte
