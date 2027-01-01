import re
from datetime import datetime

from bson import ObjectId
from pymongo import MongoClient
from pymongo.errors import PyMongoError

# Arayüz pymongo'yu tanımak zorunda kalmasın diye hata sınıfını bu isimle dışarı veriyoruz
VeritabaniHatasi = PyMongoError


class VeritabaniYoneticisi:
    """MongoDB bağlantısını ve tüm veri işlemlerini yönetir.
    Her oyun, 'oyunlar' koleksiyonunda bir belgedir (document)."""

    def __init__(self, adres="mongodb://localhost:27017", db_ismi="oyun_koleksiyonu"):
        # Sunucu kapalıysa varsayılan 30 sn yerine 3 sn bekleyip hata versin
        self.istemci = MongoClient(adres, serverSelectionTimeoutMS=3000)
        self.istemci.admin.command("ping")   # MongoClient hemen bağlanmaz; burada deniyoruz
        # Veritabanı ve koleksiyon ilk kayıt eklenince kendiliğinden oluşur
        self.oyunlar = self.istemci[db_ismi]["oyunlar"]

    @staticmethod
    def belgeye_cevir(oyun):
        """Oyun nesnesi -> MongoDB'ye yazılacak sözlük"""
        return {
            "ad": oyun.ad,
            "tur": oyun.tur,
            "cikis_yili": oyun.cikis_yili,
            "kapak_url": oyun.kapak_url,
            "platform": oyun.platform,
            "sure": oyun.sure,
            "puan": oyun.puan,
            "durum": oyun.durum,
        }

    # ---------------- Ekle / Getir / Güncelle / Sil ----------------

    def oyun_ekle(self, oyun):
        belge = self.belgeye_cevir(oyun)
        belge["eklenme_tarihi"] = datetime.now()
        self.oyunlar.insert_one(belge)   # _id alanını MongoDB sürücüsü üretir

    def oyunlari_ara(self, aranan="", platform=None, durum=None):
        """Ada göre arar; platform/durum verilirse ona göre de filtreler."""
        filtre = {}   # boş filtre = bütün oyunlar
        if aranan:
            # $regex: adın içinde geçsin, "i": büyük/küçük harf fark etmesin
            # re.escape: kullanıcı "(" veya "+" yazarsa arama bozulmasın
            filtre["ad"] = {"$regex": re.escape(aranan), "$options": "i"}
        if platform:
            filtre["platform"] = platform
        if durum:
            filtre["durum"] = durum

        # _id ekleme zamanını içerir; ona göre sıralamak ekleme sırasını verir
        return [(str(b["_id"]), b["ad"], b["platform"], b["tur"], b["cikis_yili"],
                 b["sure"], b["puan"], b["durum"])
                for b in self.oyunlar.find(filtre).sort("_id", 1)]

    def oyun_getir(self, oyun_id):
        # Sıra, Oyun sınıfının __init__ sırasıyla aynı
        b = self.oyunlar.find_one({"_id": ObjectId(oyun_id)})
        if b is None:
            return None
        return (b["ad"], b["platform"], b["tur"], b["cikis_yili"],
                b["sure"], b["puan"], b["durum"], b["kapak_url"])

    def oyun_guncelle(self, oyun_id, oyun):
        # $set sadece bu alanları değiştirir; eklenme_tarihi olduğu gibi kalır
        self.oyunlar.update_one({"_id": ObjectId(oyun_id)},
                                {"$set": self.belgeye_cevir(oyun)})

    def oyun_sil(self, oyun_id):
        self.oyunlar.delete_one({"_id": ObjectId(oyun_id)})

    # ---------------- Özet ve istatistikler ----------------

    def ozet_getir(self):
        """(toplam oyun, toplam süre, tamamlanan oyun sayısı) döndürür."""
        toplam = self.oyunlar.count_documents({})
        tamamlanan = self.oyunlar.count_documents({"durum": "Tamamlandı"})
        # _id: None -> gruplara ayırma, hepsini tek grupta topla
        sonuc = list(self.oyunlar.aggregate([
            {"$group": {"_id": None, "sure": {"$sum": "$sure"}}}
        ]))
        sure = sonuc[0]["sure"] if sonuc else 0
        return toplam, sure, tamamlanan

    def son_eklenenleri_getir(self, adet=5):
        belgeler = self.oyunlar.find().sort("_id", -1).limit(adet)   # -1: yeniden eskiye
        return [(b["ad"], b["platform"], b["durum"]) for b in belgeler]

    def ortalama_puan_getir(self):
        # $avg, puanı None olan (puanlanmamış) oyunları hesaba katmaz
        sonuc = list(self.oyunlar.aggregate([
            {"$group": {"_id": None, "ortalama": {"$avg": "$puan"}}}
        ]))
        return sonuc[0]["ortalama"] if sonuc else None   # hiç puan yoksa None

    def en_cok_oynananlari_getir(self, adet=3):
        """[(ad, sure, puan, kapak_url), ...] süresi girilmiş oyunlar, çok oynanandan aza"""
        belgeler = self.oyunlar.find({"sure": {"$gt": 0}}).sort([("sure", -1), ("_id", 1)]).limit(adet)
        return [(b["ad"], b["sure"], b["puan"], b["kapak_url"]) for b in belgeler]

    def durum_sayilari_getir(self):
        """{"Tamamlandı": 8, "Oynanıyor": 5, ...} döndürür; halka grafik bunu kullanır."""
        sonuc = self.oyunlar.aggregate([
            {"$group": {"_id": "$durum", "sayi": {"$sum": 1}}}
        ])
        return {b["_id"]: b["sayi"] for b in sonuc}

    def grup_istatistikleri_getir(self, alan):
        """Oyunları 'platform' ya da 'tur' alanına göre gruplar.
        [{"_id": "PC", "oyun_sayisi": 7, "sure": 853.5, "ortalama_puan": 8.2}, ...] döndürür."""
        adimlar = []
        if alan == "tur":
            # Tür "Macera, RPG" gibi tek metin: virgülden bölüp her tür için ayrı belge
            # üretiyoruz. Yani iki türlü bir oyun iki türde de sayılır.
            adimlar = [
                {"$addFields": {"tur": {"$split": ["$tur", ","]}}},   # "Macera, RPG" -> ["Macera", " RPG"]
                {"$unwind": "$tur"},                                  # listedeki her tür ayrı belge olur
                {"$addFields": {"tur": {"$trim": {"input": "$tur"}}}},   # baştaki/sondaki boşluklar
                {"$match": {"tur": {"$ne": ""}}},                     # türü girilmemiş oyunlar
            ]
        adimlar.append({"$group": {
            "_id": f"${alan}",
            "oyun_sayisi": {"$sum": 1},
            "sure": {"$sum": "$sure"},
            "ortalama_puan": {"$avg": "$puan"},   # hiç puan yoksa None
        }})
        return list(self.oyunlar.aggregate(adimlar))

    # ---------------- Öneri için ----------------

    def puanli_oyunlari_getir(self):
        """Puan verilmiş oyunların [(ad, tur, platform, puan), ...] listesi.
        Henüz oynanmamış ('Oynanacak') oyunlara verilen puanlar sayılmaz;
        yoksa bir oyun kendi puanıyla kendini önerir."""
        belgeler = self.oyunlar.find({"puan": {"$ne": None}, "durum": {"$ne": "Oynanacak"}})
        return [(b["ad"], b["tur"], b["platform"], b["puan"]) for b in belgeler]

    def oynanacaklari_getir(self):
        """Öneri adayları: durumu 'Oynanacak' olan oyunlar [(ad, tur, platform), ...]"""
        belgeler = self.oyunlar.find({"durum": "Oynanacak"}).sort("_id", 1)
        return [(b["ad"], b["tur"], b["platform"]) for b in belgeler]

    def kapat(self):
        self.istemci.close()
