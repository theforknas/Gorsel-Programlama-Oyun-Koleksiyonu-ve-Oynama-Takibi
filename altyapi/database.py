import sqlite3


class VeritabaniYoneticisi:
    def __init__(self, db_ismi="oyun_veritabani.db"):
        self.baglanti = sqlite3.connect(db_ismi)
        self.imlec = self.baglanti.cursor()
        self.tablo_olustur()

    def tablo_olustur(self):
        sorgu = """
        CREATE TABLE IF NOT EXISTS Oyunlar (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ad TEXT NOT NULL,
            tur TEXT,
            cikis_yili INTEGER,
            kapak_url TEXT,
            platform TEXT CHECK (platform IN ('PC', 'PlayStation', 'Xbox', 'Switch', 'Mobil')),
            sure REAL DEFAULT 0 CHECK (sure >= 0),
            puan INTEGER CHECK (puan IS NULL OR puan BETWEEN 1 AND 10),
            durum TEXT CHECK (durum IN ('Oynanacak', 'Oynanıyor', 'Tamamlandı')),
            eklenme_tarihi TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
        self.imlec.execute(sorgu)
        self.baglanti.commit()

    def oyun_ekle(self, oyun):
        sorgu = """
        INSERT INTO Oyunlar (ad, tur, cikis_yili, kapak_url, platform, sure, puan, durum)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """
        degerler = (oyun.ad, oyun.tur, oyun.cikis_yili, oyun.kapak_url,
                    oyun.platform, oyun.sure, oyun.puan, oyun.durum)

        self.imlec.execute(sorgu, degerler)
        self.baglanti.commit()

    def oyunlari_getir(self):
        # Sütunları açıkça yazıyoruz; tabloya yeni sütun eklense de arayüz kaymaz
        sorgu = """
        SELECT id, ad, platform, tur, cikis_yili, sure, puan, durum
        FROM Oyunlar
        ORDER BY id
        """
        self.imlec.execute(sorgu)
        return self.imlec.fetchall()

    def oyunlari_ara(self, aranan="", platform=None, durum=None):
        """Ada göre arar; platform/durum verilirse ona göre de filtreler."""
        sorgu = """
        SELECT id, ad, platform, tur, cikis_yili, sure, puan, durum
        FROM Oyunlar
        WHERE ad LIKE ?
        """
        degerler = [f"%{aranan}%"]

        # Filtre seçildiyse sorguya koşul ekliyoruz
        if platform:
            sorgu += " AND platform = ?"
            degerler.append(platform)
        if durum:
            sorgu += " AND durum = ?"
            degerler.append(durum)

        sorgu += " ORDER BY id"
        self.imlec.execute(sorgu, degerler)
        return self.imlec.fetchall()

    def oyun_getir(self, oyun_id):
        # Sütun sırası Oyun sınıfının __init__ sırasıyla aynı
        sorgu = """
        SELECT ad, platform, tur, cikis_yili, sure, puan, durum, kapak_url
        FROM Oyunlar
        WHERE id = ?
        """
        self.imlec.execute(sorgu, (oyun_id,))
        return self.imlec.fetchone()

    def oyun_guncelle(self, oyun_id, oyun):
        sorgu = """
        UPDATE Oyunlar
        SET ad = ?, tur = ?, cikis_yili = ?, kapak_url = ?, platform = ?, sure = ?, puan = ?, durum = ?
        WHERE id = ?
        """
        degerler = (oyun.ad, oyun.tur, oyun.cikis_yili, oyun.kapak_url,
                    oyun.platform, oyun.sure, oyun.puan, oyun.durum, oyun_id)

        self.imlec.execute(sorgu, degerler)
        self.baglanti.commit()

    def oyun_sil(self, oyun_id):
        self.imlec.execute("DELETE FROM Oyunlar WHERE id = ?", (oyun_id,))
        self.baglanti.commit()

    def ozet_getir(self):
        """(toplam oyun, toplam süre, tamamlanan oyun sayısı) döndürür."""
        sorgu = """
        SELECT COUNT(*),
               COALESCE(SUM(sure), 0),
               COALESCE(SUM(CASE WHEN durum = 'Tamamlandı' THEN 1 ELSE 0 END), 0)
        FROM Oyunlar
        """
        self.imlec.execute(sorgu)
        return self.imlec.fetchone()

    def son_eklenenleri_getir(self, adet=5):
        # En yeni id en son eklenendir, büyükten küçüğe sıralayıp ilk 'adet' kadarını alıyoruz
        sorgu = """
        SELECT ad, platform, durum
        FROM Oyunlar
        ORDER BY id DESC
        LIMIT ?
        """
        self.imlec.execute(sorgu, (adet,))
        return self.imlec.fetchall()

    def ortalama_puan_getir(self):
        # AVG, NULL puanları (puanlanmamış oyunları) zaten hesaba katmaz
        self.imlec.execute("SELECT AVG(puan) FROM Oyunlar")
        return self.imlec.fetchone()[0]   # hiç puan yoksa None döner

    def en_cok_oynanan_getir(self):
        """(ad, sure) döndürür; süresi girilmiş oyun yoksa None."""
        sorgu = """
        SELECT ad, sure
        FROM Oyunlar
        WHERE sure > 0
        ORDER BY sure DESC
        LIMIT 1
        """
        self.imlec.execute(sorgu)
        return self.imlec.fetchone()

    def platform_sayilari_getir(self):
        """[(platform, oyun sayısı), ...] döndürür; grafik bunu kullanacak."""
        sorgu = """
        SELECT platform, COUNT(*)
        FROM Oyunlar
        GROUP BY platform
        ORDER BY COUNT(*) DESC
        """
        self.imlec.execute(sorgu)
        return self.imlec.fetchall()

    def puanli_oyunlari_getir(self):
        """Öneri için: puan verilmiş oyunların [(tur, platform, puan), ...] listesi.
        Henüz oynanmamış ('Oynanacak') oyunlara verilen puanlar sayılmaz;
        yoksa bir oyun kendi puanıyla kendini önerir."""
        sorgu = """
        SELECT tur, platform, puan
        FROM Oyunlar
        WHERE puan IS NOT NULL AND durum != 'Oynanacak'
        """
        self.imlec.execute(sorgu)
        return self.imlec.fetchall()

    def oynanacaklari_getir(self):
        """Öneri adayları: durumu 'Oynanacak' olan oyunlar [(ad, tur, platform), ...]"""
        sorgu = """
        SELECT ad, tur, platform
        FROM Oyunlar
        WHERE durum = 'Oynanacak'
        ORDER BY id
        """
        self.imlec.execute(sorgu)
        return self.imlec.fetchall()

    def kapat(self):
        self.baglanti.close()