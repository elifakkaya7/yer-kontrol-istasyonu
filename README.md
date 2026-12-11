# Yer Kontrol İstasyonu (YKİ)

PySide6 ile yazılmış, ArduPlane (sabit kanatlı İHA) için yer kontrol istasyonu.
Araçla MAVLink üzerinden konuşur; ArduPilot SITL simülasyonu ve Gazebo simülasyonu ile çalışır.

## Özellikler

- **Harita** (Leaflet, uydu görüntüsü): uçağın konumu ve yönü, uçuş izi, ev noktası (H), eve uzaklık, takip modu
- **YKİ konumu seçimi:** haritaya sağ tıklayıp "YKİ konumunu buraya ayarla"
- **Buraya uç (GUIDED):** haritaya sağ tıklayıp seçilen noktaya uçma; hedef ve kalan mesafe haritada görünür
- **Duruş göstergesi:** hareketli ufuklu 3B uçak modeli, roll ölçeği, pitch merdiveni, hız ve irtifa şeritleri, pusula
- **Araç bilgileri:** roll, pitch, yaw, irtifa (AGL), GPS hızı, hava hızı, voltaj, tahmini kalan uçuş süresi, gaz %, tırmanma hızı
- **Uçuş modları:** MANUAL, FBWA, TAKEOFF, LOITER, RTL, GUIDED, AUTOLAND
- **ARM / DISARM:** onay penceresiyle; havadayken DISARM için ayrıca kırmızı uyarı
- **Olay günlüğü ve uyarı şeridi:** mod değişiklikleri, komut sonuçları ve araçtan gelen mesajlar
- Bağlantı durumu, saniyedeki mesaj sayısı ve paket kaybı göstergesi

## Kurulum

Python 3.10 veya üzeri gerekir.

```bash
pip install -r requirements.txt
```

## Çalıştırma

```bash
python main.py
```

Açılınca adres kutusunda varsayılan olarak `udp:127.0.0.1:14550` seçilidir. Simülasyon çalışırken **Bağlan**'a basmanız yeterli.

## Simülasyonla kullanım

YKİ'yi bir simülasyonla kullanmak için aşağıdaki iki yoldan birini seçin.
İkisini aynı anda çalıştırmayın: ikisi de aynı portları kullanır.

### 1. ArduPilot SITL

[ArduPilot](https://ardupilot.org/dev/docs/building-setup-linux.html) kaynak kodu ve SITL kurulu olmalıdır.
`sim_baslat.sh`, ArduPilot'un `~/ardupilot` klasöründe, Python ortamının da `~/ardupilot-venv` içinde olduğunu varsayar.
Sizde farklıysa betikteki bu iki yolu değiştirin.

```bash
./sim_baslat.sh        # normal başlat
./sim_baslat.sh -w     # parametreleri sıfırlayarak başlat
```

MAVProxy telemetriyi zaten `udp:127.0.0.1:14550` adresine gönderir; YKİ bu adresle doğrudan bağlanır.

`sim_parametreleri.parm` dosyasındaki ayarlar simülasyona otomatik yüklenir.
Şu an tek ayar `LAND_DISARMDELAY 0`: iniş sonrası otomatik DISARM kapalıdır, DISARM'ı operatör YKİ'den kendisi yapar.

### 2. Gazebo

Gazebo simülasyonunu başlattıktan sonra açılan MAVProxy konsoluna (`MANUAL>` istemi olan pencere) şunu yazın:

```
output add 127.0.0.1:14550
```

Ardından YKİ'de varsayılan adresle **Bağlan**'a basın.
Bu ayar kalıcı değildir; simülasyonu her yeniden başlattığınızda tekrar yazmanız gerekir.

## Örnek uçuş

1. **Bağlan:** motor kutusunda "KİLİTLİ" görünür.
2. Haritaya sağ tıklayıp YKİ konumunu seçin. Seçmezseniz Bağlan'a basınca uyarı çıkar.
3. **TAKEOFF** modunu seçin.
4. **ARM ET** butonuna basıp onaylayın. Uçak kalkar, hedef irtifaya çıkar ve tur atmaya başlar.
5. Haritaya sağ tıklayıp **Buraya uç (GUIDED)** seçin. Uçak o noktaya gidip orada tur atar.
   İsterseniz **LOITER** (bulunduğu yerde tur) veya **RTL** (eve dönüş) de kullanabilirsiniz.
6. **AUTOLAND:** uçak kalkış yönünde eve iner.
7. Yere indikten sonra **DISARM ET** ile motoru kilitleyin.

## ⚠ Uyarılar

- **Kumanda yokken havada MANUAL veya FBWA seçmeyin.**
  Bu modlarda gaz ve yüzeyler kumandadan gelir; kumanda bağlı değilse gaz sıfıra düşer ve uçak düşer.
  Kumandasız güvenli modlar: TAKEOFF, LOITER, RTL, GUIDED, AUTOLAND.
- **AUTOLAND için uçak TAKEOFF moduyla kalkmış olmalıdır.**
  Başka bir mod seçmek inişi iptal eder.
- **RTL iniş yapmaz;** uçak evin üstünde tur atar.
- **YKİ'yi kapatmak uçağı indirmez.**
  Simülasyon çalışmaya devam eder; YKİ'yi kapatmadan önce AUTOLAND ile indirin.
- **Uçak düşerse** (ters döner veya yerde kalırsa) önce DISARM edin, sonra simülasyonu yeniden başlatın.

## Dosyalar

| Dosya | Açıklama |
|---|---|
| `main.py` | Uygulamayı başlatır |
| `arayuz.py` | Ana pencere, mod ve motor butonları, onay pencereleri |
| `mavlink_baglanti.py` | MAVLink bağlantısı (ayrı iş parçacığında), telemetri ve komutlar |
| `harita.py` | Leaflet haritası, YKİ ve GUIDED hedef seçimi |
| `durus_gostergesi.py` | 3B duruş göstergesi |
| `arac_bilgileri.py` | Araç bilgileri paneli ve kalan uçuş süresi tahmini |
| `sim_baslat.sh` | ArduPlane SITL başlatma betiği |
| `sim_parametreleri.parm` | SITL'e yüklenen ek parametreler |
