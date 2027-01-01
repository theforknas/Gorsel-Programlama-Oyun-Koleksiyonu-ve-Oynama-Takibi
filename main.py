import os
import sys
from datetime import datetime
from PyQt5.QtWidgets import (QApplication, QMainWindow, QDialog, QTableWidgetItem,
                             QAbstractItemView, QMessageBox, QVBoxLayout,
                             QButtonGroup, QHeaderView, QDialogButtonBox, QGroupBox,
                             QFrame, QLabel, QSizePolicy)
from PyQt5.QtCore import Qt, QLocale, QEvent, QDir
from PyQt5.QtGui import QColor, QPixmap, QPainter, QPainterPath
from PyQt5 import uic
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from altyapi.database import VeritabaniYoneticisi, VeritabaniHatasi
from altyapi.models import Oyun   # models.py ana klasördeyse: from models import Oyun
from altyapi.oneri import OneriYoneticisi
from altyapi.api_servisi import OyunApiServisi, OyunApiHatasi
from altyapi.kapak_deposu import KapakDeposu

# API anahtarı ayrı dosyada; dosya yoksa uygulama yine açılır, sadece API çalışmaz
try:
    from ayarlar import RAWG_API_ANAHTARI
except ImportError:
    RAWG_API_ANAHTARI = ""

# Dosyalar her zaman main.py'nin bulunduğu klasörde aranır
KLASOR = os.path.dirname(os.path.abspath(__file__))

# Tema renkleri (stil.qss ile aynı); grafik ve tablodaki renkli yazılar için
RENK_ARKA_PLAN = "#272a30"
RENK_VURGU = "#c6f24e"
RENK_YAZI = "#eeeff0"
RENK_SOLUK = "#b1b3b8"
RENK_CERCEVE = "#40444d"

# Grafikte her platformun kendi rengi var
PLATFORM_RENKLERI = {
    "PC": "#ffb52e",
    "PlayStation": "#5cc8ff",
    "Xbox": "#5ad6a0",
    "Switch": "#ff7a6b",
    "Mobil": "#c9a2ff",
}

# Durumlar sadece renkle değil; simge + yazı rengi + arka planla ayrışsın
#            durum:       (simge, yazı rengi, hücre arka planı)
DURUM_STILLERI = {
    "Oynanacak":  ("○", "#ffb86b", "#3f3731"),   # turuncu, içi boş daire: henüz başlanmadı
    "Oynanıyor":  ("▶", "#7fd4ff", "#2c3b46"),   # mavi, oynat işareti: devam ediyor
    "Tamamlandı": ("✔", "#c3aeff", "#383548"),   # lila, tik: bitti (yeşil, limon vurguyla karışıyordu)
}


# İstatistikler: Karşılaştırma grafiğindeki seçim kutuları
#                 görünen yazı: veritabanındaki alan
GRAFIK_GRUPLARI = {"Platforma göre": "platform", "Türe göre": "tur"}
GRAFIK_OLCULERI = {"Oyun sayısı": "oyun_sayisi", "Toplam süre (saat)": "sure",
                   "Ortalama puan": "ortalama_puan"}
GRAFIK_EN_FAZLA = 8   # çok tür varsa grafik sıkışmasın, en yüksek 8 tanesi görünsün


# Durum kutusunun altında gösterilen açıklamalar
DURUM_ACIKLAMALARI = {
    "Oynanacak": "Oynanacak: henüz başlamadığın, sıradaki oyunların. "
                 "Ana Panel'deki öneri bu listeden yapılır.",
    "Oynanıyor": "Oynanıyor: şu an oynadığın oyun.",
    "Tamamlandı": "Tamamlandı: bitirdiğin oyun.",
}


def sayi_yazisi(sayi):
    """Türkçe ondalık virgül: 260.0 -> '260', 12.5 -> '12,5'"""
    sayi = int(sayi) if sayi == int(sayi) else round(sayi, 1)
    return str(sayi).replace(".", ",")


def sure_yazisi(sure):
    """260.0 -> '260 saat', 12.5 -> '12,5 saat'"""
    return f"{sayi_yazisi(sure)} saat"


class OyunDialog(QDialog):
    """Ön rapordaki Ekran 3: Oyun Ekle / Düzenle"""

    def __init__(self, parent=None, oyun=None):
        super().__init__(parent)
        uic.loadUi(os.path.join(KLASOR, "oyun_ekle.ui"), self)
        self.setWindowTitle("Oyun Ekle")
        self.kapak_url = None   # API gelince dolacak; düzenlemede kaybolmasın diye saklıyoruz

        # Seçenekleri koddan dolduruyoruz, Designer'da tek tek eklemeye gerek yok
        self.cmbPlatform.addItems(Oyun.PLATFORMLAR)
        self.cmbDurum.addItems(Oyun.DURUMLAR)

        self.spnSure.setRange(0, 100000)
        self.spnSure.setSuffix(" saat")
        # Ondalık ayırıcı her bilgisayarda virgül olsun; nokta tuşu da virgül yazsın
        turkce = QLocale(QLocale.Turkish, QLocale.Turkey)
        turkce.setNumberOptions(QLocale.OmitGroupSeparator | QLocale.RejectGroupSeparator)
        self.spnSure.setLocale(turkce)
        self.spnSure.lineEdit().installEventFilter(self)

        # 0 = "henüz puanlanmadı" / "yıl bilinmiyor" anlamına geliyor
        self.spnPuan.setRange(0, 10)
        self.spnPuan.setSpecialValueText("Puanlanmadı")
        self.spnYil.setRange(0, 2100)
        self.spnYil.setSpecialValueText("Bilinmiyor")
        # Yazarken her tuşta değil, yazma bitince sinyal gelsin
        self.spnYil.setKeyboardTracking(False)
        self.spnYil.valueChanged.connect(self.yil_degisti)

        # RAWG API: "API'den Getir" butonu
        self.api = OyunApiServisi(RAWG_API_ANAHTARI)
        self.btnApiGetir.clicked.connect(self.apiden_getir)
        self.txtAd.setPlaceholderText("Oyun adını yazıp 'API'den Getir'e basın")

        # Alttaki butonlar Türkçe; stil dosyasında renk verebilmek için isim veriyoruz
        btnKaydet = self.buttonBox.button(QDialogButtonBox.Save)
        btnIptal = self.buttonBox.button(QDialogButtonBox.Cancel)
        btnKaydet.setText("Kaydet")
        btnKaydet.setObjectName("btnKaydet")
        btnIptal.setText("İptal")
        btnIptal.setObjectName("btnIptal")
        # İsim sonradan verildiği için stil dosyasını bu butonlara yeniden uygulat
        for buton in (btnKaydet, btnIptal):
            buton.style().unpolish(buton)
            buton.style().polish(buton)

        # RAWG ücretsiz kullanım şartı: verinin kaynağına bağlantı verilmeli
        if hasattr(self, "lblRawg"):
            self.lblRawg.setText('Oyun bilgileri: <a href="https://rawg.io" '
                                 f'style="color: {RENK_VURGU}">RAWG.io</a>')
            self.lblRawg.setOpenExternalLinks(True)

        # Seçilen durumun ne anlama geldiği kutunun altında yazsın
        self.cmbDurum.currentTextChanged.connect(self.durum_aciklamasini_goster)
        self.durum_aciklamasini_goster(self.cmbDurum.currentText())

        # Düzenleme modunda formu mevcut bilgilerle doldur
        if oyun is not None:
            self.setWindowTitle("Oyunu Düzenle")
            self.formu_doldur(oyun)

    def formu_doldur(self, oyun):
        self.txtAd.setText(oyun.ad)
        self.txtTur.setText(oyun.tur or "")
        self.cmbPlatform.setCurrentText(oyun.platform)
        self.cmbDurum.setCurrentText(oyun.durum)
        self.spnSure.setValue(oyun.sure or 0)
        self.spnPuan.setValue(oyun.puan or 0)       # None ise "Puanlanmadı"
        self.spnYil.setValue(oyun.cikis_yili or 0)  # None ise "Bilinmiyor"
        self.kapak_url = oyun.kapak_url
        if self.kapak_url:
            self.kapagi_goster()

    def durum_aciklamasini_goster(self, durum):
        self.lblKisiselNot.setText("Bu bilgileri API getirmez; sen belirlersin.\n\n"
                                   + DURUM_ACIKLAMALARI.get(durum, ""))

    def eventFilter(self, nesne, olay):
        # Oynama süresi kutusunda nokta tuşuna basılırsa virgül yazılsın
        if (nesne is self.spnSure.lineEdit() and olay.type() == QEvent.KeyPress
                and olay.text() == "."):
            nesne.insert(",")
            return True   # noktayı biz hallettik, Qt ayrıca işlemesin
        return super().eventFilter(nesne, olay)

    def apiden_getir(self):
        """Yazılan oyun adını RAWG'da arar; bulunan bilgilerle formu doldurur."""
        ad = self.txtAd.text().strip()
        if not ad:
            QMessageBox.information(self, "Oyun adı yok", "Önce oyun adını yazın.")
            return

        # İstek 1-2 saniye sürebilir: buton pasif, fare imleci "bekle" şeklinde
        self.btnApiGetir.setEnabled(False)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            bilgi = self.api.oyun_ara(ad)
        except OyunApiHatasi as hata:
            QMessageBox.warning(self, "API'den getirilemedi",
                                f"{hata}\nBilgileri elle girebilirsiniz.")
            return
        finally:
            # Hata olsa da olmasa da buton ve imleç eski haline dönsün
            QApplication.restoreOverrideCursor()
            self.btnApiGetir.setEnabled(True)

        if bilgi is None:
            QMessageBox.information(self, "Oyun bulunamadı",
                                    f"'{ad}' RAWG'da bulunamadı.\nBilgileri elle girebilirsiniz.")
            return

        # Sadece API'nin bildiği alanlar dolar; platform, süre, puan, durum kullanıcıda kalır
        self.txtAd.setText(bilgi["ad"])        # RAWG'daki resmi adıyla
        if bilgi["tur"]:
            self.txtTur.setText(bilgi["tur"])
        if bilgi["cikis_yili"]:
            self.spnYil.setValue(bilgi["cikis_yili"])
        self.kapak_url = bilgi["kapak_url"]
        self.kapagi_goster()

    def kapagi_goster(self):
        """kapak_url'deki resmi indirip lblKapak'ta gösterir."""
        if not self.kapak_url:
            self.lblKapak.setText("Kapak yok")
            return

        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            veri = self.api.kapak_indir(self.kapak_url)
        finally:
            QApplication.restoreOverrideCursor()

        resim = QPixmap()
        if veri and resim.loadFromData(veri):
            # Etikete sığacak şekilde, oranı bozmadan küçült
            self.lblKapak.setPixmap(resim.scaled(self.lblKapak.size(), Qt.KeepAspectRatio,
                                                 Qt.SmoothTransformation))
        else:
            self.lblKapak.setText("Kapak yüklenemedi")

    def yil_degisti(self, deger):
        # "Bilinmiyor"dan yukarı oka basılınca 1'e değil, bu yıla atla
        if deger == 1:
            self.spnYil.setValue(datetime.now().year)

    def oyunu_al(self):
        puan = self.spnPuan.value()
        yil = self.spnYil.value()
        return Oyun(
            ad=self.txtAd.text().strip(),
            platform=self.cmbPlatform.currentText(),
            tur=self.txtTur.text().strip(),
            cikis_yili=yil if yil != 0 else None,
            sure=self.spnSure.value(),
            puan=puan if puan != 0 else None,
            durum=self.cmbDurum.currentText(),
            kapak_url=self.kapak_url,
        )

    def accept(self):
        # OK'a basıldığında çalışır; doğrulamayı Oyun sınıfı yapar
        hatalar = self.oyunu_al().hatalari_bul()
        if hatalar:
            QMessageBox.warning(self, "Hatalı giriş", "\n".join(hatalar))
            return
        super().accept()


class OyunKarti(QFrame):
    """İstatistikler'deki 'En Çok Oynadıkların' kartı: üstte kapak, altta ad ve bilgi."""

    KAPAK_YUKSEKLIGI = 110

    def __init__(self, parent=None):
        super().__init__(parent)
        self.kapak = QPixmap()   # boş resim = kapak yok
        self.ad = ""

        self.lblKapakResmi = QLabel()
        self.lblKapakResmi.setFixedHeight(self.KAPAK_YUKSEKLIGI)
        self.lblAd = QLabel()
        self.lblAd.setObjectName("lblKartAd")
        self.lblBilgi = QLabel()
        self.lblBilgi.setObjectName("lblKartBilgi")

        yerlesim = QVBoxLayout(self)
        yerlesim.setContentsMargins(0, 0, 0, 0)
        yerlesim.setSpacing(4)
        for etiket in (self.lblKapakResmi, self.lblAd, self.lblBilgi):
            # Genişliği yazı ya da resim değil, kartın kendisi belirlesin
            etiket.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            yerlesim.addWidget(etiket)

    def goster(self, sira, ad, sure, puan, kapak_verisi):
        self.ad = f"{sira}. {ad}"
        self.setToolTip(ad)   # ad sığmayıp kısalırsa tamamı üstüne gelince görünsün
        self.lblBilgi.setText(sure_yazisi(sure) + (f"  ·  {puan}/10" if puan else "  ·  puanlanmadı"))

        self.kapak = QPixmap()
        if kapak_verisi:
            self.kapak.loadFromData(kapak_verisi)
        self.genislige_uydur()

    def resizeEvent(self, olay):
        super().resizeEvent(olay)
        self.genislige_uydur()   # pencere büyüyüp küçüldükçe kapak da uysun

    def genislige_uydur(self):
        genislik, yukseklik = self.width(), self.KAPAK_YUKSEKLIGI
        # Uzun adın sonu "..." olsun
        self.lblAd.setText(self.lblAd.fontMetrics().elidedText(self.ad, Qt.ElideRight, genislik))

        # Köşeleri yuvarlak bir alana kapağı (yoksa düz renk + oyun adını) çiziyoruz
        resim = QPixmap(genislik, yukseklik)
        resim.fill(Qt.transparent)
        boyaci = QPainter(resim)
        boyaci.setRenderHint(QPainter.Antialiasing)
        alan = QPainterPath()
        alan.addRoundedRect(0, 0, genislik, yukseklik, 8, 8)
        boyaci.setClipPath(alan)
        if self.kapak.isNull():
            boyaci.fillRect(resim.rect(), QColor(RENK_CERCEVE))
            boyaci.setPen(QColor(RENK_YAZI))
            boyaci.drawText(resim.rect().adjusted(10, 10, -10, -10),
                            Qt.AlignCenter | Qt.TextWordWrap, self.toolTip())
        else:
            # Alanı tamamen kaplat, taşan kısmı ortadan kırp
            buyuk = self.kapak.scaled(genislik, yukseklik, Qt.KeepAspectRatioByExpanding,
                                      Qt.SmoothTransformation)
            boyaci.drawPixmap((genislik - buyuk.width()) // 2, (yukseklik - buyuk.height()) // 2, buyuk)
        boyaci.end()
        self.lblKapakResmi.setPixmap(resim)


class AnaPencere(QMainWindow):
    def __init__(self):
        super().__init__()

        uic.loadUi(os.path.join(KLASOR, "ana_ekran.ui"), self)

        self.db = VeritabaniYoneticisi()   # MongoDB, localhost:27017
        self.setWindowTitle("Oyun Koleksiyonu ve Oynama Takibi")
        self.oneri = OneriYoneticisi(self.db)
        self.resize(1100, 700)
        self.setMinimumSize(900, 700)

        self.menuyu_ayarla()
        self.paneli_ayarla()
        self.tabloyu_ayarla()
        self.filtreleri_ayarla()
        self.grafikleri_hazirla()
        self.en_cok_kartlarini_hazirla()

        self.tabloyu_doldur()
        self.ozetleri_yenile()

        # Buton bağlantıları
        self.btnEkle.clicked.connect(self.oyun_ekle_penceresi_ac)
        self.btnSil.clicked.connect(self.secili_oyunu_sil)
        self.btnGuncelle.clicked.connect(self.secili_oyunu_guncelle)
        self.btnBaskaOner.clicked.connect(self.baska_oner)

    def menuyu_ayarla(self):
        """Sol menü: her buton stackedWidget'ın bir sayfasını açar ve
        açık olan sayfanın butonu seçili (vurgulu) görünür."""
        self.menu_grubu = QButtonGroup(self)
        self.menu_grubu.setExclusive(True)   # aynı anda tek buton seçili olabilir

        # Butonun grup içindeki id'si = açacağı sayfanın indeksi
        # 0 = Ana Panel, 1 = Oyunlarım, 2 = İstatistikler
        for indeks, buton in enumerate([self.btnMenuPanel, self.btnMenuOyunlar, self.btnMenuIstatistik]):
            buton.setCheckable(True)
            buton.setCursor(Qt.PointingHandCursor)
            self.menu_grubu.addButton(buton, indeks)

        self.menu_grubu.idClicked.connect(self.stackedWidget.setCurrentIndex)

        # Uygulama Ana Panel ile açılsın
        self.btnMenuPanel.setChecked(True)
        self.stackedWidget.setCurrentIndex(0)

    def ozetleri_yenile(self):
        """Veri değişince Ana Panel ve İstatistikler birlikte güncellensin."""
        self.paneli_doldur()
        self.istatistikleri_doldur()

    # ---------------- Oyunlarım sayfası ----------------

    def tabloyu_ayarla(self):
        basliklar = ["ID", "Oyun Adı", "Platform", "Tür", "Çıkış Yılı", "Süre", "Puan", "Durum"]
        self.tableWidget.setColumnCount(len(basliklar))
        self.tableWidget.setHorizontalHeaderLabels(basliklar)

        # Hücreler elle düzenlenemesin, tıklayınca tüm satır seçilsin
        self.tableWidget.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tableWidget.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tableWidget.setSelectionMode(QAbstractItemView.SingleSelection)

        # Görünüm: soldaki 1-2-3 numaraları ve ızgara yok, satırlar sırayla iki renk
        self.tableWidget.verticalHeader().setVisible(False)
        self.tableWidget.verticalHeader().setDefaultSectionSize(36)
        self.tableWidget.setShowGrid(False)
        self.tableWidget.setAlternatingRowColors(True)

        # ID kullanıcıya gösterilmez ama gizli sütunda durur; güncelle/sil onu okur
        self.tableWidget.hideColumn(0)

        # Sütunlar içeriğe göre, "Oyun Adı" kalan boşluğu doldursun (yatay kaydırma çıkmasın)
        baslik = self.tableWidget.horizontalHeader()
        baslik.setSectionResizeMode(QHeaderView.ResizeToContents)
        baslik.setSectionResizeMode(1, QHeaderView.Stretch)
        # Durum etiketi kalın yazıldığı için sabit ve biraz daha geniş
        baslik.setSectionResizeMode(7, QHeaderView.Fixed)
        self.tableWidget.setColumnWidth(7, 140)

    def filtreleri_ayarla(self):
        self.txtArama.setPlaceholderText("Oyun adı ara...")

        # İlk seçenek "hepsi" anlamında; ardından rapordaki sabit listeler
        self.cmbFiltrePlatform.addItem("Tüm Platformlar")
        self.cmbFiltrePlatform.addItems(Oyun.PLATFORMLAR)
        self.cmbFiltreDurum.addItem("Tüm Durumlar")
        self.cmbFiltreDurum.addItems(Oyun.DURUMLAR)

        # Yazdıkça / seçim değiştikçe tablo kendiliğinden yenilensin
        self.txtArama.textChanged.connect(self.tabloyu_doldur)
        self.cmbFiltrePlatform.currentIndexChanged.connect(self.tabloyu_doldur)
        self.cmbFiltreDurum.currentIndexChanged.connect(self.tabloyu_doldur)

    def tabloyu_doldur(self):
        aranan = self.txtArama.text().strip()
        # 0. seçenek "Tüm ..." ise filtre uygulanmaz
        platform = self.cmbFiltrePlatform.currentText() if self.cmbFiltrePlatform.currentIndex() > 0 else None
        durum = self.cmbFiltreDurum.currentText() if self.cmbFiltreDurum.currentIndex() > 0 else None

        oyunlar = self.db.oyunlari_ara(aranan, platform, durum)
        self.tableWidget.setRowCount(len(oyunlar))

        for satir_indeksi, (oyun_id, ad, platform, tur, yil, sure, puan, durum) in enumerate(oyunlar):
            # Boş değerler "-" görünsün, süre "400.0" yerine "400 saat" yazsın
            metinler = [
                oyun_id,
                ad,
                platform,
                tur or "-",
                str(yil) if yil else "-",
                sure_yazisi(sure or 0),
                f"{puan}/10" if puan else "-",
                durum,
            ]
            for sutun_indeksi, metin in enumerate(metinler):
                hucre = QTableWidgetItem(metin)
                if sutun_indeksi >= 4:   # yıl, süre, puan, durum ortada dursun
                    hucre.setTextAlignment(Qt.AlignCenter)
                if sutun_indeksi == 7:
                    self.durum_hucresini_bicimle(hucre, durum)
                self.tableWidget.setItem(satir_indeksi, sutun_indeksi, hucre)

    @staticmethod
    def durum_hucresini_bicimle(hucre, durum):
        """Durum hücresini etiket gibi gösterir: '▶ Oynanıyor', kalın, renkli."""
        simge, yazi_rengi, arka_plan = DURUM_STILLERI.get(durum, ("", RENK_YAZI, RENK_ARKA_PLAN))
        hucre.setText(f"{simge}  {durum}")
        hucre.setForeground(QColor(yazi_rengi))
        hucre.setBackground(QColor(arka_plan))
        yazi_tipi = hucre.font()
        yazi_tipi.setBold(True)
        hucre.setFont(yazi_tipi)

    # ---------------- Ana Panel sayfası ----------------

    def paneli_ayarla(self):
        """Ana Panel'in düzeni: içerik üstte toplu dursun, liste 5 satır kadar olsun."""
        # Sayfanın en altına esnek boşluk: pencere büyüyünce kutular değil boşluk büyür
        panel_yerlesimi = self.stackedWidget.widget(0).layout()
        if hasattr(panel_yerlesimi, "addStretch"):   # dikey layout ise
            panel_yerlesimi.addStretch(1)

        # Öneri kutusunun Designer'daki başlığını saklıyoruz; yanına oyun sayısı eklenecek
        self.oneri_kutusu = self.lblOneri.parentWidget()
        if isinstance(self.oneri_kutusu, QGroupBox):
            self.oneri_basligi = self.oneri_kutusu.title()
        else:
            self.oneri_kutusu = None

    def son_eklenenler_yuksekligini_ayarla(self):
        # Liste en fazla 5 oyun gösterdiği için yüksekliği 5 satıra sabitlenir
        satir = self.listSonEklenen.sizeHintForRow(0)
        if satir > 0:
            cerceve = 2 * self.listSonEklenen.frameWidth()
            self.listSonEklenen.setFixedHeight(satir * 5 + cerceve + 10)

    def paneli_doldur(self):
        """Ana Panel'deki özet kartlarını ve son eklenenler listesini günceller."""
        toplam, sure, tamamlanan = self.db.ozet_getir()

        self.lblToplamOyun.setText(str(toplam))
        self.lblToplamSure.setText(sure_yazisi(sure))
        self.lblTamamlanan.setText(str(tamamlanan))

        self.listSonEklenen.clear()
        son_oyunlar = self.db.son_eklenenleri_getir()
        if not son_oyunlar:
            self.listSonEklenen.addItem("Henüz oyun eklenmedi.")
        for ad, platform, durum in son_oyunlar:
            simge, renk, _ = DURUM_STILLERI[durum]
            self.listSonEklenen.addItem(f"{simge}  {ad} ({platform}) - {durum}")
            # Yazı, tablodaki durum etiketiyle aynı renkte olsun
            self.listSonEklenen.item(self.listSonEklenen.count() - 1).setForeground(QColor(renk))
        self.son_eklenenler_yuksekligini_ayarla()

        # Puanlar / durumlar değişmiş olabilir, öneri listesini baştan kur
        self.oneri.yenile()
        self.oneriyi_goster()

        # Başlıkta Oynanacak listesinin büyüklüğü: önerinin nereden geldiği belli olsun
        if self.oneri_kutusu is not None:
            self.oneri_kutusu.setTitle(
                f"{self.oneri_basligi}  ·  Oynanacak listende {self.oneri.adet()} oyun var")

    def oneriyi_goster(self):
        oneri = self.oneri.simdiki()
        if oneri is None:
            self.lblOneri.setText("Önerilecek oyun yok")
            self.lblOneriSebep.setText("Durumu 'Oynanacak' olan bir oyun eklediğinde burada önerilecek.")
            self.btnBaskaOner.setEnabled(False)
            return

        ad, platform, sebep = oneri
        self.lblOneri.setText(f"{ad} ({platform})")
        self.lblOneriSebep.setText(sebep)
        # Tek aday varsa "Başka Öner"in gösterecek başka bir şeyi yok
        self.btnBaskaOner.setEnabled(self.oneri.adet() > 1)

    def baska_oner(self):
        self.oneri.sonraki()
        self.oneriyi_goster()

    # ---------------- İstatistikler sayfası ----------------

    def grafikleri_hazirla(self):
        """İki Matplotlib grafiğini Designer'daki boş alanlara yerleştirir."""
        self.durum_figuru, self.durum_tuvali = self.tuval_olustur(self.durumGrafikAlani)
        self.figur, self.canvas = self.tuval_olustur(self.grafikAlani)

        # Seçim değişince sadece karşılaştırma grafiği yeniden çizilsin
        self.cmbGrafikGrup.addItems(GRAFIK_GRUPLARI)     # sözlüğün anahtarları eklenir
        self.cmbGrafikOlcu.addItems(GRAFIK_OLCULERI)
        self.cmbGrafikGrup.currentIndexChanged.connect(self.karsilastirma_grafigini_ciz)
        self.cmbGrafikOlcu.currentIndexChanged.connect(self.karsilastirma_grafigini_ciz)

    @staticmethod
    def tuval_olustur(alan):
        figur = Figure(tight_layout=True, facecolor=RENK_ARKA_PLAN, dpi=100)   # çizim kağıdı
        tuval = FigureCanvasQTAgg(figur)   # kağıdı Qt widget'ına çeviren tuval
        yerlesim = QVBoxLayout(alan)       # layout'u burada veriyoruz
        yerlesim.setContentsMargins(0, 0, 0, 0)
        yerlesim.addWidget(tuval)
        return figur, tuval

    def istatistikleri_doldur(self):
        # Toplam süre: Ana Panel'deki sorguyu tekrar kullanıyoruz
        _, toplam_sure, _ = self.db.ozet_getir()

        ortalama = self.db.ortalama_puan_getir()
        ortalama_yazisi = f"{sayi_yazisi(ortalama)}/10" if ortalama is not None else "-"
        self.lblIstOzet.setText(f"Toplam {sure_yazisi(toplam_sure)}  ·  Ortalama puan {ortalama_yazisi}")

        self.durum_grafigini_ciz()
        self.karsilastirma_grafigini_ciz()

    def en_cok_kartlarini_hazirla(self):
        self.kapak_deposu = KapakDeposu(OyunApiServisi(RAWG_API_ANAHTARI, zaman_asimi=4),
                                        os.path.join(KLASOR, "kapaklar"))
        self.en_cok_kartlari = [OyunKarti(), OyunKarti(), OyunKarti()]
        for kart in self.en_cok_kartlari:
            self.yatayEnCok.addWidget(kart)
        self.lblEnCokBos = QLabel("Süresi girilmiş oyun yok.")
        self.yatayEnCok.addWidget(self.lblEnCokBos)

        # Kapaklar internetten inebildiği için program açılırken değil,
        # İstatistikler sayfası açılınca doldurulur
        self.stackedWidget.currentChanged.connect(self.sayfa_degisti)

    def sayfa_degisti(self, indeks):
        if indeks == 2:   # İstatistikler
            self.en_cok_oynananlari_doldur()

    def en_cok_oynananlari_doldur(self):
        oyunlar = self.db.en_cok_oynananlari_getir(len(self.en_cok_kartlari))
        self.lblEnCokBos.setVisible(not oyunlar)

        QApplication.setOverrideCursor(Qt.WaitCursor)   # ilk açılışta kapaklar iniyor olabilir
        try:
            for sira, kart in enumerate(self.en_cok_kartlari):
                kart.setVisible(sira < len(oyunlar))   # 3'ten az oyun varsa fazla kart gizlenir
                if sira < len(oyunlar):
                    ad, sure, puan, kapak_url = oyunlar[sira]
                    kart.goster(sira + 1, ad, sure, puan, self.kapak_deposu.getir(kapak_url))
        finally:
            QApplication.restoreOverrideCursor()

    @staticmethod
    def bos_grafik_yazisi(eksen, yazi):
        eksen.text(0.5, 0.5, yazi, ha="center", va="center",
                   color=RENK_YAZI, transform=eksen.transAxes)
        eksen.axis("off")

    def durum_grafigini_ciz(self):
        """Halka grafik: kaç oyun hangi durumda, ortada tamamlanma yüzdesi."""
        self.durum_figuru.clear()   # eski çizimi sil
        eksen = self.durum_figuru.add_subplot(111)

        sayilar = self.db.durum_sayilari_getir()
        # Sıra hep aynı olsun; hiç oyunu olmayan durum çizilmesin
        durumlar = [durum for durum in Oyun.DURUMLAR if sayilar.get(durum)]
        if durumlar:
            adetler = [sayilar[durum] for durum in durumlar]
            renkler = [DURUM_STILLERI[durum][1] for durum in durumlar]
            # width: dilimin kalınlığı; 1'den küçük olunca pasta yerine halka olur
            dilimler, _ = eksen.pie(adetler, colors=renkler, startangle=90, counterclock=False,
                                    wedgeprops={"width": 0.35, "edgecolor": RENK_ARKA_PLAN,
                                                "linewidth": 3})
            yuzde = round(100 * sayilar.get("Tamamlandı", 0) / sum(adetler))
            eksen.text(0, 0.08, f"%{yuzde}", ha="center", va="center",
                       color=RENK_YAZI, fontsize=20, fontweight="bold")
            eksen.text(0, -0.2, "tamamlandı", ha="center", va="center",
                       color=RENK_SOLUK, fontsize=9)
            # Renklerin anlamı ve sayılar halkanın altında
            eksen.legend(dilimler, [f"{durum}: {sayilar[durum]}" for durum in durumlar],
                         loc="upper center", bbox_to_anchor=(0.5, 0.02),
                         frameon=False, labelcolor=RENK_YAZI, fontsize=10)
        else:
            self.bos_grafik_yazisi(eksen, "Henüz oyun eklenmedi.")

        self.durum_tuvali.draw()   # değişiklikleri ekrana yansıt

    def karsilastirma_grafigini_ciz(self):
        """Seçilen gruba (platform / tür) ve ölçüye (sayı / süre / puan) göre çubuk grafik."""
        alan = GRAFIK_GRUPLARI[self.cmbGrafikGrup.currentText()]
        olcu = GRAFIK_OLCULERI[self.cmbGrafikOlcu.currentText()]

        self.figur.clear()
        eksen = self.figur.add_subplot(111)
        eksen.set_facecolor(RENK_ARKA_PLAN)

        # Değeri olmayanlar (hiç oynanmamış ya da puanlanmamış) grafikte yer kaplamasın
        veriler = [(grup["_id"], grup[olcu]) for grup in self.db.grup_istatistikleri_getir(alan)
                   if grup[olcu]]
        veriler.sort(key=lambda veri: (-veri[1], veri[0]))   # büyükten küçüğe, eşitse alfabetik
        veriler = veriler[:GRAFIK_EN_FAZLA]

        if veriler:
            adlar = [ad for ad, deger in veriler]
            degerler = [deger for ad, deger in veriler]
            renkler = [PLATFORM_RENKLERI.get(ad, RENK_VURGU) if alan == "platform" else RENK_VURGU
                       for ad in adlar]

            # Yatay çubuk: uzun tür adları üst üste binmeden sığar
            cubuklar = eksen.barh(adlar, degerler, color=renkler, height=0.6)
            eksen.bar_label(cubuklar, labels=[sayi_yazisi(deger) for deger in degerler],
                            color=RENK_YAZI, padding=5, fontweight="bold")
            eksen.invert_yaxis()   # en büyük değer en üstte olsun
            eksen.set_xlim(0, max(degerler) * 1.15)   # sağdaki sayı yazısına yer kalsın

            # Değerler çubukların ucunda yazdığı için alt eksene ve çerçeveye gerek yok
            eksen.xaxis.set_visible(False)
            eksen.tick_params(axis="y", colors=RENK_YAZI, length=0)
            for kenar in ("top", "right", "bottom"):
                eksen.spines[kenar].set_visible(False)
            eksen.spines["left"].set_color(RENK_CERCEVE)
        else:
            self.bos_grafik_yazisi(eksen, "Bu seçim için veri yok.")

        self.canvas.draw()

    # ---------------- Ekle / Güncelle / Sil ----------------

    def oyun_ekle_penceresi_ac(self):
        pencere = OyunDialog(self)
        if pencere.exec_() == QDialog.Accepted:
            self.db.oyun_ekle(pencere.oyunu_al())
            self.tabloyu_doldur()
            self.ozetleri_yenile()

    def secili_oyunu_guncelle(self):
        satir = self.tableWidget.currentRow()
        if satir == -1:
            QMessageBox.information(self, "Seçim yok", "Lütfen düzenlemek için tablodan bir oyun seçin.")
            return

        oyun_id = self.tableWidget.item(satir, 0).text()
        kayit = self.db.oyun_getir(oyun_id)
        mevcut_oyun = Oyun(*kayit)   # veritabanı satırından Oyun nesnesi

        pencere = OyunDialog(self, oyun=mevcut_oyun)
        if pencere.exec_() == QDialog.Accepted:
            self.db.oyun_guncelle(oyun_id, pencere.oyunu_al())
            self.tabloyu_doldur()
            self.ozetleri_yenile()

    def secili_oyunu_sil(self):
        satir = self.tableWidget.currentRow()
        if satir == -1:
            QMessageBox.information(self, "Seçim yok", "Lütfen silmek için tablodan bir oyun seçin.")
            return

        # ID 0. sütunda, oyun adı 1. sütunda
        oyun_id = self.tableWidget.item(satir, 0).text()
        oyun_adi = self.tableWidget.item(satir, 1).text()

        cevap = QMessageBox.question(
            self, "Oyunu sil",
            f"'{oyun_adi}' kütüphaneden silinsin mi?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No   # yanlışlıkla Enter'a basılırsa silmesin
        )
        if cevap == QMessageBox.Yes:
            self.db.oyun_sil(oyun_id)
            self.tabloyu_doldur()
            self.ozetleri_yenile()

    def closeEvent(self, event):
        # Pencere kapanırken veritabanı bağlantısını kapat
        self.db.kapat()
        event.accept()


def yakalanmayan_hata(tip, hata, iz):
    """Uygulama açıkken MongoDB kapanırsa pencere çökmesin, uyarı göstersin."""
    if issubclass(tip, VeritabaniHatasi):
        QMessageBox.critical(None, "Veritabanı hatası",
                             "MongoDB'ye ulaşılamadı, işlem yapılamadı.\n"
                             "MongoDB servisinin çalıştığından emin olup tekrar deneyin.")
    else:
        sys.__excepthook__(tip, hata, iz)


if __name__ == "__main__":
    app = QApplication(sys.argv)

    # Fusion stili, stil dosyasının Windows'ta da her yerde aynı görünmesini sağlar
    app.setStyle("Fusion")
    QDir.addSearchPath("ikon", os.path.join(KLASOR, "ikonlar"))   # stil.qss'teki ok resimleri
    stil_dosyasi = os.path.join(KLASOR, "stil.qss")
    if os.path.exists(stil_dosyasi):   # dosya yoksa uygulama yine açılsın, sadece temasız
        with open(stil_dosyasi, encoding="utf-8") as dosya:
            app.setStyleSheet(dosya.read())

    sys.excepthook = yakalanmayan_hata
    try:
        pencere = AnaPencere()
    except VeritabaniHatasi:
        QMessageBox.critical(None, "MongoDB'ye bağlanılamadı",
                             "MongoDB çalışmıyor olabilir.\n"
                             "Windows'ta 'Hizmetler'i açıp 'MongoDB Server' hizmetini başlatın.")
        sys.exit(1)
    pencere.show()
    sys.exit(app.exec_())
