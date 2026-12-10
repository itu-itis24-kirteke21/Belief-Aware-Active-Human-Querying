# Kalan işler

Son güncelleme: 10 Aralık 2026. Takvim, proposal'ın 7. bölümündeki
takvimdir. Bir maddeyi bitirince `[x]` yapın ve yanına commit'ini yazın.
Bir karar aldıysanız onu [docs/DECISIONS.md](docs/DECISIONS.md)'ye de yazın.
Sıradaki karar numarası **D38**. Maddeler kişinin baş harfiyle anılır:
F0, Furkan'ın 0. maddesi; A1, Alperen'in 1. maddesi; I4, İbrahim'in 4.
maddesi.

## Durum

- **Bitti.** Yol haritasının 01-04. adımları tamamlandı:
  - F.6 reprodüksiyonu ve sabit güven pilotu;
  - simülatör kuralları ve sızıntı testleri;
  - B0-B2 ve değerlendirme protokolü;
  - rollout prototipi ve development koşusu.

  Proposal da tamam (D31-D37).
- **Kalan.** Sırasıyla:
  - B3'ün düzeltilmesi ve 13 Aralık gate'i;
  - ayarların dondurulması (14-18 Aralık);
  - final test (19-24 Aralık);
  - analiz, rapor ve sunum (25-30 Aralık).
- **Açık karar.** D35 (Beta belief yaklaşık posterior) ekip onayı bekliyor.

> **Risk: B3, 13 Aralık gate'ini büyük olasılıkla kaçıracak.** Gate'i geçmek
> için C8'in 0.5/görevin altına inmesi gerekiyor. Development koşusunda C8
> ortalama +5.6/görev, en iyi hücrede bile +3.9; yani eşiğin yaklaşık 11
> katı. Bu sayılar D36'dan önce ölçüldü. D36 yalnızca audit simülasyonunu
> düzeltti, B3'ün zaman aşımı ve başarısız execute sorununa dokunmadı.
>
> Gate kaçarsa proposal'daki yedek plan devreye girer, ama bu mod henüz
> kodda yok. Bu yüzden yedek mod, İbrahim'in düzeltmeleriyle paralel olarak
> şimdiden yazılıyor (Furkan, madde F0).

## Herkesin uyacağı kurallar

1. **Test seed'leri tek kullanımlık.** Final test split 1, master seed
   20-39'u kullanır. Bu seed'lerle dondurmadan önce hiçbir şey koşulmaz.
   Final koşu da bir kez yapılır. Sonuçlara bakıldıktan sonra hiçbir ayar
   değişmez.
2. **Ayarlar yalnızca development verisiyle seçilir.** Development verisi:
   - split 0, seed 0-9 (B0-B2'nin ayarı);
   - split 1, seed 0-19 (eski koşu, `docs/final_evaluation/results/`).
3. **Her karar DECISIONS.md'ye yazılır.** Durumu önce "agreed (pending
   team)" olur, ekip onaylayınca "decided" olur.
4. **Commit'ten önce:** `./run_autoformat.sh` ve ilgili testler
   (`PYTHONPATH=src python -m pytest -q tests/`). B3'ü değiştiren her commit
   `tests/test_rollout.py`'yi geçmelidir.
5. Proposal XeLaTeX ile iki kez derlenir ve 5 sayfada kalır.

## Takvim

| Tarih | Kilometre taşı | Sorumlu |
|---|---|---|
| 7-13 Aralık | B3 düzeltmesi ve gate; yedek modun paralel yazılması; label gap; timeout 5/20; C10 | İbrahim; Furkan; Alperen |
| **13 Aralık** | **Gate kararı:** sabit takvimli B3, C8'de B2'nin en fazla 0.5/görev üstünde | İbrahim |
| 14-18 Aralık | Ufuk ve prior testleri, hipotez başına fiyat ayarları, dondurma | İbrahim, Alperen; herkes onaylar |
| 19-24 Aralık | Final test ve herkesin kendi karşılaştırmalarını analizi | Alperen koşar; herkes analiz eder |
| 25-30 Aralık | Hata analizi, rapor, sunum provası | Herkes |

---

## İbrahim: H3 ve B3

### 7-13 Aralık: B3'ün toparlanma açığı

Development koşusunda B3 açık ara geride kaldı (end-to-end ortalamalar, 24
hücre):

| Yöntem | Maliyet/görev | Başarı | Timeout | Başarısız execute |
|---|---|---|---|---|
| B0 (tuned) | 5.43 | 0.91 | 0.09 | 2.57 |
| B2 | 5.67 | 0.91 | 0.10 | 2.54 |
| B3 (adaptive) | 10.79 | 0.73 | 0.27 | 5.03 |
| B3 (fixed) | 11.11 | 0.72 | 0.28 | 5.40 |

C8 her hücrede plug-in kuralı lehine çıktı (ortalama +5.6/görev). Gate için
bu farkın 0.5'in altına inmesi gerekiyor.

- [ ] **1.** B3'ün hangi görevlerde zaman aşımına uğradığını ve neden
  tekrar tekrar başarısız execute yaptığını incele. Development koşusunun
  `tasks.csv` dosyasını yeniden üret ya da `pilot_rollout` ile küçük bir
  development koşusu yap. Proposal'ın işaret ettiği üç yer:
  - zaman aşımı maliyeti;
  - simülasyon erken bittiğinde kullanılan maliyet tahmini
    (`min(C_E, min_i C_i)`);
  - "her aktif çıktı doğru" başarı tahmini.
- [ ] **2.** Düzeltmeleri `experiments/rollout.py`'de yap. Her düzeltme için
  `tests/test_rollout.py`'ye bir test ekle.

  D36 (geçmiş cevaplar için ortak gizli doğru değer) development
  koşusundan sonra eklendi. B3'ün sayıları bu yüzden yeniden ölçülmeli.
- [ ] **3.** **Gate'i ölç (13 Aralık).** Development seed'lerinde, 10
  modülde, sabit takvimli B3 ile B2'yi kontrollü koşuda karşılaştır (C8).
  Örnek komut:
  `PYTHONPATH=src python -m experiments.pilot_rollout --contrasts --nodes 10 --failures 3`.
  Kullandığın ayarları ve sonucu D39 olarak yaz (D38 yedek modun kodu).
- [ ] **4.** Gate'i geçemezse **fallback** uygulanır (proposal, Section 7):
  - planlayıcı yalnızca "şimdi audit al ya da alma" kararını verir;
  - sorguları ve execute'u gerçek görevde de simülasyonda da plug-in kuralı
    seçer;
  - H3 yalnızca C7 ile test edilir, C8 "not evaluated" olur.

  Yedek mod hazır (D38, madde F0) ve senin incelemenden geçti (10 Aralık).
  Kalan işin: gate kaçarsa devreye alma kararını DECISIONS'a yazmak.

  Seçmek için: `final_evaluation.py --fallback`,
  `pilot_rollout.py --audit-only`.
- [ ] **5.** `docs/rollout/README.md`'yi yeni davranışa göre güncelle.

### 14-18 Aralık: ufuk, prior ve süre (Alperen ile)

- [ ] **6.** 10 modüllü benchmark'ta, development seed'lerinde, ufku (1, 2
  ve 4 görev) ve prior gücünü (2 ve 10) dene. Pilotlarda C7'nin işareti
  bunlara göre değişiyordu (−2.27 ile +2.75 arası). Seçilen değerleri
  `RolloutSettings` varsayılanlarına yaz ve kaydet.
- [ ] **7.** Düzeltilmiş B3'ün görev başına CPU süresini yeniden ölç. Tahmin
  42 CPU-saatinden belirgin şekilde farklıysa
  `docs/final_evaluation/README.md`'deki hesap tablosunu güncelle.
  Bütçe aşılıyorsa sırasıyla örnek sayısını, aday sorgu sayısını ve görev
  başına simüle edilen karar sayısını azalt.

### Final testten sonra: H3 analizi

- [ ] **8.** Ana test C7'dir: B3'ün audit zamanını kendisinin seçmesi ile
  sabit takvim arasındaki fark. Dondururken belirlenen fiyat ayarında
  bootstrap aralığı sıfırın altındaysa ve başarıda düşüş saptanmadıysa H3
  desteklenir.

  C8 (sorgu planlama) ve C9 (ρ örnekleme ile ortalama) ikincil
  karşılaştırmalardır. Gate geçilemediyse C8 raporlanmaz.
- [ ] **9.** Raporun H3 bölümünü ve B3'ün hata analizini yaz: B3 hangi
  hücrelerde, neden kaybediyor; birkaç örnek görev.

---

## Alperen: H2, protokol ve istatistik

### 7-13 Aralık

- [ ] **1.** **Timeout duyarlılığı.** Development seed'lerinde, timeout
  cezası 5 ve 20 iken (şu an 10) B0-B2'yi koş. Bunun için protokolün
  `StreamSettings.timeout_penalty` alanını bir komut satırı seçeneği
  olarak aç. Sonuçların değişip değişmediğini kaydet. Furkan destek olur.
- [ ] **2.** **C10 kontrolü.** C1 ve C4'ü Workload-Aware kuralıyla
  (`StreamSettings.rule = "balanced-2"`), development seed'lerinde koş.
  Final sürücüsü bu kontrolü kapsamıyor; ayrı bir koşu gerekiyor.

### 14-18 Aralık: dondurma

- [ ] **3.** Development sonuçlarına bakarak her hipotez için kriterin
  uygulanacağı fiyat ayarını (q, v) seç ve gerekçesiyle DECISIONS'a yaz.
  Ekip onaylamadan dondurma yapılmaz.
- [ ] **4.** **Dondur.** Ayarları, commit'i ve seed'leri tek bir D kaydında
  topla. Kontrol listesi:
  - [ ] Tüm testler geçiyor.
  - [ ] B3 ve fallback kararları "decided".
  - [ ] `PYTHONPATH=src python -m experiments.final_evaluation --smoke --workers 2 --output <boş-klasör>`
    hatasız bitiyor.
  - [ ] Çalışma dizini temiz ve HEAD push edilmiş. Sürücü `--final`'da
    zaten bunu kontrol eder.

### 19-24 Aralık: final test

- [ ] **5.** Dondurulmuş commit'te final koşuyu başlat:
  `PYTHONPATH=src python -m experiments.final_evaluation --final --workers 8 --output experiments/results/final-step05`.
  - Süre yaklaşık 42 CPU-saat, yani 8 işçiyle 5-6 saat. Makinenin bu süre
    boyunca açık kalacağından emin ol.
  - Sürücü yarıda kalan koşuyu devam ettiremez. Koşu yarıda kalırsa
    `tasks.csv`'ye bakmadan aynı commit'le yeni bir klasörde baştan başlat
    ve durumu DECISIONS'a yaz.
- [ ] **6.** Çıktıları commit et: `manifest.json`, `comparisons.csv`,
  `summary.csv` ve, boyutu uygunsa, `tasks.csv`. Yer olarak
  `docs/final_evaluation/final/` öneriyorum. Koşuyu bir daha çalıştırma.
- [ ] **7.** **H2 analizi.** Ana test C6'dır: windowed B3 ile stationary
  B3, kontrollü koşuda. H2 iki koşulla desteklenir:
  - önceden belirlenen yöndeki değişimden sonraki aralık sıfırın altında;
  - sabit güvenilirlikte ek maliyet en fazla 0.5/görev.

  C4/C5 plug-in kontrolleridir, C10 ise ek kontroldür. Yol haritası
  toparlanma süresini de istiyor. Bu isteğe bağlı bir ek analiz olur ve
  `tasks.csv`'den hesaplanabilir.
- [ ] **8.** Raporun istatistik ve yöntem karşılaştırması bölümlerini yaz:
  bootstrap, eşleştirme, end-to-end ile kontrollü koşu farkı.

---

## Furkan: H1, simülatör ve altyapı

### 7-13 Aralık

- [ ] **0.** **Yedek modu şimdiden yaz (en acil iş, 13 Aralık'tan önce).**
  B3'ün gate'i kaçırması muhtemel (yukarıdaki risk notu). Mod hazır
  olursa 13 Aralık'ta sıfırdan başlanmaz; gate geçilirse kullanılmaz ve
  zararı olmaz. İbrahim gözden geçirir.

  **Kod hazır (D38, 10 Aralık); İbrahim inceledi ve onayladı.**
  - [x] `experiments/rollout.py`'deki `AuditMode`'a yeni bir mod ekle
    (örneğin `"audit-only"`). Planlayıcı yalnızca Audit ile "audit alma"
    arasında seçsin. Sorgu ve execute kararlarını B2'nin kuralı versin:
    GraphQuery, Query-Until-Confident ve belief ortalaması.
  - [x] Simülasyondaki gelecekte de referans politika aynı plug-in kural
    olsun. Şu an referans politika maliyete duyarlı kural (`_reference`).
    Bu, modun en çok iş gerektiren kısmı.
  - [x] Mod `final_evaluation.py` ve `pilot_rollout.py`'den seçilebilsin.
    Yedek planda C7, audit-only planlayıcı ile sabit takvimli plug-in kuralı
    (yani B2) karşılaştırır.
  - [x] Testler:
    - boş havuzda audit seçilmiyor;
    - pahalı audit elenebiliyor;
    - aynı durum ve aynı belief'te sorgu/execute kararları B2'ninkiyle
      aynı.
  - [x] Ekip onayı (D38).
- [ ] **1.** **Label gap raporu.** Proposal label gap'i her ayarda
  raporlayacağını söylüyor. `protocol.label_selection` mevcut ama final
  sürücüsü onu çağırmıyor. Sürücüye ekle:
  - her yöntem, senaryo ve güvenilirlik seviyesi için
    `labels.csv`: audit edilen ve tüm cevaplardaki doğruluk;
  - bir test.

  Aynı raporu development verisinde de üret.
- [ ] **2.** Alperen'e timeout duyarlılığında destek ol (madde A1).
- [ ] **3.** D35 için ekip onayını al ve "decided" yap.
- [ ] **4.** (İsteğe bağlı) CI:
  - `gh auth login`;
  - `experiments/final_evaluation.py`'deki 2 mypy hatasını ve kendi
    dosyalarımızdaki pylint uyarılarını düzelt;
  - ekip isterse fork'ta GitHub Actions'ı aç (şu an kapalı, hiç koşu yok).

### 14-18 Aralık

- [ ] **5.** Dondurma kaydını gözden geçir. Sızıntı testlerinin
  (`tests/test_task_stream.py`, V8/V9) dondurulan commit'te geçtiğini
  doğrula.

### Final testten sonra: H1 analizi

- [ ] **6.** H1'in testleri C1-C3. H1 iki koşulla desteklenir:
  - önceden belirlenen fiyat ayarında B1, değeri en fazla 0.20 yanlış olan
    bir B0'dan anlamlı olarak ucuz (C2);
  - B1, audit harcaması dışında tuned B0'dan anlamlı olarak pahalı değil
    (C1).

  C3 en iyi B0 ve oracle ile karşılaştırmadır. Başarı ve sorgu sayısını da
  raporla.
- [ ] **7.** Raporun giriş, ilgili çalışmalar, yöntem ve reprodüksiyon
  bölümlerini proposal'dan uyarlayarak yaz.

---

## Herkes: 25-30 Aralık

- [ ] Hata analizi. Herkes kendi yöntemi için yazar: nerede kaybediyor,
  neden, örnek görevler.
- [ ] Rapor:
  - Herkes kendi hipotezinin sonuç bölümünü yazar.
  - Ortak figürler:
    - senaryo ve fiyat ayarı başına maliyet/görev;
    - C1-C9 farklarının aralıklarıyla birlikte tek bir grafikte gösterimi.
  - Bir kişi bütün metni tek dil ve stil için okur.
- [ ] Sunum: slaytlar ve en az bir prova. Herkes kendi bölümünü sunar ama
  bütün tasarımı anlatabilmelidir.

## Bilinmeyenler

Öğrenince buraya yazın:

- Final raporunun formatı, sayfa sınırı ve teslim tarihi.
- Sunumun tarihi ve süresi.
- Revize proposal'ın teslim edilip edilmediği ve son teslim tarihi.
