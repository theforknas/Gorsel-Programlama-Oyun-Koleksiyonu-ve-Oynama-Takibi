import requests


class OyunApiHatasi(Exception):
    """API'ye ulaşılamadığında fırlatılır; mesajı kullanıcıya gösterilecek kadar anlaşılırdır."""


class OyunApiServisi:
    """Ön rapordaki OyunApiServisi: oyun adına göre RAWG'dan tür, çıkış yılı ve kapak getirir."""

    ADRES = "https://api.rawg.io/api/games"

    # RAWG türleri İngilizce geliyor; uygulama Türkçe olduğu için çeviriyoruz.
    # Listede olmayan bir tür gelirse olduğu gibi kalır.
    TUR_CEVIRILERI = {
        "Action": "Aksiyon",
        "Adventure": "Macera",
        "RPG": "RPG",
        "Shooter": "Nişancı",
        "Strategy": "Strateji",
        "Puzzle": "Bulmaca",
        "Racing": "Yarış",
        "Sports": "Spor",
        "Simulation": "Simülasyon",
        "Platformer": "Platform",
        "Fighting": "Dövüş",
        "Indie": "Bağımsız",
        "Casual": "Gündelik",
        "Arcade": "Arcade",
        "Family": "Aile",
        "Board Games": "Kutu Oyunu",
        "Card": "Kart",
        "Educational": "Eğitim",
        "Massively Multiplayer": "MMO",
    }

    def __init__(self, anahtar, zaman_asimi=8):
        self.anahtar = anahtar
        self.zaman_asimi = zaman_asimi   # saniye; internet yavaşsa sonsuza kadar beklemesin

    def oyun_ara(self, ad):
        """Oyunu adına göre arar.
        Bulursa {"ad", "tur", "cikis_yili", "kapak_url"} sözlüğü, bulamazsa None döndürür.
        İnternet / anahtar / sunucu sorununda OyunApiHatasi fırlatır."""
        if not self.anahtar:
            raise OyunApiHatasi("RAWG API anahtarı ayarlanmamış (ayarlar.py).")

        # Adresin sonuna ?key=...&search=...&page_size=1 olarak eklenir
        parametreler = {
            "key": self.anahtar,
            "search": ad,
            "search_precise": "true",   # ada daha yakın sonuçlar
            "page_size": 1,             # sadece en uygun sonucu istiyoruz
        }

        try:
            cevap = requests.get(self.ADRES, params=parametreler, timeout=self.zaman_asimi)
        except requests.exceptions.Timeout:
            raise OyunApiHatasi("RAWG zamanında yanıt vermedi.")
        except requests.exceptions.ConnectionError:
            raise OyunApiHatasi("İnternet bağlantısı yok ya da RAWG'a ulaşılamıyor.")

        # HTTP durum kodu: 200 = başarılı, 401/403 = anahtar sorunu, diğerleri = sunucu sorunu
        if cevap.status_code in (401, 403):
            raise OyunApiHatasi("RAWG API anahtarı geçersiz.")
        if cevap.status_code != 200:
            raise OyunApiHatasi(f"RAWG bir hata döndürdü (kod {cevap.status_code}).")

        try:
            sonuclar = cevap.json().get("results", [])
        except ValueError:   # cevap JSON değilse
            raise OyunApiHatasi("RAWG'dan anlaşılamayan bir cevap geldi.")

        if not sonuclar:
            return None
        return self.oyunu_donustur(sonuclar[0])

    def oyunu_donustur(self, oyun):
        """RAWG'nin JSON'undaki bir oyunu uygulamanın kullandığı sözlüğe çevirir."""
        turler = [self.TUR_CEVIRILERI.get(tur["name"], tur["name"])
                  for tur in oyun.get("genres", [])]

        tarih = oyun.get("released")   # "2019-10-31" gibi; bilinmiyorsa None
        cikis_yili = int(tarih[:4]) if tarih else None

        return {
            "ad": oyun.get("name", ""),
            "tur": ", ".join(turler[:2]),   # en fazla 2 tür: "Aksiyon, RPG"
            "cikis_yili": cikis_yili,
            "kapak_url": oyun.get("background_image"),
        }

    def kapak_indir(self, url):
        """Kapak resminin baytlarını döndürür; indirilemezse None (kapak zorunlu değil)."""
        if not url:
            return None

        # RAWG resimleri çok büyük; önce küçültülmüş halini, olmazsa orijinalini dene
        adresler = [url.replace("/media/games/", "/media/resize/640/-/games/"), url]
        for adres in dict.fromkeys(adresler):   # aynı adresi iki kez denemesin
            try:
                cevap = requests.get(adres, timeout=self.zaman_asimi)
                if cevap.status_code == 200:
                    return cevap.content
            except requests.exceptions.RequestException:
                pass
        return None