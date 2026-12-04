"""Model class for receiving and decoding Morse code signals via an LDR sensor."""

import time  # noqa: I001
import warnings

from morsecode_led_pd.receiver.controller_receiver import ArduinoVISADevice, list_resources # noqa: F401

warnings.filterwarnings(
    "ignore",
    "TCPIP:instr resource discovery is limited to the default interface.Install psutil: pip install psutil if you want to scan all interfaces.",
)
warnings.filterwarnings(
    "ignore",
    "TCPIP::hislip resource discovery requires the zeroconf package to be installed... try 'pip install zeroconf'",
)

REVERSE_MORSE_DICT = {
    ".-": "A", "-...": "B", "-.-.": "C", "-..": "D", ".": "E",
    "..-.": "F", "--.": "G", "....": "H", "..": "I", ".---": "J",
    "-.-": "K", ".-..": "L", "--": "M", "-.": "N", "---": "O",
    ".--.": "P", "--.-": "Q", ".-.": "R", "...": "S", "-": "T",
    "..-": "U", "...-": "V", ".--": "W", "-..-": "X", "-.--": "Y",
    "--..": "Z", "-----": "0", ".----": "1", "..---": "2", "...--": "3",
    "....-": "4", ".....": "5", "-....": "6", "--...": "7", "---..": "8",
    "----.": "9",
}


class MorseReceiver:
    """Model class that decodes incoming LDR voltage pulses into text."""

    def __init__(self, port="", dot_duration=0.15, threshold=1.5, hysteresis=0.1):
        """Initializes the MorseReceiver state and timing parameters.

        Args:
            port (str, optional): VISA resource port name. Defaults to "".
            dot_duration (float, optional): Duration of a Morse dot in seconds. Defaults to 0.15.
            threshold (float, optional): Voltage threshold in Volts separating dark from light. Defaults to 1.5.
            hysteresis (float, optional): Voltage margin in Volts to prevent noise triggers. Defaults to 0.1.
        """
        self.port = port
        self.dot_duration = dot_duration
        self.threshold = threshold
        self.hysteresis = hysteresis
        self.device: ArduinoVISADevice | None = None

        self.reset()

    def reset(self):
        """Resets the decoder buffers and received message."""
        self._is_light_prev = False
        self._last_change = time.monotonic()
        self._symbol_buffer = ""
        self.received_text = ""

    def connect(self):
        """Opens the VISA device connection for continuous LDR polling."""
        if self.device is None:
            self.device = ArduinoVISADevice(self.port)

    def disconnect(self):
        """Closes the active VISA device connection if open."""
        if self.device is not None:
            self.device.close()
            self.device = None

    def get_identification(self) -> str:
        """Connects briefly to retrieve the Arduino identification string."""
        device = ArduinoVISADevice(self.port)
        try:
            return device.get_identification()
        finally:
            device.close()

    def poll(self) -> tuple[float, str, str]:
        """Reads the LDR voltage once and updates the decoded Morse message.

        Returns:
            tuple: (voltage, current_morse_buffer, full_received_text)
        """
        if self.device is None:
            self.connect()

        voltage = float(self.device.get_input_voltage(channel=1))

        if self._is_light_prev:
            is_light = voltage > (self.threshold - self.hysteresis)
        else:
            is_light = voltage > (self.threshold + self.hysteresis)

        now = time.monotonic()
        elapsed = now - self._last_change

        if is_light != self._is_light_prev:
            if self._is_light_prev:
                # Light just turned OFF -> classify pulse as dot or dash
                if elapsed < 2.0 * self.dot_duration:
                    self._symbol_buffer += "."
                else:
                    self._symbol_buffer += "-"
            self._is_light_prev = is_light
            self._last_change = now

        elif not is_light and self._symbol_buffer and elapsed > 2.2 * self.dot_duration:
            # Pause between letters -> decode current symbol buffer
            letter = REVERSE_MORSE_DICT.get(self._symbol_buffer, "?")
            self.received_text += letter
            self._symbol_buffer = ""

        elif not is_light and self.received_text and not self.received_text.endswith(" ") and elapsed > 5.5 * self.dot_duration:
            # Long pause between words -> append a space
            self.received_text += " "

        return voltage, self._symbol_buffer, self.received_text