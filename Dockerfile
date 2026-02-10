FROM python:3.11

# Устанавливаем системные зависимости для работы с сетью и компиляции
# gcc нужен для некоторых библиотек (например, если ChromaDB будет пересобирать бинарники)
RUN DEBIAN_FRONTEND=noninteractive apt-get update && \
    apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    libmupdf-dev \
    && rm -rf /var/lib/apt/lists/*

# Устанавливаем рабочую директорию
WORKDIR /app

# Копируем файл зависимостей
COPY requirements.txt .

# Устанавливаем библиотеки
# --no-cache-dir уменьшает размер образа
RUN pip install --no-cache-dir -r requirements.txt

# Копируем весь исходный код проекта
COPY . .

# Создаем папку для векторной БД, если она не проброшена через volume
RUN mkdir -p /app/jobs_vector_db

# Команда запуска бота
# Используем python -u для моментального вывода логов в консоль Docker
CMD ["python", "-u", "main.py"]
