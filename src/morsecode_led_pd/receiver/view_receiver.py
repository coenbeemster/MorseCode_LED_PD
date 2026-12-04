"""Graphical User Interface (GUI) for receiving Morse code messages via a light sensor."""

import sys

from PySide6 import QtCore, QtWidgets
from PySide6.QtCore import Slot
from pyvisa.errors import VisaIOError

from morsecode_led_pd.receiver.model_receiver import MorseReceiver, list_resources


class MorseReceiverUI(QtWidgets.QMainWindow):
    """GUI window for listening to and decoding incoming Morse code signals."""

    def __init__(self):
        """Initializes the main window, controls, message display, and polling timer."""
        super().__init__()
        self.setWindowTitle("Pythondaq - Morse Receiver")
        self.resize(750, 420)

        self.receiver = MorseReceiver()

        central_widget = QtWidgets.QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QtWidgets.QVBoxLayout(central_widget)

        # Top settings bar
        controls_layout = QtWidgets.QHBoxLayout()
        main_layout.addLayout(controls_layout)

        controls_layout.addWidget(QtWidgets.QLabel("Port:"))
        self.port_combo = QtWidgets.QComboBox()
        controls_layout.addWidget(self.port_combo)

        controls_layout.addWidget(QtWidgets.QLabel("Threshold (V):"))
        self.threshold_spin = QtWidgets.QDoubleSpinBox()
        self.threshold_spin.setRange(-3.3, 3.3)
        self.threshold_spin.setSingleStep(0.1)
        self.threshold_spin.setValue(1.5)
        controls_layout.addWidget(self.threshold_spin)

        controls_layout.addWidget(QtWidgets.QLabel("Dot (s):"))
        self.dot_spin = QtWidgets.QDoubleSpinBox()
        self.dot_spin.setRange(0.05, 1.0)
        self.dot_spin.setSingleStep(0.05)
        self.dot_spin.setValue(0.25)
        controls_layout.addWidget(self.dot_spin)

        self.invert_check = QtWidgets.QCheckBox("Light lowers voltage")
        controls_layout.addWidget(self.invert_check)

        # Action buttons
        btn_layout = QtWidgets.QHBoxLayout()
        main_layout.addLayout(btn_layout)

        self.listen_btn = QtWidgets.QPushButton("Start Listening")
        self.listen_btn.setCheckable(True)
        btn_layout.addWidget(self.listen_btn)

        self.clear_btn = QtWidgets.QPushButton("Clear")
        btn_layout.addWidget(self.clear_btn)

        # Live decoded message display
        main_layout.addWidget(QtWidgets.QLabel("Received Message:"))
        self.message_display = QtWidgets.QTextEdit()
        self.message_display.setReadOnly(True)
        self.message_display.setStyleSheet("font-size: 18px;")
        main_layout.addWidget(self.message_display)

        # Status bar
        self.status_bar = self.statusBar()
        self.status_bar.showMessage("No device selected.")

        # Timer for polling the sensor without threads
        self.poll_timer = QtCore.QTimer()
        self.poll_timer.timeout.connect(self.update_receiver)

        # Connect signals and slots
        self.port_combo.currentTextChanged.connect(self.update_device_status)
        self.listen_btn.toggled.connect(self.toggle_listening)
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
            self.receiver.port = port
            identification = self.receiver.get_identification()
            self.status_bar.showMessage(f"Connected: {identification}")
        except (VisaIOError, ValueError, OSError) as exc:
            self.status_bar.showMessage(f"Invalid device on {port}")
            QtWidgets.QMessageBox.warning(self, "Connection Error", str(exc))

    @Slot(bool)
    def toggle_listening(self, listening: bool):
        """Starts or stops reading the sensor."""
        if listening:
            port = self.port_combo.currentText()
            if not port or port == "Select a port...":
                self.listen_btn.setChecked(False)
                QtWidgets.QMessageBox.warning(self, "Connection Error", "Please select a valid port first.")
                return

            try:
                self.receiver.port = port
                self.receiver.threshold = self.threshold_spin.value()
                self.receiver.dot_duration = self.dot_spin.value()
                self.receiver.invert = self.invert_check.isChecked()
                self.receiver.reset()
                self.receiver.connect()
            except (VisaIOError, ValueError, OSError) as exc:
                self.listen_btn.setChecked(False)
                QtWidgets.QMessageBox.warning(self, "Connection Error", str(exc))
                return

            self.port_combo.setEnabled(False)
            self.listen_btn.setText("Stop Listening")
            self.poll_timer.start(20)
        else:
            self.poll_timer.stop()
            self.receiver.disconnect()
            self.port_combo.setEnabled(True)
            self.listen_btn.setText("Start Listening")
            self.status_bar.showMessage("Stopped listening.")

    @Slot()
    def update_receiver(self):
        """Polls the sensor once and updates the live text display."""
        try:
            self.receiver.threshold = self.threshold_spin.value()
            self.receiver.dot_duration = self.dot_spin.value()
            self.receiver.invert = self.invert_check.isChecked()
            voltage, buffer_str, text = self.receiver.poll()
            self.message_display.setPlainText(text)
            self.status_bar.showMessage(f"Sensor: {voltage:.2f} V | Buffer: '{buffer_str}'")
        except (VisaIOError, ValueError, OSError) as exc:
            self.listen_btn.setChecked(False)
            self.status_bar.showMessage(f"Read error: {exc}")

    @Slot()
    def clear_message(self):
        """Clears the received message and decoder buffer."""
        self.receiver.reset()
        self.message_display.clear()

    def closeEvent(self, event):
        """Ensures the timer stops and the VISA port closes when closing the window."""
        self.poll_timer.stop()
        self.receiver.disconnect()
        super().closeEvent(event)


def main():
    """Entry point for starting the Morse Receiver GUI."""
    app = QtWidgets.QApplication(sys.argv)
    ui = MorseReceiverUI()
    ui.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()