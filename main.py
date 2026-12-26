import os
import sys
from datetime import datetime
from PyQt5.QtWidgets import (QApplication, QMainWindow, QDialog, QTableWidgetItem,
                             QAbstractItemView, QMessageBox, QVBoxLayout,
                             QButtonGroup, QHeaderView, QDialogButtonBox, QGroupBox)
from PyQt5.QtCore import Qt, QLocale, QEvent
from PyQt5.QtGui import QColor, QPixmap
from PyQt5 import uic
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator
from altyapi.database import VeritabaniYoneticisi
from altyapi.models import Oyun   # models.py ana klasördeyse: from models import Oyun
from altyapi.oneri import OneriYoneticisi
from altyapi.api_servisi import OyunApiServisi, OyunApiHatasi

# API anahtarı ayrı dosyada; dosya yoksa uygulama yine açılır, sadece API çalışmaz
try:
    from ayarlar import RAWG_API_ANAHTARI
except ImportError:
    RAWG_API_ANAHTARI = ""

# Dosyalar her zaman main.py'nin bulunduğu klasörde aranır
KLASOR = os.path.dirname(os.path.abspath(__file__))

# Tema renkleri (stil.qss ile aynı); grafik ve tablodaki renkli yazılar için
RENK_ARKA_PLAN = "#ffffff"
RENK_VURGU = "#2f80ed"
RENK_YAZI = "#1f2933"
RENK_SOLUK = "#6b7785"
RENK_CERCEVE = "#dde3ea"

# Durumlar sadece renkle değil; simge + koyu yazı rengi + açık arka planla ayrışsın
#            durum:       (simge, yazı rengi, hücre arka planı)
DURUM_STILLERI = {
    "Oynanacak":  ("○", "#5f6b7a", "#eef1f5"),   # gri, içi boş daire: henüz başlanmadı
    "Oynanıyor":  ("▶", "#1c6ad6", "#e3edfb"),   # mavi, oynat işareti: devam ediyor
    "Tamamlandı": ("✔", "#22863a", "#e4f4e8"),   # yeşil, tik: bitti
}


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

        # RAWG ücretsiz kullanım şartı: verinin kaynağına bağlantı verilmeli
        if hasattr(self, "lblRawg"):
            self.lblRawg.setText('Oyun bilgileri: <a href="https://rawg.io">RAWG.io</a>')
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


class AnaPencere(QMainWindow):
    def __init__(self):
        super().__init__()

        uic.loadUi(os.path.join(KLASOR, "ana_ekran.ui"), self)

        self.db = VeritabaniYoneticisi(os.path.join(KLASOR, "oyun_veritabani.db"))
        self.setWindowTitle("Oyun Koleksiyonu ve Oynama Takibi")
        self.oneri = OneriYoneticisi(self.db)
        self.resize(1100, 700)
        self.setMinimumSize(900, 600)

        self.menuyu_ayarla()
        self.paneli_ayarla()
        self.tabloyu_ayarla()
        self.filtreleri_ayarla()
        self.grafigi_hazirla()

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
                str(oyun_id),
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
            self.listSonEklenen.addItem(f"{ad} ({platform}) - {durum}")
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

    def grafigi_hazirla(self):
        """Matplotlib grafiğini Designer'daki boş grafikAlani widget'ına yerleştirir."""
        self.figur = Figure(tight_layout=True, facecolor=RENK_ARKA_PLAN)   # çizim kağıdı
        self.canvas = FigureCanvasQTAgg(self.figur)  # kağıdı Qt widget'ına çeviren tuval
        yerlesim = QVBoxLayout(self.grafikAlani)     # layout'u burada veriyoruz
        yerlesim.addWidget(self.canvas)

    def istatistikleri_doldur(self):
        # Toplam süre: Ana Panel'deki sorguyu tekrar kullanıyoruz
        _, toplam_sure, _ = self.db.ozet_getir()
        self.lblIstToplamSure.setText(sure_yazisi(toplam_sure))

        ortalama = self.db.ortalama_puan_getir()
        self.lblOrtalamaPuan.setText(f"{ortalama:.1f} / 10".replace(".", ",")
                                     if ortalama is not None else "-")

        en_cok = self.db.en_cok_oynanan_getir()
        if en_cok:
            ad, sure = en_cok
            self.lblEnCokOynanan.setText(f"{ad}\n({sure_yazisi(sure)})")
        else:
            self.lblEnCokOynanan.setText("-")

        self.grafigi_ciz()

    def grafigi_ciz(self):
        self.figur.clear()                  # eski çizimi sil
        eksen = self.figur.add_subplot(111)  # tek bir grafik alanı
        eksen.set_facecolor(RENK_ARKA_PLAN)

        veriler = self.db.platform_sayilari_getir()   # [("PC", 4), ("Mobil", 2), ...]
        if veriler:
            platformlar = [platform for platform, sayi in veriler]
            sayilar = [sayi for platform, sayi in veriler]
            cubuklar = eksen.bar(platformlar, sayilar, color=RENK_VURGU, width=0.6)
            # Her çubuğun üstüne sayısını yaz
            eksen.bar_label(cubuklar, color=RENK_YAZI, padding=4, fontweight="bold")

            eksen.set_ylabel("Oyun sayısı", color=RENK_SOLUK)
            # Oyun sayısı tam sayıdır; eksende 0.5, 1.5 gibi değerler çıkmasın
            eksen.yaxis.set_major_locator(MaxNLocator(integer=True))
            eksen.set_ylim(0, max(sayilar) + 1)   # üstteki sayı yazısına yer kalsın

            # Koyu temaya uygun eksen renkleri; üst ve sağ çizgiler kalabalık yapmasın
            eksen.tick_params(colors=RENK_SOLUK)
            eksen.spines["top"].set_visible(False)
            eksen.spines["right"].set_visible(False)
            eksen.spines["left"].set_color(RENK_CERCEVE)
            eksen.spines["bottom"].set_color(RENK_CERCEVE)
            eksen.grid(axis="y", color=RENK_CERCEVE, linestyle="--")
            eksen.set_axisbelow(True)   # ızgara çizgileri çubukların arkasında kalsın
        else:
            eksen.text(0.5, 0.5, "Henüz oyun eklenmedi.", ha="center", va="center", color=RENK_YAZI)
            eksen.axis("off")

        self.canvas.draw()   # değişiklikleri ekrana yansıt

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

        oyun_id = int(self.tableWidget.item(satir, 0).text())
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
        oyun_id = int(self.tableWidget.item(satir, 0).text())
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


if __name__ == "__main__":
    app = QApplication(sys.argv)

    # Fusion stili, stil dosyasının Windows'ta da her yerde aynı görünmesini sağlar
    app.setStyle("Fusion")
    stil_dosyasi = os.path.join(KLASOR, "stil.qss")
    if os.path.exists(stil_dosyasi):   # dosya yoksa uygulama yine açılsın, sadece temasız
        with open(stil_dosyasi, encoding="utf-8") as dosya:
            app.setStyleSheet(dosya.read())

    pencere = AnaPencere()
    pencere.show()
    sys.exit(app.exec_())