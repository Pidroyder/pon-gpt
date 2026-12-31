# Импорт зависимостей
import requests

from history_manager import HistoryManager
from language_manager import LanguageManager
from prompt_manager import PromptManager

# Константы ссылок на api, модели, таймауты
API_URLS = (
    'https://api.apiaifree.com/v1/chat/completions',
    'https://api.apisfreellm.com/v1/chat/completions',
    'https://flm.stonech.at/v1/chat/completions',
)
MODEL_NAMES = ('free-ai', 'free-ai', 'auto')
TIMEOUT = (10, 45)


# Функция сбора сообщений для модели
def _build_messages(prompt: str, lang: str) -> list:
    '''Собирает системные промпты и историю диалога'''
    history_manager = HistoryManager()
    language_manager = LanguageManager()
    prompt_manager = PromptManager()

    system_prompts = language_manager.translate_prompts(lang)
    chat_id = history_manager.chat_manager.current_chat_id
    custom_prompt = prompt_manager.get_prompt(chat_id)

    chat_history = history_manager.get_history()
    if prompt:
        chat_history.append({'role': 'user', 'content': prompt})
    if not chat_history:
        chat_history = [{'role': 'user', 'content': prompt}]

    messages = [
        {'role': 'system', 'content': text}
        for text in system_prompts
    ]
    if custom_prompt:
        messages.append(
            {
                'role': 'system',
                'content': f'[ДОПОЛНИТЕЛЬНАЯ ИНСТРУКЦИЯ ПОЛЬЗОВАТЕЛЯ]: {custom_prompt}'
            }
        )

    for message in chat_history:
        if message.get('msg_type', 'text') != 'image':
            messages.append(
                {
                    'role': message['role'],
                    'content': message['content']
                }
            )
    return messages


# Функция получения ответа от нейросети
def get_ai_response(prompt: str, lang: str) -> str:
    '''Получает ответ нейросети через бесплатный OpenAI-совместимый API'''
    try:
        messages = _build_messages(prompt, lang)
        for url, model_name in zip(API_URLS, MODEL_NAMES):
            try:
                payload = {'model': model_name, 'messages': messages}
                response = requests.post(url, json=payload, timeout=TIMEOUT)
                response.raise_for_status()
                choices = response.json().get('choices') or []
                if not choices:
                    continue
                content = str(choices[0].get('message', {}).get('content') or '').strip()
                if content:
                    return content
            except Exception:
                continue
    except Exception:
        pass
    return False
