import os
import telebot

TOKEN = os.getenv("BOT_TOKEN")
bot = telebot.TeleBot(TOKEN)

@bot.message_handler(commands=['start'])
def start(m):
    bot.send_message(m.chat.id, "Сэр! Я Джарвис, на связи 24/7. Напиши мне: придумай объявление или придумай идеи для видео")

@bot.message_handler(func=lambda m: True)
def answer(m):
    text = m.text.lower()
    if "объявление" in text:
        bot.send_message(m.chat.id, "Готовое объявление:\n🔥 Срочно! Качественно и недорого!\nПиши мне, договоримся! ✅")
    elif "идеи" in text or "видео" in text:
        bot.send_message(m.chat.id, "5 идей для видео:\n1. День из моей жизни\n2. Что я умею делать?\n3. Топ-3 ошибки новичков\n4. Как я заработал первые деньги\n5. Отвечаю на вопросы подписчиков")
    else:
        bot.send_message(m.chat.id, "Понял, Сэр! Напиши 'придумай объявление' или 'придумай идеи для видео'")

bot.polling(none_stop=True)
