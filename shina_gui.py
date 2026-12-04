#!/usr/bin/env python3
import signal
import sys
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from ui.main_window import MainWindow


def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName("Yumina Shina")
    win = MainWindow()

    closing = False

    def _handle_quit_signal(*_args) -> None:
        nonlocal closing
        if not closing:
            closing = True
            QTimer.singleShot(0, win.close)
        else:
            app.quit()

    signal.signal(signal.SIGINT, _handle_quit_signal)
    signal.signal(signal.SIGTERM, _handle_quit_signal)

    sig_pump = QTimer(app)
    sig_pump.timeout.connect(lambda: None)
    sig_pump.start(250)

    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

