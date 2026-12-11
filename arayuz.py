"""
Yer istasyonu arayüzü (PySide6).

Sadece görüntü ve kullanıcı etkileşimi burada. MAVLink ile ilgili her şey
mavlink_baglanti.py içindeki MavlinkBaglanti sınıfında; arayüz onunla
yalnızca Signal'ler ve komut metotları üzerinden konuşur.
"""

import time
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
    QPlainTextEdit, QProgressBar, QPushButton, QSizePolicy,
    QScrollArea, QSplitter, QVBoxLayout, QWidget,
)

from arac_bilgileri import AracBilgileri
from durus_gostergesi import DurusGostergesi
from harita import Harita
from mavlink_baglanti import PLANE_MODLARI, BaglantiDurumu, MavlinkBaglanti

VARSAYILAN_ADRES = "udp:127.0.0.1:14550"
# Bağlantı kaynakları: (listede görünen ad, adres). None = kullanıcı yazar.
HAZIR_BAGLANTILAR = [
    ("SITL · UDP", VARSAYILAN_ADRES),
    # 5760 MAVProxy tarafından kullanılır; 5762 SITL'in ikinci MAVLink portudur
    ("SITL · TCP 5762", "tcp:127.0.0.1:5762"),
    # Çelebi Gazebo simülasyonu (runsim): MAVProxy --out udp:127.0.0.1:5760.
    # Çelebi YKİ de bu portu dinler; aynı anda yalnızca biri bağlanabilir.
    ("Çelebi Gazebo · UDP 5760", "udp:127.0.0.1:5760"),
]
OZEL_ADRES = "Özel adres"
BAUD_HIZLARI = ["57600", "115200", "921600", "38400", "9600"]
BOS = "—"

# Renk paleti (stil dosyası ve çizimler ortak kullanır)
RENK = {
    "arka": "#0e131a",
    "panel": "#161c25",
    "kenar": "#252f3d",
    "yazi": "#e6edf3",
    "soluk": "#8592a3",
    "vurgu": "#3b82f6",
    "yesil": "#22c55e",
    "sari": "#f59e0b",
    "kirmizi": "#ef4444",
    "gok": "#2f6fb0",
    "yer": "#7a5230",
}

STIL = f"""
QWidget {{
    background: {RENK['arka']};
    color: {RENK['yazi']};
    font-size: 13px;
}}
QFrame#panel, QFrame#kart {{
    background: {RENK['panel']};
    border: 1px solid {RENK['kenar']};
    border-radius: 10px;
}}
QFrame#kart QLabel, QFrame#panel QLabel {{ background: transparent; border: none; }}
QLabel#baslik {{ font-size: 18px; font-weight: 700; letter-spacing: 1px; }}
QLabel#altBaslik {{ color: {RENK['soluk']}; font-size: 12px; }}
QLabel#kartBaslik {{
    color: {RENK['soluk']}; font-size: 11px; font-weight: 600; letter-spacing: 1px;
}}
QLabel#kartDeger {{ font-size: 22px; font-weight: 600; }}
QLabel#kartBirim {{ color: {RENK['soluk']}; font-size: 13px; }}
QLabel#kartAlt {{ color: {RENK['soluk']}; font-size: 12px; }}
QFrame#bilgiKutu {{ background: {RENK['arka']}; border: 1px solid {RENK['kenar']}; border-radius: 8px; }}
QFrame#bilgiKutu QLabel {{ background: transparent; }}
QLabel#bilgiAd {{ color: {RENK['soluk']}; font-size: 11px; }}
QLabel#bilgiDeger {{ font-family: monospace; font-size: 19px; font-weight: 700; }}
QLabel#modDeger {{ font-size: 22px; font-weight: 700; color: {RENK['vurgu']}; }}

QLabel#durum {{
    border-radius: 12px; padding: 4px 12px; font-weight: 600;
    background: #2a313c; color: {RENK['soluk']};
}}
QLabel#durum[durum="bagli"]      {{ background: #123524; color: {RENK['yesil']}; }}
QLabel#durum[durum="baglaniyor"] {{ background: #3a2c0c; color: {RENK['sari']}; }}
QLabel#durum[durum="veri_yok"]   {{ background: #3a2c0c; color: {RENK['sari']}; }}
QLabel#durum[durum="hata"]       {{ background: #3b1518; color: {RENK['kirmizi']}; }}


QComboBox {{
    background: {RENK['panel']}; border: 1px solid {RENK['kenar']};
    border-radius: 8px; padding: 6px 10px; min-height: 20px;
}}
QComboBox:focus {{ border-color: {RENK['vurgu']}; }}
QComboBox:disabled {{ color: {RENK['soluk']}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{
    background: {RENK['panel']}; border: 1px solid {RENK['kenar']};
    selection-background-color: #16325c; outline: none; padding: 4px;
}}

QLabel#saglik {{ color: {RENK['soluk']}; font-family: monospace; font-size: 12px; }}
QLabel#saglik[seviye="iyi"]   {{ color: {RENK['yesil']}; }}
QLabel#saglik[seviye="orta"]  {{ color: {RENK['sari']}; }}
QLabel#saglik[seviye="kotu"]  {{ color: {RENK['kirmizi']}; }}

QFrame#serit {{
    background: {RENK['panel']}; border: 1px solid {RENK['kenar']}; border-radius: 8px;
}}
QFrame#serit[seviye="uyari"] {{ background: #2a2109; border-color: #5c4510; }}
QFrame#serit[seviye="hata"]  {{ background: #2c1214; border-color: #6b2228; }}
QFrame#serit QLabel {{ background: transparent; border: none; }}
QLabel#seritIkon  {{ color: {RENK['soluk']}; font-weight: 700; }}
QLabel#seritSaat  {{ color: {RENK['soluk']}; font-family: monospace; font-size: 12px; }}
QLabel#seritYazi  {{ color: {RENK['soluk']}; }}
QFrame#serit[seviye="uyari"] QLabel#seritIkon, QFrame#serit[seviye="uyari"] QLabel#seritYazi {{ color: {RENK['sari']}; }}
QFrame#serit[seviye="hata"] QLabel#seritIkon, QFrame#serit[seviye="hata"] QLabel#seritYazi {{ color: {RENK['kirmizi']}; }}
QFrame#serit[seviye="uyari"] QLabel#seritYazi, QFrame#serit[seviye="hata"] QLabel#seritYazi {{ font-weight: 600; }}
QPushButton#seritKapat {{ background: transparent; border: none; padding: 0 6px; color: {RENK['soluk']}; }}
QPushButton#seritKapat:hover {{ color: {RENK['yazi']}; }}

QLineEdit {{
    background: {RENK['panel']}; border: 1px solid {RENK['kenar']};
    border-radius: 8px; padding: 7px 10px; font-family: monospace;
}}
QLineEdit:focus {{ border-color: {RENK['vurgu']}; }}
QLineEdit:disabled {{ color: {RENK['soluk']}; }}

QPushButton {{
    background: #222b38; border: 1px solid {RENK['kenar']};
    border-radius: 8px; padding: 9px 14px; font-weight: 600;
}}
QPushButton:hover {{ background: #2b3647; }}
QPushButton:pressed {{ background: #1b2330; }}
QPushButton:disabled {{ color: #4d5867; background: #1a212b; }}

QPushButton#baglanBtn {{ background: {RENK['vurgu']}; border: none; min-width: 90px; }}
QPushButton#baglanBtn:hover {{ background: #5b9bff; }}
QPushButton#baglanBtn[bagli="true"] {{ background: #3b4656; }}
QPushButton#baglanBtn[bagli="true"]:hover {{ background: #4a5769; }}

QPushButton#modBtn[inis="true"] {{ color: #fcd34d; }}
QPushButton#modBtn[inis="true"]:disabled {{ color: #4d5867; }}
QPushButton#modBtn[aktif="true"] {{
    background: #16325c; border: 1px solid {RENK['vurgu']}; color: #ffffff;
}}

QPushButton#armBtn {{
    padding: 13px; font-size: 15px; letter-spacing: 1px; border: none;
    background: #9a3412; color: #fff1e8;
}}
QPushButton#armBtn:hover {{ background: #b23d14; }}
QPushButton#armBtn[armed="true"] {{
    background: #222b38; color: {RENK['yazi']}; border: 1px solid #3b4656;
}}
QPushButton#armBtn[armed="true"]:hover {{ background: #2b3647; }}
QPushButton#armBtn:disabled {{ background: #1a212b; color: #4d5867; border: none; }}

QDialog#onayPenceresi {{ background: {RENK['panel']}; }}
QDialog#onayPenceresi QLabel {{ background: transparent; }}
QLabel#onayBaslik {{ font-size: 17px; font-weight: 700; color: {RENK['yazi']}; }}
QLabel#onayBaslik[tehlikeli="true"] {{ color: #fb923c; }}
QLabel#onayMesaj {{ font-size: 13px; color: {RENK['yazi']}; }}
QLabel#onayDetay {{
    font-size: 12px; color: {RENK['soluk']}; background: {RENK['arka']};
    border: 1px solid {RENK['kenar']}; border-radius: 6px; padding: 8px 10px;
}}
QPushButton#vazgecBtn, QPushButton#onayBtn {{ min-width: 110px; padding: 9px 16px; }}
QPushButton#onayBtn {{ background: #334155; border: none; font-weight: 700; }}
QPushButton#onayBtn:hover {{ background: #3f4d63; }}
QPushButton#onayBtn[tehlikeli="true"] {{ background: #9a3412; color: #fff1e8; }}
QPushButton#onayBtn[tehlikeli="true"]:hover {{ background: #b23d14; }}

QLabel#motorDurum {{
    border-radius: 9px; padding: 2px 10px; font-size: 11px; font-weight: 700;
    background: #2a313c; color: {RENK['soluk']};
}}
QLabel#motorDurum[durum="kilitli"] {{ background: #123524; color: {RENK['yesil']}; }}
QLabel#motorDurum[durum="armed"]   {{ background: #3b1518; color: {RENK['kirmizi']}; }}
QLabel#motorIpucu {{ color: {RENK['soluk']}; font-size: 11px; }}

QProgressBar {{
    background: #0b0f14; border: none; border-radius: 3px;
    max-height: 6px; min-height: 6px;
}}
QProgressBar::chunk {{ border-radius: 3px; background: {RENK['yesil']}; }}
QProgressBar[seviye="orta"]::chunk {{ background: {RENK['sari']}; }}
QProgressBar[seviye="dusuk"]::chunk {{ background: {RENK['kirmizi']}; }}

QPlainTextEdit {{
    background: #0b0f14; border: 1px solid {RENK['kenar']}; border-radius: 8px;
    font-family: monospace; font-size: 12px; padding: 6px;
}}
QSplitter::handle {{ background: transparent; height: 8px; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: #2b3647; border-radius: 4px; min-height: 20px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
"""

GPS_FIX = {0: "Yok", 1: "Yok", 2: "2D", 3: "3D", 4: "DGPS", 5: "RTK Float", 6: "RTK Fix"}
LOG_RENK = {"bilgi": RENK["yazi"], "basari": RENK["yesil"],
            "uyari": RENK["sari"], "hata": RENK["kirmizi"]}
DURUM_YAZI = {
    BaglantiDurumu.KAPALI: "● Bağlı değil",
    BaglantiDurumu.BAGLANIYOR: "● Bağlanıyor…",
    BaglantiDurumu.BAGLI: "● Bağlı",
    BaglantiDurumu.VERI_YOK: "● Veri yok",
    BaglantiDurumu.HATA: "● Hata",
}


def stili_yenile(widget: QWidget):
    """Dinamik property değişince QSS'in yeniden uygulanmasını sağlar."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)


# ----------------------------------------------------------------------
# Küçük yapı taşları
# ----------------------------------------------------------------------
class Kart(QFrame):
    """Başlık + büyük değer + birim + isteğe bağlı alt satır gösteren kart."""

    def __init__(self, baslik: str, birim: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("kart")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

        self.baslik = QLabel(baslik.upper(), objectName="kartBaslik")
        self.deger = QLabel(BOS, objectName="kartDeger")
        self.birim = QLabel(birim, objectName="kartBirim")
        self.alt = QLabel("", objectName="kartAlt")
        self.alt.setVisible(False)

        deger_satiri = QHBoxLayout()
        deger_satiri.setSpacing(6)
        deger_satiri.addWidget(self.deger, 0, Qt.AlignBottom)
        deger_satiri.addWidget(self.birim, 0, Qt.AlignBottom)
        deger_satiri.addStretch()

        self.duzen = QVBoxLayout(self)
        self.duzen.setContentsMargins(14, 8, 14, 8)
        self.duzen.setSpacing(2)
        self.duzen.addWidget(self.baslik)
        self.duzen.addLayout(deger_satiri)
        self.duzen.addWidget(self.alt)
        self.duzen.addStretch()

    def ayarla(self, deger: str, alt: str | None = None):
        self.deger.setText(deger)
        if alt is not None:
            self.alt.setText(alt)
            self.alt.setVisible(bool(alt))


MOD_IPUCLARI = {
    "MANUAL": "Kumanda doğrudan yüzeylere gider, otopilot yardımı yok",
    "FBWA": "Kumandayla uçuş, otopilot yatışı ve yunuslamayı sınırlar",
    "TAKEOFF": "ARM ile otomatik kalkış; hedef irtifada tur atar",
    "LOITER": "Bulunduğu noktanın etrafında tur atar",
    "RTL": "Eve döner ve evin üstünde tur atar (iniş yapmaz)",
    "GUIDED": "Bulunduğu yerde tur atar ve hedef bekler. Hedef vermek için "
              "haritaya sağ tıklayıp 'Buraya uç' seçin.",
    "AUTOLAND": "Kalkış yönünde eve otomatik iner. Uçak TAKEOFF modunda "
                "kalkmış olmalıdır; başka mod seçmek inişi iptal eder.",
}


class OnayPenceresi(QDialog):
    """ARM/DISARM gibi kritik komutlar için onay penceresi.

    Varsayılan seçim "Vazgeç"tir: Enter'a yanlışlıkla basmak komutu göndermez.
    """

    def __init__(self, baslik: str, mesaj: str, detay: str, onay_metni: str,
                 tehlikeli: bool, parent=None):
        super().__init__(parent)
        self.setWindowTitle(baslik)
        self.setModal(True)
        self.setObjectName("onayPenceresi")
        self.setMinimumWidth(400)

        duzen = QVBoxLayout(self)
        duzen.setContentsMargins(22, 20, 22, 18)
        duzen.setSpacing(10)
        bas = QLabel(baslik, objectName="onayBaslik")
        bas.setProperty("tehlikeli", tehlikeli)
        duzen.addWidget(bas)
        m = QLabel(mesaj, objectName="onayMesaj")
        m.setWordWrap(True)
        duzen.addWidget(m)
        if detay:
            d = QLabel(detay, objectName="onayDetay")
            d.setWordWrap(True)
            duzen.addWidget(d)
        duzen.addSpacing(6)

        butonlar = QHBoxLayout()
        butonlar.setSpacing(10)
        butonlar.addStretch()
        self.vazgec_btn = QPushButton("Vazgeç")
        self.vazgec_btn.setObjectName("vazgecBtn")
        self.vazgec_btn.clicked.connect(self.reject)
        self.onay_btn = QPushButton(onay_metni)
        self.onay_btn.setObjectName("onayBtn")
        self.onay_btn.setProperty("tehlikeli", tehlikeli)
        self.onay_btn.clicked.connect(self.accept)
        for btn in (self.vazgec_btn, self.onay_btn):
            btn.setCursor(Qt.PointingHandCursor)
            btn.setAutoDefault(False)
            butonlar.addWidget(btn)
        self.vazgec_btn.setDefault(True)
        self.vazgec_btn.setFocus()
        duzen.addLayout(butonlar)


class KaynakSecici(QComboBox):
    """Bağlantı kaynağı listesi. Her açılışta takılı seri portları yeniden tarar."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.yenile()

    @staticmethod
    def seri_portlar() -> list[tuple[str, str]]:
        try:
            from serial.tools import list_ports
        except ImportError:          # pyserial yoksa seri port listelenmez
            return []
        portlar = []
        for p in list_ports.comports():
            # Anakarttaki sabit ttyS portları (açıklaması "n/a") gereksiz kalabalık
            if p.description and p.description != "n/a":
                portlar.append((f"Modem · {p.device.split('/')[-1]}  ({p.description})", p.device))
        return portlar

    def yenile(self):
        ilk_doldurma = self.count() == 0
        secili = self.currentData()
        self.blockSignals(True)
        self.clear()
        for ad, adres in HAZIR_BAGLANTILAR + self.seri_portlar():
            self.addItem(ad, adres)
        self.addItem(OZEL_ADRES, None)
        # İlk açılışta varsayılan (SITL · UDP); sonra önceki seçim korunur.
        # Çıkarılan bir modem seçiliyse ilk seçeneğe döner.
        i = -1 if ilk_doldurma else self.findData(secili)
        self.setCurrentIndex(i if i >= 0 else 0)
        self.blockSignals(False)

    def showPopup(self):
        self.yenile()
        super().showPopup()


# ----------------------------------------------------------------------
# Ana pencere
# ----------------------------------------------------------------------
class YerIstasyonu(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("YKİ — Yer Kontrol İstasyonu")
        self.resize(1360, 900)
        self.setMinimumSize(1200, 700)
        self.setStyleSheet(STIL)

        self.baglanti: MavlinkBaglanti | None = None
        self.armed = False
        self.aktif_mod: str | None = None
        self._son_yaw = 0.0
        self._son_irtifa = 0.0
        self._guided_hedef: tuple[float, float] | None = None
        self._arm_baslangic: float | None = None   # ARM anı (monotonic)
        self._ucus_suresi = 0.0
        self._sure_zamanlayici = QTimer(self)
        self._sure_zamanlayici.timeout.connect(self._ucus_suresi_yaz)
        self._sure_zamanlayici.start(1000)

        merkez = QWidget()
        self.setCentralWidget(merkez)
        ana = QVBoxLayout(merkez)
        ana.setContentsMargins(16, 14, 16, 16)
        ana.setSpacing(12)

        ana.addLayout(self._ust_bar())
        ana.addWidget(self._kritik_serit())

        # Sol: harita; altında Araç Bilgileri + olay günlüğü (sürüklenebilir ayraçlar)
        # Sağ: pencerenin tüm yüksekliğini kullanan yan panel
        govde = QHBoxLayout()
        govde.setSpacing(12)
        alt = QSplitter(Qt.Horizontal)
        alt.setChildrenCollapsible(False)
        self.arac_bilgileri = AracBilgileri()
        alt.addWidget(self.arac_bilgileri)
        log = self._log_paneli()
        log.setMinimumWidth(160)
        alt.addWidget(log)
        alt.setStretchFactor(0, 0)
        alt.setStretchFactor(1, 1)
        ayrac = QSplitter(Qt.Vertical)
        ayrac.setChildrenCollapsible(False)
        ayrac.addWidget(self._harita_paneli())
        ayrac.addWidget(alt)
        ayrac.setStretchFactor(0, 1)
        ayrac.setStretchFactor(1, 0)
        # Alt bölüm (araç bilgileri + olay günlüğü) içeriğinden ~%50 yüksek açılır;
        # ayırıcı sürüklenerek yine değiştirilebilir.
        ayrac.setSizes([2000, int(self.arac_bilgileri.sizeHint().height() * 1.5)])
        govde.addWidget(ayrac, 1)
        # Yan panel: telemetri kartları kaydırılabilir (pencere kısalınca ezilmez),
        # uçuş modu ve motor panelleri ise her zaman görünür kalır.
        tel_kap = QWidget()
        tel_duzen = QVBoxLayout(tel_kap)
        tel_duzen.setContentsMargins(0, 0, 12, 0)   # sağda kaydırma çubuğu payı
        tel_duzen.addWidget(self._telemetri_paneli())
        kaydir = QScrollArea()
        kaydir.setWidget(tel_kap)
        kaydir.setWidgetResizable(True)
        kaydir.setFrameShape(QFrame.NoFrame)
        kaydir.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        yan_kap = QWidget()
        yan_kap.setFixedWidth(452)                  # 440 panel + kaydırma çubuğu payı
        yan = QVBoxLayout(yan_kap)
        yan.setContentsMargins(0, 0, 0, 0)
        yan.setSpacing(12)
        yan.addWidget(kaydir, 1)
        for panel in (self._kontrol_paneli(), self._motor_paneli()):
            sarmal = QHBoxLayout()
            sarmal.setContentsMargins(0, 0, 12, 0)
            sarmal.addWidget(panel)
            yan.addLayout(sarmal)
        govde.addWidget(yan_kap)
        ana.addLayout(govde, 1)

        self._baglanti_arayuzu(False)
        self._log("bilgi", "Yer istasyonu hazır. Adresi kontrol edip Bağlan'a basın.")

    # ---------------- Bölümler ----------------
    def _ust_bar(self) -> QHBoxLayout:
        duzen = QHBoxLayout()
        duzen.setSpacing(10)

        baslik_kutu = QVBoxLayout()
        baslik_kutu.setSpacing(0)
        baslik_kutu.addWidget(QLabel("YKİ", objectName="baslik"))
        baslik_kutu.addWidget(QLabel("ArduPlane yer istasyonu", objectName="altBaslik"))
        duzen.addLayout(baslik_kutu)
        duzen.addSpacing(20)

        self.kaynak = KaynakSecici()
        self.kaynak.setToolTip("Bağlantı kaynağı (seri portlar liste açılınca taranır)")
        self.kaynak.setMinimumWidth(190)
        self.kaynak.currentIndexChanged.connect(self._kaynak_secildi)
        duzen.addWidget(self.kaynak)

        self.adres_girdi = QLineEdit(VARSAYILAN_ADRES)
        self.adres_girdi.setPlaceholderText("örn. udp:127.0.0.1:14550, tcp:127.0.0.1:5762, /dev/ttyUSB0")
        self.adres_girdi.returnPressed.connect(self._baglan_kes)
        self.adres_girdi.textEdited.connect(self._adres_elle_degisti)
        duzen.addWidget(self.adres_girdi, 1)

        self.baud = QComboBox()
        self.baud.addItems(BAUD_HIZLARI)
        self.baud.setToolTip("Seri port hızı (baud)")
        self.baud.setVisible(False)
        duzen.addWidget(self.baud)

        self.baglan_btn = QPushButton("Bağlan", objectName="baglanBtn")
        self.baglan_btn.setCursor(Qt.PointingHandCursor)
        self.baglan_btn.clicked.connect(self._baglan_kes)
        duzen.addWidget(self.baglan_btn)

        self.durum_etiket = QLabel(DURUM_YAZI[BaglantiDurumu.KAPALI], objectName="durum")
        self.durum_etiket.setProperty("durum", BaglantiDurumu.KAPALI)
        self.durum_etiket.setMinimumWidth(120)
        self.durum_etiket.setAlignment(Qt.AlignCenter)
        duzen.addWidget(self.durum_etiket)

        self.saglik_etiket = QLabel("", objectName="saglik")
        self.saglik_etiket.setToolTip("Telemetri sağlığı: saniyedeki mesaj sayısı ve paket kaybı")
        self.saglik_etiket.setMinimumWidth(150)
        duzen.addWidget(self.saglik_etiket)
        return duzen

    def _kritik_serit(self) -> QWidget:
        """Araçtan gelen son uyarı/hata. Hep yerinde durur, düzen kaymaz."""
        self.serit = QFrame(objectName="serit")
        self.serit.setFixedHeight(36)
        duzen = QHBoxLayout(self.serit)
        duzen.setContentsMargins(12, 0, 6, 0)
        duzen.setSpacing(10)
        self.serit_ikon = QLabel("●", objectName="seritIkon")
        self.serit_saat = QLabel("", objectName="seritSaat")
        self.serit_yazi = QLabel("Kritik mesaj yok", objectName="seritYazi")
        self.serit_kapat = QPushButton("✕", objectName="seritKapat")
        self.serit_kapat.setCursor(Qt.PointingHandCursor)
        self.serit_kapat.setToolTip("Mesajı kapat")
        self.serit_kapat.clicked.connect(self._serit_temizle)
        self.serit_kapat.setVisible(False)
        duzen.addWidget(self.serit_ikon)
        duzen.addWidget(self.serit_saat)
        duzen.addWidget(self.serit_yazi, 1)
        duzen.addWidget(self.serit_kapat)
        return self.serit

    def _harita_paneli(self) -> QWidget:
        panel = QFrame(objectName="panel")
        duzen = QVBoxLayout(panel)
        duzen.setContentsMargins(2, 2, 2, 2)
        self.harita = Harita()
        self.harita.setMinimumSize(400, 300)
        self.yki_konum: tuple[float, float] | None = None   # sağ tıkla seçilir
        self.harita.yki_secildi.connect(self._yki_secildi)
        self.harita.yki_kaldirildi.connect(self._yki_kaldirildi)
        self.harita.buraya_uc.connect(self._buraya_uc)
        duzen.addWidget(self.harita)
        return panel

    def _telemetri_paneli(self) -> QWidget:
        panel = QFrame(objectName="panel")
        izgara = QGridLayout(panel)
        izgara.setContentsMargins(8, 8, 8, 8)
        izgara.setSpacing(8)

        # Üstte tam genişlik: 3B uçuş göstergesi (duruş + hız + irtifa + yön)
        ufuk_kart = QFrame(objectName="kart")
        ufuk_duzen = QVBoxLayout(ufuk_kart)
        ufuk_duzen.setContentsMargins(8, 10, 8, 8)
        ufuk_kart.setMinimumHeight(255)
        ufuk_duzen.setSpacing(4)
        ufuk_duzen.addWidget(QLabel("DURUŞ", objectName="kartBaslik"))
        self.ufuk = DurusGostergesi()
        ufuk_duzen.addWidget(self.ufuk, 1)

        self.mod_kart = Kart("Aktif mod")
        self.mod_kart.deger.setObjectName("modDeger")

        self.batarya_kart = Kart("Batarya", "%")
        self.batarya_bar = QProgressBar()
        self.batarya_bar.setRange(0, 100)
        self.batarya_bar.setTextVisible(False)
        self.batarya_bar.setValue(0)
        self.batarya_kart.duzen.insertWidget(2, self.batarya_bar)

        # Hava hızı ve irtifa göstergedeki şeritlerde; burada tamamlayıcı bilgiler
        # Hız kartı: hava hızı büyük; yer hızı ve dikey hız alt satırda küçük
        self.hiz_kart = Kart("Hava hızı", "m/s")
        self.hiz_kart.deger.setStyleSheet("font-size: 28px; font-weight: 700;")
        self.gps_kart = Kart("GPS konumu")
        self.gps_kart.deger.setStyleSheet("font-size: 13px; font-family: monospace;")

        izgara.addWidget(ufuk_kart, 0, 0, 1, 2)
        izgara.addWidget(self.mod_kart, 1, 0)
        izgara.addWidget(self.batarya_kart, 1, 1)
        izgara.addWidget(self.hiz_kart, 2, 0)
        izgara.addWidget(self.gps_kart, 2, 1)
        izgara.setColumnStretch(0, 1)
        izgara.setColumnStretch(1, 1)
        izgara.setRowStretch(0, 1)
        return panel

    def _kontrol_paneli(self) -> QWidget:
        panel = QFrame(objectName="panel")
        duzen = QVBoxLayout(panel)
        duzen.setContentsMargins(14, 14, 14, 14)
        duzen.setSpacing(10)

        duzen.addWidget(QLabel("UÇUŞ MODU", objectName="kartBaslik"))
        izgara = QGridLayout()
        izgara.setSpacing(8)
        self.mod_butonlari: dict[str, QPushButton] = {}
        for i, mod in enumerate(PLANE_MODLARI):
            btn = QPushButton(mod, objectName="modBtn")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            btn.clicked.connect(lambda _=False, m=mod: self._mod_iste(m))
            if mod in MOD_IPUCLARI:
                btn.setToolTip(MOD_IPUCLARI[mod])
            if mod == "AUTOLAND":                    # iniş: sarı yazıyla ayırt edilir
                btn.setText("⬇ AUTOLAND")
                btn.setProperty("inis", True)
            if mod == "AUTOLAND" and i % 3 == 0:     # son satırda tek kalırsa tam genişlik
                izgara.addWidget(btn, i // 3, 0, 1, 3)
            else:
                izgara.addWidget(btn, i // 3, i % 3)
            self.mod_butonlari[mod] = btn
        duzen.addLayout(izgara)
        return panel

    def _motor_paneli(self) -> QWidget:
        """ARM/DISARM: modlardan ayrı, onay penceresiyle gönderilir."""
        panel = QFrame(objectName="panel")
        duzen = QVBoxLayout(panel)
        duzen.setContentsMargins(14, 12, 14, 12)
        duzen.setSpacing(8)

        baslik = QHBoxLayout()
        baslik.addWidget(QLabel("MOTOR", objectName="kartBaslik"))
        baslik.addStretch()
        self.ucus_sure_etiket = QLabel("", objectName="motorIpucu")
        self.ucus_sure_etiket.setToolTip("Uçuş süresi (ARM edildiğinden beri)")
        baslik.addWidget(self.ucus_sure_etiket)
        baslik.addSpacing(8)
        self.motor_durum = QLabel("BAĞLI DEĞİL", objectName="motorDurum")
        baslik.addWidget(self.motor_durum)
        duzen.addLayout(baslik)

        self.arm_btn = QPushButton("ARM ET")
        self.arm_btn.setObjectName("armBtn")
        self.arm_btn.setCursor(Qt.PointingHandCursor)
        self.arm_btn.clicked.connect(self._arm_degistir)
        duzen.addWidget(self.arm_btn)
        return panel

    def _log_paneli(self) -> QWidget:
        panel = QFrame(objectName="panel")
        duzen = QVBoxLayout(panel)
        duzen.setContentsMargins(12, 10, 12, 12)
        duzen.setSpacing(6)

        baslik = QHBoxLayout()
        baslik.addWidget(QLabel("OLAY GÜNLÜĞÜ", objectName="kartBaslik"))
        baslik.addStretch()
        temizle = QPushButton("Temizle")
        temizle.setStyleSheet("padding: 3px 10px; font-weight: 500;")
        temizle.clicked.connect(lambda: self.log_kutu.clear())
        baslik.addWidget(temizle)
        duzen.addLayout(baslik)

        self.log_kutu = QPlainTextEdit(readOnly=True)
        self.log_kutu.setMaximumBlockCount(1000)
        self.log_kutu.setMinimumHeight(80)
        duzen.addWidget(self.log_kutu, 1)
        return panel

    # ---------------- Bağlantı yönetimi ----------------
    def _baglan_kes(self):
        if self.baglanti is None:
            adres = self.adres_girdi.text().strip()
            if not adres:
                self._log("hata", "Bağlantı adresi boş olamaz")
                return
            self.baglanti = MavlinkBaglanti(adres, baud=int(self.baud.currentText()))
            self.baglanti.saglik.connect(self._saglik_guncelle)
            self.baglanti.durum_degisti.connect(self._durum_guncelle)
            self.baglanti.log.connect(self._log)
            self.baglanti.telemetri.connect(self._telemetri_guncelle)
            self.baglanti.heartbeat.connect(self._heartbeat_guncelle)
            self.baglanti.finished.connect(self._baglanti_bitti)
            self.baglanti.start()
            if self.yki_konum is None:
                self.harita.yki_uyari(True)
                self._log("uyari", "YKİ seçilmedi — haritaya sağ tıklayıp "
                                   "\"YKİ konumunu buraya ayarla\"yı seçin")
            for w in (self.adres_girdi, self.kaynak, self.baud):
                w.setEnabled(False)
            self.baglan_btn.setText("Kes")
            self.baglan_btn.setProperty("bagli", True)
            stili_yenile(self.baglan_btn)
        else:
            # Bloklamadan durdur; thread bitince _baglanti_bitti çağrılır
            self.baglanti.durdur()
            self.baglan_btn.setEnabled(False)
            self.baglan_btn.setText("Kesiliyor…")

    # ---------------- GUIDED: haritada "Buraya uç" ----------------
    GUIDED_MIN_IRTIFA = 30.0        # hedef irtifası en az bu kadar (m, eve göre)

    def _buraya_uc(self, enlem: float, boylam: float):
        if self.baglanti is None or self.durum_etiket.property("durum") != BaglantiDurumu.BAGLI:
            self._log("uyari", "Buraya uç: araca bağlı değilsiniz")
            return
        if not self.armed or self._son_irtifa < 10.0:
            self._log("uyari", "Buraya uç: uçak havada olmalı (önce TAKEOFF ile kaldırın)")
            return
        irtifa = max(self._son_irtifa, self.GUIDED_MIN_IRTIFA)
        self.baglanti.buraya_git(enlem, boylam, irtifa)
        self._guided_hedef = (enlem, boylam)
        self.harita.hedef_ayarla(enlem, boylam)
        # Araç 3 sn içinde GUIDED'a geçmediyse (komut reddedildi) işareti kaldır
        QTimer.singleShot(3000, self._guided_kontrol)

    def _guided_kontrol(self):
        if self._guided_hedef and self.aktif_mod != "GUIDED":
            self._log("uyari", "Araç GUIDED moduna geçmedi; hedef kaldırıldı")
            self._hedef_temizle()

    def _hedef_temizle(self):
        if self._guided_hedef:
            self._guided_hedef = None
            self.harita.hedef_ayarla(None)

    # ---------------- YKİ konumu ----------------
    def _yki_secildi(self, enlem: float, boylam: float):
        self.yki_konum = (enlem, boylam)
        self.harita.yki_ayarla(enlem, boylam)
        self.harita.yki_uyari(False)
        if "YKİ seçilmedi" in self.serit_yazi.text():
            self._serit_temizle()
        self._log("basari", f"YKİ konumu ayarlandı: {enlem:.6f}, {boylam:.6f}")

    def _yki_kaldirildi(self):
        self.yki_konum = None
        self.harita.yki_ayarla(None)
        self.harita.yki_uyari(self.baglanti is not None)
        self._log("bilgi", "YKİ konumu kaldırıldı")

    def _baglanti_bitti(self):
        if self.baglanti is not None:
            self.baglanti.deleteLater()
            self.baglanti = None
        for w in (self.adres_girdi, self.kaynak, self.baud):
            w.setEnabled(True)
        self.baglan_btn.setEnabled(True)
        self.baglan_btn.setText("Bağlan")
        self.baglan_btn.setProperty("bagli", False)
        stili_yenile(self.baglan_btn)
        self._baglanti_arayuzu(False)
        self.harita.yki_uyari(False)
        self._hedef_temizle()
        self._telemetri_sifirla()
        self.saglik_etiket.setText("")
        self._arm_baslangic = None
        self._ucus_suresi = 0.0

    # ---------------- Kaynak seçimi ----------------
    @staticmethod
    def _seri_mi(adres: str) -> bool:
        return adres.startswith("/dev/") or adres.upper().startswith("COM")

    def _kaynak_secildi(self, _):
        adres = self.kaynak.currentData()
        if adres is None:                      # Özel adres: kullanıcı yazsın
            self.adres_girdi.setFocus()
            self.adres_girdi.selectAll()
        else:
            self.adres_girdi.setText(adres)
        self.baud.setVisible(self._seri_mi(self.adres_girdi.text().strip()))

    def _adres_elle_degisti(self, metin: str):
        # Elle yazılan adres hazır bir kaynağa uymuyorsa "Özel adres" seç
        i = self.kaynak.findData(metin.strip())
        self.kaynak.blockSignals(True)
        self.kaynak.setCurrentIndex(i if i >= 0 else self.kaynak.count() - 1)
        self.kaynak.blockSignals(False)
        self.baud.setVisible(self._seri_mi(metin.strip()))

    def _saglik_guncelle(self, hiz: float, kayip: float):
        self.saglik_etiket.setText(f"{hiz:4.0f} msj/sn · kayıp %{kayip:.1f}")
        if kayip > 20 or hiz < 2:
            seviye = "kotu"
        elif kayip > 5 or hiz < 10:
            seviye = "orta"
        else:
            seviye = "iyi"
        if self.saglik_etiket.property("seviye") != seviye:
            self.saglik_etiket.setProperty("seviye", seviye)
            stili_yenile(self.saglik_etiket)

    def _durum_guncelle(self, durum: str, aciklama: str):
        self.durum_etiket.setText(DURUM_YAZI.get(durum, durum))
        self.durum_etiket.setToolTip(aciklama)
        self.durum_etiket.setProperty("durum", durum)
        stili_yenile(self.durum_etiket)
        self._baglanti_arayuzu(durum == BaglantiDurumu.BAGLI)

    def _baglanti_arayuzu(self, bagli: bool):
        """Komut butonlarını sadece canlı bağlantı varken aktif yapar."""
        for btn in self.mod_butonlari.values():
            btn.setEnabled(bagli)
        self.arm_btn.setEnabled(bagli)

    # ---------------- Komutlar ----------------
    def _mod_iste(self, mod: str):
        if self.baglanti:
            self.baglanti.mod_degistir(mod)

    def _arm_degistir(self):
        if not self.baglanti:
            return
        irtifa = self.ufuk.irtifa if self.ufuk.aktif else 0.0
        if self.armed:
            havada = irtifa > 3.0
            onay = self._onay_sor(
                "DISARM onayı",
                "Motorlar kapatılacak. Devam etmek istiyor musunuz?",
                f"Aktif mod: {self.aktif_mod or '—'}   ·   İrtifa: {irtifa:.0f} m"
                + ("\n⚠ Araç havada görünüyor! Havada DISARM uçağın düşmesine yol açar."
                   if havada else ""),
                "DISARM ET", tehlikeli=havada)
            if onay:
                self.baglanti.disarm()
            else:
                self._log("bilgi", "DISARM iptal edildi")
        else:
            onay = self._onay_sor(
                "ARM onayı",
                "Motorlar etkinleşecek ve pervane dönebilir. Pervanenin çevresinde "
                "kimse olmadığından emin olun.",
                f"Aktif mod: {self.aktif_mod or '—'}"
                + ("   ·   TAKEOFF modunda ARM ile kalkış otomatik başlar" if self.aktif_mod == "TAKEOFF"
                   else ""),
                "ARM ET", tehlikeli=True)
            if onay:
                self.baglanti.arm()
            else:
                self._log("bilgi", "ARM iptal edildi")

    def _onay_sor(self, baslik, mesaj, detay, onay_metni, tehlikeli) -> bool:
        pencere = OnayPenceresi(baslik, mesaj, detay, onay_metni, tehlikeli, self)
        return pencere.exec() == QDialog.Accepted

    # ---------------- Gelen veriler ----------------
    def _heartbeat_guncelle(self, mod: str, armed: bool):
        if self.aktif_mod == "GUIDED" and mod != "GUIDED" and self._guided_hedef:
            self._hedef_temizle()                    # GUIDED'dan çıkıldı: hedef geçersiz
        self.aktif_mod = mod
        self.mod_kart.ayarla(mod)
        for ad, btn in self.mod_butonlari.items():
            btn.setProperty("aktif", ad == mod)
            stili_yenile(btn)

        if armed and not self.armed:                  # ARM anı: süre sıfırdan başlar
            self._arm_baslangic = time.monotonic()
            self._ucus_suresi = 0.0
        elif not armed and self.armed and self._arm_baslangic is not None:
            self._ucus_suresi = time.monotonic() - self._arm_baslangic
            self._arm_baslangic = None                # DISARM: son süre ekranda kalır
        self.armed = armed
        self._ucus_suresi_yaz()
        self._motor_gorunumu(armed)
        self.arac_bilgileri.armed_ayarla(armed)

    def _motor_gorunumu(self, armed: bool | None):
        """armed: True/False, bağlantı yoksa None."""
        if armed is None:
            durum, yazi = "", "BAĞLI DEĞİL"
        elif armed:
            durum, yazi = "armed", "● ARMED · MOTOR AKTİF"
        else:
            durum, yazi = "kilitli", "● KİLİTLİ"
        if self.motor_durum.property("durum") != durum or self.motor_durum.text() != yazi:
            self.motor_durum.setText(yazi)
            self.motor_durum.setProperty("durum", durum)
            stili_yenile(self.motor_durum)
        hedef_armed = bool(armed)
        if self.arm_btn.property("armed") != hedef_armed or armed is None:
            self.arm_btn.setText("DISARM ET" if hedef_armed else "ARM ET")
            self.arm_btn.setProperty("armed", hedef_armed)
            stili_yenile(self.arm_btn)

    def _telemetri_guncelle(self, veri: dict):
        self.arac_bilgileri.guncelle(veri)
        if "irtifa" in veri:
            self._son_irtifa = veri["irtifa"]
            self.ufuk.hiz_irtifa(irtifa=veri["irtifa"])
            self.gps_kart.ayarla(f"{veri['enlem']:.6f}, {veri['boylam']:.6f}")
            self.harita.konum_guncelle(veri["enlem"], veri["boylam"], self._son_yaw)
        if "ev_enlem" in veri:
            self.harita.ev_ayarla(veri["ev_enlem"], veri["ev_boylam"])
        if "hava_hizi" in veri:
            self.ufuk.hiz_irtifa(hava_hizi=veri["hava_hizi"], yer_hizi=veri["yer_hizi"])
            dikey = veri["dikey_hiz"]
            ok = "▲" if dikey > 0.05 else ("▼" if dikey < -0.05 else "•")
            self.hiz_kart.ayarla(f"{veri['hava_hizi']:.1f}",
                                 f"Yer {veri['yer_hizi']:.1f} m/s  ·  Dikey {ok} {abs(dikey):.1f} m/s")
        if "roll" in veri:
            self.ufuk.guncelle(veri["roll"], veri["pitch"], veri["yaw"])
            self._son_yaw = veri["yaw"]
        if "voltaj" in veri:
            yuzde = veri["batarya"]
            if yuzde < 0:
                self.batarya_kart.ayarla(BOS, f"{veri['voltaj']:.2f} V")
                self.batarya_bar.setValue(0)
            else:
                self.batarya_kart.ayarla(str(yuzde), f"{veri['voltaj']:.2f} V")
                self.batarya_bar.setValue(yuzde)
                seviye = "iyi" if yuzde > 50 else "orta" if yuzde > 20 else "dusuk"
                if self.batarya_bar.property("seviye") != seviye:
                    self.batarya_bar.setProperty("seviye", seviye)
                    stili_yenile(self.batarya_bar)
        if "gps_fix" in veri:
            fix = GPS_FIX.get(veri["gps_fix"], str(veri["gps_fix"]))
            self.gps_kart.ayarla(self.gps_kart.deger.text(),
                                 f"Fix: {fix}  ·  Uydu: {veri['uydu']}")

    def _telemetri_sifirla(self):
        for kart in (self.mod_kart, self.batarya_kart, self.gps_kart, self.hiz_kart):
            kart.ayarla(BOS, "")
        self.batarya_bar.setValue(0)
        self.ufuk.sifirla()
        self.arac_bilgileri.sifirla()
        self.harita.baglanti_yok()   # iz kalır, uçak gri olur
        for btn in self.mod_butonlari.values():
            btn.setProperty("aktif", False)
            stili_yenile(btn)
        self._heartbeat_guncelle_sifir()

    def _heartbeat_guncelle_sifir(self):
        self.armed = False
        self.ucus_sure_etiket.setText("")
        self._motor_gorunumu(None)

    # ---------------- Log ----------------
    def _ucus_suresi_yaz(self):
        if self._arm_baslangic is not None:
            sure = time.monotonic() - self._arm_baslangic
        elif self._ucus_suresi:
            sure = self._ucus_suresi
        else:
            return
        dk, sn = divmod(int(sure), 60)
        sa, dk = divmod(dk, 60)
        metin = f"{sa}:{dk:02d}:{sn:02d}" if sa else f"{dk:02d}:{sn:02d}"
        self.ucus_sure_etiket.setText(f"Uçuş süresi  {metin}")

    def _serit_goster(self, seviye: str, saat: str, mesaj: str):
        self.serit.setProperty("seviye", seviye)
        self.serit_ikon.setText("▲" if seviye == "uyari" else "■")
        self.serit_saat.setText(saat)
        self.serit_yazi.setText(mesaj)
        self.serit_kapat.setVisible(True)
        for w in (self.serit, self.serit_ikon, self.serit_yazi):
            stili_yenile(w)

    def _serit_temizle(self):
        self.serit.setProperty("seviye", "")
        self.serit_ikon.setText("●")
        self.serit_saat.setText("")
        self.serit_yazi.setText("Kritik mesaj yok")
        self.serit_kapat.setVisible(False)
        for w in (self.serit, self.serit_ikon, self.serit_yazi):
            stili_yenile(w)

    def _log(self, seviye: str, mesaj: str):
        saat = datetime.now().strftime("%H:%M:%S")
        if seviye in ("uyari", "hata"):
            self._serit_goster(seviye, saat, mesaj)
        renk = LOG_RENK.get(seviye, RENK["yazi"])
        mesaj = mesaj.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        self.log_kutu.appendHtml(
            f'<span style="color:{RENK["soluk"]}">[{saat}]</span> '
            f'<span style="color:{renk}">{mesaj}</span>')

    # ---------------- Kapanış ----------------
    def closeEvent(self, olay):
        if self.baglanti is not None:
            self.baglanti.durdur()
            self.baglanti.wait(2000)
        super().closeEvent(olay)
