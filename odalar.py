"""e-Devlet'e liste girmeyen 12 il için eczacı odası sitelerinden okuma (yapay zekasız, sadece HTML).

Her okuyucu verilen günler için ham kayıt listesi döndürür:
    {"gun": date, "ad", "ilce", "adres", "tel", "lat", "lon", "bas": datetime|None, "bit": datetime|None}
Saat vermeyen odalarda bas/bit None kalır; build_data varsayılan nöbet saatini koyar.
Odaların çoğu (Oben Teknoloji altyapısı) User-Agent tam "Mozilla/5.0" olunca 403 veriyor; kendimizi
açıkça tanıtan bir UA kullanıyoruz. Sadece sitelerin herkese açık tarih arama formları kullanılır.
"""
import html, http.cookiejar, re, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

TR = timezone(timedelta(hours=3))
UA = "EczanemBot/1.0 (nobetci eczane uygulamasi)"


class OdaClient:
    def __init__(self):
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.opener.addheaders = [("User-Agent", UA)]

    def get(self, url, data=None, enc="utf-8"):
        body = urllib.parse.urlencode(data, encoding=enc).encode() if data is not None else None
        for bekle in (3, 10, None):
            try:
                with self.opener.open(url, body, timeout=30) as r:
                    raw = r.read()
                time.sleep(0.5)  # odaların küçük sunucularını yormamak için
                return raw.decode(enc, errors="replace")
            except OSError:
                if bekle is None:
                    raise
                time.sleep(bekle)


def temiz(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def eczane_adi(s):
    """'SİNEM  ECZANESİ' / 'Güneş Eczanesi ECZANESİ' / 'ERUÇAN ECZANESİ(KİLİS)' -> 'SİNEM' / 'Güneş' / 'ERUÇAN'"""
    s = re.sub(r"\(.*?\)", "", temiz(s))
    s = re.sub(r"(\s*ECZANES[İI]\b|\s*Eczanesi\b)+\s*$", "", s, flags=re.I)
    return s.strip(" -")


def gun_of(s):  # "07.12.2026" ya da "07-12-2026"
    return datetime.strptime(s.replace("-", "."), "%d.%m.%Y").date()


def parcala(sayfa, bas_re):
    """Kart başlığı eşleşmelerinden bir sonrakine kadar olan HTML parçaları."""
    ms = list(re.finditer(bas_re, sayfa, re.S))
    for i, m in enumerate(ms):
        yield m, sayfa[m.start():ms[i + 1].start() if i + 1 < len(ms) else len(sayfa)]


def alanlar(p):
    """Oben kartlarında ortak alanlar: ilçe (ok ikonu), adres (ev ikonu), telefon, harita linki, saat aralığı."""
    ilce = re.search(r"(?:fa-arrow-right|icon-hand-right)[^>]*></i>\s*([^<]+)", p)
    adres = re.search(r"(?:fa-home|icon-home)[^>]*></i>(.*?)(?:<br|<i |</p)", p, re.S)
    tel = re.search(r'href="tel:([^"]*)"', p)
    k = re.search(r"maps\?q=([-\d.]+),([-\d.]+)", p)
    saat = re.search(r"(\d\d\.\d\d\.\d{4}) (\d\d:\d\d)\s*[/-]\s*(\d\d\.\d\d\.\d{4}) (\d\d:\d\d)", p)
    bas = bit = None
    if saat:
        bas = datetime.strptime(f"{saat[1]} {saat[2]}", "%d.%m.%Y %H:%M").replace(tzinfo=TR)
        bit = datetime.strptime(f"{saat[3]} {saat[4]}", "%d.%m.%Y %H:%M").replace(tzinfo=TR)
    return {"ilce": temiz(ilce[1]) if ilce else "", "adres": temiz(adres[1]) if adres else "",
            "tel": tel[1] if tel else "", "lat": float(k[1]) if k else None, "lon": float(k[2]) if k else None,
            "bas": bas, "bit": bit}


def kayit(gun, ad, a, ilce=None):
    return {**a, "gun": gun, "ad": eczane_adi(ad), "ilce": ilce if ilce is not None else a["ilce"]}


# --- Oben sonuç kartı: "<strong>AD - 07.12.2026</strong> ... ok ikonu İLÇE" (Edirne, Van, Batman) ---
def oben_tarihli(sayfa):
    for m, p in parcala(sayfa, r"<strong>([^<]+?) - (\d\d\.\d\d\.\d{4})</strong>"):
        yield gun_of(m[2]), m[1], alanlar(p)


def edirne(c, gunler):
    s = c.get("https://www.edirneeo.org.tr/nobetci-eczaneler",
              {"tarih1": gunler[0].isoformat(), "tarih2": gunler[-1].isoformat(), "ilce": "", "gnr": "ARA"})
    return [kayit(g, ad, a) for g, ad, a in oben_tarihli(s)]


def hakkari(c, gunler):  # Van Bitlis Hakkari Eczacı Odası; il adı yok, ilçe adından süzülür
    ilceler = {"HAKKARİ": "Merkez", "YÜKSEKOVA": "Yüksekova", "ÇUKURCA": "Çukurca", "ŞEMDİNLİ": "Şemdinli",
               "DERECİK BELDESİ": "Şemdinli", "DERECİK": "Derecik"}
    out = []
    for g in gunler:
        s = c.get("https://www.vaneczaciodasi.org.tr/nobetci-eczaneler",
                  {"tarih1": g.isoformat(), "ilce": "", "gnr": "NÖBET GÖSTER"})
        out += [kayit(gg, ad, a, ilceler[a["ilce"]]) for gg, ad, a in oben_tarihli(s) if a["ilce"] in ilceler]
    return out


def mus(c, gunler):  # Batman Eczacı Odası; "MERKEZ / MUS"
    out = []
    for g in gunler:
        s = c.get("https://batmaneczaciodasi.org.tr/nobetci-eczaneler",
                  {"tarih1": g.isoformat(), "ilce": "", "gnr": "NÖBET GÖSTER"})
        for gg, ad, a in oben_tarihli(s):
            ilce, _, il = a["ilce"].rpartition("/")
            if il.strip() in ("MUS", "MUŞ"):
                out.append(kayit(gg, ad, a, ilce.strip()))
    return out


def kirsehir(c, gunler):  # Aksaray Eczacı Odası; "fa-calendar 07.12.2026 / KAMAN/KIRŞEHİR"
    s = c.get("https://www.aksarayeo.org.tr/nobetci-eczaneler",
              {"tarih1": gunler[0].strftime("%d-%m-%Y"), "tarih2": gunler[-1].strftime("%d-%m-%Y"),
               "ilce": "", "gnr": "ARA"})
    out = []
    for m, p in parcala(s, r"<strong>(?:<i[^>]*></i>)?\s*([^<]+?)</strong>(?:&nbsp;|\s)*<i class=\"fa fa-calendar\"></i>\s*"
                           r"(\d\d\.\d\d\.\d{4}) / ([^<]+?)\s*</h5>"):
        yer = temiz(m[3])
        if yer == "KIRŞEHİR" or yer.endswith("/KIRŞEHİR"):
            out.append(kayit(gun_of(m[2]), m[1], alanlar(p), "Merkez" if "/" not in yer else yer.split("/")[0]))
    return out


def kayseri(c, gunler):  # tarih aralığı tek istekte; sadece merkez 3 ilçe yayınlanıyor
    s = c.get("https://www.kayserieo.org.tr/nobetci-eczaneler",
              {"tarih1": gunler[0].strftime("%d.%m.%Y"), "tarih2": gunler[-1].strftime("%d.%m.%Y"),
               "gnr": " NÖBETLERİ GÖSTER "})
    out = []
    for m, p in parcala(s, r'<h4 class="red border">\s*(?:[\d.]+<br>)?<strong>([^<]+)</strong>'):
        a = alanlar(p)
        if a["bas"]:
            g = a["bas"].date() if a["bas"].hour >= 8 else a["bas"].date() - timedelta(days=1)
            out.append(kayit(g, m[1], a))
    return out


def eskisehir(c, gunler):
    out = []
    for g in gunler:
        s = c.get("https://www.eskisehireo.org.tr/eskisehir-nobetci-eczaneler",
                  {"tarih1": g.isoformat(), "gnr": "NÖBETLERİ GÖSTER"})
        for m, p in parcala(s, r'<h4 class="text-danger">([^<]+)<br>\s*-\s*([^<]+?)\s*-\s*</h4>'):
            out.append(kayit(g, m[1], alanlar(p), temiz(m[2])))
    return out


def artvin(c, gunler):  # Trabzon Eczacı Odası, il 8; il boş bırakılırsa tüm illeri döker, ilçe ilçe sorulur
    ilceler = {1152: "Merkez", 1145: "Ardanuç", 1147: "Arhavi", 1202: "Borçka", 1395: "Hopa", 1828: "Murgul",
               1653: "Şavşat", 1736: "Yusufeli", 2104: "Kemalpaşa"}
    out = []
    for kod, ilce in ilceler.items():
        s = c.get("https://www.trabzoneczaciodasi.org.tr/nobetci-eczaneler/8",
                  {"tarih1": gunler[0].isoformat(), "tarih2": gunler[-1].isoformat(), "ilce": kod, "gnr": "ARA"})
        for m, p in parcala(s, r'<h2 class="red mgosterme"><strong>([^<]+)</strong>'):
            a = alanlar(p)
            if a["bas"]:
                out.append(kayit(a["bas"].date(), m[1], a, ilce))
    return out


def burdur(c, gunler):  # ISO-8859-9; "Tümü" yok, ilçe ilçe
    ilceler = {1215: "Merkez", 1211: "Bucak", 1357: "Gölhisar", 1728: "Yeşilova", 1672: "Tefenni",
               1813: "Karamanlı", 1109: "Ağlasun", 1899: "Çavdır", 1816: "Kemer", 1874: "Altınyayla",
               1903: "Çeltikçi"}
    out = []
    for kod, ilce in ilceler.items():
        s = c.get("https://www.burdureo.org.tr/nobetci-eczaneler",
                  {"tarih1": gunler[0].strftime("%d.%m.%Y"), "tarih2": gunler[-1].strftime("%d.%m.%Y"),
                   "ilce": kod, "kaydet": "Ara"}, enc="iso-8859-9")
        for m, p in parcala(s, r'<font size="\+1" class="color"><strong><i class="icon-user-md"></i>\s*'
                               r'(\d\d\.\d\d\.\d{4}) / ([^<]+)</strong>'):
            out.append(kayit(gun_of(m[1]), m[2], alanlar(p), ilce))
    return out


# --- Yazdırma kartı biçimi: div.adi / div.adres / ... (Aydın, Malatya); koordinat yok ---
def kart_bloklari(s):
    for blok in re.split(r'<div class="adi">', s)[1:]:
        ad = blok.split("</div>", 1)[0]
        adresler = re.findall(r'<div class="adres">(.*?)</div>', blok, re.S)
        yield ad, blok, temiz(adresler[0]) if adresler else ""


def aydin(c, gunler):
    out = []
    # Bugünün ana sayfası koordinat veriyor; ad -> koordinat eşlemesi kartlara taşınır.
    bugun = c.get("https://www.aydineczaciodasi.org.tr/nobetci-eczaneler", enc="iso-8859-9")
    konum = {eczane_adi(m[1]): (float(m[2]), float(m[3])) for m in re.finditer(
        r'icon-user-md"></i>\s*([^<]+?)\s*</strong>.*?maps\?q=([-\d.]+),([-\d.]+)', bugun, re.S)}
    for g in gunler:
        s = c.get("https://www.aydineczaciodasi.org.tr/nobet-karti2",
                  {"tarih1": g.strftime("%d.%m.%Y"), "ilce": "", "kaydet": "Nöbet Kartı Yazdır"}, enc="iso-8859-9")
        for ad, blok, adres in kart_bloklari(s):
            t = re.search(r'class="tel">TEL:\s*([\d ]*)(?:&nbsp;|\s)*([^<]*)<', blok)
            k = konum.get(eczane_adi(ad), (None, None))
            out.append({"gun": g, "ad": eczane_adi(ad), "ilce": temiz(t[2]) if t else "", "adres": adres,
                        "tel": t[1] if t else "", "lat": k[0], "lon": k[1], "bas": None, "bit": None})
    return out


def malatya(c, gunler):
    ilceler = {None: None, 101: "Akçadağ", 102: "Arapgir", 103: "Arguvan", 105: "Darende", 107: "Hekimhan",
               108: "Pütürge", 112: "Kuluncak", 113: "Yazıhan"}
    out = []
    for g in gunler:
        for kod, ilce in ilceler.items():
            veri = {"tarihk": g.isoformat(), **({"ilce": kod} if kod else {})}
            s = c.get("https://www.malatyaeczaciodasi.org.tr/nobetkarti", veri)
            for ad, blok, adres in kart_bloklari(s):
                t = re.search(r"TELEFON:\s*</b>\s*([\d ]*)", blok)
                yer = re.search(r"&nbsp;\s*<b>([^<]+)<", blok)  # merkezde BATTALGAZİ / YEŞİLYURT / ESKİ MALATYA
                out.append({"gun": g, "ad": eczane_adi(ad), "ilce": ilce or (temiz(yer[1]) if yer else "Merkez"),
                            "adres": adres, "tel": t[1] if t else "", "lat": None, "lon": None, "bas": None, "bit": None})
    return out


def kilis(c, gunler):  # Gaziantep Eczacı Odası (yeni site); koordinatlar sayfadaki JS dizisinde
    sahte = (37.06675232813354, 37.38321304321289)  # sitenin varsayılan noktası (Gaziantep), konum değil
    out = []
    for g in gunler:
        s = c.get("https://www.gaziantepeo.org.tr/nobetci-eczaneler/filtrele?"
                  + urllib.parse.urlencode({"tarih": g.strftime("%d.%m.%Y"), "bolge": "all-KİLİS"}))
        konum = {eczane_adi(m[1]): (float(m[2]), float(m[3])) for m in re.finditer(
            r"\['<h4>(.*?)</h4>.*?',\s*([-\d.]+),\s*([-\d.]+),", s)}
        for m in re.finditer(r"<tr>\s*<td>([^<]+)</td>\s*<td>(.*?) / <b>([^<]+)</b><br\s*/?>\s*Telefon\s*:\s*([^<]*)</td>", s, re.S):
            ad = eczane_adi(m[1])
            k = konum.get(ad)
            k = k if k and (abs(k[0] - sahte[0]) > 1e-6 or abs(k[1] - sahte[1]) > 1e-6) else (None, None)
            ilce = temiz(m[3]).replace("KİLİS MERKEZ", "Merkez")
            out.append({"gun": g, "ad": ad, "ilce": ilce, "adres": temiz(m[2]), "tel": m[4],
                        "lat": k[0], "lon": k[1], "bas": None, "bit": None})
    return out


def konya(c, gunler):
    """Sadece bugün; adres/telefon/konum bot korumalı bir uçtan geliyor, onu aşmıyoruz: ad + bölge + saat."""
    s = c.get("https://www.konyanobetcieczaneleri.com/")
    bugun = datetime.now(TR).date()
    out = []
    for m in re.finditer(r"<article([^>]*\bdata-kart\b[^>]*)>(.*?)</article>", s, re.S):
        attr = dict(re.findall(r'data-(\w+)="([^"]*)"', m[1]))
        saat = re.search(r"\b([01]\d|2[0-3]):([0-5]\d)\s*[–-]\s*([01]\d|2[0-3]):([0-5]\d)\b", m[2])
        h1, m1, h2, m2 = (int(x) for x in saat.groups()) if saat else (8, 30, 8, 30)  # "Nöbet değişimi her sabah 08:30"
        bas = datetime.combine(bugun, datetime.min.time(), TR).replace(hour=h1, minute=m1)
        bit = bas.replace(hour=h2, minute=m2)
        if bit <= bas:
            bit += timedelta(days=1)
        out.append({"gun": bugun, "ad": eczane_adi(html.unescape(attr.get("ad", ""))),
                    "ilce": html.unescape(attr.get("bolge", "")), "adres": "", "tel": "",
                    "lat": None, "lon": None, "bas": bas, "bit": bit})
    return out


ODALAR = {
    8: ("Trabzon Eczacı Odası", artvin), 9: ("Aydın Eczacı Odası", aydin), 15: ("Burdur Eczacı Odası", burdur),
    22: ("Edirne Eczacı Odası", edirne), 26: ("Eskişehir Eczacı Odası", eskisehir),
    30: ("Van Bitlis Hakkari Eczacı Odası", hakkari), 38: ("Kayseri Eczacı Odası", kayseri),
    40: ("Aksaray Eczacı Odası", kirsehir), 42: ("Konya Eczacı Odası", konya), 44: ("Malatya Eczacı Odası", malatya),
    49: ("Batman Eczacı Odası", mus), 79: ("Gaziantep Eczacı Odası", kilis),
}
