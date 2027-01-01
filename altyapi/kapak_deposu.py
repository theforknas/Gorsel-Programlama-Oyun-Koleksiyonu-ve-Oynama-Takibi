import os
from urllib.parse import urlparse


class KapakDeposu:
    """Kapak resimlerini bir kez indirip klasörde saklar;
    sonraki açılışlarda internete gerek kalmadan diskten okur."""

    def __init__(self, api, klasor):
        self.api = api            # indirme işini OyunApiServisi yapar
        self.klasor = klasor
        self.inmeyenler = set()   # indirilemeyenleri bu oturumda tekrar tekrar deneme

    def getir(self, url):
        """Resmin baytlarını döndürür; kapak yoksa ya da indirilemezse None."""
        if not url or url in self.inmeyenler:
            return None

        # ".../games/a9c/a9c789951de6.jpg" -> "a9c789951de6.jpg"
        yol = os.path.join(self.klasor, os.path.basename(urlparse(url).path))
        if os.path.isfile(yol):
            with open(yol, "rb") as dosya:
                return dosya.read()

        veri = self.api.kapak_indir(url)
        if veri is None:
            self.inmeyenler.add(url)
            return None

        os.makedirs(self.klasor, exist_ok=True)
        with open(yol, "wb") as dosya:
            dosya.write(veri)
        return veri
