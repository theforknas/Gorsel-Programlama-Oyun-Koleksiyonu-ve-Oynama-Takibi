class Oyun:
    # Ön rapordaki sabit listeler
    PLATFORMLAR = ("PC", "PlayStation", "Xbox", "Switch", "Mobil")
    DURUMLAR = ("Oynanacak", "Oynanıyor", "Tamamlandı")

    def __init__(self, ad, platform, tur="", cikis_yili=None, sure=0, puan=None,
                 durum="Oynanacak", kapak_url=None):
        self.ad = ad
        self.platform = platform
        self.tur = tur
        self.cikis_yili = cikis_yili
        self.sure = sure
        self.puan = puan            # 1-10 arası, henüz puanlanmadıysa None
        self.durum = durum
        self.kapak_url = kapak_url

    def hatalari_bul(self):
        """Geçersiz değerleri kontrol eder; hata mesajlarını liste olarak döndürür."""
        hatalar = []
        if not self.ad or not self.ad.strip():
            hatalar.append("Oyun adı boş bırakılamaz.")
        if self.platform not in self.PLATFORMLAR:
            hatalar.append("Geçersiz platform seçildi.")
        if self.sure is None or self.sure < 0:
            hatalar.append("Oynama süresi negatif olamaz.")
        if self.puan is not None and not (1 <= self.puan <= 10):
            hatalar.append("Puan 1 ile 10 arasında olmalıdır.")
        if self.durum not in self.DURUMLAR:
            hatalar.append("Geçersiz durum seçildi.")
        return hatalar

    def gecerli_mi(self):
        return len(self.hatalari_bul()) == 0

    def bilgileri_goster(self):
        puan_metni = self.puan if self.puan is not None else "-"
        return (f"{self.ad} [{self.platform}] - Tür: {self.tur} - Durum: {self.durum} "
                f"({self.sure} saat) Puan: {puan_metni}/10")






