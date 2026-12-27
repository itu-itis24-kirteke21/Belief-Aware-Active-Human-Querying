# Kalan işler

Son güncelleme: 27 Aralık 2026. Takvim, proposal'ın 7. bölümündeki
takvimdir. Bir maddeyi bitirince `[x]` yapın ve yanına commit'ini yazın.
Bir karar aldıysanız onu [docs/DECISIONS.md](docs/DECISIONS.md)'ye de yazın.
Sıradaki karar numarası **D63**. Maddeler kişinin baş harfiyle anılır:
F0, Furkan'ın 0. maddesi; A1, Alperen'in 1. maddesi; I4, İbrahim'in 4.
maddesi.

## Durum

- **Bitti.** Yol haritasının 01-04. adımları tamamlandı:
  - F.6 reprodüksiyonu ve sabit güven pilotu;
  - simülatör kuralları ve sızıntı testleri;
  - B0-B2 ve değerlendirme protokolü;
  - rollout prototipi ve development koşusu.

  Proposal da tamam (D31-D37).
- **Bitti (17 Aralık).** B3 düzeltildi ve gate'i geçti (D39); yedek mod
  devreye alınmadı. Ufuk ve prior testleri (D40), tam gridde doğrulama ve
  CPU bütçesi (D41), timeout 5/20, C10 ve label gap (D42) tamam.
- **Dondurma (17 Aralık).** Ekip D35 ve D39-D44'ü onayladı. H1 ve H2'nin
  testleri D45 ve D46 ile son hâlini aldı. Final test `d15e8e4`'ün
  koduyla donduruldu (D44) ve push edildi.
- **Final test bitti (17 Aralık).** Koşu bir kez yapıldı: 480/480 akış,
  4 sa 34 dk, plandan sapma yok (D44 koşu notu). Sonuçlar D47'de:
  - H1 desteklendi: B1 altı senaryonun hepsinde uygun bir yanlış B0'dan
    ucuz; C1'in üst uçları en fazla +0.38.
  - H2 çürütüldü: 0.7'ye düşüşten sonra C6 +0.31 [+0.04, +0.57].
  - H3 desteklendi: C7 −0.23 [−0.36, −0.10], başarıda düşüş yok.

  Analiz (`3baba24`), D47 (`3e84497`) ve rapor (`ae72bf2`) bitti. Sunum
  slaytları Claude artifact'i olarak hazır (Furkan paylaşır). Canlı demo
  `demo/`'da (D48, `ef14936`).
- **Teslim (26 Aralık, D50).** Dersin IEEE şablonundaki rapor
  `report/ieee/`'de, ona göre yazılan slaytlar `slides/`'ta. Teslim edilecek
  rapor bu; `report/Report.tex` eski uzun sürüm. E-posta ve öğrenci
  numaraları depoda yok, yalnızca teslim PDF'inde. İbrahim ve Furkan henüz
  okumadı.
- **Kalan.** Video (en fazla 7 dakika, üçümüz de konuşuyoruz); sunum provası; herkes rapordaki ve sunumdaki kendi
  bölümünü okur. F4 (CI) isteğe bağlı.
- **Açık kararlar.** Yok. Final koşu bir daha çalıştırılmaz.

> **Risk notu kapandı (17 Aralık).** Düzeltilmiş B3 gate'i rahat geçti: C8
> ortalama −2.18/görev, en kötü hücrede +0.13 (D39). D40 ayarlarıyla da
> ortalama −2.11, en kötü +0.16 (D41). Yedek mod kodda duruyor ama
> kullanılmıyor.
>
> **Gerçekleşti: H2 çürütüldü (D47).** Aşağıdaki risk final testte
> gerçekleşti: yükselişten sonra C6 sıfırın altında ama 0.7'ye düşüşten
> sonra üstünde.
>
> **Risk: H2 zayıf.** Seçilen ayarda (q = 0.16, yükseliş) C6'nın
> development aralığı sıfırın hemen altında bitiyor (−0.15 [−0.29, −0.01]).
> q = 0.32'de drift sonrası C6 belirgin pozitif (+1.47). Belief'i C6'ya
> göre değiştirmek H2'yi kendi verisine uydurmak olurdu, bu yüzden
> değiştirilmedi (D46). 20 seed'le aralık daralır ama H2'nin ilk koşulu
> yine de tutmayabilir.
>
> **Kapandı: H1'in C1 testi (D45).** Audit bir adım harcar. Zaman aşımına
> giden görevlerde bu adım aksi halde 1 maliyetli başarısız execute olurdu.
> C1 artık bu adımları başarısız execute sayan `beyond_audit_cost`'u
> kullanıyor (`d15e8e4`), 0.5/görev non-inferiority marjıyla (D25).
> Development verisinde q = 0.32, v = 0.08'de altı senaryonun hepsinde üst
> uç +0.5'in altında (en büyüğü +0.44).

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

- [x] **1.** (`b44ad65`, D39) B3'ün hangi görevlerde zaman aşımına uğradığını ve neden
  tekrar tekrar başarısız execute yaptığını incele. Development koşusunun
  `tasks.csv` dosyasını yeniden üret ya da `pilot_rollout` ile küçük bir
  development koşusu yap. Proposal'ın işaret ettiği üç yer:
  - zaman aşımı maliyeti;
  - simülasyon erken bittiğinde kullanılan maliyet tahmini
    (`min(C_E, min_i C_i)`);
  - "her aktif çıktı doğru" başarı tahmini.

  **Sonuç:** iki neden bulundu. Başarısız execute'tan sonra her simüle
  gelecek görevi baştan çekiyordu, bu yüzden aynı çıktılarla tekrar
  execute ediyordu. Sorgu kazançları eşit kalınca robotun emin olduğu
  modüllere soruyordu. Zaman aşımı maliyeti ve kesme maliyeti suçlu
  değildi. Ayrıntı `docs/rollout/README.md`, "Repair after the development
  run (D39)".
- [x] **2.** (`b44ad65`) Düzeltmeleri `experiments/rollout.py`'de yap. Her düzeltme için
  `tests/test_rollout.py`'ye bir test ekle.

  D36 (geçmiş cevaplar için ortak gizli doğru değer) development
  koşusundan sonra eklendi. B3'ün sayıları bu yüzden yeniden ölçülmeli.
- [x] **3.** (`d13f71d`, D39; D40 ayarlarıyla yeniden: D41) **Gate'i ölç (13 Aralık).** Development seed'lerinde, 10
  modülde, sabit takvimli B3 ile B2'yi kontrollü koşuda karşılaştır (C8).
  Örnek komut:
  `PYTHONPATH=src python -m experiments.pilot_rollout --contrasts --nodes 10 --failures 3`.
  Kullandığın ayarları ve sonucu D39 olarak yaz (D38 yedek modun kodu).

  **Sonuç:** pilot yerine final sürücüsünün `--development` modu kullanıldı
  (tam grid, seed 0-9). C8 ortalama −2.18/görev, en kötü hücre +0.13:
  gate geçildi.
- [x] **4.** (`d13f71d`, D39: yedek mod devreye alınmadı) Gate'i geçemezse **fallback** uygulanır (proposal, Section 7):
  - planlayıcı yalnızca "şimdi audit al ya da alma" kararını verir;
  - sorguları ve execute'u gerçek görevde de simülasyonda da plug-in kuralı
    seçer;
  - H3 yalnızca C7 ile test edilir, C8 "not evaluated" olur.

  Yedek mod hazır (D38, madde F0) ve senin incelemenden geçti (10 Aralık).
  Kalan işin: gate kaçarsa devreye alma kararını DECISIONS'a yazmak.

  Seçmek için: `final_evaluation.py --fallback`,
  `pilot_rollout.py --audit-only`.
- [x] **5.** (`d13f71d`, `4ed610f`) `docs/rollout/README.md`'yi yeni davranışa göre güncelle.

### 14-18 Aralık: ufuk, prior ve süre (Alperen ile)

- [x] **6.** (`1f7e82f`, `b9ed8b9`, D40) 10 modüllü benchmark'ta, development seed'lerinde, ufku (1, 2
  ve 4 görev) ve prior gücünü (2 ve 10) dene. Pilotlarda C7'nin işareti
  bunlara göre değişiyordu (−2.27 ile +2.75 arası). Seçilen değerleri
  `RolloutSettings` varsayılanlarına yaz ve kaydet.

  **Sonuç:** ufuk 1 görev. C7 kollarında prior gücü 2; kontrollü
  varyantlar B2'nin belief'ini kullanır. Ufuk 4 / güç 10 koşulmadı
  (gerekçe D40'ta). Ekip onayladı (17 Aralık), adaptive kolu öne alan
  seçim kuralıyla (D40, "Caveats").
- [x] **7.** (`11cf718`, D41) Düzeltilmiş B3'ün görev başına CPU süresini yeniden ölç. Tahmin
  42 CPU-saatinden belirgin şekilde farklıysa
  `docs/final_evaluation/README.md`'deki hesap tablosunu güncelle.
  Bütçe aşılıyorsa sırasıyla örnek sayısını, aday sorgu sayısını ve görev
  başına simüle edilen karar sayısını azalt.

  **Sonuç:** yaklaşık 37 CPU-saat ve tuning için 3 CPU-saat, toplam 40;
  ölçüm 15 süreç / 8 çekirdekte yapıldı. Bütçe aşılmıyor, kesinti
  gerekmedi. `docs/final_evaluation/README.md`'deki tablo güncellendi.

### Final testten sonra: H3 analizi

- [x] **8.** (`3baba24`, D47) Ana test C7'dir: B3'ün audit zamanını kendisinin seçmesi ile
  sabit takvim arasındaki fark. Dondururken belirlenen fiyat ayarında
  (q = 0.32, v = 0.32, altı senaryo birleşik; D43) bootstrap aralığı
  sıfırın altındaysa ve başarıda düşüş saptanmadıysa H3 desteklenir.

  C8 (sorgu planlama) ve C9 (ρ örnekleme ile ortalama) ikincil
  karşılaştırmalardır. Gate geçilemediyse C8 raporlanmaz.

  **Sonuç:** H3 desteklendi. C7 −0.23 [−0.36, −0.10], başarı farkı
  −0.001 [−0.006, +0.004]. Audit ucuzken (v = 0.08) C7 pozitif (+0.24,
  +0.45). C8 −1.93 ve −2.32, C9 sıfırı kapsıyor.
- [x] **9.** (`ae72bf2`; `failures.md`, `3baba24`) Raporun H3 bölümünü ve B3'ün hata analizini yaz: B3 hangi
  hücrelerde, neden kaybediyor; birkaç örnek görev.

---

## Alperen: H2, protokol ve istatistik

### 7-13 Aralık

- [x] **1.** (`b44ad65` seçenek, `11cf718` D42 sonuç) **Timeout duyarlılığı.** Development seed'lerinde, timeout
  cezası 5 ve 20 iken (şu an 10) B0-B2'yi koş. Bunun için protokolün
  `StreamSettings.timeout_penalty` alanını bir komut satırı seçeneği
  olarak aç. Sonuçların değişip değişmediğini kaydet. Furkan destek olur.

  **Sonuç:** kararlar değişmiyor; B0-B2 fiyat kullanmıyor. Tuning λ=20'de
  aynı. λ=5'te yalnızca q=0.16'da B2 penceresi 5'ten 20'ye çıkıyor. Hiçbir
  karşılaştırmanın işareti dönmüyor (D42).
- [x] **2.** (`11cf718`, D42) **C10 kontrolü.** C1 ve C4'ü Workload-Aware kuralıyla
  (`StreamSettings.rule = "balanced-2"`), development seed'lerinde koş.
  Final sürücüsü bu kontrolü kapsamıyor; ayrı bir koşu gerekiyor.

  **Sonuç:** `--rule balanced-2` ile koşuldu. Workload-Aware kuralı
  yaklaşık 10 kat yavaş olduğu için iki fiyat ayarında (v=0.08) ve seed
  0-9'da. Bu kuralda hiçbir karar güvenilirliğe bağlı değil: bütün
  yöntemler her başarısız modülü bir kez soruyor, yanlış cevabı hiç
  düzeltmiyor. C4/C5 tam 0. C1 −1.05 çıkıyor, ama yalnızca audit'ler
  zaman aşımına giden görevlerde başarısız execute'ların yerine adım
  harcadığı için. Ayrıntı D42'de; bu etkinin H1'e yansıması D43'te.

### 14-18 Aralık: dondurma

- [x] **3.** (`11cf718` D43, `6921766` D45-D46; ekip onayladı) Development sonuçlarına bakarak her hipotez için kriterin
  uygulanacağı fiyat ayarını (q, v) seç ve gerekçesiyle DECISIONS'a yaz.
  Ekip onaylamadan dondurma yapılmaz.

  **Sonuç:** H1 q = 0.32, v = 0.08; H2 q = 0.16, yükseliş; H3 q = 0.32,
  v = 0.32, altı senaryo birleşik. H1'in C1'i ve H2'nin sabit
  güvenilirlik koşulu 0.5 marjlı non-inferiority testi (D45, D46).
- [x] **4.** (`6921766`, D44) **Dondur.** Ayarları, commit'i ve seed'leri tek bir D kaydında
  topla. Kayıt D44'te; kod `d15e8e4`'te donduruldu. Kontrol listesi:
  - [x] Tüm testler geçiyor: 106 testin 105'i geçiyor.
    `test_modular_policy` bu makinede SCIP olmadığı için çalışmıyor; CI
    SCIP'i kuruyor.
  - [x] B3 ve fallback kararları "decided" (D38-D41).
  - [x] `PYTHONPATH=src python -m experiments.final_evaluation --smoke --workers 2 --output <boş-klasör>`
    hatasız bitiyor.
  - [x] Çalışma dizini temiz ve HEAD push edilmiş. Sürücü `--final`'da
    zaten bunu kontrol eder.

### 19-24 Aralık: final test

- [x] **5.** (`3e84497`, D44 koşu notu) Dondurulmuş commit'te final koşuyu başlat:
  `PYTHONPATH=src python -m experiments.final_evaluation --final --workers 8 --output experiments/results/final-step05`.
  - Süre yaklaşık 40 CPU-saat, yani 8 işçiyle 4-5 saat (D41). Makinenin bu
    süre boyunca açık kalacağından emin ol.
  - Koşuyu terminalden bağımsız başlat (örneğin `nohup`). Development
    koşularından biri, başlatan aracın süre sınırı yüzünden yarıda kaldı.
  - Sürücü yarıda kalan koşuyu devam ettiremez. Koşu yarıda kalırsa
    `tasks.csv`'ye bakmadan aynı commit'le yeni bir klasörde baştan başlat
    ve durumu DECISIONS'a yaz.
- [x] **6.** (`3baba24`; `tasks.csv` sıkıştırılmış olarak `tasks.csv.gz`) Çıktıları commit et: `manifest.json`, `comparisons.csv`,
  `summary.csv` ve, boyutu uygunsa, `tasks.csv`. Yer olarak
  `docs/final_evaluation/final/` öneriyorum. Koşuyu bir daha çalıştırma.
- [x] **7.** (`3baba24`, D47) **H2 analizi.** Ana test C6'dır: windowed B3 ile stationary
  B3, kontrollü koşuda, q = 0.16'da (D43, D46). H2 iki koşulla
  desteklenir:
  - yükselişten sonraki (görev 30-59) aralık sıfırın altında;
  - iki sabit güvenilirlik senaryosunda da aralığın üst ucu +0.5'in
    altında.

  Dört değişim senaryosundan birinde aralık sıfırın üstündeyse H2
  çürütülür.

  C4/C5 plug-in kontrolleridir, C10 ise ek kontroldür. Yol haritası
  toparlanma süresini de istiyor. Bu isteğe bağlı bir ek analiz olur ve
  `tasks.csv`'den hesaplanabilir.

  **Sonuç:** H2 çürütüldü. Yükselişten sonra C6 −0.12 [−0.20, −0.04],
  sabit senaryolarda üst uçlar +0.14 ve +0.05; ama 0.7'ye düşüşten sonra
  +0.31 [+0.04, +0.57]. Toparlanma süresi `failures.md`'de: windowed
  tahmin 6 görevde, stationary 29'dan fazla görevde toparlanıyor.
- [x] **8.** (taslak `227430e`, sonuçlarla `ae72bf2`; Alperen gözden geçirir) Raporun istatistik ve yöntem karşılaştırması bölümlerini yaz:
  bootstrap, eşleştirme, end-to-end ile kontrollü koşu farkı.

---

## Furkan: H1, simülatör ve altyapı

### 7-13 Aralık

- [x] **0.** (`4412a10`, D38) **Yedek modu şimdiden yaz (en acil iş, 13 Aralık'tan önce).**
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
- [x] **1.** (`b44ad65`, D42) **Label gap raporu.** Proposal label gap'i her ayarda
  raporlayacağını söylüyor. `protocol.label_selection` mevcut ama final
  sürücüsü onu çağırmıyor. Sürücüye ekle:
  - her yöntem, senaryo ve güvenilirlik seviyesi için
    `labels.csv`: audit edilen ve tüm cevaplardaki doğruluk;
  - bir test.

  Aynı raporu development verisinde de üret.
- [x] **2.** (`11cf718`, D42) Alperen'e timeout duyarlılığında destek ol (madde A1).
- [x] **3.** (`6921766`) D35 için ekip onayını al ve "decided" yap. Ekip 17 Aralık'ta onayladı.
- [ ] **4.** (İsteğe bağlı; mypy ve pylint `fb3947d`'de bitti, kalan iki madde kimlik bilgisi ve ekip kararı istiyor) CI:
  - `gh auth login`;
  - `experiments/final_evaluation.py`'deki 2 mypy hatasını ve kendi
    dosyalarımızdaki pylint uyarılarını düzelt;
  - ekip isterse fork'ta GitHub Actions'ı aç (şu an kapalı, hiç koşu yok).

### 14-18 Aralık

- [x] **5.** (`d15e8e4`, D44) Dondurma kaydını gözden geçir. Sızıntı testlerinin
  (`tests/test_task_stream.py`, V8/V9) dondurulan commit'te geçtiğini
  doğrula. Geçiyorlar.

### Final testten sonra: H1 analizi

- [x] **6.** (`3baba24`, D47) H1'in testleri C1-C3, q = 0.32, v = 0.08'de (D43, D45). H1
  iki koşulla desteklenir:
  - en az bir senaryoda B1, değeri tuned B0'dan farklı, 1.0 olmayan ve
    gerçek güvenilirlikten en fazla 0.20 uzak bir B0'dan anlamlı olarak
    ucuz (C2);
  - her senaryoda C1 `beyond_audit_cost` aralığının üst ucu +0.5'in
    altında. Bu metrik audit fiyatını çıkarır, zaman aşımına giden
    görevlerdeki audit adımlarını başarısız execute sayar.

  Bir senaryoda alt uç +0.5'in üstündeyse ya da hiçbir uygun C2 sıfırın
  altında değilse H1 çürütülür. Proposal'ın marjsız okuması
  (`non_audit_cost`) da betimleme olarak raporlanır.

  C3 en iyi B0 ve oracle ile karşılaştırmadır. Başarı ve sorgu sayısını da
  raporla.

  **Sonuç:** H1 desteklendi. C2 altı senaryonun hepsinde sıfırın altında
  (beşinde B0(0.7), sabit 0.7'de B0(0.6)); C1'in en büyük üst ucu +0.38.
  Birleşik C1 +0.05 [−0.01, +0.12]: B1 doğru değerden ucuz değil.
- [x] **7.** (`227430e`, `report/Report.tex` taslak) Raporun giriş, ilgili çalışmalar, yöntem ve reprodüksiyon
  bölümlerini proposal'dan uyarlayarak yaz.

---

## Herkes: 25-30 Aralık

- [x] (`3baba24`, `ae72bf2`) Hata analizi. Herkes kendi yöntemi için yazar: nerede kaybediyor,
  neden, örnek görevler. Hepsi `docs/final_evaluation/final/analysis/failures.md`'de
  ve raporun "Failure Analysis" bölümünde; sahipler kendi kısmını okur.
- [x] (`ae72bf2`) Rapor:
  - Herkes kendi hipotezinin sonuç bölümünü yazar.
  - Ortak figürler:
    - senaryo ve fiyat ayarı başına maliyet/görev;
    - C1-C9 farklarının aralıklarıyla birlikte tek bir grafikte gösterimi.
  - Bir kişi bütün metni tek dil ve stil için okur.
- [x] (D49) 25 Aralık'taki değerlendirmeye göre düzeltmeler. H1'in abstract'taki
  kapsamı, ufuk cümlesi ve B3'ün üstünlüğünün nedeni raporda ve slaytlarda
  düzeltildi. B3'ün 5 ve 20 cezalarıyla koşulmadığı ve belief'in hangi
  sinyalleri kullanmadığı da yazıldı.
  - [x] Ekip bu dosyadaki iş bölümünü onayladı (25 Aralık).
  - [x] "Individual Contributions" bölümü rapora girdi, PDF yeniden derlendi
    (kaynakçayla 12 sayfa), D49 "decided" oldu.
- Sunum. Herkes kendi bölümünü sunar ama bütün tasarımı anlatabilmelidir.
  - [x] Slaytlar: 20 ana ve 3 yedek slayt, Claude artifact'i (Furkan
    paylaşır). Konuşmacı notları kimin sunacağını yazar.
  - [x] Sunum tam 10 slayt (D55). Sıra: Furkan 1-3, Alperen 4-6, İbrahim
    7-10. 12 yedek slayt ayrı dosyada: `slides/YZV406E_Backup_Slides.pdf`.
  - [x] Canlı demo (D48, `ef14936`): `demo/README.md`'deki komutlarla açılır, üç
    dakikalık akış da orada. Provadan önce `python -m demo` bir kez
    çalıştırılır.
  - [ ] En az bir prova, demo dahil.

## Bilinmeyenler

Öğrenince buraya yazın:

- Final raporunun formatı, sayfa sınırı ve teslim tarihi.
- Sunumun tarihi ve süresi.
- Revize proposal'ın teslim edilip edilmediği ve son teslim tarihi.
