# Nöbetçi eczane verisi

Türkiye'deki nöbetçi eczaneleri e-Devlet'teki **TİTCK Nöbetçi Eczane Sorgulama** hizmetinden il il çeker ve statik JSON olarak yayınlar. Yapay zeka yok, sadece HTML ayrıştırma (`build_data.py`). e-Devlet'e liste girmeyen 12 il (Artvin, Aydın, Burdur, Edirne, Eskişehir, Hakkari, Kayseri, Kırşehir, Konya, Malatya, Muş, Kilis) bağlı oldukları eczacı odasının sitesinden okunur (`odalar.py`); bunlarda takvim için 8 günlük liste gelir. Her saat GitHub Actions ile güncellenir.

- `v1/iller.json`: il listesi
- `v1/il/{plaka}.json`: o ildeki onaylı nöbetçi eczaneler (nöbet başlangıç/bitiş, telefon, koordinat)

Nöbetler son anda değişebilir; gitmeden önce eczaneyi aramak önerilir.
