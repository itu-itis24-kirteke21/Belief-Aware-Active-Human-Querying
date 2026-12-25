# Bireysel katkılar: rapora girecek bölümün taslağı (D49)

Gelen değerlendirme, kurs yönergesine göre her üyenin katkısının raporda
yazılması gerektiğini söylüyor. Raporda şu an yalnızca hipotez başına bir
sahip var. Aşağıdaki taslak yalnızca kayıtlardaki bilgiye dayanıyor:
TASKS.md, docs/DECISIONS.md, git geçmişi ve slayt notları. Git dışında
yapılan işler (tasarım, inceleme, analiz, yazım) bu kayıtlarda görünmüyor.

**Herkes kendi paragrafını düzeltsin.** Köşeli parantezli yerleri
doldurun, yanlış olanı silin. Bölüm rapora ancak üçünüz onayladıktan sonra
girecek (Reproducibility'den önce, yaklaşık 10 satır).

Git'te `f787f44..project` arasında 58 commit var: 50'si Furkan'ın (46'sı
`itu-itis24-kirteke21`, 4'ü `FK484K3`), 5'i Alperen'in, 3'ü İbrahim'in.
5 Aralık'tan sonraki bütün commit'ler Furkan'ın hesabından. TASKS.md'ye
göre bunların bir kısmı İbrahim'in (I1-I9) ve Alperen'in (A1-A8)
maddeleri. Bölüm bu durumu açıklamalı. Bir değerlendirici git'e bakarsa
yazılanla çelişki görmemeli.

## Önerilen bölüm (İngilizce, rapor için)

```latex
\section{Individual Contributions}
All three members took part in the design decisions, which are recorded
with their owners and dates in \texttt{docs/DECISIONS.md}[, and each member
read and corrected their own sections of this report: only once true]. [How the work was
split in practice, e.g. who wrote the code after 5 December and why most
commits come from one account.]

\textbf{\.{I}brahim Bancar} wrote the first belief-aware rollout planner
and the frozen evaluation used in the proposal, and owned the planner and
H3. [His part in the B3 repair, the gate (D39), the horizon and prior tests
(D40), the CPU measurement (D41), the H3 analysis and the H3 section.] He
confirmed the H3 criterion, the gate and the fallback (D32), the planner
correction D36 and the fallback mode (D38), and presents the methods,
rollout, repair, H3, failures and lessons slides.

\textbf{Furkan K\i{}rteke} ran the reference reproduction and the
fixed-confidence pilot (step 01), wrote the simulator rules (step 02,
D16--D19), the audit-only fallback (D38), the label-gap report and H1's
tests and analysis, and drafted the introduction, related work, method
and reproduction sections. [His part in the work committed from his account
after 5 December: the B3 repair, the final run's outputs and analysis
scripts, the report's results.] He built the live demo (D48) and the
slides, and presents the opening, question, H1 and conclusion slides.

\textbf{Alperen Sa\u{g}lam} implemented the baselines B0--B2 and the
evaluation protocol (step 03, D20--D30) and owned H2 and the statistics.
[His part in the timeout sensitivity and the Workload-Aware control (D42),
the criteria (D43, D45, D46), the freeze (D44), the final run (D44), the H2
analysis and the statistics and method-comparison sections.] He presents
the simulator, belief, design, scenarios, tests, overview, H2 and
comparison slides.
```

## Kayıtlarda ne var (taslağın dayanağı)

### İbrahim
- Git (3 commit, 4-5 Aralık): `2b6e69e` ilk belief-aware rollout, frozen
  evaluation ve revize proposal; `31d6492` held-out değerlendirme
  özetleri; `f3e8d69` proposal'ın teslim sürümü.
- TASKS.md'de sahibi olduğu maddeler: I1-I2 B3'ün hatalarının incelenmesi
  ve onarımı (`b44ad65`), I3-I4 gate ve fallback kararı (`d13f71d`, D39),
  I6 ufuk ve prior testleri (`1f7e82f`, `b9ed8b9`, D40), I7 CPU ölçümü
  (`11cf718`, D41), I8 H3 analizi (`3baba24`, D47), I9 H3 bölümü ve B3 hata
  analizi (`ae72bf2`). Bu commit'lerin hepsi Furkan'ın hesabından.
- DECISIONS.md: H3 ifadesini, kriterini, gate'i ve fallback'i onayladı
  (D32); planlayıcı düzeltmesini (D36), proposal'ın ikinci değerlendirmeye
  cevabını (D37) ve fallback modunu (D38) onayladı.
- Slaytlar: methods, rollout, repair, h3, failures, lessons.

### Furkan
- Roadmap adım 01 (referans deney ve sabit güvenle pilot) ve adım 02
  (simülatör kuralları, D16-D19; DECISIONS'a göre ekip inceledi).
- Proposal'ın plan olarak yeniden yazılması (D31-D37), fallback modu F0
  (`4412a10`, D38), label gap raporu F1 (D42), H1'in testleri ve analizi
  F6 (D45, D47), raporun giriş, ilgili çalışmalar, yöntem ve reprodüksiyon
  taslağı F7 (`227430e`), canlı demo (D48), slaytlar (Claude artifact'i).
- Git: 50 commit; yukarıdaki maddelere ek olarak İbrahim'in ve Alperen'in
  maddelerinin commit'leri.
- Slaytlar: cover, problem, reference, question, h1, conclusion.

### Alperen
- Git (5 commit, 4 Aralık): `39c1790` B0-B2 ve değerlendirme protokolü,
  `a0bac2c` adım 03 pilot sonuçları, `35fca21` audit kaydı seçimi (D28),
  `f0dd507` adım 03 kararları (D29), `5b57938` proposal güncellemesi (D30).
- DECISIONS.md: D20-D30'un sahibi; D28'i kendisi karara bağladı.
- TASKS.md'de sahibi olduğu maddeler: A1 timeout duyarlılığı, A2 C10
  kontrolü (`11cf718`, D42), A3 kriterler (D43, D45, D46), A4 dondurma
  (`6921766`, D44), A5-A6 final koşu ve çıktılar (`3e84497`, `3baba24`),
  A7 H2 analizi (D47), A8 istatistik ve yöntem karşılaştırma bölümleri
  (`227430e`, `ae72bf2`). Bu commit'lerin hepsi Furkan'ın hesabından.
  D44'ün koşu notu final koşuyu kimin başlattığını yazmıyor.
- Slaytlar: simulator, belief, design, scenarios, tests, overview, h2,
  contrasts.

## Her üyeye sorular
- **İbrahim:** I1-I9'da neyi sen yaptın (inceleme, tasarım, kod, analiz,
  yazım)? Commit'ler neden Furkan'ın hesabından?
- **Alperen:** A1-A8'de neyi sen yaptın? Final koşuyu kim başlattı?
- **Furkan:** İbrahim'in ve Alperen'in maddelerinde senin payın ne?
