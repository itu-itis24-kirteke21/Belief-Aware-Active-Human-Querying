# Fetch A/B/C ön deneyi

Bu deney, kişinin konum önerilerini audit etmenin robotun fiziksel bir kaldırma görevine katkısını ölçer. Ortam Gymnasium Robotics `FetchPickAndPlace-v4`, motor MuJoCo. Ölçtüğümüz görev, küpü fiziksel kavramayla en az 10 cm kaldırma alt görevidir. Ortamın varsayılan hedefe yerleştirme ödülü kullanılmaz.

- **A** görev başında ortak geçmiş kaydı kontrol eder ve doğrulanmış etiketi güvenilirlik tahminine ekler.
- **B** aynı kaydı, aynı ücret ve adımla kontrol eder. Etiket karar mekanizmasına verilmez.
- **C** audit yapmaz. B ve C başlangıç güvenini korur.

Her kolda ilk soru zorunludur. Bu ilk cevabın kaydı bir sonraki görevde A ve B'nin ortak audit kaydıdır. Sonraki soruların yanıtları da soru sırasına göre eşleştirilir, ancak audit havuzuna eklenmez. İlk görev için geçmiş kayıt yoktur. Bu düzen audit zamanlamasını çalışma dışında tutup etiketin katkısını ayırır.

## Ortam ve karar kuralı

Değerlendirme katmanı gerçek küp konumundan sentetik bir sensör tahmini ve sentetik insan önerileri üretir. Karar katmanı yalnızca iki boyutlu tahmini konumları ve önceki fiziksel girişimlerin başarı durumunu alır. Simülatörün gerçek küp konumu karar fonksiyonuna verilmez. Denetleyici, insan önerisinin isabetli olup olmadığını simülatörün konumuyla doğrular. İlk aşamada insan ve sensör sentetiktir, denetleyici kusursuzdur.

İsabetli cevaplar gerçek konumun 1.4 cm çevresindeki diskte, hatalı cevaplar 4.5–8.5 cm arasındaki halkada örneklenir. Sensörün isabet olasılığı 0.75 olarak sabittir. Kontrolcü sensör ve insan önerilerini konum ızgarasında birleştirir. İnsan önerisine verdiği ağırlığı, başlangıç güveni ve A kolunda geçmiş audit sonuçları belirler. En olası kavrama bölgesinin güveni 0.65'in altındaysa bütçe içinde yeni soru sorar. Bir deneme başarısız olursa aynı hedef çevresindeki olasılıkları düşürür. Karar kuralı bütün kollarda aynıdır ve bir B3 rollout'u kullanılmaz.

Her Execute, aynı sahnenin başlangıç durumundan çalışan sabit bir kol yaklaşma, kavrama ve kaldırma hareketidir. İlk prototipte başarısız deneme sonrası sahne yeniden kurulur. Konum hatası ile fiziksel kavrama başarısı ölçülür. Hareket eden nesnenin yeni konumunu tekrar algılama bu deneyin kapsamı dışındadır. Gerçek başarının ölçütü fiziksel yükselmedir. Kontrolcünün içindeki ±2 cm pencere bunun yaklaşık tahminidir.

Pilot ayarları: 8 bağımsız master seed, senaryo başına seed başına 24 görev. Senaryolar sabit 0.90 ve akışın ortasında 0.90'dan 0.70'e düşüş. Başlangıç ortalamaları 0.60 ve 0.90, Beta prior gücü 2. Her görev en fazla 8 üst düzey karar içerir. Query ve Audit 0.32, başarısız Execute 1, bütçe sonunda çözülemeyen görev 10 ek maliyet. Fiyatlar simülasyon birimidir. Bu ayarlar keşif amaçlı ilk koşu için seçildi.

## Çalıştırma

Depo kökünden, Python 3.12 kullanılan bir sanal ortamla:

```sh
python -m pip install -e ".[fetch]"
python -m experiments.fetch_abc --output experiments/results/fetch-abc-pilot
```

Yeni bir çıktı klasörü seçin. `tasks.csv` görevleri, adımları ve hedefleri içerir.
`summary.json` ayarları, yöntem ortalamalarını ve eşleştirilmiş A–B / A–C
farklarının master seed düzeyindeki bootstrap aralıklarını içerir. İlk koşunun
kayıtları bu klasördeki [summary.json](summary.json) ve [tasks.csv.gz](tasks.csv.gz)
dosyalarındadır. Bu pilot keşif amaçlıdır.

Görsel demo için `python -m pip install -e ".[demo]"` ve sonra
`streamlit run demo/app.py` komutunu çalıştırıp **Fetch physics** seçin. Video
kayıtlarını yeniden üretmek için Fetch bağımlılıkları ve FFmpeg kurulu olmalıdır.
Depo kökünden `python -m demo.build_fetch_clips` komutunu çalıştırın.
