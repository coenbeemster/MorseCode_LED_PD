"""Model class for encoding text into Morse code and transmitting it via an LED."""

import time  # noqa: I001
import warnings

from morsecode_led_pd.sender.controller_sender import ArduinoVISADevice, list_resources

warnings.filterwarnings(
    "ignore",
    "TCPIP:instr resource discovery is limited to the default interface.Install psutil: pip install psutil if you want to scan all interfaces.",
)
warnings.filterwarnings(
    "ignore",
    "TCPIP::hislip resource discovery requires the zeroconf package to be installed... try 'pip install zeroconf'",
)

MORSE_DICT = {
    "A": ".-",
    "B": "-...",
    "C": "-.-.",
    "D": "-..",
    "E": ".",
    "F": "..-.",
    "G": "--.",
    "H": "....",
    "I": "..",
    "J": ".---",
    "K": "-.-",
    "L": ".-..",
    "M": "--",
    "N": "-.",
    "O": "---",
    "P": ".--.",
    "Q": "--.-",
    "R": ".-.",
    "S": "...",
    "T": "-",
    "U": "..-",
    "V": "...-",
    "W": ".--",
    "X": "-..-",
    "Y": "-.--",
    "Z": "--..",
    "0": "-----",
    "1": ".----",
    "2": "..---",
    "3": "...--",
    "4": "....-",
    "5": ".....",
    "6": "-....",
    "7": "--...",
    "8": "---..",
    "9": "----.",
}


class MorseSender:
    """Model class that translates text into timed LED pulses for Morse transmission."""

    def __init__(
        self,
        port: str = "",
        dot_duration: float = 0.15,
        led_voltage: float = 3.3,
        channel: int = 0,
    ):
        """Initializes the MorseSender state and timing parameters.

        Args:
            port (str, optional): VISA resource port name. Defaults to "".
            dot_duration (float, optional): Duration of a Morse dot in seconds. Defaults to 0.15.
            led_voltage (float, optional): LED ON voltage in Volts (0.0-3.3). Defaults to 3.3.
            channel (int, optional): Arduino output channel connected to the LED. Defaults to 0.
        """
        self.port = port
        self.dot_duration = dot_duration
        self.led_voltage = led_voltage
        self.channel = channel
        self.device: ArduinoVISADevice | None = None

    def connect(self):
        """Opens the VISA device connection for LED control."""
        if self.device is None:
            self.device = ArduinoVISADevice(self.port)

    def disconnect(self):
        """Turns off the LED and closes the active VISA device connection if open."""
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

    def set_led(self, on: bool):
        """Turns the LED ON (at led_voltage) or OFF (0.0 V)."""
        if self.device is None:
            self.connect()
        voltage = self.led_voltage if on else 0.0
        self.device.set_output_voltage(voltage, channel=self.channel)

    @staticmethod
    def text_to_morse(text: str) -> str:
        """Converts plain text into a readable Morse code string.

        Unsupported characters are ignored; words are separated by ' / '.
        """
        morse_words = []
        for word in text.upper().split():
            morse_letters = [MORSE_DICT[ch] for ch in word if ch in MORSE_DICT]
            if morse_letters:
                morse_words.append(" ".join(morse_letters))
        return " / ".join(morse_words)

    def build_schedule(self, text: str) -> list[tuple[bool, float, str]]:
        """Builds a timed list of (led_on, duration_s, status_label) steps.

        Timing units match standard Morse code and MorseReceiver thresholds:
            - Dot ON: 1x dot_duration (< 2.0x)
            - Dash ON: 3x dot_duration (> 2.0x)
            - Intra-character OFF: 1x dot_duration (< 2.2x)
            - Inter-character OFF: 3x dot_duration (between 2.2x and 5.5x)
            - Inter-word OFF: 7x dot_duration (> 5.5x)
            - End-of-message OFF: 3x dot_duration (allows receiver to decode last letter)
        """
        unit = self.dot_duration
        words = []
        for raw_word in text.upper().split():
            valid_chars = [ch for ch in raw_word if ch in MORSE_DICT]
            if valid_chars:
                words.append(valid_chars)

        schedule: list[tuple[bool, float, str]] = []

        for w_idx, word in enumerate(words):
            for c_idx, char in enumerate(word):
                code = MORSE_DICT[char]
                for s_idx, symbol in enumerate(code):
                    pulse_duration = unit if symbol == "." else 3.0 * unit
                    schedule.append(
                        (True, pulse_duration, f"Sending '{char}' ({symbol})")
                    )

                    if s_idx < len(code) - 1:
                        schedule.append((False, unit, f"Sending '{char}' (gap)"))

                if c_idx < len(word) - 1:
                    schedule.append((False, 3.0 * unit, "Letter pause"))

            if w_idx < len(words) - 1:
                schedule.append((False, 7.0 * unit, "Word pause"))

        if schedule:
            schedule.append((False, 3.0 * unit, "Finishing message..."))

        return schedule

    def send_message(self, text: str):
        """Blocking helper to transmit a complete text message without a GUI."""
        schedule = self.build_schedule(text)
        if not schedule:
            return

        self.connect()
        try:
            for led_on, duration, _ in schedule:
                self.set_led(led_on)
                time.sleep(duration)
        finally:
            self.set_led(False)
