class OneriYoneticisi:
    """Ön rapordaki akıllı öneri: 'Oynanacak' oyunlar arasından, kullanıcının
    yüksek puan verdiği tür ve platformlara en uygun olanı önerir."""

    def __init__(self, db):
        self.db = db
        self.oneriler = []   # [(ad, platform, sebep), ...] en uygun olan başta
        self.sira = 0        # şu an gösterilen önerinin indeksi

    @staticmethod
    def tur_anahtari(tur):
        # "RPG", "Rpg", " rpg " aynı tür sayılsın
        return (tur or "").strip().lower()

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
        puanlilar = self.db.puanli_oyunlari_getir()   # [(tur, platform, puan), ...]

        # Hangi türe / platforma ortalama kaç puan verilmiş?
        tur_ortalamalari = self.ortalamalari_hesapla(
            [(self.tur_anahtari(tur), puan) for tur, platform, puan in puanlilar
             if self.tur_anahtari(tur)])   # türü boş olanları saymıyoruz
        platform_ortalamalari = self.ortalamalari_hesapla(
            [(platform, puan) for tur, platform, puan in puanlilar])

        adaylar = []
        for ad, tur, platform in self.db.oynanacaklari_getir():
            # Hiç puan verilmemiş tür/platform 0 katkı yapar
            tur_puani = tur_ortalamalari.get(self.tur_anahtari(tur), 0)
            platform_puani = platform_ortalamalari.get(platform, 0)
            skor = tur_puani + platform_puani
            sebep = self.sebep_yaz(tur, tur_puani, platform, platform_puani)
            adaylar.append((skor, ad, platform, sebep))

        # Skoru yüksek olan başa; eşitlikte önce eklenen önde kalır
        adaylar.sort(key=lambda aday: aday[0], reverse=True)
        self.oneriler = [(ad, platform, sebep) for skor, ad, platform, sebep in adaylar]
        self.sira = 0

    @staticmethod
    def sebep_yaz(tur, tur_puani, platform, platform_puani):
        """Kullanıcıya bu oyunun neden önerildiğini anlatan kısa metin.
        Skora düşük puanlar da girer ama gerekçede sadece beğenilenler gösterilir."""
        BEGENI_SINIRI = 7   # ortalaması 7 ve üstü olan tür/platform "beğenilen" sayılır
        parcalar = []
        # f"{x:.1f}" noktalı yazar; uygulamanın geri kalanı gibi virgüle çeviriyoruz
        if tur_puani >= BEGENI_SINIRI:
            puan = f"{tur_puani:.1f}".replace(".", ",")
            parcalar.append(f"{tur} türüne ortalama {puan} puan veriyorsun")
        if platform_puani >= BEGENI_SINIRI:
            puan = f"{platform_puani:.1f}".replace(".", ",")
            parcalar.append(f"{platform} oyunlarına ortalama {puan} puan veriyorsun")
        if not parcalar:
            return "Beğendiğin tür ve platformlarla pek eşleşmiyor ama listende sıradaki seçenek bu."
        return " ve ".join(parcalar).capitalize() + "."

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