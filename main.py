import os
import io
import base64
import random
import threading
import urllib.parse
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
import requests
import telebot

bot = telebot.TeleBot(os.getenv("BOT_TOKEN"))
KEY = os.getenv("GEMINI_API_KEY")
history = {}

PROMPT = "Ты Джарвис, весёлый друг и помощник. Отвечай по-русски, коротко и живо, шути когда уместно, болтай на любые темы. Не упоминай видео, если не спросят. Не используй звёздочки. Если вопрос про свежие события, погоду, цены, новости или спорт, обязательно поищи в интернете и отвечай по найденному."

SEARCH_WORDS = ["погод", "новост", "курс", "цена", "стоит", "сегодня", "завтра", "вчера", "матч", "счёт", "счет", "выиграл", "последн", "актуальн", "погугли", "найди в интернете", "что нового"]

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
    today = datetime.now(timezone(timedelta(hours=5))).strftime("%d.%m.%Y %H:%M")
    data = {
        "systemInstruction": {"parts": [{"text": PROMPT + f" Сейчас {today} по времени Казахстана."}]},
        "contents": h[-12:] + [{"role": "user", "parts": parts}],
    }
    if not media and any(w in text.lower() for w in SEARCH_WORDS):
        data["tools"] = [{"googleSearch": {}}]
    for model in ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash", "gemini-3.6-flash"]:
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": KEY},
            json=data, timeout=60,
        )
        print(model, r.status_code, r.text[:300], flush=True)
        if r.ok:
            cand = r.json()["candidates"][0]
            ans = "".join(p.get("text", "") for p in cand["content"]["parts"])
            h.append({"role": "user", "parts": [{"text": text}]})
            h.append({"role": "model", "parts": [{"text": ans}]})
            chunks = cand.get("groundingMetadata", {}).get("groundingChunks", [])
            links = []
            for c in chunks:
                web = c.get("web", {})
                if web.get("uri") and web["uri"] not in links:
                    links.append(web["uri"])
            if links:
                ans += "\n\nИсточники:\n" + "\n".join(links[:3])
            return ans.replace("*", "")
    return "Сэр, мои мозги временно недоступны. Попробуй ещё раз через минуту."

def translate(prompt):
    for model in ["gemini-3.1-flash-lite", "gemini-3.5-flash-lite"]:
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": KEY},
                json={"contents": [{"parts": [{"text": "Rewrite this as a detailed English prompt for an image generator. Keep every attribute, clothing and object from the request, describe them explicitly on the main subject. Reply with the prompt only: " + prompt}]}]},
                timeout=30,
            )
            print("translate", model, r.status_code, flush=True)
            if r.ok:
                return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        except Exception as e:
            print("translate error", e, flush=True)
    return prompt

def draw(m, prompt):
    bot.send_chat_action(m.chat.id, "upload_photo")
    prompt = translate(prompt)
    print("prompt:", prompt, flush=True)
    url = "https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt) + f"?width=1024&height=1024&model=zimage&enhance=true&seed={random.randint(1, 999999)}&nologo=true"
    try:
        r = requests.get(url, timeout=120)
        print("image", r.status_code, len(r.content), flush=True)
        if r.ok and len(r.content) > 10000:
            bot.send_photo(m.chat.id, io.BytesIO(r.content), caption="Готово, сэр. Как вам?")
            return
    except Exception as e:
        print("image error", e, flush=True)
    bot.reply_to(m, "Сэр, художник временно недоступен. Попробуй ещё раз.")

@bot.message_handler(commands=["start"])
def start(m):
    bot.reply_to(m, "Сэр, Джарвис на связи. Пиши, скидывай фото или голосовые. Могу поискать в интернете и нарисовать картинку, просто скажи: нарисуй кота.")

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
    text = (m.text or "").strip()
    low = text.lower()
    for word in ["нарисуй", "сгенерируй", "нарисовать", "картинку", "изображение"]:
        if low.startswith(word):
            prompt = text[len(word):].strip(" :,-") or "красивый робот Джарвис"
            draw(m, prompt)
            return
    bot.send_chat_action(m.chat.id, "typing")
    bot.reply_to(m, ask(m.chat.id, text))

print("Jarvis started", flush=True)
bot.infinity_polling()
