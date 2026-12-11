"""Yer istasyonunu başlatır:  python main.py"""

import sys

from PySide6.QtWidgets import QApplication

from arayuz import YerIstasyonu


def main():
    uygulama = QApplication(sys.argv)
    uygulama.setStyle("Fusion")   # her platformda aynı görünüm
    pencere = YerIstasyonu()
    pencere.show()
    sys.exit(uygulama.exec())


if __name__ == "__main__":
    main()
