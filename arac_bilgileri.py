"""
Araç Bilgileri paneli: temel uçuş verileri tek yerde, küçük kutucuklar halinde.

Gösterilenler: Roll, Pitch, Yaw, İrtifa (AGL), GPS hızı, Hava hızı, Volt,
Tahmini uçuş (dk), Gaz %, Tırmanma hızı.

Panel, MavlinkBaglanti.telemetri sinyalinin taşıdığı sözlüğü doğrudan alır
(guncelle). Tahmini uçuş süresi: otopilot gönderiyorsa o; göndermiyorsa
ARM'lıyken batarya yüzdesinin düşüş hızından kaba tahmin ("≈" ile).

Stil (QSS) ana pencereden gelir: QFrame#bilgiKutu, QLabel#bilgiAd, #bilgiDeger.
"""

import time
from collections import deque

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QSizePolicy, QVBoxLayout

BOS = "—"

# (anahtar, başlık, birim) — 5 sütun x 2 satır
ALANLAR = [
    ("roll", "Roll", "°"), ("pitch", "Pitch", "°"), ("yaw", "Yaw", "°"),
    ("irtifa", "İrtifa (AGL)", "m"), ("gps_hizi", "GPS hızı", "m/s"),
    ("hava_hizi", "Hava hızı", "m/s"), ("voltaj", "Volt", "V"),
    ("kalan", "Tahmini uçuş", "dk"), ("gaz", "Gaz", "%"), ("tirmanma", "Tırmanma", "m/s"),
]
SUTUN = 5
IPUCLARI = {
    "irtifa": "Kalkış (ev) noktasına göre yükseklik",
    "gps_hizi": "Yere göre hız (GPS)",
    "kalan": "Tahmini kalan uçuş süresi. ≈ : batarya düşüş hızından hesaplandı",
    "tirmanma": "Dikey hız (+ tırmanma, − alçalma)",
}


def _isaretli(x: float) -> str:
    """'-0.0' yerine '+0.0' yazar."""
    x = round(x, 1)
    return f"{0.0 if x == 0 else x:+.1f}"


class AracBilgileri(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("panel")
        self.degerler: dict[str, QLabel] = {}

        duzen = QVBoxLayout(self)
        duzen.setContentsMargins(14, 10, 14, 12)
        duzen.setSpacing(8)
        duzen.addWidget(QLabel("ARAÇ BİLGİLERİ", objectName="kartBaslik"))

        izgara = QGridLayout()
        izgara.setSpacing(8)
        for i, (anahtar, baslik, birim) in enumerate(ALANLAR):
            kutu = QFrame(objectName="bilgiKutu")
            kutu.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)   # eşit genişlik, boş yüksekliği doldurur
            kutu.setMinimumWidth(106)
            k = QVBoxLayout(kutu)
            k.setContentsMargins(10, 6, 10, 6)
            k.setSpacing(0)
            ad = QLabel(f"{baslik} <span style='color:#5f6b7a'>{birim}</span>", objectName="bilgiAd")
            deger = QLabel(BOS, objectName="bilgiDeger")
            k.addStretch()
            k.addWidget(ad)
            k.addWidget(deger)
            k.addStretch()
            if anahtar in IPUCLARI:
                kutu.setToolTip(IPUCLARI[anahtar])
            izgara.addWidget(kutu, i // SUTUN, i % SUTUN)
            self.degerler[anahtar] = deger
        for c in range(SUTUN):
            izgara.setColumnStretch(c, 1)
        duzen.addLayout(izgara, 1)

        self._armed = False
        self._otopilot_kalan = False
        self._batarya_gecmisi: deque[tuple[float, int]] = deque()

    # ---------------- dış API ----------------
    def armed_ayarla(self, armed: bool):
        if armed != self._armed:
            self._batarya_gecmisi.clear()     # yeni uçuş: tahmin baştan
        self._armed = armed

    def sifirla(self):
        for etiket in self.degerler.values():
            etiket.setText(BOS)
        self._otopilot_kalan = False
        self._batarya_gecmisi.clear()

    def guncelle(self, v: dict):
        d = self.degerler
        if "roll" in v:
            d["roll"].setText(_isaretli(v["roll"]))
            d["pitch"].setText(_isaretli(v["pitch"]))
            d["yaw"].setText(f"{v['yaw']:03.0f}")
        if "hava_hizi" in v:
            d["hava_hizi"].setText(f"{v['hava_hizi']:.1f}")
            d["gps_hizi"].setText(f"{v['yer_hizi']:.1f}")
            d["tirmanma"].setText(_isaretli(v["dikey_hiz"]))
            d["gaz"].setText(f"{v['gaz']}")
        if "irtifa" in v:
            d["irtifa"].setText(f"{v['irtifa']:.1f}")
        if "voltaj" in v:
            d["voltaj"].setText(f"{v['voltaj']:.2f}")
            self._kalan_tahmin(v["batarya"])
        if "kalan_sn" in v:
            self._otopilot_kalan = True
            d["kalan"].setText(f"{v['kalan_sn'] / 60:.0f}")

    # ---------------- hesaplar ----------------
    def _kalan_tahmin(self, yuzde: int):
        """Batarya yüzdesinin son ~2 dakikadaki düşüşünden kalan süreyi tahmin eder."""
        if self._otopilot_kalan or yuzde < 0:
            return
        etiket = self.degerler["kalan"]
        if not self._armed:
            etiket.setText(BOS)
            return
        simdi = time.monotonic()
        g = self._batarya_gecmisi
        g.append((simdi, yuzde))
        while g and simdi - g[0][0] > 120:
            g.popleft()
        sure = simdi - g[0][0]
        dusus = g[0][1] - yuzde
        if sure < 30 or dusus < 1:
            etiket.setText("…")
            return
        etiket.setText(f"≈ {yuzde / (dusus / sure) / 60:.0f}")
