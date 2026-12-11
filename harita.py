"""
Harita bileşeni: uçağın anlık konumu, yönü, geçtiği iz, ev noktası ve YKİ konumu.

QWebEngineView içinde Leaflet çalışır. Python -> JS: birkaç JS fonksiyonu
çağrılır. JS -> Python: QWebChannel üzerinden (sağ tık menüsünden YKİ seçimi);
sonuç `yki_secildi` / `yki_kaldirildi` sinyalleriyle dışarı verilir.
Arayüz ve MAVLink katmanından bağımsızdır.

Not: Leaflet kütüphanesi ve harita karoları internetten yüklenir.
"""

import json

from PySide6.QtCore import QFile, QIODevice, QObject, QUrl, Signal, Slot
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineWidgets import QWebEngineView

_HTML = r"""
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>/*QWEBCHANNEL_JS*/</script>
<style>
  html, body, #harita { margin: 0; height: 100%; background: #0b0f14; }
  body { font-family: sans-serif; color: #e6edf3; }
  #hata { display: none; position: absolute; inset: 0; align-items: center;
          justify-content: center; color: #8592a3; font-size: 14px; text-align: center; }
  .leaflet-container { background: #0b0f14; }
  .ucak { transition: transform 0.2s linear; transform-origin: 50% 50%; }
  .ucak.pasif svg path { fill: #6b7685; }
  .kutu { background: rgba(14,19,26,0.88); border: 1px solid #252f3d; border-radius: 8px;
          padding: 6px 10px; font-size: 12px; color: #e6edf3; }
  .kutu b { color: #8592a3; font-weight: 600; margin-right: 4px; }
  .butonlar { display: flex; gap: 6px; }
  .butonlar button { background: rgba(14,19,26,0.88); color: #e6edf3; border: 1px solid #252f3d;
          border-radius: 8px; padding: 6px 10px; font-size: 12px; font-weight: 600; cursor: pointer; }
  .butonlar button:hover { background: #222b38; }
  .butonlar button.acik { border-color: #3b82f6; background: #16325c; }
  .leaflet-control-layers { background: rgba(14,19,26,0.9) !important; color: #e6edf3;
          border: 1px solid #252f3d !important; border-radius: 8px !important; }
  .leaflet-control-attribution { background: rgba(14,19,26,0.7) !important; color: #8592a3 !important; }
  .leaflet-control-attribution a { color: #8592a3 !important; }
  .yki-ikon { background: #0e131a; border: 2px solid #22d3ee; border-radius: 50%;
          display: flex; align-items: center; justify-content: center; box-shadow: 0 0 0 3px rgba(34,211,238,0.25); }
  .yki-uyari { display: none; background: #7f1d1d; color: #fecaca; border: 1px solid #ef4444;
          border-radius: 8px; padding: 7px 14px; font: 700 13px sans-serif; letter-spacing: 0.5px;
          box-shadow: 0 4px 14px rgba(0,0,0,0.4); text-align: center; }
  .yki-uyari small { display: block; font-weight: 500; font-size: 11px; color: #fca5a5; letter-spacing: 0; }
  .menu .leaflet-popup-content-wrapper { background: #161c25; color: #e6edf3; border: 1px solid #252f3d;
          border-radius: 8px; padding: 0; }
  .menu .leaflet-popup-content { margin: 6px; font-size: 12px; }
  .menu .leaflet-popup-tip { background: #161c25; }
  .menu button { display: block; width: 100%; text-align: left; background: none; border: none;
          color: #e6edf3; padding: 7px 10px; border-radius: 6px; font-size: 13px; cursor: pointer; }
  .menu button:hover { background: #222b38; }
  .menu .koord { color: #8592a3; font: 11px monospace; padding: 2px 10px 4px; }
  .hedef-ikon { display: flex; align-items: center; justify-content: center; }
  .ev-ikon { background: #22c55e; color: #052e16; border: 2px solid #0e131a; border-radius: 50%;
          font: 700 11px sans-serif; display: flex; align-items: center; justify-content: center; }
</style>
</head>
<body>
<div id="harita"></div>
<div id="hata">Harita yüklenemedi.<br>İnternet bağlantısı gerekiyor.</div>
<script>
if (typeof L === "undefined") {
  document.getElementById("hata").style.display = "flex";
} else {
  const harita = L.map("harita", { zoomControl: true, attributionControl: true })
                  .setView([39.92, 32.85], 5);   // bağlanana kadar Türkiye
  const uydu = L.tileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    { maxZoom: 19, attribution: "Tiles &copy; Esri" });
  const koyu = L.tileLayer(
    "https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png",
    { maxZoom: 19, subdomains: "abcd",
      attribution: "&copy; OpenStreetMap &copy; CARTO" });
  uydu.addTo(harita);
  L.control.layers({ "Uydu": uydu, "Harita": koyu }, null, { position: "topright" }).addTo(harita);
  L.control.scale({ imperial: false, position: "bottomright" }).addTo(harita);

  // Uçak simgesi (burnu yukarı bakan SVG; yaw kadar döndürülür)
  const ucakSvg = `<div class="ucak" id="ucak"><svg width="40" height="40" viewBox="0 0 40 40">
    <path d="M20 2 L23 15 L37 22 L37 25 L23 21 L22 32 L27 36 L27 38 L20 36 L13 38 L13 36 L18 32 L17 21 L3 25 L3 22 L17 15 Z"
      fill="#f59e0b" stroke="#0e131a" stroke-width="1.5" stroke-linejoin="round"/></svg></div>`;
  const ucak = L.marker([0, 0], {
    icon: L.divIcon({ html: ucakSvg, className: "", iconSize: [40, 40], iconAnchor: [20, 20] }),
    zIndexOffset: 1000, interactive: false });
  const iz = L.polyline([], { color: "#f59e0b", weight: 3, opacity: 0.85 }).addTo(harita);
  let ev = null, evIsaret = null, ilkKonum = true, takip = true, son = null;
  const MAKS_IZ = 5000;

  // ---- YKİ (yer istasyonu) konumu: sağ tık menüsünden seçilir ----
  let yki = null, ykiIsaret = null, kopru = null;
  if (typeof QWebChannel !== "undefined" && window.qt && qt.webChannelTransport) {
    new QWebChannel(qt.webChannelTransport, ch => { kopru = ch.objects.kopru; });
  }
  const ykiSvg = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#22d3ee" stroke-width="2.2"
      stroke-linecap="round"><path d="M12 13v8M8 21h8"/><circle cx="12" cy="11" r="2" fill="#22d3ee"/>
      <path d="M7.8 6.8a6 6 0 0 0 0 8.4M16.2 6.8a6 6 0 0 1 0 8.4M5 4a10 10 0 0 0 0 14M19 4a10 10 0 0 1 0 14"/></svg>`;
  const menu = L.popup({ className: "menu", closeButton: false, minWidth: 190, offset: [0, -4] });
  harita.on("contextmenu", e => {
    const p = e.latlng;
    let html = `<div class="koord">${p.lat.toFixed(6)}, ${p.lng.toFixed(6)}</div>
      <button id="burayaUc">✈ Buraya uç (GUIDED)</button>
      <button id="ykiBuraya">📡 YKİ konumunu buraya ayarla</button>`;
    if (yki) html += `<button id="ykiKaldir">✕ YKİ konumunu kaldır</button>`;
    menu.setLatLng(p).setContent(html).openOn(harita);
    document.getElementById("burayaUc").onclick = () => {
      harita.closePopup(); if (kopru) kopru.burayaUc(p.lat, p.lng);
    };
    document.getElementById("ykiBuraya").onclick = () => {
      harita.closePopup(); if (kopru) kopru.ykiSecildi(p.lat, p.lng);
    };
    const k = document.getElementById("ykiKaldir");
    if (k) k.onclick = () => { harita.closePopup(); if (kopru) kopru.ykiKaldirildi(); };
  });
  // Üst orta: "YKİ SEÇİLMEDİ" uyarısı
  const YkiUyari = L.Control.extend({ options: { position: "topright" },
    onAdd() { this.div = L.DomUtil.create("div", "yki-uyari");
      this.div.innerHTML = "YKİ SEÇİLMEDİ<small>Haritaya sağ tıklayıp YKİ konumunu seçin</small>";
      return this.div; } });
  const ykiUyari = new YkiUyari().addTo(harita);

  window.ykiAyarla = function (lat, lon) {
    if (lat === null) {
      yki = null;
      if (ykiIsaret) { harita.removeLayer(ykiIsaret); ykiIsaret = null; }
    } else {
      yki = L.latLng(lat, lon);
      if (!ykiIsaret) {
        ykiIsaret = L.marker(yki, { icon: L.divIcon({ html: ykiSvg, className: "yki-ikon", iconSize: [26, 26] }),
                                   zIndexOffset: 500 }).addTo(harita).bindTooltip("YKİ (yer istasyonu)");
      } else ykiIsaret.setLatLng(yki);
    }
    bilgiYaz();
  };
  // ---- GUIDED hedefi ----
  let hedef = null, hedefIsaret = null, hedefCizgi = null;
  const hedefSvg = `<svg width="30" height="30" viewBox="0 0 30 30"><circle cx="15" cy="15" r="11" fill="rgba(217,70,239,0.18)"
      stroke="#e879f9" stroke-width="2.5"/><circle cx="15" cy="15" r="3.5" fill="#e879f9"/>
      <path d="M15 0v6M15 24v6M0 15h6M24 15h6" stroke="#e879f9" stroke-width="2"/></svg>`;
  window.hedefAyarla = function (lat, lon) {
    if (lat === null) {
      hedef = null;
      if (hedefIsaret) { harita.removeLayer(hedefIsaret); harita.removeLayer(hedefCizgi); hedefIsaret = hedefCizgi = null; }
    } else {
      hedef = L.latLng(lat, lon);
      if (!hedefIsaret) {
        hedefIsaret = L.marker(hedef, { icon: L.divIcon({ html: hedefSvg, className: "hedef-ikon", iconSize: [30, 30] }),
                                       zIndexOffset: 600, interactive: true }).addTo(harita).bindTooltip("GUIDED hedef");
        hedefCizgi = L.polyline([son || hedef, hedef], { color: "#e879f9", weight: 2, dashArray: "4 6", opacity: 0.9 }).addTo(harita);
      } else { hedefIsaret.setLatLng(hedef); hedefCizgi.setLatLngs([son || hedef, hedef]); }
    }
    bilgiYaz();
  };

  window.ykiUyariGoster = function (goster) { ykiUyari.div.style.display = goster ? "block" : "none"; };

  // Sol alt: bilgi kutusu
  const Bilgi = L.Control.extend({ options: { position: "bottomleft" },
    onAdd() { this.div = L.DomUtil.create("div", "kutu"); this.div.innerHTML = "<b>Konum</b>bekleniyor…"; return this.div; } });
  const bilgi = new Bilgi().addTo(harita);

  // Sol üst (zoom altında): takip ve iz temizleme butonları
  const Butonlar = L.Control.extend({ options: { position: "topleft" },
    onAdd() {
      const d = L.DomUtil.create("div", "butonlar");
      d.innerHTML = '<button id="takipBtn" class="acik">◎ Takip</button><button id="temizleBtn">İzi temizle</button>';
      L.DomEvent.disableClickPropagation(d);
      return d;
    } });
  new Butonlar().addTo(harita);
  const takipBtn = document.getElementById("takipBtn");
  function takipAyarla(acik) {
    takip = acik; takipBtn.classList.toggle("acik", acik);
    if (acik && son) harita.panTo(son);
  }
  takipBtn.onclick = () => takipAyarla(!takip);
  document.getElementById("temizleBtn").onclick = () => izTemizle();
  harita.on("dragstart", () => takipAyarla(false));   // elle kaydırınca takibi bırak

  const mesafe = m => m < 1000 ? m.toFixed(0) + " m" : (m / 1000).toFixed(2) + " km";
  function bilgiYaz() {
    if (!son) {
      if (yki) bilgi.div.innerHTML = `<b>Konum</b>bekleniyor…&nbsp;&nbsp;<b>YKİ</b>seçildi`;
      return;
    }
    let html = `<b>Konum</b>${son.lat.toFixed(6)}, ${son.lng.toFixed(6)}`;
    if (ev) html += `&nbsp;&nbsp;<b>Eve</b>${mesafe(harita.distance(son, ev))}`;
    if (yki) html += `&nbsp;&nbsp;<b>YKİ</b>${mesafe(harita.distance(son, yki))}`;
    if (hedef) html += `&nbsp;&nbsp;<b style="color:#e879f9">Hedef</b>${mesafe(harita.distance(son, hedef))}`;
    bilgi.div.innerHTML = html;
  }

  // Simge açısı 0-360'a sarılmaz: 359° → 1° geçişinde CSS geçişi 358° geri
  // dönüp simgeyi tam tur çevirmesin diye en kısa farkı birikimli açıya ekleriz.
  let simgeAci = null;
  window.konumGuncelle = function (lat, lon, yaw) {
    const p = L.latLng(lat, lon);
    if (ilkKonum) { harita.setView(p, 16); ucak.addTo(harita); ilkKonum = false; }
    ucak.setLatLng(p);
    const el = document.getElementById("ucak");
    if (el) {
      if (simgeAci === null) simgeAci = yaw;
      else simgeAci += ((yaw - simgeAci) % 360 + 540) % 360 - 180;
      el.style.transform = `rotate(${simgeAci}deg)`;
      el.classList.remove("pasif");
    }
    // İz: 2 m'den fazla hareket ettiyse nokta ekle
    const noktalar = iz.getLatLngs();
    if (noktalar.length === 0 || harita.distance(noktalar[noktalar.length - 1], p) > 2) {
      iz.addLatLng(p);
      if (noktalar.length > MAKS_IZ) { noktalar.shift(); iz.setLatLngs(noktalar); }
    }
    son = p;
    if (hedefCizgi) hedefCizgi.setLatLngs([p, hedef]);
    if (takip && !harita.getBounds().pad(-0.25).contains(p)) harita.panTo(p);
    bilgiYaz();
  };

  window.evAyarla = function (lat, lon) {
    ev = L.latLng(lat, lon);
    if (!evIsaret) {
      evIsaret = L.marker(ev, { icon: L.divIcon({ html: "H", className: "ev-ikon", iconSize: [20, 20] }) })
                  .addTo(harita).bindTooltip("Ev (kalkış noktası)");
    } else {
      evIsaret.setLatLng(ev);   // ArduPilot her ARM'da evi yeniden ayarlar
    }
    bilgiYaz();
  };

  window.izTemizle = function () { iz.setLatLngs(son ? [son] : []); };

  // Hata ayıklama / test için haritanın durumunu döndürür
  window.haritaDurum = () => JSON.stringify({ izNokta: iz.getLatLngs().length, ev, son, takip, yki,
      ykiUyari: ykiUyari.div.style.display === "block", hedef, kopru: !!kopru, bilgi: bilgi.div.innerText });

  window.baglantiYok = function () {
    const el = document.getElementById("ucak");
    if (el) el.classList.add("pasif");
  };
}
</script>
</body>
</html>
"""


def _qwebchannel_js() -> str:
    """Qt'nin gömülü qwebchannel.js dosyası. Sayfa http kökenli olduğundan
    qrc:// adresinden <script src> ile yüklenemez; metni sayfaya gömeriz."""
    f = QFile(":/qtwebchannel/qwebchannel.js")
    if not f.open(QIODevice.ReadOnly):
        return ""
    try:
        return bytes(f.readAll()).decode("utf-8")
    finally:
        f.close()


class _Kopru(QObject):
    """JS tarafının çağırdığı nesne (QWebChannel)."""
    secildi = Signal(float, float)
    kaldirildi = Signal()
    hedef = Signal(float, float)

    @Slot(float, float)
    def ykiSecildi(self, enlem, boylam):
        self.secildi.emit(enlem, boylam)

    @Slot()
    def ykiKaldirildi(self):
        self.kaldirildi.emit()

    @Slot(float, float)
    def burayaUc(self, enlem, boylam):
        self.hedef.emit(enlem, boylam)


class Harita(QWebEngineView):
    """Uçak konumunu, izini, ev noktasını ve YKİ konumunu gösteren harita."""

    yki_secildi = Signal(float, float)    # sağ tık -> "YKİ konumunu buraya ayarla"
    yki_kaldirildi = Signal()
    buraya_uc = Signal(float, float)      # sağ tık -> "Buraya uç (GUIDED)"

    def __init__(self, parent=None):
        super().__init__(parent)
        self._hazir = False
        self._bekleyen: list[str] = []
        self._ev = None
        self._kopru = _Kopru(self)
        self._kopru.secildi.connect(self.yki_secildi)
        self._kopru.kaldirildi.connect(self.yki_kaldirildi)
        self._kopru.hedef.connect(self.buraya_uc)
        self._kanal = QWebChannel(self)
        self._kanal.registerObject("kopru", self._kopru)
        self.page().setWebChannel(self._kanal)
        self.loadFinished.connect(self._yuklendi)
        # baseUrl verilir ki karo sunucuları istekleri normal bir sayfadan gelmiş gibi görsün
        html = _HTML.replace("/*QWEBCHANNEL_JS*/", _qwebchannel_js())
        self.setHtml(html, QUrl("http://yki.localhost/"))

    def _yuklendi(self, basarili: bool):
        self._hazir = basarili
        for kod in self._bekleyen:
            self.page().runJavaScript(kod)
        self._bekleyen.clear()

    def _js(self, fonksiyon: str, *argumanlar):
        kod = (f"window.{fonksiyon} && window.{fonksiyon}("
               f"{', '.join(json.dumps(a) for a in argumanlar)});")
        if self._hazir:
            self.page().runJavaScript(kod)
        else:
            self._bekleyen.append(kod)

    # --- Dışarıya açık metotlar ---
    def konum_guncelle(self, enlem: float, boylam: float, yaw: float):
        if enlem == 0 and boylam == 0:   # GPS fix yokken gelen boş konum
            return
        self._js("konumGuncelle", enlem, boylam, yaw)

    def ev_ayarla(self, enlem: float, boylam: float):
        if (enlem, boylam) != self._ev:
            self._ev = (enlem, boylam)
            self._js("evAyarla", enlem, boylam)

    def iz_temizle(self):
        self._js("izTemizle")

    def baglanti_yok(self):
        self._js("baglantiYok")

    def yki_ayarla(self, enlem: float | None, boylam: float | None = None):
        """YKİ işaretini koyar; None ile kaldırır."""
        self._js("ykiAyarla", enlem, boylam)

    def hedef_ayarla(self, enlem: float | None, boylam: float | None = None):
        """GUIDED hedef işaretini koyar; None ile kaldırır."""
        self._js("hedefAyarla", enlem, boylam)

    def yki_uyari(self, goster: bool):
        """Harita üstünde 'YKİ SEÇİLMEDİ' uyarısı."""
        self._js("ykiUyariGoster", goster)
