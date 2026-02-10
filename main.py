import asyncio
import logging
import io

from aiogram import Bot, Dispatcher, types, F, Router
from aiogram.types import Message
from aiogram.filters import Command

from config import BOT_TOKEN
from files_handler import extract_text_from_docx, extract_text_from_pdf, extract_text_from_txt
from hr_service import AsyncHRHelperService

# Настройка логирования
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')
logger = logging.getLogger(__name__)

# Инициализация объектов
hr_helper = AsyncHRHelperService()

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
router = Router()
dp.include_router(router) 

# Константа максимально допустимого размера (в байтах)
# 5 МБ = 5 * 1024 * 1024
MAX_FILE_SIZE = 5 * 1024 * 1024 

@dp.message(Command("start"))
async def start(message: types.Message):
    await message.answer("Пришли мне docx/pdf/txt файл резюме или краткий текст резюме одним сообщением!")

@dp.message(Command("load"))
async def start(message: types.Message):
    new_count = await hr_helper.load_vacancies()
    await message.answer(f"Добавлено {new_count} новых вакансий!")

@dp.message(F.text)
async def handle_question(message: types.Message):
    # Отправляем статус "печатает...", пока LLM думает
    await bot.send_chat_action(chat_id=message.chat.id, action="typing")
    
    try:
        answer = await hr_helper.find_best_matches(message.text)
        await message.reply(
            text=f"✅ **Анализ завершен!**\n\n{answer}",
            parse_mode="Markdown"
        )
    except Exception as e:
        logging.error(f"Error handling question: {e}")
        await message.reply("🧨 Произошла ошибка при анализе. Попробуйте еще раз.")

# Универсальный хендлер для документов
@router.message(F.document)
async def handle_resume_files(message: Message):
    file_name = message.document.file_name.lower()
    file_size = message.document.file_size  # Размер файла в байтах
    
    # Проверка поддерживаемых расширений
    if not (file_name.endswith('.docx') or file_name.endswith('.pdf') or file_name.endswith('.txt')):
        return # Игнорируем другие типы файлов
    
    # Проверка размера файла
    if file_size > MAX_FILE_SIZE:
        await message.reply(
            f"⚠️ **Файл слишком большой!**\n"
            f"Максимальный размер для анализа — 5 МБ.\n"
            f"Ваш файл: {round(file_size / (1024 * 1024), 2)} МБ."
        )
        return

    status_msg = await message.answer("⏳ Загружаю и анализирую ваше резюме...")
    await message.bot.send_chat_action(chat_id=message.chat.id, action="typing")
    
    try:
        # Получаем информацию о файле
        file_id = message.document.file_id
        file = await message.bot.get_file(file_id)
        
        # Скачиваем файл в память (BytesIO)
        file_data = io.BytesIO()
        await message.bot.download_file(file.file_path, file_data)
        file_data.seek(0) # Сбрасываем указатель в начало

        # Выбор парсера
        if file_name.endswith('.docx'):
            resume_text = extract_text_from_docx(file_data)
        elif file_name.endswith('.pdf'):
            resume_text = extract_text_from_pdf(file_data)
        else: # .txt
            resume_text = extract_text_from_txt(file_data)

        if not resume_text.strip():
            await status_msg.edit_text("❌ Не удалось извлечь текст из файла.")
            return

        # Отправляем текст в ваш HR RAG-сервис
        # Метод find_best_matches сделает Retrieval (ChromaDB) + Ranking (LLM)
        analysis_result = await hr_helper.find_best_matches(resume_text)

        # Отправляем финальный результат (Reply на сообщение с файлом)
        await message.reply(
            text=f"✅ **Анализ завершен!**\n\n{analysis_result}",
            parse_mode="Markdown"
        )
        await status_msg.delete()

    except Exception as e:
        logging.error(f"Ошибка при обработке файла: {e}")
        await status_msg.edit_text("🧨 Произошла ошибка при анализе файла. Попробуйте еще раз.")


async def main():
    # Удаляем старые сообщения, чтобы бот не "тупил" при старте
    await bot.delete_webhook(drop_pending_updates=True)

    await hr_helper.load_vacancies()

    print("Бот запущен...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

