"""Controller module for communicating with the Arduino VISA device."""

import pyvisa


def list_resources():
    """Returns a tuple of available VISA resource names."""
    rm = pyvisa.ResourceManager("@py")
    return rm.list_resources()


class ArduinoVISADevice:
    """Controller class wrapping VISA communication with the Arduino."""

    def __init__(self, port: str):
        """Opens a VISA connection to the Arduino on the specified port."""
        rm = pyvisa.ResourceManager("@py")
        self.device = rm.open_resource(
            port,
            read_termination="\r\n",
            write_termination="\n",
        )
        self.v_ref = 3.3
        self.adc_max = 1023
        self.adc_to_volt = self.v_ref / self.adc_max
        self.volt_to_dac = self.adc_max / self.v_ref
        self._bias_written = False

    def get_identification(self) -> str:
        """Queries and returns the device identification string."""
        return self.device.query("*IDN?")

    def set_output_value(self, value: int, channel: int = 0) -> int:
        """Sets the raw 10-bit DAC output value (0-1023) on the given channel."""
        clamped = max(0, min(self.adc_max, int(value)))
        response = self.device.query(f"OUT:CH{channel} {clamped}")
        self._bias_written = True
        return int(float(response))

    def set_output_voltage(self, voltage: float, channel: int = 0) -> float:
        """Sets the output voltage (0.0-3.3 V) on the given channel."""
        clamped_v = max(0.0, min(self.v_ref, float(voltage)))
        raw_value = round(clamped_v * self.volt_to_dac)
        actual_raw = self.set_output_value(raw_value, channel=channel)
        return actual_raw * self.adc_to_volt

    def get_input_voltage(self, channel: int = 2) -> float:
        """Reads the raw ADC value on the given channel and converts it to Volts."""
        raw_value = int(self.device.query(f"MEAS:CH{channel}?"))
        return raw_value * self.adc_to_volt

    def get_averaged_voltage(self, channel: int = 2, samples: int = 10) -> float:
        """Reads multiple ADC samples and returns the mean voltage."""
        count = max(1, int(samples))
        total = sum(self.get_input_voltage(channel=channel) for _ in range(count))
        return total / count

    def close(self):
        """Safely turns off CH0 if it was driven and closes the VISA connection."""
        try:
            if self._bias_written:
                self.set_output_value(0, channel=0)
        except Exception:
            pass
        finally:
            self.device.close()