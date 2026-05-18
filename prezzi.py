import os
import requests
import asyncio
import threading
from http.server import SimpleHTTPRequestHandler, HTTPServer
from bs4 import BeautifulSoup
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

TELEGRAM_TOKEN = "8470911952:AAG_PheaHLid_mtsXWJux9R6VlQ1_r02Igg"
FILE_DATABASE = "prodotti_salvati.txt"

# --- FINTO SERVER PER IL CLOUD ---
def avvia_finto_server():
    class SafeHandler(SimpleHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Bot Online!")
    port = int(os.environ.get("PORT", 8080))
    server = HTTPServer(("0.0.0.0", port), SafeHandler)
    server.serve_forever()

# --- FUNZIONI DI SCRAPING E TELEGRAM ---
def estrai_prezzo_amazon(url):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept-Language": "it-IT,it;q=0.9"
    }
    try:
        risposta = requests.get(url, headers=headers, timeout=10)
        if risposta.status_code == 200:
            soup = BeautifulSoup(risposta.text, "html.parser")
            classe_prezzo = soup.find("span", class_="a-price-whole")
            classe_centesimi = soup.find("span", class_="a-price-fraction")
            if classe_prezzo:
                prezzo_intero = classe_prezzo.get_text().strip().replace(",", "").replace(".", "")
                prezzo_centesimi = classe_centesimi.get_text().strip() if classe_centesimi else "00"
                return float(f"{prezzo_intero}.{prezzo_centesimi}")
        return None
    except Exception:
        return None

def salva_prodotto(chat_id, url, prezzo):
    with open(FILE_DATABASE, "a", encoding="utf-8") as f:
        f.write(f"{chat_id}|||{url}|||{prezzo}\n")

async def controllo_prezzi_periodico(context: ContextTypes.DEFAULT_TYPE):
    if not os.path.exists(FILE_DATABASE):
        return
    print("🔄 Controllo automatico dei prezzi...")
    rimasti = []
    with open(FILE_DATABASE, "r", encoding="utf-8") as f:
        righe = f.readlines()
    for riga in righe:
        if not riga.strip(): continue
        chat_id, url, prezzo_vecchio = riga.strip().split("|||")
        prezzo_vecchio = float(prezzo_vecchio)
        prezzo_nuovo = estrai_prezzo_amazon(url)
        if prezzo_nuovo and prezzo_nuovo < prezzo_vecchio:
            messaggio = f"📉 **SCONTO TROVATO!**\n\nUn prodotto è sceso!\n❌ Prima: {prezzo_vecchio:.2f}€\n✅ Ora: {prezzo_nuovo:.2f}€\n\n{url}"
            await context.bot.send_message(chat_id=chat_id, text=messaggio, parse_mode="Markdown")
            rimasti.append(f"{chat_id}|||{url}|||{prezzo_nuovo}\n")
        else:
            rimasti.append(riga)
    with open(FILE_DATABASE, "w", encoding="utf-8") as f:
        f.writelines(rimasti)

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Ciao! Sono attivo nel Cloud 24/7! Mandami un link di Amazon e lo terrò d'occhio! 💸")

async def gestisci_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    testo_utente = update.message.text
    chat_id = update.message.chat_id
    if "amazon" in testo_utente.lower() or "amzn" in testo_utente.lower():
        await update.message.reply_text("Vedo il link! Lo inserisco nel radar Cloud... 🔍")
        prezzo_attuale = estrai_prezzo_amazon(testo_utente)
        if prezzo_attuale:
            salva_prodotto(chat_id, testo_utente, prezzo_attuale)
            await update.message.reply_text(f"🎯 **Inserito nel radar h24!**\nPrezzo: {prezzo_attuale:.2f}€")
        else:
            await update.message.reply_text("❌ Errore lettura pagina, riprova tra un minuto!")

def main():
    # Avviamo il finto server in sottofondo
    threading.Thread(target=avvia_finto_server, daemon=True).start()
    
    print("Avvio del Bot Radar Cloud...")
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, gestisci_link))
    
    job_queue = app.job_queue
    job_queue.run_repeating(controllo_prezzi_periodico, interval=3600, first=10)
    
    app.run_polling()

if __name__ == '__main__':
    main()
