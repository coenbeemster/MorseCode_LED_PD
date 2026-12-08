"""Graphical User Interface (GUI) for receiving Morse code messages via a light sensor."""

import sys
import webbrowser

from PySide6 import QtCore, QtWidgets
from PySide6.QtCore import Slot
from pyvisa.errors import VisaIOError

from morsecode_led_pd.receiver.model_receiver import MorseReceiver, list_resources
from morsecode_led_pd.receiver.rainbow_effects import (
    RainbowExplosionOverlay,
    enable_rainbow_text,
)


class MorseReceiverUI(QtWidgets.QMainWindow):
    """GUI window for listening to and decoding incoming Morse code signals."""

    def __init__(self):
        """Initializes the main window, controls, calibration tools, and polling timer."""
        super().__init__()
        self.setWindowTitle("Pythondaq - Morse Receiver")
        self.resize(780, 460)

        self.receiver = MorseReceiver()
        self._cal_dark: float | None = None
        self._cal_light: float | None = None
        self._last_text = ""
        self._celebrated_current_msg = False

        central_widget = QtWidgets.QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QtWidgets.QVBoxLayout(central_widget)

        # Rij 1: Apparaat- en sensorinstellingen
        hw_layout = QtWidgets.QHBoxLayout()
        main_layout.addLayout(hw_layout)

        hw_layout.addWidget(QtWidgets.QLabel("Port:"))
        self.port_combo = QtWidgets.QComboBox()
        hw_layout.addWidget(self.port_combo, stretch=2)

        hw_layout.addWidget(QtWidgets.QLabel("Channel:"))
        self.channel_combo = QtWidgets.QComboBox()
        self.channel_combo.addItems(["CH2", "CH1"])
        hw_layout.addWidget(self.channel_combo)

        hw_layout.addWidget(QtWidgets.QLabel("CH0 Bias:"))
        self.bias_combo = QtWidgets.QComboBox()
        self.bias_combo.addItems(["3.3 V", "0.0 V", "Off"])
        hw_layout.addWidget(self.bias_combo)

        # Rij 2: Decoderinstellingen
        decode_layout = QtWidgets.QHBoxLayout()
        main_layout.addLayout(decode_layout)

        decode_layout.addWidget(QtWidgets.QLabel("Threshold (V):"))
        self.threshold_spin = QtWidgets.QDoubleSpinBox()
        self.threshold_spin.setDecimals(3)
        self.threshold_spin.setRange(0.0, 3.3)
        self.threshold_spin.setSingleStep(0.02)
        self.threshold_spin.setValue(0.500)
        decode_layout.addWidget(self.threshold_spin)

        decode_layout.addWidget(QtWidgets.QLabel("Dot (s):"))
        self.dot_spin = QtWidgets.QDoubleSpinBox()
        self.dot_spin.setRange(0.05, 1.0)
        self.dot_spin.setSingleStep(0.05)
        self.dot_spin.setValue(0.15)
        decode_layout.addWidget(self.dot_spin)

        self.invert_check = QtWidgets.QCheckBox("Light lowers voltage")
        decode_layout.addWidget(self.invert_check)

        # Rij 3: Actie- en kalibratieknoppen
        btn_layout = QtWidgets.QHBoxLayout()
        main_layout.addLayout(btn_layout)

        self.listen_btn = QtWidgets.QPushButton("Start Listening")
        self.listen_btn.setCheckable(True)
        btn_layout.addWidget(self.listen_btn)

        self.cal_dark_btn = QtWidgets.QPushButton("Calibrate Dark")
        btn_layout.addWidget(self.cal_dark_btn)

        self.cal_light_btn = QtWidgets.QPushButton("Calibrate Light")
        btn_layout.addWidget(self.cal_light_btn)

        self.clear_btn = QtWidgets.QPushButton("Clear")
        btn_layout.addWidget(self.clear_btn)

        # Live gedecodeerd bericht
        main_layout.addWidget(QtWidgets.QLabel("Received Message:"))
        self.message_display = QtWidgets.QTextEdit()
        self.message_display.setReadOnly(True)
        self.message_display.setStyleSheet("font-size: 18px;")
        main_layout.addWidget(self.message_display)

        # Statusbalk
        self.status_bar = self.statusBar()
        self.status_bar.showMessage("No device selected.")

        # Regenboog-explosie overlay over het hele venster
        self.rainbow_overlay = RainbowExplosionOverlay(central_widget)

        # Timer voor snelle, niet-blokkerende polling
        self.poll_timer = QtCore.QTimer()
        self.poll_timer.timeout.connect(self.update_receiver)

        # Timer die detecteert wanneer een bericht klaar is met binnenkomen
        self.msg_done_timer = QtCore.QTimer()
        self.msg_done_timer.setSingleShot(True)
        self.msg_done_timer.timeout.connect(self._celebrate_message_complete)

        # Signalen en slots verbinden
        self.port_combo.currentTextChanged.connect(self.update_device_status)
        self.channel_combo.currentTextChanged.connect(self.update_sensor_settings)
        self.bias_combo.currentTextChanged.connect(self.update_sensor_settings)
        self.listen_btn.toggled.connect(self.toggle_listening)
        self.cal_dark_btn.clicked.connect(self.calibrate_dark)
        self.cal_light_btn.clicked.connect(self.calibrate_light)
        self.clear_btn.clicked.connect(self.clear_message)

        # Beschikbare poorten laden
        self.port_combo.addItem("Select a port...")
        self.port_combo.addItems(list_resources())

    def _celebrate_calibration(self):
        """Triggers rainbow button text and a particle burst when calibration succeeds."""
        enable_rainbow_text(self.cal_dark_btn, speed_ms=12, duration_ms=3000)
        enable_rainbow_text(self.cal_light_btn, speed_ms=12, duration_ms=3000)
        center = self.cal_light_btn.mapTo(
            self.centralWidget(), self.cal_light_btn.rect().center()
        )
        self.rainbow_overlay.trigger(origin=QtCore.QPointF(center), count=65)
        webbrowser.open(
            "https://tlc.uva.nl/wp-content/uploads/2022/03/Foto2_TDreef-300x281.jpg"
        )

    @Slot()
    def _celebrate_message_complete(self):
        """Triggers a full rainbow explosion when a full message finishes decoding."""
        if self._celebrated_current_msg or not self.receiver.received_text.strip():
            return
        self._celebrated_current_msg = True
        enable_rainbow_text(self.listen_btn, speed_ms=10, duration_ms=3500)
        center = self.message_display.mapTo(
            self.centralWidget(), self.message_display.rect().center()
        )
        webbrowser.open(
            "https://tlc.uva.nl/wp-content/uploads/2022/03/Foto2_TDreef-300x281.jpg"
        )
        self.rainbow_overlay.trigger(origin=QtCore.QPointF(center), count=130)

    def _sync_settings_to_model(self):
        """Copies current UI settings into the MorseReceiver model."""
        self.receiver.channel = 2 if self.channel_combo.currentText() == "CH2" else 1
        self.receiver.bias_mode = self.bias_combo.currentText()
        self.receiver.threshold = self.threshold_spin.value()
        self.receiver.dot_duration = self.dot_spin.value()
        self.receiver.invert = self.invert_check.isChecked()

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

    @Slot(str)
    def update_sensor_settings(self, _value: str):
        """Applies channel and CH0 bias changes live without needing to reconnect."""
        self._cal_dark = None
        self._cal_light = None
        self._sync_settings_to_model()
        try:
            self.receiver.apply_bias()
            self.receiver.reset()
        except (VisaIOError, ValueError, OSError) as exc:
            self.status_bar.showMessage(f"Config error: {exc}")

    @Slot(bool)
    def toggle_listening(self, listening: bool):
        """Starts or stops reading the sensor."""
        if listening:
            port = self.port_combo.currentText()
            if not port or port == "Select a port...":
                self.listen_btn.setChecked(False)
                QtWidgets.QMessageBox.warning(
                    self, "Connection Error", "Please select a valid port first."
                )
                return

            try:
                self.receiver.port = port
                self._sync_settings_to_model()
                self.receiver.reset()
                self._last_text = ""
                self._celebrated_current_msg = False
                self.receiver.connect()
            except (VisaIOError, ValueError, OSError) as exc:
                self.listen_btn.setChecked(False)
                QtWidgets.QMessageBox.warning(self, "Connection Error", str(exc))
                return

            self.port_combo.setEnabled(False)
            self.listen_btn.setText("Stop Listening")
            self.poll_timer.start(15)
        else:
            self.poll_timer.stop()
            self.msg_done_timer.stop()
            self.receiver.disconnect()
            self.port_combo.setEnabled(True)
            self.listen_btn.setText("Start Listening")
            self.status_bar.showMessage("Stopped listening.")
            if self.receiver.received_text.strip():
                self._celebrate_message_complete()

    def _run_calibration_step(self, is_light: bool):
        """Measures either the dark or light reference voltage and updates threshold."""
        port = self.port_combo.currentText()
        if not port or port == "Select a port...":
            QtWidgets.QMessageBox.warning(
                self, "Connection Error", "Please select a valid port first."
            )
            return

        self.receiver.port = port
        self._sync_settings_to_model()

        try:
            voltage = self.receiver.measure_average_voltage(samples=10)
        except (VisaIOError, ValueError, OSError) as exc:
            QtWidgets.QMessageBox.warning(self, "Calibration Error", str(exc))
            return

        if is_light:
            self._cal_light = voltage
            label = "Light"
        else:
            self._cal_dark = voltage
            label = "Dark"

        if self._cal_dark is not None and self._cal_light is not None:
            threshold, invert, hyst, diff = self.receiver.apply_calibration(
                self._cal_dark, self._cal_light
            )
            self.threshold_spin.setValue(threshold)
            self.invert_check.setChecked(invert)
            self.receiver.reset()
            self._last_text = ""
            self._celebrated_current_msg = False

            if diff < 0.015:
                QtWidgets.QMessageBox.information(
                    self,
                    "Klein signaalverschil",
                    f"Dark: {self._cal_dark:.3f} V | Light: {self._cal_light:.3f} V "
                    f"(verschil: {diff:.3f} V).\n\n"
                    "Probeer een andere combinatie van 'CH0 Bias' (3.3 V / 0.0 V / Off) "
                    "of 'Channel' (CH2 / CH1) en kalibreer opnieuw.",
                )
            else:
                self.status_bar.showMessage(
                    f"Gekalibreerd! Dark={self._cal_dark:.3f}V, Light={self._cal_light:.3f}V -> "
                    f"Threshold={threshold:.3f}V (hyst={hyst:.3f}V)"
                )
                self._celebrate_calibration()
        else:
            self.status_bar.showMessage(
                f"{label} gemeten: {voltage:.3f} V. Meet nu ook de andere stand."
            )

    @Slot()
    def calibrate_dark(self):
        """Measures dark voltage reference."""
        self._run_calibration_step(is_light=False)

    @Slot()
    def calibrate_light(self):
        """Measures light voltage reference."""
        self._run_calibration_step(is_light=True)

    @Slot()
    def update_receiver(self):
        """Polls the sensor once and updates the live text display."""
        try:
            self._sync_settings_to_model()
            voltage, is_light, buffer_str, text, last_pulse = self.receiver.poll()
            self.message_display.setPlainText(text)

            # Reset de eind-timer zolang er nog licht binnenkomt of tekens in de buffer staan
            if is_light or buffer_str:
                self.msg_done_timer.stop()
                self._celebrated_current_msg = False
            elif text.strip() and text != self._last_text:
                self._last_text = text
                # Wacht tot na een volledige woordpauze (~8x dot_duration) om explosie te starten
                wait_ms = max(900, int(self.receiver.dot_duration * 8000))
                self.msg_done_timer.start(wait_ms)

            state = "LIGHT" if is_light else "DARK"
            ch = self.channel_combo.currentText()
            self.status_bar.showMessage(
                f"{ch}: {voltage:.3f} V ({state}) | Buffer: '{buffer_str}' | Last: {last_pulse}"
            )
        except (VisaIOError, ValueError, OSError) as exc:
            self.listen_btn.setChecked(False)
            self.status_bar.showMessage(f"Read error: {exc}")

    @Slot()
    def clear_message(self):
        """Clears the received message and decoder buffer."""
        self.msg_done_timer.stop()
        self.receiver.reset()
        self._last_text = ""
        self._celebrated_current_msg = False
        self.message_display.clear()

    def closeEvent(self, event):
        """Ensures the timer stops and the VISA port closes when closing the window."""
        self.poll_timer.stop()
        self.msg_done_timer.stop()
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
