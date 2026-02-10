import os
from openai import AsyncOpenAI
from typing import List, Dict, Any
import logging

from indexer import AsyncVacancyIndexer
from config import OPENAI_API_KEY, PROMT_PATH, OPENAI_BASE_URL, MODEL_NAME, DB_PATH

# Настройка логирования
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')
logger = logging.getLogger(__name__)


class AsyncHRHelperService:
    def __init__(self, db_path: str = DB_PATH, model_name: str = None):
        # 1. Загружаем шаблон промпта из файла
        if not os.path.exists(PROMT_PATH):
            raise FileNotFoundError(f"Файл промпта {PROMT_PATH} не найден!")
            
        with open(PROMT_PATH, 'r', encoding='utf-8') as f:
            self.prompt_template = f.read()

        # 2. Инициализация векторной БД
        self.indexer = AsyncVacancyIndexer(db_path)
        
        # 3. Инициализация LLM
        if OPENAI_BASE_URL:
            self.llm = AsyncOpenAI(
                api_key=OPENAI_API_KEY,
                base_url=OPENAI_BASE_URL
            )
        else:
            self.llm = AsyncOpenAI(api_key=OPENAI_API_KEY)

        self.model_name = model_name or MODEL_NAME

    async def load_vacancies(self):
        new_count = await self.indexer.index_new_vacancies()
        print(f"Добавлено {new_count} новых вакансий!") 
        return new_count

    def prepare_llm_prompt(self, resume_text: str, candidates: List[Dict[str, Any]]) -> str:
        """
        Подготовка промпта через заполнение шаблона.
        """
        context_parts = []
        
        for idx, cand in enumerate(candidates, 1):
            title = cand['metadata'].get('job_title', 'Без названия')
            cand_id = cand['metadata'].get('id_original', cand['uid'])
            desc = cand['document']
            context_parts.append(f"ВАКАНСИЯ №{idx} (ID: {cand_id}):\n{title}\n{desc}\n")
        
        candidates_context = "\n---\n".join(context_parts)
        
        # Заполняем шаблон из файла
        try:
            return self.prompt_template.format(
                resume_text=resume_text, 
                candidates_context=candidates_context
            )
        except KeyError as e:
            logger.error(f"Ошибка в шаблоне промпта: отсутствует плейсхолдер {e}")
            return f"Ошибка подготовки данных. Контекст: {candidates_context}"

    async def rank_with_llm(self, prompt: str) -> str:
        """
        Анализ через LLM (Ranking).
        Вынесено отдельно для тестирования интеграции с API.
        """
        response = await self.llm.chat.completions.create(
            model=self.model_name,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2 # Небольшая креативность для обоснования, но строгость в выборе
        )
        return response.choices[0].message.content

    async def find_best_matches(self, resume_text: str) -> str:
        """Главный пайплайн: Поиск -> Промпт -> LLM."""
        # 1. Поиск (Retrieval)
        top_5 = await self.indexer.retrieve_top_vacancies(resume_text, k=5)
        if not top_5:
            return "В базе данных не найдено подходящих вакансий."
            
        # 2. Сборка промпта из файла
        prompt = self.prepare_llm_prompt(resume_text, top_5)
        
        # 3. Вердикт (Ranking)
        return await self.rank_with_llm(prompt)
        

