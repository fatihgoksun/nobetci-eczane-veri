# Nöbetçi eczane verisi

Türkiye'deki nöbetçi eczaneleri e-Devlet'teki **TİTCK Nöbetçi Eczane Sorgulama** hizmetinden il il çeker ve statik JSON olarak yayınlar. Yapay zeka yok, sadece HTML ayrıştırma (`build_data.py`). Her saat GitHub Actions ile güncellenir.

- `v1/iller.json`: il listesi
- `v1/il/{plaka}.json`: o ildeki onaylı nöbetçi eczaneler (nöbet başlangıç/bitiş, telefon, koordinat)

Nöbetler son anda değişebilir; gitmeden önce eczaneyi aramak önerilir.
