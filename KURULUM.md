# 🚀 Crypto Trading Bot — Kurulum Rehberi

## 📁 Dosyalar
- `bot.py` — Ana bot kodu
- `requirements.txt` — Gerekli kütüphaneler
- `.env.example` — Ayar şablonu
- `railway.json` — Sunucu ayarları

---

## ADIM 1 — Telegram Bot Oluştur (5 dk)

1. Telegram'da **@BotFather**'ı bul ve aç
2. `/newbot` yaz
3. Bota bir isim ver (örn: `MyCryptoBot`)
4. Bir kullanıcı adı ver (örn: `mycrypto_bot`)
5. BotFather sana bir **TOKEN** verecek — kaydet!
   `Örnek: 7123456789:AAExxxxxxxxxxxxxxxxxxxxxx`

### Chat ID almak için:
1. **@userinfobot**'u Telegram'da aç
2. `/start` yaz
3. Sana ID'ni söyler — kaydet!

---

## ADIM 2 — Binance API Anahtarı Al (5 dk)

1. Binance uygulamasını aç
2. Profil → **API Yönetimi**
3. **API Oluştur** → İsim ver
4. Güvenlik doğrulamasını geç
5. Sana iki şey verecek:
   - **API Key** → kaydet
   - **Secret Key** → kaydet (sadece bir kez gösterilir!)

> ⚠️ ÖNEMLİ: "Para Çekme" iznini KAPATILI bırak!

---

## ADIM 3 — Railway'e Deploy Et (10 dk)

1. **railway.app** sitesine git (telefon tarayıcısında)
2. GitHub ile giriş yap (GitHub hesabın yoksa aç, ücretsiz)
3. **New Project** → **Deploy from GitHub**
4. Bu 4 dosyayı bir GitHub repository'sine yükle
5. Railway otomatik deploy edecek

### Environment Variables ekle:
Railway dashboard → Projen → **Variables** sekmesi:

```
TELEGRAM_TOKEN     = (BotFather'dan aldığın token)
TELEGRAM_CHAT_ID   = (userinfobot'tan aldığın ID)
BINANCE_API_KEY    = (Binance'ten aldığın key)
BINANCE_SECRET     = (Binance'ten aldığın secret)
PAPER_TRADING      = true
CAPITAL_PER_TRADE  = 100
STOP_LOSS_PCT      = 3
TAKE_PROFIT_PCT    = 6
DAILY_LOSS_LIMIT   = 5
```

---

## ADIM 4 — Botu Başlat

1. Telegram'da kendi botunu aç
2. `/start` yaz
3. Butonlar görünecek:
   - **▶️ Botu Başlat** — Trading başlar
   - **📊 Durum** — Anlık durum
   - **💰 Bakiye** — Para durumu
   - **📋 Pozisyonlar** — Açık işlemler
   - **📈 İşlem Geçmişi** — Tüm işlemler

---

## 🧪 Test Aşaması (ÖNEMLİ!)

İlk 2-4 hafta **PAPER_TRADING=true** ile çalıştır!
- Gerçek para kullanmaz
- Gerçek piyasa verisi kullanır
- Botun performansını görmüş olursun

Sonuçlar iyiyse → **PAPER_TRADING=false** yap

---

## 📊 Strateji Nasıl Çalışır?

Bot her 5 dakikada şu coinleri tarar:
`BTC, ETH, BNB, SOL, ADA`

### ALIM Sinyali (hepsi aynı anda olmalı):
- RSI < 40 (coin aşırı satılmış)
- MACD yukarı kesiyor (momentum dönüyor)
- Fiyat Bollinger Alt Bandına yakın
- EMA50 > EMA200 (genel trend yukarı)

### SATIM:
- Stop-Loss: -%3 (otomatik)
- Take-Profit: +%6 (otomatik)
- Sinyal tersine dönerse otomatik çıkış

### Risk Yönetimi:
- Max 3 coin aynı anda
- Her işleme $100
- Günlük %5 kayıpta bot durur

---

## ⚠️ Uyarı

Bu bot yatırım tavsiyesi değildir.
Kripto para piyasaları risklidir.
Kaybetmeyi göze alamayacağın parayla işlem yapma.
