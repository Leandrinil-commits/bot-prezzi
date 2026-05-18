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
SCRAPER_API_KEY = "612b222fbdf7951245d9055a1fd0eaee"

# --- FINTO SERVER PER IL CLOUD ---
def avvia_finto_server():
    class SafeHandler(SimpleHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Bot Online con Proxy e Cancella!")
    port = int(os.environ.get("PORT", 8080))
    server = HTTPServer(("0.0.0.0", port), SafeHandler)
    server.serve_forever()

# --- FUNZIONE DI SCRAPING TRAMITE PROXY ---
def estrai_prezzo_amazon(url):
    payload = {
        'api_key': SCRAPER_API_KEY,
        'url': url,
        'country_code': 'it'
    }
    try:
        risposta = requests.get('http://api.scraperapi.com', params=payload, timeout=30)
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
    await update.message.reply_text("Ciao! Mandami un link Amazon per il radar h24.\n\nComandi utili:\n📋 /lista - Vedi i tuoi prodotti\n❌ /cancella [numero] - Elimina un prodotto")

async def lista_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = str(update.message.chat_id)
    if not os.path.exists(FILE_DATABASE):
        await update.message.reply_text("La tua lista radar è vuota!")
        return
    
    messaggio = "📋 **Prodotti nel tuo Radar:**\n\n"
    indice = 1
    trovati = False
    with open(FILE_DATABASE, "r", encoding="utf-8") as f:
        for riga in f:
            if riga.strip() and riga.startswith(chat_id):
                _, url, prezzo = riga.strip().split("|||")
                messaggio += f"*{indice}.* Prezzo iniziale: {float(prezzo):.2f}€\n🔗 {url}\n\n"
                indice += 1
                trovati = True
                
    if trovati:
        messaggio += "💡 Per rimuovere un prodotto usa: `/cancella numero` (es: `/cancella 1`)"
        await update.message.reply_text(messaggio, parse_mode="Markdown", disable_web_page_preview=True)
    else:
        await update.message.reply_text("La tua lista radar è vuota!")

async def cancella_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = str(update.message.chat_id)
    if not context.args:
        await update.message.reply_text("Specifica il numero del prodotto da cancellare! Es: `/cancella 1`", parse_mode="Markdown")
        return
    
    try:
        numero_da_cancellare = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Inserisci un numero valido!")
        return

    if not os.path.exists(FILE_DATABASE):
        await update.message.reply_text("Non hai prodotti salvati.")
        return

    righe_salvate = []
    with open(FILE_DATABASE, "r", encoding="utf-8") as f:
        righe_salvate = f.readlines()

    nuove_righe = []
    indice_corrente = 1
    cancellato = False

    for riga in righe_salvate:
        if riga.strip():
            if riga.startswith(chat_id):
                if indice_corrente == numero_da_cancellare:
                    cancellato = True
                    # Saltiamo questa riga così viene eliminata
                    indice_corrente += 1
                    continue
                indice_corrente += 1
            nuove_righe.append(riga)

    with open(FILE_DATABASE, "w", encoding="utf-8") as f:
        f.writelines(nuove_righe)

    if cancellato:
        await update.message.reply_text(f"✅ Prodotto numero {numero_da_cancellare} rimosso dal radar!")
    else:
        await update.message.reply_text("❌ Numero non trovato nella tua lista.")

async def gestisci_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    testo_utente = update.message.text
    chat_id = update.message.chat_id
    if "amazon" in testo_utente.lower() or "amzn" in testo_utente.lower():
        await update.message.reply_text("Vedo il link! Sto usando il tunnel Proxy per leggere Amazon senza blocchi... 🛡️")
        prezzo_attuale = estrai_prezzo_amazon(testo_utente)
        if prezzo_attuale:
            salva_prodotto(chat_id, testo_utente, prezzo_attuale)
            await update.message.reply_text(f"🎯 **Inserito nel radar h24!**\nPrezzo: {prezzo_attuale:.2f}€")
        else:
            await update.message.reply_text("❌ Errore temporaneo di lettura. Amazon è blindata, riprova tra un minuto!")

def main():
    threading.Thread(target=avvia_finto_server, daemon=True).start()
    
    print("Avvio del Bot Radar Cloud Definitivo...")
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("lista", lista_command))
    app.add_handler(CommandHandler("cancella", cancella_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, gestisci_link))
    
    job_queue = app.job_queue
    job_queue.run_repeating(controllo_prezzi_periodico, interval=3600, first=10)
    
    app.run_polling()

if __name__ == '__main__':
    main()
