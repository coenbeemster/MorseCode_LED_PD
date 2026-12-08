"""Graphical User Interface (GUI) for sending Morse code messages via an LED."""

import sys
import webbrowser

from PySide6 import QtCore, QtWidgets
from PySide6.QtCore import Slot
from pyvisa.errors import VisaIOError

from morsecode_led_pd.sender.explosion_sender import trigger_explosion
from morsecode_led_pd.sender.model_sender import MorseSender, list_resources
from morsecode_led_pd.sender.rainbow_sender import enable_rainbow_text


class MorseSenderUI(QtWidgets.QMainWindow):
    """GUI window for typing and transmitting Morse code signals via an LED."""

    def __init__(self):
        """Initializes the main window, controls, message input, and step timer."""
        super().__init__()
        self.setWindowTitle("Pythondaq - Morse Sender")
        self.resize(650, 460)
        self.sender = MorseSender()
        self._schedule: list[tuple[bool, float, str]] = []
        self._step_index = 0

        central_widget = QtWidgets.QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QtWidgets.QVBoxLayout(central_widget)

        # Top settings bar
        controls_layout = QtWidgets.QHBoxLayout()
        main_layout.addLayout(controls_layout)

        controls_layout.addWidget(QtWidgets.QLabel("Port:"))
        self.port_combo = QtWidgets.QComboBox()
        controls_layout.addWidget(self.port_combo)

        controls_layout.addWidget(QtWidgets.QLabel("LED Voltage (V):"))
        self.voltage_spin = QtWidgets.QDoubleSpinBox()
        self.voltage_spin.setRange(0.0, 3.3)
        self.voltage_spin.setSingleStep(0.1)
        self.voltage_spin.setValue(3.3)
        controls_layout.addWidget(self.voltage_spin)

        controls_layout.addWidget(QtWidgets.QLabel("Dot (s):"))
        self.dot_spin = QtWidgets.QDoubleSpinBox()
        self.dot_spin.setRange(0.05, 1.0)
        self.dot_spin.setSingleStep(0.05)
        self.dot_spin.setValue(0.15)
        controls_layout.addWidget(self.dot_spin)

        # Message input
        main_layout.addWidget(QtWidgets.QLabel("Message to Send (A-Z, 0-9):"))
        self.message_input = QtWidgets.QTextEdit()
        self.message_input.setPlaceholderText("Type your message here...")
        self.message_input.setStyleSheet("font-size: 16px;")
        main_layout.addWidget(self.message_input)

        # Live Morse preview
        main_layout.addWidget(QtWidgets.QLabel("Morse Preview:"))
        self.morse_preview = QtWidgets.QTextEdit()
        self.morse_preview.setReadOnly(True)
        self.morse_preview.setMaximumHeight(90)
        self.morse_preview.setStyleSheet("font-size: 16px; font-family: monospace;")
        main_layout.addWidget(self.morse_preview)

        # Action buttons
        btn_layout = QtWidgets.QHBoxLayout()
        main_layout.addLayout(btn_layout)

        self.send_btn = QtWidgets.QPushButton("Send Morse")
        self.send_btn.setCheckable(True)
        btn_layout.addWidget(self.send_btn)
        self.send_btn.setObjectName("crazysendbutton")
        self.send_btn.setStyleSheet(
            "QWidget#crazysendbutton { background-color: black; }"
        )
        enable_rainbow_text(self.send_btn)

        self.clear_btn = QtWidgets.QPushButton("Clear")
        btn_layout.addWidget(self.clear_btn)
        self.clear_btn.setObjectName("crazyclearbutton")
        self.clear_btn.setStyleSheet(
            "QWidget#crazyclearbutton { background-color: purple; }"
        )
        enable_rainbow_text(self.clear_btn)

        # Progress bar
        self.progress_bar = QtWidgets.QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        main_layout.addWidget(self.progress_bar)

        # Status bar
        self.status_bar = self.statusBar()
        self.status_bar.showMessage("No device selected.")

        # Single-shot timer for non-blocking LED pulses without threads
        self.step_timer = QtCore.QTimer()
        self.step_timer.setSingleShot(True)
        self.step_timer.timeout.connect(self._execute_next_step)

        # Connect signals and slots
        self.port_combo.currentTextChanged.connect(self.update_device_status)
        self.message_input.textChanged.connect(self.update_morse_preview)
        self.send_btn.toggled.connect(self.toggle_sending)
        self.clear_btn.clicked.connect(self.clear_message)

        # Populate available ports
        self.port_combo.addItem("Select a port...")
        self.port_combo.addItems(list_resources())

    @Slot(str)
    def update_device_status(self, port: str):
        """Checks the identification string of the selected Arduino port."""
        if not port or port == "Select a port...":
            self.status_bar.showMessage("No device selected.")
            return

        try:
            self.sender.port = port
            identification = self.sender.get_identification()
            self.status_bar.showMessage(f"Connected: {identification}")
        except (VisaIOError, ValueError, OSError) as exc:
            self.status_bar.showMessage(f"Invalid device on {port}")
            QtWidgets.QMessageBox.warning(self, "Connection Error", str(exc))

    @Slot()
    def update_morse_preview(self):
        """Updates the live Morse preview box as the user types."""
        text = self.message_input.toPlainText()
        self.morse_preview.setPlainText(self.sender.text_to_morse(text))

    @Slot(bool)
    def toggle_sending(self, sending: bool):
        """Starts or stops transmitting the Morse code message."""
        if sending:
            port = self.port_combo.currentText()
            if not port or port == "Select a port...":
                self._reset_send_button()
                QtWidgets.QMessageBox.warning(
                    self, "Connection Error", "Please select a valid port first."
                )
                return

            text = self.message_input.toPlainText().strip()
            self.sender.dot_duration = self.dot_spin.value()
            self.sender.led_voltage = self.voltage_spin.value()
            schedule = self.sender.build_schedule(text)

            if not schedule:
                self._reset_send_button()
                QtWidgets.QMessageBox.warning(
                    self,
                    "Empty Message",
                    "Please enter at least one valid character (A-Z, 0-9).",
                )
                return

            try:
                self.sender.port = port
                self.sender.connect()
            except (VisaIOError, ValueError, OSError) as exc:
                self._reset_send_button()
                QtWidgets.QMessageBox.warning(self, "Connection Error", str(exc))
                return

            self._schedule = schedule
            self._step_index = 0
            self.progress_bar.setValue(0)
            self._set_inputs_enabled(False)
            self.send_btn.setText("Stop Sending")
            self._execute_next_step()
        else:
            self._stop_sending("Transmission stopped.")

    @Slot()
    def _execute_next_step(self):
        """Executes the next LED ON/OFF step in the transmission schedule."""
        if self._step_index >= len(self._schedule):
            self.progress_bar.setValue(100)
            self._stop_sending("Message sent successfully.")
            return

        led_on, duration, label = self._schedule[self._step_index]
        self._step_index += 1

        try:
            self.sender.set_led(led_on)
            led_state = f"ON ({self.sender.led_voltage:.1f} V)" if led_on else "OFF"
            progress = int((self._step_index / len(self._schedule)) * 100)
            self.progress_bar.setValue(progress)
            self.status_bar.showMessage(f"{label} | LED: {led_state}")
            self.step_timer.start(int(round(duration * 1000)))
        except (VisaIOError, ValueError, OSError) as exc:
            self._stop_sending(f"Send error: {exc}")

    def _stop_sending(self, status_message: str):
        """Stops the timer, turns off the LED, disconnects, and restores the UI."""
        self.step_timer.stop()
        self.sender.disconnect()
        self._schedule = []
        self._step_index = 0
        self._set_inputs_enabled(True)
        self._reset_send_button()
        self.status_bar.showMessage(status_message)
        for i in range(0, 10):
            trigger_explosion(self.send_btn, count=100, scale=5)
        webbrowser.open(
            "https://pbs.twimg.com/profile_images/1375731309696409600/apMkOQcY_400x400.jpg"
        )

    def _set_inputs_enabled(self, enabled: bool):
        """Enables or disables input controls during transmission."""
        self.port_combo.setEnabled(enabled)
        self.voltage_spin.setEnabled(enabled)
        self.dot_spin.setEnabled(enabled)
        self.message_input.setEnabled(enabled)
        self.clear_btn.setEnabled(enabled)

    def _reset_send_button(self):
        """Resets the send button without re-triggering the toggled signal."""
        self.send_btn.blockSignals(True)
        self.send_btn.setChecked(False)
        self.send_btn.setText("Send Morse")
        self.send_btn.blockSignals(False)

    @Slot()
    def clear_message(self):
        """Clears the input message, Morse preview, and progress bar."""
        self.message_input.clear()
        self.morse_preview.clear()
        self.progress_bar.setValue(0)

    def closeEvent(self, event):
        """Ensures the timer stops, the LED turns off, and the port closes on exit."""
        self.step_timer.stop()
        self.sender.disconnect()
        super().closeEvent(event)


def main():
    """Entry point for starting the Morse Sender GUI."""
    app = QtWidgets.QApplication(sys.argv)
    ui = MorseSenderUI()
    ui.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
