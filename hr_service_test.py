import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from hr_service import AsyncHRHelperService

@pytest.fixture
def mock_indexer(mocker):
    """Мокаем весь класс индексатора."""
    # Патчим путь импорта в зависимости от того, где лежит сервис
    # Предполагаем, что AsyncHRHelperService импортирует AsyncVacancyIndexer из indexer.py
    mock = mocker.patch("service.AsyncVacancyIndexer", autospec=True)
    instance = mock.return_value
    
    # Настраиваем возвращаемое значение для поиска вакансий
    instance.retrieve_top_vacancies = AsyncMock(return_value=[
        {
            "uid": "test_uid_1",
            "document": "Description of Python Developer",
            "metadata": {"job_title": "Python Developer"}
        }
    ])
    return instance

@pytest.fixture
def hr_service(mock_indexer, mocker):
    """Инициализируем сервис с замоканным индексатором и промптом."""
    # Мокаем чтение файла промпта, чтобы не зависеть от файловой системы
    fake_prompt = "Resume: {resume_text}\nContext: {candidates_context}"
    mocker.patch("os.path.exists", return_value=True)
    mocker.patch("builtins.open", mocker.mock_open(read_data=fake_prompt))
    
    # Мокаем переменные конфига
    mocker.patch("service.OPENAI_API_KEY", "fake_key")
    mocker.patch("service.PROMT_PATH", "fake_path.txt")
    mocker.patch("service.MODEL_NAME", "fake_model")
    
    return AsyncHRHelperService()

@pytest.mark.asyncio
async def test_load_vacancies(hr_service, mock_indexer):
    """Проверка вызова метода загрузки вакансий."""
    mock_indexer.index_new_vacancies.return_value = 10
    
    count = await hr_service.load_vacancies()
    
    assert count == 10
    mock_indexer.index_new_vacancies.assert_called_once()

def test_prepare_llm_prompt(hr_service):
    """Проверка сборки текста промпта."""
    resume = "My experience in Python"
    candidates = [{
        "uid": "123",
        "document": "Python Job Desc",
        "metadata": {"job_title": "Python Dev"}
    }]
    
    prompt = hr_service.prepare_llm_prompt(resume, candidates)
    
    assert resume in prompt
    assert "123" in prompt
    assert "Python Dev" in prompt

@pytest.mark.asyncio
async def test_rank_with_llm(hr_service, mocker):
    """Проверка взаимодействия с OpenAI API."""
    # Создаем структуру ответа OpenAI: response.choices[0].message.content
    mock_response = MagicMock()
    mock_choice = MagicMock()
    mock_choice.message.content = "ID: test_uid_1 is the best match"
    mock_response.choices = [mock_choice]
    
    # Патчим метод create
    mocker.patch.object(
        hr_service.llm.chat.completions, 
        'create', 
        new_callable=AsyncMock, 
        return_value=mock_response
    )

    result = await hr_service.rank_with_llm("Some prompt")
    
    assert "test_uid_1" in result
    hr_service.llm.chat.completions.create.assert_called_once()

@pytest.mark.asyncio
async def test_find_best_matches_full_pipeline(hr_service, mock_indexer, mocker):
    """Интеграционный тест: от резюме до финального ответа LLM."""
    
    # 1. Настраиваем возврат от индексатора
    mock_indexer.retrieve_top_vacancies.return_value = [
        {"uid": "job_99", "document": "Data Science", "metadata": {"job_title": "DS"}}
    ]
    
    # 2. Настраиваем возврат от LLM
    mock_response = MagicMock()
    mock_response.choices = [MagicMock()]
    mock_response.choices[0].message.content = "Best match is job_99"
    mocker.patch.object(hr_service.llm.chat.completions, 'create', new_callable=AsyncMock, return_value=mock_response)

    # Выполняем
    result = await hr_service.find_best_matches("I love data science")

    assert "job_99" in result
    mock_indexer.retrieve_top_vacancies.assert_called_once_with("I love data science", k=5)

@pytest.mark.asyncio
async def test_find_best_matches_empty_db(hr_service, mock_indexer):
    """Проверка поведения при пустой базе данных."""
    mock_indexer.retrieve_top_vacancies.return_value = []
    
    result = await hr_service.find_best_matches("Anything")
    
    assert "не найдено подходящих вакансий" in result
