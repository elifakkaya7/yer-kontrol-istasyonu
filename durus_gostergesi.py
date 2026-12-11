"""
Uçuş göstergesi: standart "hareketli ufuk" (inside-out) yapay ufku, uçak
sembolü olarak arkadan görülen 3B İHA modeli.

- Uçak sembolü ekranda sabittir; düz uçuşta kanatları tam ufuk çizgisi
  üzerindedir. Roll/pitch değiştikçe ufuk (gök/yer, zemin ızgarası ve
  pitch merdiveni) döner ve kayar — FAA / Mission Planner / QGC standardı.
- Zemin ızgarası uçağın yer hızıyla kayar.
- Solda hava hızı, sağda irtifa şeridi, altta yön (pusula) şeridi.
- Üstte ufukla dönen roll ölçeği ve sabit roll işaretçisi.

Tamamen QPainter ile çizilir; dış bağımlılığı yoktur. Değerler yumuşak
geçişle hedefe kayar (≈60 fps), telemetri seyrek gelse de akıcı görünür.

Kullanım:
    g = DurusGostergesi()
    g.guncelle(roll=12.5, pitch=-3.0, yaw=271.0)     # derece
    g.hiz_irtifa(hava_hizi=22.0, irtifa=85.0, yer_hizi=23.1)
    g.sifirla()                                      # bağlantı yok görünümü
"""

import math

from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF,
    QRadialGradient,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

# ---------------------------------------------------------------- renkler
VURGU = QColor("#f59e0b")
YAZI = QColor("#e6edf3")
SOLUK = QColor("#8592a3")
KENAR = QColor("#252f3d")
SERIT_ARKA = QColor(11, 15, 20, 215)
GOVDE_RENK = (0.83, 0.86, 0.90)      # açık gri gövde
VURGU_RENK = (0.96, 0.62, 0.04)      # turuncu (V-kuyruk, winglet)
PASIF_RENK = (0.42, 0.46, 0.52)

YON_SERIT_H = 24                     # alt pusula şeridi yüksekliği (px)
DIKEY_SERIT_W = 50                   # hız / irtifa şerit genişliği (px)
KAMERA_UZAKLIK = 6.4                 # modelin kameraya uzaklığı (model birimi)
KAMERA_YUKSEKLIK = 1.6               # kamera modelin ne kadar üstünde
KAMERA_EGIM = math.atan2(KAMERA_YUKSEKLIK, KAMERA_UZAKLIK)   # modele doğru aşağı bakış
ZEMIN_DERINLIK = 3.4                 # zemin ızgarası, ufuk düzleminin ne kadar altında
ISIK = (0.35, 0.80, -0.48)           # ışık yönü (kamera uzayında)


def _normalize(v):
    n = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / n for c in v)


ISIK = _normalize(ISIK)


def _yon_farki(hedef: float, simdiki: float) -> float:
    """İki yön arasındaki en kısa fark (-180..180)."""
    return (hedef - simdiki + 180.0) % 360.0 - 180.0


# ---------------------------------------------------------------- 3B model
def _model_olustur():
    """V-kuyruklu, itici pervaneli sabit kanat İHA. x sağ, y yukarı, z ileri.
    Dönen liste: [(köşe noktaları, renk, çift_yüzlü_mü), ...]"""
    yuzler = []

    # Gövde: sekizgen kesitli, burundan kuyruğa incelen tüp
    halkalar = [  # (z, yarıçap, merkez_y)
        (1.20, 0.04, 0.00), (1.00, 0.18, 0.00), (0.60, 0.26, 0.03),
        (-0.30, 0.23, 0.04), (-0.92, 0.12, 0.06), (-1.08, 0.08, 0.06),
    ]
    kenar_sayisi = 8
    def halka(z, r, yc):
        return [(r * math.cos(math.radians(k * 45 + 22.5)),
                 yc + 0.92 * r * math.sin(math.radians(k * 45 + 22.5)), z)
                for k in range(kenar_sayisi)]
    noktalar = [halka(*h) for h in halkalar]
    for a, b in zip(noktalar, noktalar[1:]):
        for k in range(kenar_sayisi):
            k2 = (k + 1) % kenar_sayisi
            yuzler.append(([a[k], a[k2], b[k2], b[k]], GOVDE_RENK, False))
    yuzler.append((list(reversed(noktalar[-1])), GOVDE_RENK, False))   # arka kapak

    # Kanatlar (dihedral, uca doğru daralan), kalınlıklı
    for s in (-1, 1):
        kok_x, uc_x = s * 0.20, s * 1.95
        kok_y, uc_y = 0.08, 0.24
        kok_on, kok_arka = 0.48, -0.18
        uc_on, uc_arka = 0.30, 0.00
        t = 0.03
        ku_on_t, ku_ar_t = (kok_x, kok_y + t, kok_on), (kok_x, kok_y + t, kok_arka)
        uc_on_t, uc_ar_t = (uc_x, uc_y + t, uc_on), (uc_x, uc_y + t, uc_arka)
        ku_on_b, ku_ar_b = (kok_x, kok_y - t, kok_on), (kok_x, kok_y - t, kok_arka)
        uc_on_b, uc_ar_b = (uc_x, uc_y - t, uc_on), (uc_x, uc_y - t, uc_arka)
        yuzler += [
            ([ku_on_t, uc_on_t, uc_ar_t, ku_ar_t], GOVDE_RENK, True),   # üst
            ([ku_on_b, ku_ar_b, uc_ar_b, uc_on_b], GOVDE_RENK, True),   # alt
            ([ku_ar_t, uc_ar_t, uc_ar_b, ku_ar_b], GOVDE_RENK, True),   # firar kenarı
            ([uc_on_t, uc_on_b, uc_ar_b, uc_ar_t], GOVDE_RENK, True),   # uç
        ]
        # Winglet (turuncu)
        yuzler.append(([uc_on_t, uc_ar_t, (uc_x + s * 0.05, uc_y + 0.24, uc_arka - 0.06),
                        (uc_x + s * 0.05, uc_y + 0.22, uc_on - 0.12)], VURGU_RENK, True))
        # V-kuyruk (turuncu)
        yuzler.append(([(s * 0.06, 0.12, -0.62), (s * 0.06, 0.12, -1.04),
                        (s * 0.58, 0.50, -1.14), (s * 0.60, 0.52, -0.90)], VURGU_RENK, True))
    return yuzler


MODEL = _model_olustur()
# Ufkun hizalandığı nokta: yarı açıklıkta kanat üst yüzeyi (y=0.19), ekranda
# görünen aydınlık kanat bandının ortasına düşen veter konumu (z=0.40).
# Kanat kökü kullanılınca dihedral ve yukarıdan bakış yüzünden kanatlar ufkun
# üstünde kalıyordu.
KANAT_REF = (0.0, 0.19, 0.40)
# İtici pervane diski (kuyruk ucunda)
PERVANE = [(0.21 * math.cos(math.radians(a)), 0.06 + 0.21 * math.sin(math.radians(a)), -1.12)
           for a in range(0, 360, 20)]


def _egim(x, y, z):
    """Kamera uzayı (kamera düz ileri bakıyor) -> aşağı eğik kamera uzayı."""
    c, s = math.cos(KAMERA_EGIM), math.sin(KAMERA_EGIM)
    return x, y * c + z * s, -y * s + z * c


def _dondur(p, roll, pitch):
    """Önce roll (gövde ileri ekseni), sonra pitch (kanat ekseni)."""
    x, y, z = p
    cr, sr = math.cos(roll), math.sin(roll)
    x, y = x * cr + y * sr, -x * sr + y * cr          # roll: sağ kanat aşağı (+)
    cp, sp = math.cos(pitch), math.sin(pitch)
    y, z = y * cp + z * sp, -y * sp + z * cp          # pitch: burun yukarı (+)
    return _egim(x, y - KAMERA_YUKSEKLIK, z + KAMERA_UZAKLIK)


# ---------------------------------------------------------------- widget
class DurusGostergesi(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(320, 220)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.aktif = False
        # ekranda çizilen değerler / hedef değerler
        self.roll = self.pitch = self.yaw = 0.0
        self.hiz = self.irtifa = self.yer_hizi = 0.0
        self._hedef = {"roll": 0.0, "pitch": 0.0, "yaw": 0.0, "hiz": 0.0, "irtifa": 0.0}
        self._zemin_kayma = 0.0            # ızgaranın ileri kayma miktarı
        self._saat = QElapsedTimer()
        self._animasyon = QTimer(self)
        self._animasyon.setInterval(16)
        self._animasyon.timeout.connect(self._adim)

    # ---------------- dış API ----------------
    def guncelle(self, roll: float, pitch: float, yaw: float):
        self._hedef.update(roll=roll, pitch=pitch, yaw=yaw % 360.0)
        self._baslat()

    def hiz_irtifa(self, hava_hizi: float | None = None, irtifa: float | None = None,
                   yer_hizi: float | None = None):
        if hava_hizi is not None:
            self._hedef["hiz"] = hava_hizi
        if irtifa is not None:
            self._hedef["irtifa"] = irtifa
        if yer_hizi is not None:
            self.yer_hizi = yer_hizi
        self._baslat()

    def sifirla(self):
        self.aktif = False
        self._animasyon.stop()
        self.roll = self.pitch = self.yaw = self.hiz = self.irtifa = self.yer_hizi = 0.0
        self._hedef = dict.fromkeys(self._hedef, 0.0)
        self.update()

    # ---------------- animasyon ----------------
    def _baslat(self):
        if not self.aktif:                  # ilk veri: atlamadan başla
            self.aktif = True
            for ad, deger in self._hedef.items():
                setattr(self, ad, deger)
        if not self._animasyon.isActive():
            self._saat.start()
            self._animasyon.start()

    def _adim(self):
        dt = min(0.1, self._saat.restart() / 1000.0)
        oran = 1.0 - math.pow(0.0005, dt)   # kare hızından bağımsız yumuşatma
        sabit = True
        for ad in ("roll", "pitch", "hiz", "irtifa"):
            fark = self._hedef[ad] - getattr(self, ad)
            if abs(fark) > 0.01:
                sabit = False
            setattr(self, ad, getattr(self, ad) + fark * oran)
        fy = _yon_farki(self._hedef["yaw"], self.yaw)
        if abs(fy) > 0.01:
            sabit = False
        self.yaw = (self.yaw + fy * oran) % 360.0
        # Zemin ızgarası yer hızıyla kayar (görsel ölçek: 1 m/s ≈ 0.12 birim/sn)
        if self.yer_hizi > 0.5:
            self._zemin_kayma = (self._zemin_kayma + self.yer_hizi * 0.12 * dt) % 2.0
            sabit = False
        self.update()
        if sabit:
            self._animasyon.stop()

    # ---------------- çizim ----------------
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)

        W, H = self.width(), self.height()
        gorus = QRectF(0, 0, W, H - YON_SERIT_H - 6)      # 3B görüş alanı
        yol = QPainterPath(); yol.addRoundedRect(gorus, 8, 8)

        p.save()
        p.setClipPath(yol)
        cx = gorus.center().x()
        cy = gorus.top() + gorus.height() * 0.60          # model projeksiyon merkezi
        f = gorus.height() * 1.40                         # odak uzaklığı (px)
        self._proj = lambda q: QPointF(cx + f * q[0] / q[2], cy - f * q[1] / q[2])
        # Referans noktası: düz uçuşta kanatların ekrandaki ortalama yüksekliği.
        # Ufuk çizgisi pitch=0 iken tam buradan geçer (kanatlar ufukta).
        ref = QPointF(cx, self._proj(_dondur(KANAT_REF, 0.0, 0.0)).y())
        ppd = gorus.height() / 46.0                        # pitch: derece başına piksel
        self._arka_plan_ciz(p, gorus, ref, f, ppd)
        self._model_ciz(p)
        self._roll_olcegi_ciz(p, ref, gorus.top() + 10)
        self._merkez_isareti_ciz(p, ref)
        self._dikey_serit_ciz(p, QRectF(gorus.left() + 6, gorus.top() + 30,
                                        DIKEY_SERIT_W, gorus.height() - 44),
                              self.hiz, "HIZ", "m/s", 1, 5, 7.0, sol=True)
        self._dikey_serit_ciz(p, QRectF(gorus.right() - DIKEY_SERIT_W - 6, gorus.top() + 30,
                                        DIKEY_SERIT_W, gorus.height() - 44),
                              self.irtifa, "İRT", "m", 5, 10, 2.4, sol=False)
        self._aci_degerleri_ciz(p, gorus)
        if not self.aktif:
            yazi = QFont(); yazi.setPixelSize(12); yazi.setBold(True)
            yazi.setLetterSpacing(QFont.AbsoluteSpacing, 2)
            p.setFont(yazi); p.setPen(SOLUK)
            p.drawText(QRectF(0, gorus.bottom() - 34, W, 20), Qt.AlignCenter, "VERİ YOK")
        p.restore()

        p.setPen(QPen(KENAR, 1)); p.setBrush(Qt.NoBrush)
        p.drawPath(yol)
        self._pusula_ciz(p, QRectF(0, H - YON_SERIT_H, W, YON_SERIT_H))

    def _arka_plan_ciz(self, p, r, ref, f, ppd):
        """Hareketli ufuk: gök/yer, zemin ızgarası ve pitch merdiveni ref noktası
        etrafında -roll döner, pitch kadar kayar."""
        if self.aktif:
            gok_ust, gok_alt = QColor("#0b2346"), QColor("#3d78bd")
            yer_ust, yer_alt = QColor("#5b4127"), QColor("#1f160d")
        else:
            gok_ust, gok_alt = QColor("#1a2029"), QColor("#2b333f")
            yer_ust, yer_alt = QColor("#22272f"), QColor("#14181e")
        R = math.hypot(r.width(), r.height()) + abs(self.pitch) * ppd   # dönünce boşluk kalmasın
        p.save()
        p.translate(ref)
        p.rotate(-self.roll)                   # sağa yatış (+) -> ufuk saat yönü tersine
        p.translate(0, self.pitch * ppd)        # burun yukarı (+) -> ufuk aşağı
        # y=0 ufuk çizgisi (bu çerçevede)
        g = QLinearGradient(0, -r.height(), 0, 0)
        g.setColorAt(0, gok_ust); g.setColorAt(1, gok_alt)
        p.fillRect(QRectF(-R, -R, 2 * R, R), g)
        g = QLinearGradient(0, 0, 0, r.height())
        g.setColorAt(0, yer_ust); g.setColorAt(1, yer_alt)
        p.fillRect(QRectF(-R, 0, 2 * R, R), g)

        parilti = QLinearGradient(0, -18, 0, 6)
        parilti.setColorAt(0, QColor(255, 255, 255, 0))
        parilti.setColorAt(0.75, QColor(190, 220, 255, 55 if self.aktif else 15))
        parilti.setColorAt(1, QColor(255, 255, 255, 0))
        p.fillRect(QRectF(-R, -18, 2 * R, 24), parilti)

        # Perspektif zemin ızgarası (ufuk düzleminin ZEMIN_DERINLIK altında)
        h = ZEMIN_DERINLIK
        def yer(x, z):
            return QPointF(f * x / z, f * h / z)
        z_yakin, z_uzak = 0.6, 80.0
        p.setPen(QPen(QColor(255, 255, 255, 34 if self.aktif else 14), 1))
        for k in range(-20, 21):                       # ileri uzanan çizgiler
            p.drawLine(yer(k * 1.6, z_yakin), yer(k * 1.6, z_uzak))
        for j in range(0, 40):                         # yanal çizgiler (kayan)
            z = 0.6 + j * 2.0 - self._zemin_kayma
            if z <= 0.5:
                continue
            y = f * h / z
            alfa = max(0, min(34, int(34 * (1 - z / 60)))) if self.aktif else 10
            p.setPen(QPen(QColor(255, 255, 255, alfa), 1))
            p.drawLine(QPointF(-R, y), QPointF(R, y))

        # Ufuk çizgisi
        p.setPen(QPen(QColor(255, 255, 255, 190 if self.aktif else 50), 1.4))
        p.drawLine(QPointF(-R, 0), QPointF(R, 0))

        # Pitch merdiveni (her 5°, 10°'lerde etiketli), merkez çevresinde
        if self.aktif:
            yazi = QFont("monospace"); yazi.setPixelSize(10); yazi.setBold(True)
            p.setFont(yazi)
            gorunur = (r.height() * 0.42) / ppd
            for derece in range(-30, 31, 5):
                if derece == 0 or abs(derece - self.pitch) > gorunur:
                    continue
                y = -derece * ppd
                buyuk = derece % 10 == 0
                w = 38 if buyuk else 18
                p.setPen(QPen(QColor(255, 255, 255, 200 if buyuk else 130), 1.3,
                              Qt.SolidLine if derece > 0 else Qt.DashLine))
                p.drawLine(QPointF(-w, y), QPointF(w, y))
                if buyuk:
                    p.setPen(QColor(255, 255, 255, 200))
                    for x, hiza in ((-w - 28, Qt.AlignRight), (w + 4, Qt.AlignLeft)):
                        p.drawText(QRectF(x, y - 7, 24, 14), hiza | Qt.AlignVCenter, f"{abs(derece)}")
        p.restore()

        vin = QRadialGradient(ref, max(r.width(), r.height()) * 0.75)
        vin.setColorAt(0.55, QColor(0, 0, 0, 0)); vin.setColorAt(1, QColor(0, 0, 0, 120))
        p.fillRect(r, vin)

    def _model_ciz(self, p):
        """Uçak sembolü: her zaman düz duruşta (ekrana sabit)."""
        roll = pitch = 0.0
        yansit = self._proj

        cizilecek = []
        for kose, renk, cift in MODEL:
            q = [_dondur(k, roll, pitch) for k in kose]
            # yüzey normali
            ax, ay, az = (q[1][i] - q[0][i] for i in range(3))
            bx, by, bz = (q[2][i] - q[0][i] for i in range(3))
            n = _normalize((ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx))
            mx = sum(c[0] for c in q) / len(q)
            my = sum(c[1] for c in q) / len(q)
            mz = sum(c[2] for c in q) / len(q)
            bakis = n[0] * mx + n[1] * my + n[2] * mz   # >0: kameradan uzağa bakıyor
            if not cift and bakis > 0:
                continue
            isik = abs(sum(n[i] * ISIK[i] for i in range(3))) if cift else \
                max(0.0, -sum(n[i] * ISIK[i] for i in range(3)))
            cizilecek.append((mz, q, renk, 0.32 + 0.68 * isik))

        cizilecek.sort(key=lambda t: -t[0])             # uzaktan yakına (ressam algoritması)
        for _, q, renk, parlaklik in cizilecek:
            temel = renk if self.aktif else PASIF_RENK
            c = QColor.fromRgbF(*(min(1.0, k * parlaklik) for k in temel))
            p.setBrush(c)
            p.setPen(QPen(c.darker(135), 0.7))
            p.drawPolygon(QPolygonF([yansit(k) for k in q]))

        # İtici pervane diski (yarı saydam) — modelin arkasında, kameraya en yakın
        disk = QPolygonF([yansit(_dondur(k, roll, pitch)) for k in PERVANE])
        p.setBrush(QColor(220, 230, 240, 28 if self.aktif else 14))
        p.setPen(QPen(QColor(220, 230, 240, 70 if self.aktif else 30), 1))
        p.drawPolygon(disk)
        gobek = yansit(_dondur((0, 0.06, -1.12), roll, pitch))
        p.setPen(Qt.NoPen); p.setBrush(QColor("#0b0f14"))
        p.drawEllipse(gobek, 2.5, 2.5)

    def _roll_olcegi_ciz(self, p, ref, ust):
        """Ufukla birlikte dönen roll ölçeği (yay) ve üstte sabit işaretçi."""
        r = max(40.0, ref.y() - ust)
        p.save()
        p.translate(ref)
        p.save()
        p.rotate(-self.roll)
        for aci in (-60, -45, -30, -20, -10, 0, 10, 20, 30, 45, 60):
            p.save(); p.rotate(aci)
            uzun = aci % 30 == 0
            p.setPen(QPen(YAZI if uzun else QColor(255, 255, 255, 140),
                          1.8 if uzun else 1.1, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(0, -r), QPointF(0, -r + (9 if uzun else 5)))
            p.restore()
        p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 200))   # 0° üçgeni (göğe bakar)
        p.drawPolygon(QPolygonF([QPointF(0, -r), QPointF(-5, -r - 8), QPointF(5, -r - 8)]))
        yay = QRectF(-r, -r, 2 * r, 2 * r)
        p.setPen(QPen(QColor(255, 255, 255, 70), 1)); p.setBrush(Qt.NoBrush)
        p.drawArc(yay, (90 - 60) * 16, 120 * 16)
        p.restore()
        # sabit işaretçi (uçağa bağlı)
        p.setPen(Qt.NoPen); p.setBrush(VURGU if self.aktif else SOLUK)
        p.drawPolygon(QPolygonF([QPointF(0, -r + 11), QPointF(-6, -r + 22), QPointF(6, -r + 22)]))
        p.restore()

    def _merkez_isareti_ciz(self, p, ref):
        """Kanat hizasında sabit referans çizgileri (uçak sembolünün kanat seviyesi)."""
        w = self.width()
        renk = VURGU if self.aktif else SOLUK
        p.setPen(QPen(QColor(0, 0, 0, 140), 5, Qt.SolidLine, Qt.RoundCap))
        for x0, x1 in ((-w * 0.30, -w * 0.22), (w * 0.22, w * 0.30)):
            p.drawLine(QPointF(ref.x() + x0, ref.y()), QPointF(ref.x() + x1, ref.y()))
        p.setPen(QPen(renk, 3, Qt.SolidLine, Qt.RoundCap))
        for x0, x1 in ((-w * 0.30, -w * 0.22), (w * 0.22, w * 0.30)):
            p.drawLine(QPointF(ref.x() + x0, ref.y()), QPointF(ref.x() + x1, ref.y()))

    def _aci_degerleri_ciz(self, p, r):
        etiket = QFont(); etiket.setPixelSize(9); etiket.setBold(True)
        etiket.setLetterSpacing(QFont.AbsoluteSpacing, 1)
        deger = QFont("monospace"); deger.setPixelSize(13); deger.setBold(True)
        for x, hiza, ad, v in ((r.left() + 10, Qt.AlignLeft, "ROLL", self.roll),
                               (r.right() - 90, Qt.AlignRight, "PITCH", self.pitch)):
            p.setFont(etiket); p.setPen(QColor(230, 237, 243, 170))
            p.drawText(QRectF(x, r.top() + 6, 80, 11), hiza, ad)
            p.setFont(deger); p.setPen(YAZI if self.aktif else SOLUK)
            p.drawText(QRectF(x, r.top() + 16, 80, 15), hiza,
                       f"{v:+.1f}°" if self.aktif else "—")

    def _dikey_serit_ciz(self, p, r, deger, baslik, birim, kucuk, buyuk, ppu, sol):
        """Kayan dikey şerit. kucuk/buyuk: çizgi aralıkları, ppu: birim başına piksel."""
        p.save()
        yol = QPainterPath(); yol.addRoundedRect(r, 6, 6)
        p.setPen(QPen(QColor(255, 255, 255, 30), 1)); p.setBrush(SERIT_ARKA)
        p.drawPath(yol)
        p.setClipPath(yol)

        orta_y = r.center().y()
        yazi = QFont("monospace"); yazi.setPixelSize(10)
        p.setFont(yazi)
        alt_sinir = deger - (r.height() / 2) / ppu
        ust_sinir = deger + (r.height() / 2) / ppu
        v = math.floor(alt_sinir / kucuk) * kucuk
        while v <= ust_sinir:
            y = orta_y - (v - deger) * ppu
            buyuk_mu = abs(v / buyuk - round(v / buyuk)) < 1e-6
            uzunluk = 9 if buyuk_mu else 5
            x0 = r.right() - uzunluk if sol else r.left()
            p.setPen(QPen(SOLUK if buyuk_mu else QColor("#4d5867"), 1))
            p.drawLine(QPointF(x0, y), QPointF(x0 + uzunluk, y))
            if buyuk_mu:
                p.setPen(SOLUK)
                metin_r = QRectF(r.left() + 3, y - 7, r.width() - 14, 14) if sol else \
                    QRectF(r.left() + 11, y - 7, r.width() - 14, 14)
                p.drawText(metin_r, (Qt.AlignRight if sol else Qt.AlignLeft) | Qt.AlignVCenter,
                           f"{v:.0f}")
            v += kucuk

        # başlık
        bas = QFont(); bas.setPixelSize(9); bas.setBold(True)
        bas.setLetterSpacing(QFont.AbsoluteSpacing, 1)
        p.setFont(bas); p.setPen(QColor(230, 237, 243, 160))
        p.fillRect(QRectF(r.left(), r.top(), r.width(), 15), QColor(11, 15, 20, 230))
        p.drawText(QRectF(r.left(), r.top() + 2, r.width(), 12), Qt.AlignCenter, baslik)
        p.fillRect(QRectF(r.left(), r.bottom() - 14, r.width(), 14), QColor(11, 15, 20, 230))
        p.setPen(SOLUK)
        p.drawText(QRectF(r.left(), r.bottom() - 13, r.width(), 12), Qt.AlignCenter, birim)
        p.restore()

        # ortadaki değer kutusu (şeridin dışına doğru sivri uçlu)
        kh, kw = 20, r.width() + 4
        kx = r.left() - 2
        kutu = QPainterPath()
        kutu.addRoundedRect(QRectF(kx, orta_y - kh / 2, kw, kh), 4, 4)
        uc = QPainterPath()
        if sol:
            uc.addPolygon(QPolygonF([QPointF(kx + kw, orta_y - 5), QPointF(kx + kw + 6, orta_y),
                                     QPointF(kx + kw, orta_y + 5)]))
        else:
            uc.addPolygon(QPolygonF([QPointF(kx, orta_y - 5), QPointF(kx - 6, orta_y),
                                     QPointF(kx, orta_y + 5)]))
        kutu = kutu.united(uc)
        p.setPen(QPen(VURGU if self.aktif else KENAR, 1.2))
        p.setBrush(QColor("#161c25"))
        p.drawPath(kutu)
        d = QFont("monospace"); d.setPixelSize(13); d.setBold(True)
        p.setFont(d); p.setPen(YAZI if self.aktif else SOLUK)
        p.drawText(QRectF(kx, orta_y - kh / 2, kw, kh), Qt.AlignCenter,
                   f"{deger:.1f}" if self.aktif and abs(deger) < 100 else
                   (f"{deger:.0f}" if self.aktif else "—"))

    def _pusula_ciz(self, p, r: QRectF):
        p.save()
        yol = QPainterPath(); yol.addRoundedRect(r, 6, 6)
        p.setPen(QPen(KENAR, 1)); p.setBrush(QColor("#0b0f14"))
        p.drawPath(yol)
        p.setClipPath(yol)
        orta = r.center().x()
        kapsam = 50.0
        ppd = r.width() / (2 * kapsam)
        yazi = QFont(); yazi.setPixelSize(10); yazi.setBold(True)
        p.setFont(yazi)
        harfler = {0: "K", 90: "D", 180: "G", 270: "B"}
        bas = int(math.floor((self.yaw - kapsam) / 5.0) * 5)
        for d in range(bas, int(self.yaw + kapsam) + 6, 5):
            dd = d % 360
            x = orta + _yon_farki(dd, self.yaw) * ppd
            if dd % 10 == 0:
                p.setPen(QPen(SOLUK, 1.2)); p.drawLine(QPointF(x, r.top() + 1), QPointF(x, r.top() + 7))
            else:
                p.setPen(QPen(QColor("#4d5867"), 1)); p.drawLine(QPointF(x, r.top() + 1), QPointF(x, r.top() + 4))
            if dd % 30 == 0:
                harf = harfler.get(dd)
                p.setPen(VURGU if harf == "K" else (YAZI if harf else SOLUK))
                p.drawText(QRectF(x - 14, r.top() + 7, 28, r.height() - 8), Qt.AlignCenter, harf or str(dd))
        for sol in (True, False):
            g = QLinearGradient(r.left() if sol else r.right(), 0,
                                r.left() + 40 if sol else r.right() - 40, 0)
            g.setColorAt(0, QColor(11, 15, 20, 255)); g.setColorAt(1, QColor(11, 15, 20, 0))
            p.fillRect(QRectF(r.left() if sol else r.right() - 40, r.top(), 40, r.height()), g)
        kutu = QRectF(orta - 26, r.top() + 2, 52, r.height() - 4)
        p.setPen(QPen(VURGU if self.aktif else KENAR, 1.2)); p.setBrush(QColor("#161c25"))
        p.drawRoundedRect(kutu, 4, 4)
        d = QFont("monospace"); d.setPixelSize(13); d.setBold(True)
        p.setFont(d); p.setPen(YAZI if self.aktif else SOLUK)
        p.drawText(kutu, Qt.AlignCenter, f"{round(self.yaw) % 360:03d}°" if self.aktif else "—")
        p.restore()
