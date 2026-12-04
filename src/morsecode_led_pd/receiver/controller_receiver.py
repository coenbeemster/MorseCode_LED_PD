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
        self.adc_to_volt = 3.3 / 1023

    def get_identification(self) -> str:
        """Queries and returns the device identification string."""
        return self.device.query("*IDN?")

    def get_input_voltage(self, channel: int = 1) -> float:
        """Reads the raw ADC value on the given channel and converts it to Volts."""
        raw_value = int(self.device.query(f"MEAS:CH{channel}?"))
        return raw_value * self.adc_to_volt

    def get_differential_voltage(self, ch_high: int = 1, ch_low: int = 2) -> float:
        """Reads the voltage difference (V_ch_high - V_ch_low) in Volts."""
        raw_high = int(self.device.query(f"MEAS:CH{ch_high}?"))
        raw_low = int(self.device.query(f"MEAS:CH{ch_low}?"))
        return (raw_high - raw_low) * self.adc_to_volt

    def close(self):
        """Closes the VISA connection."""
        self.device.close()