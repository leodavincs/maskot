<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/maskot-lockup-dark.svg">
    <img src="docs/assets/maskot-lockup-light.svg" alt="maskot" width="300">
  </picture>
</p>

# maskot

[English](README.md) | **Türkçe**

Düz çizilmiş 2D bir maskotu, elinizdeki sıradan poz PNG'lerinden konuşturur ve ekranda yerden yere taşır.
Kemik kurmak yok, render sırasında yapay zeka üretimi yok, yeni çizim yok. Karakterinizin birkaç pozunu
getirirsiniz, baş ve ağız yerini bir kez işaretlersiniz, küçük bir plan dosyası yazarsınız (ya da bir kod
ajanına yazdırırsınız) ve saniyeler içinde video alırsınız.

- **Kukla değil, poz.** Her çekimde bir ya da birkaç poz, ekranda adı konmuş bir yerde durur. Geçişler sert
  kesmedir, anlatım videolarındaki gibi: içerik sağdayken maskot solda belirir, vurgu için yakın çekime
  atlar, içerik bütün ekranı isteyince köşeye çekilir.
- **Kelime saatlerinden dudak senkronu.** Türkçe harf kuralları hazır gelir: ağız heceden heceye hareket
  eder, küçük açılır, b, p, m harflerinde dudaklar kapanır. Başka dillerde ağız yalnızca ses yüksekliğini
  izler, bunun için hiçbir modele gerek yoktur.
- **İki ağız kipi.** Kodla çizilen ağız (renk, çizgi kalınlığı ve boyut sizin) ya da kendi ağız resimleriniz.
- **Her kurgu programına uyan çıktı.** `.mov` (ProRes 4444) ve `.webm` (VP9) saydamlığı korur; `.mp4` bir renk
  ya da resim zeminin üstüne çıkar. Ses isteğe bağlı.

![Örnek maskot Leo konuşuyor ve poz değiştiriyor](docs/leo.gif)

## Bir dakikada ilk sonuç

Python 3.10 ya da üstü ve PATH üzerinde [ffmpeg](https://ffmpeg.org/) gerekir.

```sh
pip install .
maskot doctor                                    # ffmpeg ve kodlayıcıları denetler
maskot render examples/blob/plan.json -o blob.mp4
```

Sonra gerçeğini deneyin: çizilmiş gerçek bir karakter ve gerçek bir ses (28 saniye, Türkçe):

```sh
maskot render examples/leo/plan.json -o leo.mp4
```

`examples/leo/` yazarın kanalının maskotu Leo'dur: 16 poz, bir ses parçası, kelime zamanlamaları ve bir plan.
`mascot.json` içindeki işaretler `maskot mark --auto` ile çıktı, elle düzeltilmedi. Leo'nun çizimleri ve ses
parçası MIT lisansı altında **değildir**: aracın çalıştığını görmeniz için buradadır, yeniden kullanım için
değil (bkz. `examples/leo/README.md`).

`examples/blob/` tamamen kodla çizilmiş küçük bir maskottur (`examples/make_blob.py`). Yanında 6 saniyelik
yapay bir "konuşma" sesi ve sol, yakın çekim, köşe ve üçlü yerleşimleri kullanan bir plan vardır.

## Kendi maskotunuz, üç adımda

```
benim-maskotum/
  poses/*.png        saydam PNG'ler, her poza bir dosya (neutral.png, point.png, think.png ...)
  mouths/*.png       isteğe bağlı: rest a i o u m, "images" ağız kipi için
  mascot.json        `maskot mark` yazar
```

**1. İşaretle.** `maskot mark benim-maskotum` yerel bir sayfa açar (yalnızca 127.0.0.1). Her pozda başın
çevresine bir kutu sürükleyin, sonra ağzın iki köşesine tıklayın. Her değişiklik anında kaydedilir. Ağzı açık
çizilmiş pozlarda "always draw" kutusunu işaretleyin. `--auto` önce baş ve ağzı kendisi bulur, siz yalnızca
onaylarsınız; `--no-open` tarayıcı açmadan adresi yazar. Ardından `maskot check benim-maskotum` bir
`check.png` yazar: her pozdaki işaretler ve altı ağız biçimi tek resimde, ağzın yerine oturup oturmadığını
görürsünüz.

**2. İlk sonuç.** `maskot say benim-maskotum ses.wav` tek bir pozu sesinizle konuşturur.
Daha iyi dudak senkronu için kelime zamanlamalarını ekleyin: `maskot words ses.wav -o words.json` (bunun için
`pip install faster-whisper`, Apple Silicon'da `mlx-whisper` gerekir), sonra
`maskot say benim-maskotum ses.wav --words words.json`.

**3. Planla ve çıkar.** `plan.json` dosyasını yazın ya da metninizi
[`skills/maskot/SKILL.md`](skills/maskot/SKILL.md) ile birlikte bir kod ajanına verin; sahneleme kuralları
oradadır. Sonra:

```sh
maskot render plan.json -o out.mov --background transparent   # saydam, kurgu programınız için
maskot render plan.json -o out.mp4       # planın zemini üstünde
maskot render plan.json -o part.mp4 --from 12 --to 20 --no-audio
```

## plan.json

Örnek ve alanların tam açıklaması İngilizce [README.md](README.md) içindedir. Kısaca:

- Yollar plan dosyasına göredir. `words` ve `background` isteğe bağlıdır; `audio` yoksa `duration` verin.
- Bir çekim bir sonrakine kadar sürer. İlk çekimden önce ve maskotsuz bir çekimde kare boştur.
- `layout` ya bir addır (`maskot layouts` hepsini listeler) ya da 1920x1080 karede başın merkezi için
  `[x, y, ölçek, eğim]`. Konumlar çıktının genişliğine ve yüksekliğine uyar, ama maskotun boyu bu iki
  oranın küçüğüyle ölçeklenir; bu yüzden dikey boyutlarda (1080x1920) daha küçük çıkar. Orada boyunu
  ayarlamak için açık `[x, y, ölçek, eğim]` yerleşimlerini kullanın. Ölçek 1, 1920x1080 karede başı 383
  piksel genişlikte çizer; eğim saat yönünün tersine derecedir.
- `delay` bir kopyanın kesmeden biraz sonra gelmesini sağlar, `mute` o kopyanın ağzını kıpırdatmaz, bir
  girişteki `mascot` aynı plana ikinci bir karakter koyar.

## Ağzın görünüşü

`mascot.json` içindeki `style` bölümü çizilen ağzı ayarlar: `line_color`, `line_width` (ağız yarı
genişliğinin oranı), `inside_color`, `tongue_color`, `teeth_color`, `size`. Çizmeden önce pozun kendi ağzı,
çevresinden alınan ten rengiyle örtülür. `"mouth_mode": "images"` yazarsanız onun yerine
`mouths/rest.png`, `a.png`, `i.png`, `o.png`, `u.png`, `m.png` kullanılır: hepsini aynı tuval boyutunda,
ağız ortada olacak biçimde çizin; tuvalin genişliği işaretlenen ağız genişliğine ölçeklenir.

## Tek bir resimden poz üretmek

1. Karakterinizin temiz bir önden görünüşüyle başlayın: düz renkler, belirgin dış çizgi, kapalı ağız.
2. Bir görsel modelinden aynı karakteri başka bir pozda isteyin ("aynı karakter, aynı düz çizim tarzı, aynı
   renkler ve çizgi kalınlığı, sade zemin, sağı gösteriyor"). 5 ile 10 arası poz yeter: neutral, point,
   think, shrug, cheer ve konunuza uyan birkaç tane.
3. Zemini silin, her birini pozun adıyla saydam PNG olarak kaydedin.
4. Yüzü sade ve önden tutun. Kapalı, sade bir ağzı değiştirmek en kolayıdır; ağzı açık çizilmiş bir poz da
   "always draw" ile çalışır.

## Diller

Dudak senkronu kuralları `maskot/rules/` altındadır. Bir dil modülü tek bir işlev ister:
`word_shapes(kelime)`, her seslendirilen harf için `(ağırlık, biçim, yükseklik)` döndürür;
`maskot.rules.register("xx", modul)` ile eklenir. Türkçe hazır gelir. Planın `lang` değeri için kural
yoksa ağız yalnızca ses yüksekliğini izler.

## Sınırlar

- En iyi sonuç düz, sade yüzlerde alınır. Eski ağız ten rengi bir yamayla gizlenir; ağız çevresinde renk
  geçişi ya da doku varsa yama belli olur.
- Ağız düz çizilir, eğik ağız köşelerini izlemez. Profilden çizilmiş bir poz tuhaf görünür.
- Ara kare yok, göz kırpma yok; bir çekim içinde sesle gelen küçük bir baş sallanması dışında hareket yok.
- Plan başına tek ses: sesi kapatılmamış her kopya aynı sesi konuşur.

## Geliştirme

```sh
python -m pytest            # ffmpeg yoksa ona ihtiyaç duyan testler atlanır
python examples/make_blob.py
```

Ayrıntılar için [CONTRIBUTING.md](CONTRIBUTING.md) ve [AGENTS.md](AGENTS.md).

Kod MIT lisansı altındadır. `examples/leo/` içindeki Leo çizimleri ve ses parçası ile `docs/leo.gif` bu
lisansın dışındadır: bkz. [NOTICE](NOTICE).
