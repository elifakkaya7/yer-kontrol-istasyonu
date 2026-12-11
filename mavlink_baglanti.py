"""
MAVLink bağlantı katmanı.

Bu dosya arayüzden tamamen bağımsızdır: hiçbir widget import etmez.
Dışarıya sadece Qt Signal'leri ve birkaç komut metodu açar; böylece
başka bir arayüz (veya arayüzsüz bir script) aynı sınıfı kullanabilir.

Kullanım:
    baglanti = MavlinkBaglanti("udp:127.0.0.1:14550")
    baglanti.telemetri.connect(lambda veri: print(veri))
    baglanti.start()          # QThread başlar, okuma arka planda yapılır
    # Seri port (telemetri modemi) için:  MavlinkBaglanti("/dev/ttyUSB0", baud=57600)
    baglanti.mod_degistir("LOITER")
    baglanti.arm()
    baglanti.durdur()         # thread'e kapanmasını söyler (bloklamaz)
"""

import math
import queue
import time

from PySide6.QtCore import QThread, Signal
from pymavlink import mavutil

# Aracın kalp atışı bu süre gelmezse bağlantı "veri yok" sayılır (saniye)
HEARTBEAT_ZAMAN_ASIMI = 3.0
# İlk bağlantıda araçtan heartbeat beklenecek en uzun süre (saniye)
ILK_BAGLANTI_ZAMAN_ASIMI = 15.0

# ArduPlane modları (arayüzde gösterilecek sırayla).
# İsimler pymavlink'in mode_mapping() sözlüğündeki anahtarlarla aynıdır.
PLANE_MODLARI = ["MANUAL", "FBWA", "TAKEOFF", "LOITER", "RTL", "GUIDED", "AUTOLAND"]

# COMMAND_ACK sonuç kodlarının okunur karşılıkları
_ACK_SONUC = {
    mavutil.mavlink.MAV_RESULT_ACCEPTED: "kabul edildi",
    mavutil.mavlink.MAV_RESULT_TEMPORARILY_REJECTED: "geçici olarak reddedildi",
    mavutil.mavlink.MAV_RESULT_DENIED: "reddedildi",
    mavutil.mavlink.MAV_RESULT_UNSUPPORTED: "desteklenmiyor",
    mavutil.mavlink.MAV_RESULT_FAILED: "başarısız",
    mavutil.mavlink.MAV_RESULT_IN_PROGRESS: "işleniyor",
}


class BaglantiDurumu:
    """Bağlantı durumları (durum_degisti sinyali bu değerleri taşır)."""
    KAPALI = "kapali"          # bağlı değil
    BAGLANIYOR = "baglaniyor"  # port açıldı, heartbeat bekleniyor
    BAGLI = "bagli"            # araçtan düzenli heartbeat geliyor
    VERI_YOK = "veri_yok"      # bağlıydı ama heartbeat kesildi
    HATA = "hata"              # bağlantı kurulamadı


class MavlinkBaglanti(QThread):
    """MAVLink verisini ayrı bir thread'de okuyup Signal ile yayınlar.

    Tüm pymavlink çağrıları (okuma VE yazma) bu thread içinde yapılır.
    Arayüzden gelen komutlar bir kuyruğa atılır ve döngüde gönderilir;
    böylece arayüz thread'i hiçbir zaman ağ işlemi beklemez.
    """

    # --- Sinyaller (arayüz bunlara bağlanır) ---
    durum_degisti = Signal(str, str)   # (BaglantiDurumu, açıklama)
    log = Signal(str, str)             # (seviye: bilgi/uyari/hata/basari, mesaj)
    telemetri = Signal(dict)           # değişen alanlar, örn. {"irtifa": 12.3}
    heartbeat = Signal(str, bool)      # (aktif mod adı, arm durumu)
    saglik = Signal(float, float)      # saniyede bir: (mesaj/sn, paket kaybı %)

    def __init__(self, adres: str, baud: int = 57600, parent=None):
        super().__init__(parent)
        self.adres = adres.strip()
        self.baud = baud                 # sadece seri portta kullanılır
        self._calisiyor = False
        self._komutlar: "queue.Queue[tuple]" = queue.Queue()
        self._master = None
        self._son_heartbeat = 0.0
        self._son_gcs_heartbeat = 0.0
        self._durum = BaglantiDurumu.KAPALI
        self._mod = None
        self._armed = None
        self._bekleyen_ack: set[int] = set()   # cevabı beklenen komut kimlikleri
        self._son_ev_istegi = 0.0
        self._mesaj_sayaci = 0
        self._son_saglik = 0.0
        self._metin_parcalari: dict[int, list[str]] = {}   # parçalı STATUSTEXT'ler

    # ------------------------------------------------------------------
    # Arayüz thread'inden çağrılan metotlar (hepsi anında döner)
    # ------------------------------------------------------------------
    def durdur(self):
        """Thread'e kapanmasını söyler. Bitince QThread.finished yayınlanır."""
        self._calisiyor = False

    def mod_degistir(self, mod_adi: str):
        self._komutlar.put(("mod", mod_adi))

    def arm(self):
        self._komutlar.put(("arm", True))

    def disarm(self):
        self._komutlar.put(("arm", False))

    def buraya_git(self, enlem: float, boylam: float, irtifa: float):
        """GUIDED: aracı verilen noktaya (eve göre irtifa, m) gönderir; varınca tur atar."""
        self._komutlar.put(("git", (enlem, boylam, irtifa)))

    # ------------------------------------------------------------------
    # Thread gövdesi
    # ------------------------------------------------------------------
    def run(self):
        self._calisiyor = True
        self._durum_ayarla(BaglantiDurumu.BAGLANIYOR, f"{self.adres} açılıyor…")

        try:
            self._master = mavutil.mavlink_connection(
                self.adres, baud=self.baud, source_system=255, source_component=190
            )
        except Exception as hata:  # geçersiz adres, port kullanımda vb.
            self._durum_ayarla(BaglantiDurumu.HATA, f"Port açılamadı: {hata}")
            self._calisiyor = False
            return

        try:
            if self._ilk_heartbeat_bekle():
                self._akislari_iste()
                self._dongu()
        except Exception as hata:
            self.log.emit("hata", f"Bağlantı hatası: {hata}")
            self._durum_ayarla(BaglantiDurumu.HATA, str(hata))
        finally:
            try:
                self._master.close()
            except Exception:
                pass
            self._master = None
            if self._durum != BaglantiDurumu.HATA:
                self._durum_ayarla(BaglantiDurumu.KAPALI, "Bağlantı kapatıldı")

    def _ilk_heartbeat_bekle(self) -> bool:
        """Araçtan (GCS olmayan) ilk heartbeat'i bekler. Durdurulabilir."""
        baslangic = time.monotonic()
        while self._calisiyor:
            self._gcs_heartbeat_gonder()
            msg = self._master.recv_match(type="HEARTBEAT", blocking=True, timeout=0.5)
            if msg is not None and self._aractan_mi(msg):
                self._master.target_system = msg.get_srcSystem()
                self._master.target_component = msg.get_srcComponent()
                self._son_heartbeat = time.monotonic()
                self._durum_ayarla(
                    BaglantiDurumu.BAGLI,
                    f"Bağlandı (sistem {self._master.target_system})",
                )
                self._heartbeat_isle(msg)
                return True
            if time.monotonic() - baslangic > ILK_BAGLANTI_ZAMAN_ASIMI:
                self._durum_ayarla(
                    BaglantiDurumu.HATA,
                    f"{int(ILK_BAGLANTI_ZAMAN_ASIMI)} sn içinde araçtan heartbeat gelmedi",
                )
                return False
        return False

    def _dongu(self):
        self._son_saglik = time.monotonic()
        while self._calisiyor:
            self._komutlari_isle()
            self._gcs_heartbeat_gonder()
            self._ev_konumu_iste()

            msg = self._master.recv_match(blocking=True, timeout=0.1)
            if msg is not None:
                self._mesaj_isle(msg)
            self._saglik_yayinla()

            # Heartbeat kesildi mi / geri geldi mi?
            gecen = time.monotonic() - self._son_heartbeat
            if gecen > HEARTBEAT_ZAMAN_ASIMI and self._durum == BaglantiDurumu.BAGLI:
                self._durum_ayarla(BaglantiDurumu.VERI_YOK,
                                   f"{gecen:.0f} sn'dir araçtan veri gelmiyor")
            elif gecen <= HEARTBEAT_ZAMAN_ASIMI and self._durum == BaglantiDurumu.VERI_YOK:
                self._durum_ayarla(BaglantiDurumu.BAGLI, "Veri akışı geri geldi")

    # ------------------------------------------------------------------
    # Yardımcılar
    # ------------------------------------------------------------------
    def _durum_ayarla(self, durum: str, aciklama: str):
        self._durum = durum
        self.durum_degisti.emit(durum, aciklama)
        seviye = {BaglantiDurumu.BAGLI: "basari",
                  BaglantiDurumu.VERI_YOK: "uyari",
                  BaglantiDurumu.HATA: "hata"}.get(durum, "bilgi")
        self.log.emit(seviye, aciklama)

    @staticmethod
    def _aractan_mi(msg) -> bool:
        """Heartbeat bir araçtan mı (GCS/MAVProxy'nin kendisi değil)?"""
        return (msg.type != mavutil.mavlink.MAV_TYPE_GCS
                and msg.autopilot != mavutil.mavlink.MAV_AUTOPILOT_INVALID)

    def _gcs_heartbeat_gonder(self):
        """Saniyede bir yer istasyonu heartbeat'i yollar (araç bizi görsün)."""
        simdi = time.monotonic()
        if simdi - self._son_gcs_heartbeat >= 1.0:
            self._son_gcs_heartbeat = simdi
            self._master.mav.heartbeat_send(
                mavutil.mavlink.MAV_TYPE_GCS,
                mavutil.mavlink.MAV_AUTOPILOT_INVALID, 0, 0, 0)

    def _saglik_yayinla(self):
        """Saniyede bir mesaj hızını ve paket kaybını yayınlar."""
        simdi = time.monotonic()
        gecen = simdi - self._son_saglik
        if gecen >= 1.0:
            hiz = self._mesaj_sayaci / gecen
            self._mesaj_sayaci = 0
            self._son_saglik = simdi
            self.saglik.emit(hiz, self._master.packet_loss())

    def _ev_konumu_iste(self):
        """5 sn'de bir HOME_POSITION ister (ev, GPS fix'te ve her ARM'da değişir)."""
        simdi = time.monotonic()
        if simdi - self._son_ev_istegi >= 5.0:
            self._son_ev_istegi = simdi
            self._master.mav.command_long_send(
                self._master.target_system, self._master.target_component,
                mavutil.mavlink.MAV_CMD_REQUEST_MESSAGE, 0,
                mavutil.mavlink.MAVLINK_MSG_ID_HOME_POSITION, 0, 0, 0, 0, 0, 0)

    def _akislari_iste(self):
        """Araçtan telemetri akışlarını ister (saniyede 5 kez)."""
        self._master.mav.request_data_stream_send(
            self._master.target_system, self._master.target_component,
            mavutil.mavlink.MAV_DATA_STREAM_ALL, 5, 1)

    def _komutlari_isle(self):
        while True:
            try:
                tur, deger = self._komutlar.get_nowait()
            except queue.Empty:
                return
            if tur == "mod":
                self._mod_gonder(deger)
            elif tur == "arm":
                self._arm_gonder(deger)
            elif tur == "git":
                self._git_gonder(*deger)

    def _mod_gonder(self, mod_adi: str):
        eslesme = self._master.mode_mapping() or {}
        if mod_adi not in eslesme:
            self.log.emit("hata", f"{mod_adi} modu bu araçta yok")
            return
        self._bekleyen_ack.add(mavutil.mavlink.MAV_CMD_DO_SET_MODE)
        self._master.set_mode(eslesme[mod_adi])
        self.log.emit("bilgi", f"Mod isteği gönderildi: {mod_adi}")

    def _arm_gonder(self, arm: bool):
        self._bekleyen_ack.add(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM)
        self._master.mav.command_long_send(
            self._master.target_system, self._master.target_component,
            mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 0,
            1 if arm else 0, 0, 0, 0, 0, 0, 0)
        self.log.emit("bilgi", f"{'ARM' if arm else 'DISARM'} komutu gönderildi")

    def _git_gonder(self, enlem: float, boylam: float, irtifa: float):
        # DO_REPOSITION + "mod değiştir" bayrağı: araç GUIDED'a geçer, noktaya uçar,
        # varınca etrafında tur atar (ArduPlane).
        self._bekleyen_ack.add(mavutil.mavlink.MAV_CMD_DO_REPOSITION)
        self._master.mav.command_int_send(
            self._master.target_system, self._master.target_component,
            mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT,
            mavutil.mavlink.MAV_CMD_DO_REPOSITION, 0, 0,
            -1,                                               # hız: değiştirme
            mavutil.mavlink.MAV_DO_REPOSITION_FLAGS_CHANGE_MODE,
            0, 0,                                             # tur yarıçapı: varsayılan
            int(enlem * 1e7), int(boylam * 1e7), irtifa)
        self.log.emit("bilgi", f"GUIDED hedef gönderildi: {enlem:.6f}, {boylam:.6f} · {irtifa:.0f} m")

    # ------------------------------------------------------------------
    # Gelen mesajlar
    # ------------------------------------------------------------------
    def _mesaj_isle(self, msg):
        tip = msg.get_type()
        if tip == "BAD_DATA":
            return
        # Başka sistemlerden (ör. MAVProxy'nin kendi heartbeat'i) gelenleri atla
        if msg.get_srcSystem() != self._master.target_system:
            return
        self._mesaj_sayaci += 1

        if tip == "HEARTBEAT":
            if self._aractan_mi(msg):
                self._son_heartbeat = time.monotonic()
                self._heartbeat_isle(msg)

        elif tip == "VFR_HUD":
            self.telemetri.emit({
                "hava_hizi": msg.airspeed,
                "yer_hizi": msg.groundspeed,
                "dikey_hiz": msg.climb,
                "gaz": msg.throttle,                    # %
            })

        elif tip == "GLOBAL_POSITION_INT":
            self.telemetri.emit({
                "irtifa": msg.relative_alt / 1000.0,   # mm -> m (eve göre)
                "enlem": msg.lat / 1e7,
                "boylam": msg.lon / 1e7,
            })

        elif tip == "ATTITUDE":
            self.telemetri.emit({
                "roll": math.degrees(msg.roll),
                "pitch": math.degrees(msg.pitch),
                "yaw": math.degrees(msg.yaw) % 360,
            })

        elif tip == "SYS_STATUS":
            self.telemetri.emit({
                "voltaj": msg.voltage_battery / 1000.0,   # mV -> V
                "batarya": msg.battery_remaining,          # %, -1 = bilinmiyor
            })

        elif tip == "BATTERY_STATUS":
            if msg.id == 0 and getattr(msg, "time_remaining", 0) > 0:
                self.telemetri.emit({"kalan_sn": msg.time_remaining})   # otopilotun tahmini

        elif tip == "GPS_RAW_INT":
            self.telemetri.emit({
                "gps_fix": msg.fix_type,
                "uydu": msg.satellites_visible,
            })

        elif tip == "HOME_POSITION":
            self.telemetri.emit({
                "ev_enlem": msg.latitude / 1e7,
                "ev_boylam": msg.longitude / 1e7,
            })

        elif tip == "STATUSTEXT":
            metin = self._statustext_birlestir(msg)
            if metin is None:
                return                       # devamı gelecek
            seviye = "hata" if msg.severity <= 3 else (
                "uyari" if msg.severity == 4 else "bilgi")
            self.log.emit(seviye, f"Araç: {metin}")

        elif tip == "COMMAND_ACK":
            komutlar = {
                mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM: "ARM/DISARM",
                mavutil.mavlink.MAV_CMD_DO_SET_MODE: "Mod değişimi",
                mavutil.mavlink.MAV_CMD_DO_REPOSITION: "GUIDED hedef",
            }
            ad = komutlar.get(msg.command)
            # Sadece bizim gönderdiğimiz komutun ilk cevabını yaz
            # (MAVProxy aynı ACK'ı birden fazla kez iletebilir)
            if ad and msg.command in self._bekleyen_ack:
                self._bekleyen_ack.discard(msg.command)
                sonuc = _ACK_SONUC.get(msg.result, f"sonuç {msg.result}")
                seviye = "basari" if msg.result == 0 else "hata"
                self.log.emit(seviye, f"{ad}: {sonuc}")

    def _statustext_birlestir(self, msg):
        """50 karakterden uzun mesajlar parça parça gelir (aynı id, artan chunk_seq).
        Tam 50 karakterlik parça "devamı var" demektir. Mesaj tamamlanınca metni döndürür."""
        mesaj_id = getattr(msg, "id", 0)
        if not mesaj_id:                     # tek parçalı mesaj
            return msg.text
        parcalar = self._metin_parcalari.setdefault(mesaj_id, [])
        parcalar.append(msg.text)
        if len(msg.text) < 50 or len(parcalar) >= 8:
            return "".join(self._metin_parcalari.pop(mesaj_id))
        return None

    def _heartbeat_isle(self, msg):
        mod = mavutil.mode_string_v10(msg)
        armed = bool(msg.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
        if mod != self._mod:
            if self._mod is not None:
                self.log.emit("bilgi", f"Mod değişti: {self._mod} → {mod}")
            self._mod = mod
        if self._armed is None and armed:
            # YKİ ARM etmedi: araç bağlanmadan önce zaten ARM edilmişti
            self.log.emit("uyari", "Araç bağlanıldığında zaten ARM durumdaydı "
                                   "(YKİ tarafından ARM komutu gönderilmedi)")
        if armed != self._armed:
            self._son_ev_istegi = 0.0   # ARM'da ev değişir, hemen yeniden iste
            if self._armed is not None:
                self.log.emit("basari" if armed else "bilgi",
                              "Araç ARM edildi" if armed else "Araç DISARM edildi")
            self._armed = armed
        self.heartbeat.emit(mod, armed)
