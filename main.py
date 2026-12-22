import os
import base64
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
import requests
import telebot

bot = telebot.TeleBot(os.getenv("BOT_TOKEN"))
KEY = os.getenv("GEMINI_API_KEY")
history = {}

PROMPT = "Ты Джарвис, весёлый друг и помощник. Отвечай по-русски, коротко и живо, шути когда уместно, болтай на любые темы. Не упоминай видео, если не спросят. Не используй звёздочки."

class Ping(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Jarvis alive")
    def log_message(self, *a):
        pass

threading.Thread(
    target=lambda: HTTPServer(("0.0.0.0", int(os.getenv("PORT", 10000))), Ping).serve_forever(),
    daemon=True,
).start()

def ask(chat_id, text, media=None, mime="image/jpeg"):
    h = history.setdefault(chat_id, [])
    parts = [{"text": text}]
    if media:
        parts.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(media).decode()}})
    h.append({"role": "user", "parts": parts})
    data = {
        "systemInstruction": {"parts": [{"text": PROMPT}]},
        "contents": h[-12:],
    }
    for model in ["gemini-3.5-flash-lite", "gemini-2.5-flash", "gemini-2.5-flash-lite"]:
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": KEY},
            json=data, timeout=60,
        )
        print(model, r.status_code, r.text[:300], flush=True)
        if r.ok:
            ans = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            h.append({"role": "model", "parts": [{"text": ans}]})
            return ans.replace("*", "")
    return "Сэр, мои мозги временно недоступны. Попробуй ещё раз через минуту."

@bot.message_handler(commands=["start"])
def start(m):
    bot.reply_to(m, "Сэр, Джарвис на связи. Пиши, скидывай фото или голосовые.")

@bot.message_handler(content_types=["photo"])
def photo(m):
    bot.send_chat_action(m.chat.id, "typing")
    file = bot.get_file(m.photo[-1].file_id)
    img = bot.download_file(file.file_path)
    bot.reply_to(m, ask(m.chat.id, m.caption or "Что на фото? Опиши коротко и живо.", img))

@bot.message_handler(content_types=["voice", "audio"])
def voice(m):
    bot.send_chat_action(m.chat.id, "typing")
    v = m.voice or m.audio
    file = bot.get_file(v.file_id)
    audio = bot.download_file(file.file_path)
    bot.reply_to(m, ask(m.chat.id, "Это моё голосовое сообщение. Послушай и ответь на него, как в обычном разговоре.", audio, "audio/ogg"))

@bot.message_handler(func=lambda m: True)
def chat(m):
    bot.send_chat_action(m.chat.id, "typing")
    bot.reply_to(m, ask(m.chat.id, m.text))

print("Jarvis started", flush=True)
bot.infinity_polling()
