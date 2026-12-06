"""Nöbetçi eczane veri hattı (API'siz, yapay zekasız).

e-Devlet "TİTCK Nöbetçi Eczane Sorgulama" sayfasını il bazında sorgular, bugün + yarın
listelerini önceki çekimlerle birleştirir (gece 02:00'de açık olan eczane DÜNÜN listesindedir),
koordinatları önbelleğe alır, doğrular ve uygulamanın okuyacağı statik JSON'u üretir.

Kullanım:
    python3 backend/build_data.py --il 34            # sadece İstanbul
    python3 backend/build_data.py --il 34 6 35       # birkaç il
    python3 backend/build_data.py --all              # 81 il (ilk çalıştırma uzun sürer: koordinatlar)
Çıktı: backend/public/v1/iller.json ve backend/public/v1/il/{plaka}.json
"""
import argparse, hashlib, html, http.client, http.cookiejar, json, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from odalar import ODALAR, OdaClient

BASE = "https://www.turkiye.gov.tr/saglik-titck-nobetci-eczane-sorgulama"
KAYNAK = "e-Devlet / TİTCK Nöbetçi Eczane Sorgulama"
TR = timezone(timedelta(hours=3))
ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "cache"
OUT = ROOT / "public" / "v1"
TURKIYE = (35.8, 42.2, 25.6, 44.9)  # lat_min, lat_max, lon_min, lon_max

ILLER = {1: "Adana", 2: "Adıyaman", 3: "Afyonkarahisar", 4: "Ağrı", 5: "Amasya", 6: "Ankara", 7: "Antalya",
    8: "Artvin", 9: "Aydın", 10: "Balıkesir", 11: "Bilecik", 12: "Bingöl", 13: "Bitlis", 14: "Bolu", 15: "Burdur",
    16: "Bursa", 17: "Çanakkale", 18: "Çankırı", 19: "Çorum", 20: "Denizli", 21: "Diyarbakır", 22: "Edirne",
    23: "Elazığ", 24: "Erzincan", 25: "Erzurum", 26: "Eskişehir", 27: "Gaziantep", 28: "Giresun", 29: "Gümüşhane",
    30: "Hakkari", 31: "Hatay", 32: "Isparta", 33: "Mersin", 34: "İstanbul", 35: "İzmir", 36: "Kars",
    37: "Kastamonu", 38: "Kayseri", 39: "Kırklareli", 40: "Kırşehir", 41: "Kocaeli", 42: "Konya", 43: "Kütahya",
    44: "Malatya", 45: "Manisa", 46: "Kahramanmaraş", 47: "Mardin", 48: "Muğla", 49: "Muş", 50: "Nevşehir",
    51: "Niğde", 52: "Ordu", 53: "Rize", 54: "Sakarya", 55: "Samsun", 56: "Siirt", 57: "Sinop", 58: "Sivas",
    59: "Tekirdağ", 60: "Tokat", 61: "Trabzon", 62: "Tunceli", 63: "Şanlıurfa", 64: "Uşak", 65: "Van",
    66: "Yozgat", 67: "Zonguldak", 68: "Aksaray", 69: "Bayburt", 70: "Karaman", 71: "Kırıkkale", 72: "Batman",
    73: "Şırnak", 74: "Bartın", 75: "Ardahan", 76: "Iğdır", 77: "Yalova", 78: "Karabük", 79: "Kilis",
    80: "Osmaniye", 81: "Düzce"}


class Client:
    def __init__(self):
        jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        self.opener.addheaders = [("User-Agent", "Mozilla/5.0")]

    def get(self, url, data=None):
        body = urllib.parse.urlencode(data).encode() if data else None
        for bekle in (5, 15, None):  # e-Devlet bazen bağlantıyı kesiyor; bekleyip yeniden dene
            try:
                with self.opener.open(url, body, timeout=30) as r:
                    return r.read().decode("utf-8")
            except (OSError, http.client.HTTPException):
                if bekle is None:
                    raise
                time.sleep(bekle)


def clean(cell):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", cell))).strip()


def parse_dt(s):  # "09:00 06/12/2026" -> aware datetime
    return datetime.strptime(s, "%H:%M %d/%m/%Y").replace(tzinfo=TR)


def phone(s):  # "0 - (212) 263 - 3072" -> "+902122633072"
    digits = re.sub(r"\D", "", s)
    digits = digits[1:] if digits.startswith("0") else digits
    return "+90" + digits if len(digits) == 10 else None


def title_tr(s):
    """'LEVENT FENİL' -> 'Levent Fenil' (Türkçe i/ı kurallarıyla)."""
    def word(w):
        if not w:
            return w
        head, tail = w[0], w[1:]
        head = head.replace("i", "İ").upper()
        tail = tail.replace("I", "ı").replace("İ", "i").lower()
        return head + tail
    return " ".join(word(w) for w in s.split(" "))


def query(client, il, date, coords):
    page = client.get(BASE)
    tok = re.search(r'name="token" value="([^"]+)"', page).group(1)
    res = client.get(BASE + "?submit", {"ilkod-address-il": il, "ilkod-full": "", "ilkod": il,
                                        "nobetTarihi": date.strftime("%d/%m/%Y"), "token": tok})
    table = re.search(r"<table.*?</table>", res, re.S)
    if not table:
        if "bulunamadı" in res:
            return None  # liste henüz yayınlanmamış (ya da oda e-Devlet'e hiç girmiyor)
        raise RuntimeError("e-Devlet beklenmeyen sayfa döndü (teknik aksaklık?)")  # eski dosya yerinde kalır
    out = []
    for row in [r for r in re.findall(r"<tr[^>]*>(.*?)</tr>", table.group(0), re.S) if "<td" in r]:
        c = [clean(x) for x in re.split(r"<td[^>]*>", row)[1:]]  # e-Devlet HTML'inde </td> eksik olabiliyor
        idx = int(re.search(r"index=(\d+)", row).group(1))
        tel = phone(c[3])
        key = hashlib.sha1(f"{il}|{c[1]}|{tel}".encode()).hexdigest()[:12]
        if key not in coords:  # eczane konumu değişmez; bir kez çekilir
            harita = client.get(f"{BASE}?harita=Goster&index={idx}")
            nums = re.findall(r"parseFloat\(([-\d.]+)\)", harita)[:2]
            coords[key] = [float(nums[0]), float(nums[1])] if len(nums) == 2 else None
            time.sleep(0.4)
        out.append({"id": key, "ad": title_tr(c[1]), "ilce": c[0], "adres": c[2], "tel": tel,
                    "baslangic": parse_dt(c[4]).isoformat(), "bitis": parse_dt(c[5]).isoformat(),
                    "durum": c[6]})
    return out


def valid_coord(c):
    return c is not None and TURKIYE[0] <= c[0] <= TURKIYE[1] and TURKIYE[2] <= c[1] <= TURKIYE[3]


def varsayilan_saat(gun):
    """Saat yayınlamayan odalar için: pazar 08:30, diğer günler 18:00 başlar; ertesi sabah 08:30 biter."""
    bas = datetime.combine(gun, datetime.min.time(), TR).replace(hour=8 if gun.weekday() == 6 else 18,
                                                                  minute=30 if gun.weekday() == 6 else 0)
    return bas, datetime.combine(gun + timedelta(days=1), datetime.min.time(), TR).replace(hour=8, minute=30)


def oda_query(il, gunler, coords):
    """e-Devlet'e girmeyen iller: eczacı odası sitesi (odalar.py). Çıktı query() ile aynı biçimde."""
    out = []
    for r in ODALAR[il][1](OdaClient(), gunler):
        tel = phone(r["tel"])
        key = hashlib.sha1(f"{il}|{r['ad'].upper()}|{tel}".encode()).hexdigest()[:12]
        if r["lat"] is not None:
            coords[key] = [r["lat"], r["lon"]]  # oda bir gün konum verdiyse sonraki günlerde de kullanılır
        bas, bit = (r["bas"], r["bit"]) if r["bas"] and r["bit"] else varsayilan_saat(r["gun"])
        out.append({"id": key, "ad": title_tr(r["ad"]), "ilce": title_tr(r["ilce"]) or ILLER[il], "adres": r["adres"],
                    "tel": tel, "baslangic": bas.isoformat(), "bitis": bit.isoformat(), "durum": "Onaylanmış",
                    "gun": r["gun"].isoformat()})
    return out


def build_il(client, il, now, coords):
    state_file = CACHE / f"nobet_{il}.json"
    known = {e["id"] + e["baslangic"]: e for e in json.loads(state_file.read_text())} if state_file.exists() else {}
    bugun_yok = False
    if il in ODALAR:  # dünden itibaren 9 gün; takvim için ileri günler de gelir
        rows = oda_query(il, [now.date() + timedelta(days=i) for i in range(-1, 8)], coords)
        taze = {r["gun"] for r in rows}  # odanın yeniden yayınladığı günlerin eski kayıtları atılır (değişmiş olabilir)
        known = {k: v for k, v in known.items() if v.get("gun") not in taze}
        known.update({r["id"] + r["baslangic"]: r for r in rows})
        bugun_yok = now.date().isoformat() not in taze
    for day in (() if il in ODALAR else (now.date(), now.date() + timedelta(days=1))):
        rows = query(client, il, datetime.combine(day, datetime.min.time()), coords)
        if rows is None:
            bugun_yok |= day == now.date()
            continue
        for r in rows:
            known[r["id"] + r["baslangic"]] = r
        time.sleep(1)
    # Bitmiş nöbetleri at; dünün listesindeki hâlâ açık olanlar kalır.
    known = {k: v for k, v in known.items() if datetime.fromisoformat(v["bitis"]) > now}
    state_file.write_text(json.dumps(list(known.values()), ensure_ascii=False))

    eczaneler, atlanan = [], {"onaysiz": 0, "konumsuz": 0, "telefonsuz": 0}
    for e in sorted(known.values(), key=lambda e: (e["baslangic"], e["ilce"], e["ad"])):
        if e["durum"] != "Onaylanmış":
            atlanan["onaysiz"] += 1
            continue
        c = coords.get(e["id"])
        if not e["tel"]:
            atlanan["telefonsuz"] += 1
        if not valid_coord(c):
            atlanan["konumsuz"] += 1  # listede kalır ama "konum belirsiz" gösterilir, mesafe uydurulmaz
        item = {k: e[k] for k in ("id", "ad", "ilce", "adres", "tel", "baslangic", "bitis")}
        item["lat"], item["lon"] = (c[0], c[1]) if valid_coord(c) else (None, None)
        eczaneler.append(item)
    doc = {"il": il, "ilAdi": ILLER[il], "guncellendi": now.isoformat(timespec="seconds"), "kaynak": ODALAR[il][0] if il in ODALAR else KAYNAK,
           "bugunYayinda": not bugun_yok, "atlanan": atlanan, "eczaneler": eczaneler}
    (OUT / "il").mkdir(parents=True, exist_ok=True)
    (OUT / "il" / f"{il}.json").write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")))
    return doc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--il", type=int, nargs="*", default=[])
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args()
    iller = sorted(ILLER) if args.all else args.il
    if not iller:
        ap.error("--il veya --all ver")
    CACHE.mkdir(exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    coords_file = CACHE / "koordinatlar.json"
    coords = json.loads(coords_file.read_text()) if coords_file.exists() else {}
    now = datetime.now(TR)

    def tur(liste):  # bir il bozulursa diğerleri devam eder; o ilin eski dosyası yerinde kalır
        client, hatali = Client(), []
        for il in liste:
            try:
                doc = build_il(client, il, now, coords)
                print(f"{il:2} {ILLER[il]:15} {len(doc['eczaneler']):4} eczane  atlanan={doc['atlanan']}", file=sys.stderr)
            except Exception as e:
                hatali.append(il)
                print(f"{il:2} {ILLER[il]:15} HATA: {e}", file=sys.stderr)
            finally:
                coords_file.write_text(json.dumps(coords))
        return hatali

    hatali = tur(iller)
    if hatali:  # e-Devlet arada bağlantı kesiyor: hata verenler bir dakika sonra bir kez daha
        time.sleep(60)
        hatali = tur(hatali)
    (OUT / "iller.json").write_text(json.dumps(
        [{"plaka": k, "ad": v} for k, v in sorted(ILLER.items(), key=lambda kv: kv[1])], ensure_ascii=False))


if __name__ == "__main__":
    main()
