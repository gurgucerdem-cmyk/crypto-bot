#!/usr/bin/env python3
"""
🚀 Crypto Trading Bot - Telegram Controlled
Strategy: RSI + MACD + Bollinger Bands
Exchange: Binance
"""

import os
import time
import logging
import asyncio
from datetime import datetime
from dotenv import load_dotenv
import pandas as pd
import numpy as np
import ta
from binance.client import Client
from binance.exceptions import BinanceAPIException
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, ContextTypes
)

load_dotenv()
logging.basicConfig(
    format='%(asctime)s - %(levelname)s - %(message)s',
    level=logging.INFO,
    handlers=[
        logging.FileHandler('bot.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# ── CONFIG ────────────────────────────────────────────────────────────────────
TELEGRAM_TOKEN   = os.getenv("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
BINANCE_API_KEY  = os.getenv("BINANCE_API_KEY")
BINANCE_SECRET   = os.getenv("BINANCE_SECRET")
PAPER_TRADING    = os.getenv("PAPER_TRADING", "true").lower() == "true"

COINS = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "ADAUSDT"]
CAPITAL_PER_TRADE = float(os.getenv("CAPITAL_PER_TRADE", "100"))   # $ per trade
STOP_LOSS_PCT     = float(os.getenv("STOP_LOSS_PCT",     "3"))     # %
TAKE_PROFIT_PCT   = float(os.getenv("TAKE_PROFIT_PCT",  "6"))      # %
DAILY_LOSS_LIMIT  = float(os.getenv("DAILY_LOSS_LIMIT", "5"))      # %
INTERVAL          = Client.KLINE_INTERVAL_1HOUR

# ── STATE ─────────────────────────────────────────────────────────────────────
bot_running   = False
positions     = {}          # symbol -> {entry, qty, stop, target, side}
paper_balance = 1000.0
daily_pnl     = 0.0
total_pnl     = 0.0
trade_history = []
last_daily_reset = datetime.now().date()

# ── BINANCE ───────────────────────────────────────────────────────────────────
def get_binance_client():
    if BINANCE_API_KEY and BINANCE_SECRET:
        return Client(BINANCE_API_KEY, BINANCE_SECRET)
    return None

client = get_binance_client()

# ── INDICATORS ────────────────────────────────────────────────────────────────
def get_klines(symbol: str, limit: int = 100) -> pd.DataFrame:
    if client and not PAPER_TRADING:
        raw = client.get_klines(symbol=symbol, interval=INTERVAL, limit=limit)
    else:
        # Simulated/paper mode – still fetches real market data for analysis
        raw = Client("", "").get_klines(symbol=symbol, interval=INTERVAL, limit=limit)

    df = pd.DataFrame(raw, columns=[
        "time","open","high","low","close","volume",
        "close_time","quote_vol","trades","taker_buy","taker_sell","ignore"
    ])
    for col in ["open","high","low","close","volume"]:
        df[col] = df[col].astype(float)
    df["time"] = pd.to_datetime(df["time"], unit="ms")
    return df

def compute_signals(df: pd.DataFrame) -> dict:
    close = df["close"]

    # RSI
    rsi = ta.momentum.RSIIndicator(close, window=14).rsi()

    # MACD
    macd_obj  = ta.trend.MACD(close)
    macd_line = macd_obj.macd()
    macd_sig  = macd_obj.macd_signal()

    # Bollinger Bands
    bb      = ta.volatility.BollingerBands(close, window=20, window_dev=2)
    bb_low  = bb.bollinger_lband()
    bb_high = bb.bollinger_hband()
    bb_mid  = bb.bollinger_mavg()

    # EMA trend filter
    ema50  = ta.trend.EMAIndicator(close, window=50).ema_indicator()
    ema200 = ta.trend.EMAIndicator(close, window=200).ema_indicator()

    last = -1
    rsi_val      = rsi.iloc[last]
    macd_val     = macd_line.iloc[last]
    macd_sig_val = macd_sig.iloc[last]
    price        = close.iloc[last]
    bb_l         = bb_low.iloc[last]
    bb_h         = bb_high.iloc[last]
    ema50_val    = ema50.iloc[last]
    ema200_val   = ema200.iloc[last]

    # ── SIGNAL LOGIC ──────────────────────────────────────────────────────────
    # BUY when:  RSI < 35  AND  MACD crosses up  AND  price near lower BB  AND  EMA50 > EMA200
    buy_signal = (
        rsi_val < 40 and
        macd_val > macd_sig_val and
        macd_line.iloc[-2] <= macd_sig.iloc[-2] and   # fresh crossover
        price <= bb_l * 1.02 and
        ema50_val > ema200_val * 0.98
    )

    # SELL when: RSI > 65  AND  MACD crosses down  AND  price near upper BB
    sell_signal = (
        rsi_val > 60 and
        macd_val < macd_sig_val and
        macd_line.iloc[-2] >= macd_sig.iloc[-2] and
        price >= bb_h * 0.98
    )

    return {
        "price":      price,
        "rsi":        round(rsi_val, 2),
        "macd":       round(macd_val, 4),
        "macd_sig":   round(macd_sig_val, 4),
        "bb_low":     round(bb_l, 4),
        "bb_high":    round(bb_h, 4),
        "ema50":      round(ema50_val, 4),
        "ema200":     round(ema200_val, 4),
        "buy_signal": buy_signal,
        "sell_signal": sell_signal,
    }

# ── TRADING LOGIC ─────────────────────────────────────────────────────────────
async def open_position(symbol: str, sig: dict, app):
    global paper_balance, daily_pnl, positions

    price = sig["price"]
    qty   = round(CAPITAL_PER_TRADE / price, 6)
    stop  = round(price * (1 - STOP_LOSS_PCT / 100), 4)
    tgt   = round(price * (1 + TAKE_PROFIT_PCT / 100), 4)

    if PAPER_TRADING:
        if paper_balance < CAPITAL_PER_TRADE:
            return
        paper_balance -= CAPITAL_PER_TRADE
        positions[symbol] = {"entry": price, "qty": qty, "stop": stop, "target": tgt, "side": "LONG"}
        msg = (
            f"📈 *PAPER BUY* — {symbol}\n"
            f"💰 Giriş: `${price:,.4f}`\n"
            f"📦 Miktar: `{qty}`\n"
            f"🛑 Stop-Loss: `${stop:,.4f}`\n"
            f"🎯 Hedef: `${tgt:,.4f}`\n"
            f"📊 RSI: `{sig['rsi']}` | MACD: `{sig['macd']}`\n"
            f"💵 Kalan Bakiye: `${paper_balance:,.2f}`"
        )
    else:
        try:
            order = client.order_market_buy(symbol=symbol, quoteOrderQty=CAPITAL_PER_TRADE)
            qty   = float(order["executedQty"])
            positions[symbol] = {"entry": price, "qty": qty, "stop": stop, "target": tgt, "side": "LONG"}
            msg = (
                f"📈 *GERÇEK BUY* — {symbol}\n"
                f"💰 Giriş: `${price:,.4f}`\n"
                f"📦 Miktar: `{qty}`\n"
                f"🛑 Stop-Loss: `${stop:,.4f}`\n"
                f"🎯 Hedef: `${tgt:,.4f}`"
            )
        except BinanceAPIException as e:
            logger.error(f"Buy error {symbol}: {e}")
            return

    trade_history.append({"time": datetime.now(), "symbol": symbol, "side": "BUY", "price": price, "qty": qty})
    await app.bot.send_message(chat_id=TELEGRAM_CHAT_ID, text=msg, parse_mode="Markdown")


async def close_position(symbol: str, current_price: float, reason: str, app):
    global paper_balance, daily_pnl, total_pnl, positions

    if symbol not in positions:
        return

    pos   = positions.pop(symbol)
    pnl   = (current_price - pos["entry"]) * pos["qty"]
    pnl_p = ((current_price - pos["entry"]) / pos["entry"]) * 100

    if PAPER_TRADING:
        paper_balance += CAPITAL_PER_TRADE + pnl
    else:
        try:
            client.order_market_sell(symbol=symbol, quantity=pos["qty"])
        except BinanceAPIException as e:
            logger.error(f"Sell error {symbol}: {e}")

    daily_pnl += pnl
    total_pnl += pnl
    emoji = "✅" if pnl >= 0 else "❌"
    trade_history.append({"time": datetime.now(), "symbol": symbol, "side": "SELL", "price": current_price, "pnl": pnl})

    msg = (
        f"{emoji} *{'PAPER ' if PAPER_TRADING else ''}SELL* — {symbol}\n"
        f"📌 Neden: {reason}\n"
        f"💵 Çıkış: `${current_price:,.4f}`\n"
        f"📈 Giriş: `${pos['entry']:,.4f}`\n"
        f"{'💚' if pnl>=0 else '🔴'} PnL: `${pnl:+.2f}` ({pnl_p:+.2f}%)\n"
        f"📊 Toplam PnL: `${total_pnl:+.2f}`"
    )
    await app.bot.send_message(chat_id=TELEGRAM_CHAT_ID, text=msg, parse_mode="Markdown")


async def check_exits(app):
    for symbol in list(positions.keys()):
        try:
            df  = get_klines(symbol, limit=50)
            sig = compute_signals(df)
            price = sig["price"]
            pos   = positions[symbol]

            if price <= pos["stop"]:
                await close_position(symbol, price, "🛑 Stop-Loss", app)
            elif price >= pos["target"]:
                await close_position(symbol, price, "🎯 Take-Profit", app)
            elif sig["sell_signal"]:
                await close_position(symbol, price, "📉 Sinyal Tersine Döndü", app)
        except Exception as e:
            logger.error(f"Exit check error {symbol}: {e}")


async def scan_entries(app):
    global daily_pnl, last_daily_reset

    # Daily reset
    today = datetime.now().date()
    if today != last_daily_reset:
        daily_pnl = 0.0
        last_daily_reset = today

    # Daily loss limit check
    capital = paper_balance if PAPER_TRADING else float(client.get_asset_balance(asset="USDT")["free"])
    if daily_pnl < 0 and abs(daily_pnl) / capital * 100 >= DAILY_LOSS_LIMIT:
        logger.warning("Günlük kayıp limitine ulaşıldı, işlem yapılmıyor.")
        return

    for symbol in COINS:
        if symbol in positions:
            continue
        if len(positions) >= 3:   # max 3 açık pozisyon
            break
        try:
            df  = get_klines(symbol, limit=210)
            sig = compute_signals(df)
            if sig["buy_signal"]:
                await open_position(symbol, sig, app)
                await asyncio.sleep(1)
        except Exception as e:
            logger.error(f"Scan error {symbol}: {e}")


# ── BOT LOOP ──────────────────────────────────────────────────────────────────
async def trading_loop(app):
    global bot_running
    logger.info("Trading loop başladı.")
    while bot_running:
        try:
            await check_exits(app)
            await scan_entries(app)
        except Exception as e:
            logger.error(f"Loop error: {e}")
        await asyncio.sleep(300)   # 5 dakikada bir tara


# ── TELEGRAM COMMANDS ─────────────────────────────────────────────────────────
async def start_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    kb = [
        [InlineKeyboardButton("▶️ Botu Başlat",  callback_data="start_bot")],
        [InlineKeyboardButton("⏹ Botu Durdur",   callback_data="stop_bot")],
        [InlineKeyboardButton("📊 Durum",         callback_data="status")],
        [InlineKeyboardButton("💰 Bakiye",         callback_data="balance")],
        [InlineKeyboardButton("📋 Pozisyonlar",   callback_data="positions")],
        [InlineKeyboardButton("📈 İşlem Geçmişi", callback_data="history")],
    ]
    mode = "📝 PAPER (Sanal)" if PAPER_TRADING else "💸 GERÇEK"
    await update.message.reply_text(
        f"🤖 *Crypto Trading Bot*\n"
        f"Mod: {mode}\n"
        f"Durum: {'🟢 Çalışıyor' if bot_running else '🔴 Durdu'}\n\n"
        f"Aşağıdan kontrol edebilirsin:",
        reply_markup=InlineKeyboardMarkup(kb),
        parse_mode="Markdown"
    )

async def button_handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    global bot_running
    q = update.callback_query
    await q.answer()
    data = q.data

    if data == "start_bot":
        if not bot_running:
            bot_running = True
            asyncio.create_task(trading_loop(ctx.application))
            await q.edit_message_text("✅ Bot başlatıldı! 5 dk'da bir coin tarayacak.")
        else:
            await q.edit_message_text("⚠️ Bot zaten çalışıyor.")

    elif data == "stop_bot":
        bot_running = False
        await q.edit_message_text("⏹ Bot durduruldu.")

    elif data == "status":
        mode = "📝 PAPER" if PAPER_TRADING else "💸 GERÇEK"
        txt = (
            f"📊 *Bot Durumu*\n"
            f"Mod: {mode}\n"
            f"Durum: {'🟢 Çalışıyor' if bot_running else '🔴 Durdu'}\n"
            f"Açık Pozisyon: {len(positions)}\n"
            f"Günlük PnL: `${daily_pnl:+.2f}`\n"
            f"Toplam PnL: `${total_pnl:+.2f}`"
        )
        await q.edit_message_text(txt, parse_mode="Markdown")

    elif data == "balance":
        if PAPER_TRADING:
            txt = f"💰 Paper Bakiye: `${paper_balance:,.2f}`\nPnL: `${total_pnl:+.2f}`"
        else:
            bal = client.get_asset_balance(asset="USDT")
            txt = f"💰 USDT Bakiye: `${float(bal['free']):,.2f}`"
        await q.edit_message_text(txt, parse_mode="Markdown")

    elif data == "positions":
        if not positions:
            await q.edit_message_text("📋 Açık pozisyon yok.")
        else:
            lines = ["📋 *Açık Pozisyonlar*\n"]
            for sym, pos in positions.items():
                try:
                    df  = get_klines(sym, limit=5)
                    cur = df["close"].iloc[-1]
                    pnl = (cur - pos["entry"]) * pos["qty"]
                    lines.append(
                        f"• *{sym}*\n"
                        f"  Giriş: ${pos['entry']:,.4f} → Şimdi: ${cur:,.4f}\n"
                        f"  PnL: ${pnl:+.2f} | Stop: ${pos['stop']:,.4f} | Hedef: ${pos['target']:,.4f}\n"
                    )
                except:
                    lines.append(f"• {sym}: veri alınamadı\n")
            await q.edit_message_text("\n".join(lines), parse_mode="Markdown")

    elif data == "history":
        if not trade_history:
            await q.edit_message_text("📈 Henüz işlem yok.")
        else:
            last = trade_history[-10:]
            lines = ["📈 *Son 10 İşlem*\n"]
            for t in reversed(last):
                side_em = "🟢" if t["side"] == "BUY" else "🔴"
                pnl_str = f" | PnL: ${t.get('pnl', 0):+.2f}" if "pnl" in t else ""
                lines.append(f"{side_em} {t['symbol']} {t['side']} @ ${t['price']:,.4f}{pnl_str}")
            await q.edit_message_text("\n".join(lines), parse_mode="Markdown")


# ── MAIN ──────────────────────────────────────────────────────────────────────
def main():
    if not TELEGRAM_TOKEN:
        raise ValueError("TELEGRAM_TOKEN eksik! .env dosyasını kontrol et.")

    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CallbackQueryHandler(button_handler))

    logger.info("🚀 Bot başlatıldı. Telegram'da /start yaz!")
    app.run_polling(allowed_updates=["message", "callback_query"])

if __name__ == "__main__":
    main()
