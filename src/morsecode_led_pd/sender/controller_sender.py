"""Controller module for controlling the Arduino VISA LED output."""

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
        self.dac_max = 1023
        self.v_ref = 3.3
        self.dac_to_volt = self.v_ref / self.dac_max
        self.volt_to_dac = self.dac_max / self.v_ref

    def get_identification(self) -> str:
        """Queries and returns the device identification string."""
        return self.device.query("*IDN?")

    def set_output_value(self, value: int, channel: int = 0) -> int:
        """Sets the raw 10-bit DAC output value (0-1023) on the given channel."""
        clamped = max(0, min(self.dac_max, int(value)))
        response = self.device.query(f"OUT:CH{channel} {clamped}")
        return int(float(response))

    def set_output_voltage(self, voltage: float, channel: int = 0) -> float:
        """Sets the output voltage (0.0-3.3 V) on the given channel."""
        clamped_v = max(0.0, min(self.v_ref, float(voltage)))
        raw_value = int(round(clamped_v * self.volt_to_dac))
        actual_raw = self.set_output_value(raw_value, channel=channel)
        return actual_raw * self.dac_to_volt

    def get_output_value(self, channel: int = 0) -> int:
        """Queries and returns the current raw output value on the given channel."""
        return int(float(self.device.query(f"OUT:CH{channel}?")))

    def close(self):
        """Turns off the LED output safely and closes the VISA connection."""
        try:
            self.set_output_value(0, channel=0)
        except Exception:
            pass
        finally:
            self.device.close()
