"""Model class for receiving and decoding Morse code signals via a light sensor."""

import time  # noqa: I001
import warnings

from morsecode_led_pd.receiver.controller_receiver import ArduinoVISADevice, list_resources  # noqa: F401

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
    """Model class that decodes incoming light sensor voltage pulses into text."""

    def __init__(
        self,
        port: str = "",
        dot_duration: float = 0.15,
        threshold: float = 0.5,
        invert: bool = False,
        hysteresis: float = 0.03,
        channel: int = 2,
        bias_mode: str = "3.3 V",
        debounce_samples: int = 2,
    ):
        """Initializes the MorseReceiver state and timing parameters."""
        self.port = port
        self.dot_duration = dot_duration
        self.threshold = threshold
        self.invert = invert
        self.hysteresis = hysteresis
        self.channel = channel
        self.bias_mode = bias_mode
        self.debounce_samples = max(1, int(debounce_samples))
        self.device: ArduinoVISADevice | None = None

        self.reset()

    def reset(self):
        """Resets the decoder buffers, debounce state, and received message."""
        self._is_light = False
        self._last_change = time.monotonic()
        self._pending_state: bool | None = None
        self._pending_since = 0.0
        self._pending_count = 0
        self._symbol_buffer = ""
        self.received_text = ""
        self.last_pulse_info = "-"

    def apply_bias(self):
        """Applies the configured CH0 bias voltage on the active device."""
        if self.device is None:
            return
        if self.bias_mode == "3.3 V":
            self.device.set_output_voltage(3.3, channel=0)
        elif self.bias_mode == "0.0 V":
            self.device.set_output_voltage(0.0, channel=0)
        # Bij "Off" wordt bewust niet naar CH0 geschreven

    def connect(self):
        """Opens the VISA device connection and applies CH0 bias if configured."""
        if self.device is None:
            self.device = ArduinoVISADevice(self.port)
            self.apply_bias()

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

    def measure_average_voltage(self, samples: int = 10) -> float:
        """Measures the average sensor voltage, reusing the active connection if open."""
        if self.device is not None:
            self.apply_bias()
            return self.device.get_averaged_voltage(channel=self.channel, samples=samples)

        device = ArduinoVISADevice(self.port)
        try:
            if self.bias_mode == "3.3 V":
                device.set_output_voltage(3.3, channel=0)
            elif self.bias_mode == "0.0 V":
                device.set_output_voltage(0.0, channel=0)
            return device.get_averaged_voltage(channel=self.channel, samples=samples)
        finally:
            device.close()

    def apply_calibration(self, v_dark: float, v_light: float) -> tuple[float, bool, float, float]:
        """Computes threshold, polarity, and hysteresis from dark/light voltages.

        Returns:
            tuple: (threshold, invert, hysteresis, signal_diff)
        """
        diff = abs(v_light - v_dark)
        self.threshold = (v_dark + v_light) / 2.0
        self.invert = v_light < v_dark
        self.hysteresis = max(0.004, min(0.15, diff * 0.15))
        return self.threshold, self.invert, self.hysteresis, diff

    def _classify_light(self, voltage: float) -> bool:
        """Applies Schmitt-trigger hysteresis to classify voltage as light or dark."""
        eff_hyst = min(self.hysteresis, max(0.003, abs(self.threshold) * 0.2))

        if self.invert:
            if self._is_light:
                return voltage < (self.threshold + eff_hyst)
            return voltage < (self.threshold - eff_hyst)

        if self._is_light:
            return voltage > (self.threshold - eff_hyst)
        return voltage > (self.threshold + eff_hyst)

    def poll(self) -> tuple[float, bool, str, str, str]:
        """Reads the sensor voltage once and updates the decoded Morse message.

        Returns:
            tuple: (voltage, is_light, current_morse_buffer, full_received_text, last_pulse_info)
        """
        if self.device is None:
            self.connect()

        voltage = float(self.device.get_input_voltage(channel=self.channel))
        raw_is_light = self._classify_light(voltage)
        now = time.monotonic()

        # Debounce: een overgang telt pas na meerdere opeenvolgende metingen
        if raw_is_light != self._is_light:
            if self._pending_state == raw_is_light:
                self._pending_count += 1
            else:
                self._pending_state = raw_is_light
                self._pending_since = now
                self._pending_count = 1

            if self._pending_count >= self.debounce_samples:
                transition_time = self._pending_since
                pulse_duration = transition_time - self._last_change

                if self._is_light:  # noqa: SIM102
                    # Bevestigde overgang LIGHT -> DARK: classificeer dot of dash
                    if pulse_duration >= 0.3 * self.dot_duration:
                        symbol = "." if pulse_duration < 2.0 * self.dot_duration else "-"
                        self._symbol_buffer += symbol
                        self.last_pulse_info = f"{pulse_duration:.2f}s -> '{symbol}'"

                self._is_light = raw_is_light
                self._last_change = transition_time
                self._pending_state = None
                self._pending_count = 0
        else:
            self._pending_state = None
            self._pending_count = 0

        # Pauzedetectie tussen letters en woorden (alleen bij stabiel donker signaal)
        elapsed = now - self._last_change
        if not self._is_light and self._pending_state is None:
            if self._symbol_buffer and elapsed > 2.1 * self.dot_duration:
                letter = REVERSE_MORSE_DICT.get(self._symbol_buffer, "?")
                self.received_text += letter
                self._symbol_buffer = ""
            elif (
                self.received_text
                and not self.received_text.endswith(" ")
                and elapsed > 5.2 * self.dot_duration
            ):
                self.received_text += " "

        return voltage, self._is_light, self._symbol_buffer, self.received_text, self.last_pulse_info