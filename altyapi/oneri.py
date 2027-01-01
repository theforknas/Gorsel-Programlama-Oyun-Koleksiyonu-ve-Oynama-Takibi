class OneriYoneticisi:
    """Ön rapordaki akıllı öneri: 'Oynanacak' oyunlar arasından, kullanıcının
    yüksek puan verdiği tür ve platformlara en uygun olanı önerir."""

    BEGENI_SINIRI = 7   # ortalaması 7 ve üstü olan tür/platform "beğenilen" sayılır
    DUSUK_SINIRI = 5    # ortalaması 5'in altında olan tür "pek sevilmeyen" sayılır

    # Gerekçe cümleleri. Her durum için birkaç tane var; listedeki oyunlara sırayla
    # dağıtılır, böylece "Farklı Bir Oyun Öner"e basınca hep aynı kalıp çıkmaz.
    TUR_BEGENILEN = (
        "{tur} türüne ortalama {ortalama} veriyorsun, bu da o türden.",
        "{oyun} oyununa {puan} vermiştin; bu da {tur} türünde.",
        "{tur} oyunlarını seviyorsun (ortalaman {ortalama}), sırada bu olabilir.",
    )
    TUR_ORTA = (
        "{tur} türüne ortalama {ortalama} veriyorsun, bu oyun ortalamayı yükseltebilir.",
        "{tur} türüne puanların orta seviyede ({ortalama}), bir şans vermeye değer.",
    )
    TUR_DUSUK = (
        "{tur} türüne genelde düşük puan veriyorsun ({ortalama}), belki bu fikrini değiştirir.",
        "{tur} pek senlik görünmüyor (ortalaman {ortalama}) ama listende bekliyor.",
    )
    TUR_YENI = (
        "{tur} türünde henüz puanladığın oyun yok, değişiklik olur.",
        "Puanladığın ilk {tur} oyunu bu olabilir, yeni bir tür denemek istersen ideal.",
    )
    PLATFORM_BEGENILEN = (
        "{platform} oyunlarına ortalama {ortalama} puan veriyorsun.",
        "{platform} platformunda puanların yüksek: ortalama {ortalama}.",
    )

    def __init__(self, db):
        self.db = db
        self.oneriler = []   # [(ad, platform, sebep), ...] en uygun olan başta
        self.sira = 0        # şu an gösterilen önerinin indeksi

    @staticmethod
    def turlere_ayir(tur):
        """'Macera, RPG' -> ['Macera', 'RPG']"""
        return [parca.strip() for parca in (tur or "").split(",") if parca.strip()]

    @staticmethod
    def ortalamalari_hesapla(ciftler):
        """[(anahtar, puan), ...] -> {anahtar: ortalama puan}"""
        toplamlar = {}   # anahtar -> [puan toplamı, oyun sayısı]
        for anahtar, puan in ciftler:
            if anahtar not in toplamlar:
                toplamlar[anahtar] = [0, 0]
            toplamlar[anahtar][0] += puan
            toplamlar[anahtar][1] += 1
        return {anahtar: toplam / adet for anahtar, (toplam, adet) in toplamlar.items()}

    def yenile(self):
        """Veritabanındaki güncel puanlara göre öneri listesini baştan oluşturur."""
        puanlilar = self.db.puanli_oyunlari_getir()   # [(ad, tur, platform, puan), ...]

        # Hangi türe / platforma ortalama kaç puan verilmiş?
        # İki türlü oyunun puanı iki türe de sayılır; lower(): "RPG" ile "rpg" aynı tür olsun
        tur_puanlari = []
        en_iyi_oyunlar = {}   # tür -> (oyun adı, puan): o türde en yüksek puan verilen oyun
        for ad, tur, platform, puan in puanlilar:
            for parca in self.turlere_ayir(tur):
                anahtar = parca.lower()
                tur_puanlari.append((anahtar, puan))
                if anahtar not in en_iyi_oyunlar or puan > en_iyi_oyunlar[anahtar][1]:
                    en_iyi_oyunlar[anahtar] = (ad, puan)
        tur_ortalamalari = self.ortalamalari_hesapla(tur_puanlari)
        platform_ortalamalari = self.ortalamalari_hesapla(
            [(platform, puan) for ad, tur, platform, puan in puanlilar])

        adaylar = []
        for ad, tur, platform in self.db.oynanacaklari_getir():
            # Oyunun puanlanmış türleri: [(tür, ortalama), ...]
            turler = [(parca, tur_ortalamalari[parca.lower()]) for parca in self.turlere_ayir(tur)
                      if parca.lower() in tur_ortalamalari]
            # Hiç puan verilmemiş tür/platform 0 katkı yapar
            tur_puani = sum(ortalama for _, ortalama in turler) / len(turler) if turler else 0
            platform_puani = platform_ortalamalari.get(platform, 0)
            adaylar.append((tur_puani + platform_puani, ad, tur, platform, turler, platform_puani))

        # Skoru yüksek olan başa; eşitlikte önce eklenen önde kalır
        adaylar.sort(key=lambda aday: aday[0], reverse=True)

        self.oneriler = []
        for sira, (skor, ad, tur, platform, turler, platform_puani) in enumerate(adaylar):
            cumleler = [self.tur_cumlesi(sira, tur, turler, en_iyi_oyunlar),
                        self.platform_cumlesi(sira, platform, platform_puani)]
            sebep = " ".join(cumle for cumle in cumleler if cumle)
            self.oneriler.append((ad, platform, sebep or "Listende sıradaki seçenek bu."))
        self.sira = 0

    @staticmethod
    def puan_yazisi(puan):
        # f"{x:.1f}" noktalı yazar; uygulamanın geri kalanı gibi virgüle çeviriyoruz
        return f"{puan:.1f}".replace(".", ",")

    def tur_cumlesi(self, sira, tur, turler, en_iyi_oyunlar):
        """Oyunun türüne göre uygun cümleyi seçip içini gerçek puanlarla doldurur."""
        if not turler:
            parcalar = self.turlere_ayir(tur)
            if not parcalar:
                return ""   # tür girilmemiş
            return self.TUR_YENI[sira % len(self.TUR_YENI)].format(tur=parcalar[0])

        # Oyunun türleri arasından en çok beğenileni anlat
        en_iyi_tur, ortalama = max(turler, key=lambda cift: cift[1])
        if ortalama >= self.BEGENI_SINIRI:
            cumleler = self.TUR_BEGENILEN
        elif ortalama >= self.DUSUK_SINIRI:
            cumleler = self.TUR_ORTA
        else:
            cumleler = self.TUR_DUSUK

        oyun, puan = en_iyi_oyunlar[en_iyi_tur.lower()]
        # sira % uzunluk: cümleler bitince baştan başlar
        return cumleler[sira % len(cumleler)].format(
            tur=en_iyi_tur, ortalama=self.puan_yazisi(ortalama), oyun=oyun, puan=puan)

    def platform_cumlesi(self, sira, platform, platform_puani):
        """Platform sadece beğeniliyorsa gerekçeye eklenir."""
        if platform_puani < self.BEGENI_SINIRI:
            return ""
        return self.PLATFORM_BEGENILEN[sira % len(self.PLATFORM_BEGENILEN)].format(
            platform=platform, ortalama=self.puan_yazisi(platform_puani))

    def simdiki(self):
        """(ad, platform, sebep) ya da hiç 'Oynanacak' oyun yoksa None."""
        if not self.oneriler:
            return None
        return self.oneriler[self.sira]

    def sonraki(self):
        """'Başka Öner': sıradaki seçeneğe geç, listenin sonundaysa başa dön."""
        if self.oneriler:
            self.sira = (self.sira + 1) % len(self.oneriler)

    def adet(self):
        return len(self.oneriler)
