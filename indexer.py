import asyncio
import pandas as pd
import chromadb
from chromadb.utils import embedding_functions
from chromadb.config import Settings
from typing import List, Dict, Any
from concurrent.futures import ThreadPoolExecutor

from config import DB_PATH, VACANCIES_PATH

class AsyncVacancyIndexer:
    def __init__(self, db_path: str = DB_PATH):
        # ChromaDB пока не имеет нативного async API, поэтому работаем через обертку
        self.client = chromadb.PersistentClient(path=db_path, settings=Settings(anonymized_telemetry=False))
        self.ef = embedding_functions.DefaultEmbeddingFunction()
        self.collection = self.client.get_or_create_collection(
            name="vacancies", 
            embedding_function=self.ef
        ) 
        # Executor для блокирующих вызовов ChromaDB
        self.executor = ThreadPoolExecutor(max_workers=4)

    async def get_existing_ids(self) -> set:
        """Асинхронное получение всех ID из базы."""
        loop = asyncio.get_running_loop()
        # Выполняем блокирующее чтение в отдельном потоке
        result = await loop.run_in_executor(self.executor, self.collection.get)
        return set(result['ids'])

    async def index_new_vacancies(self):
        """Основной метод асинхронной индексации."""
        # 1. Читаем CSV (это быстро, но можно и асинхронно через aiofiles)
        df = pd.read_csv(VACANCIES_PATH)
        
        # 2. Получаем ID (не блокируя event loop)
        existing_ids = await self.get_existing_ids()
        
        documents, metadatas, ids = [], [], []

        for _, row in df.iterrows():
            uid = str(row['uid'])
            if uid not in existing_ids:
                combined_text = f"Title: {row['job_title']}\nDescription: {row['job_description']}"
                documents.append(combined_text)
                metadatas.append({
                    "job_title": row['job_title'],
                    "uid": row['uid'],
                    "id_original": str(row['id'])
                })
                ids.append(uid)

        # 3. Самая тяжелая часть: генерация весов и запись
        if ids:
            print(f"Начинаю асинхронную вставку {len(ids)} вакансий...")
            loop = asyncio.get_running_loop()
            
            # Вставка — это тяжелая CPU задача (эмбеддинги), пускаем в executor
            await loop.run_in_executor(
                self.executor, 
                self.collection.upsert, 
                ids, 
                None, # embeddings генерируются автоматически внутри upsert
                metadatas, 
                documents
            )
            return len(ids)
        return 0
    
    async def retrieve_top_vacancies(self, resume_text: str, k: int = 5) -> List[Dict[str, Any]]:
        """
        Поиск в векторной базе (Retrieval).
        Вынесено в отдельный метод для unit-тестирования точности поиска.
        """
        loop = asyncio.get_running_loop()
    
        # Выполняем поиск
        results = await loop.run_in_executor(
            self.executor, 
            lambda: self.collection.query(
                query_texts=[resume_text],
                n_results=k
            )
        )

        # Извлекаем списки из вложенных структур (берем индекс [0])
        # Если база ничего не нашла, списки могут быть пустыми
        uids = results['ids'][0] if results['ids'] else []
        docs = results['documents'][0] if results['documents'] else []
        metas = results['metadatas'][0] if results['metadatas'] else []
        dists = results['distances'][0] if results['distances'] else []

        candidates = []

        # Собираем данные в список словарей
        for i in range(len(uids)):
            candidates.append({
                "uid": uids[i],
                "document": docs[i] if i < len(docs) else "",
                "metadata": metas[i] if i < len(metas) else {},
                "distance": dists[i] if i < len(dists) else float('inf')
            })

        return candidates



