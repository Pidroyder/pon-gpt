# Импорт библиотек
import html
import json
import os

import requests
from kivy.utils import platform
if platform == 'android':
    try:
        from android.storage import app_storage_path
    except Exception:
        app_storage_path = None
else:
    app_storage_path = None

OCR_SPACE_URL = 'https://api.ocr.space/parse/image'
OCR_SPACE_KEY = 'helloworld'
UPLOAD_URL = 'https://yandex.com/images/touch/search'
SEARCH_URL = 'https://yandex.ru/images/search'
ALT_SEARCH_URL = 'https://yandex.com/images/search'
HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Linux; Android 13; Mobile) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36',
    'Accept': 'application/json, text/javascript, */*; q=0.01',
    'Accept-Language': 'ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7',
    'X-Requested-With': 'XMLHttpRequest',
}
DESKTOP_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.9',
    'X-Requested-With': None,
}
UPLOAD_PARAMS = {
    'rpt': 'imageview',
    'format': 'json',
    'request': json.dumps({
        'blocks': [{'block': 'b-page_type_search-by-image__link'}]
    })
}
TIMEOUT = 25
OCR_SPACE_TIMEOUT = (10, 45)


# Функция получения базовой папки приложения
def _get_base_dir() -> str:
    '''Получает базовую папку приложения'''
    if platform == 'android' and app_storage_path:
        return app_storage_path()
    return os.path.dirname(os.path.abspath(__file__))


# Функция получения пути до файла
def _get_file_path(filename: str) -> str:
    '''Получает путь до файла'''
    if not filename:
        return ''

    if os.path.isabs(filename) and os.path.isfile(filename):
        return filename

    base = _get_base_dir()
    for folder in ('sent_images', 'users_images'):
        path = os.path.join(base, folder, filename)
        if os.path.isfile(path):
            return path
    return ''


# Функция очистки распознанного текста
def _clean_ocr_text(text: str) -> str:
    '''Убирает служебные строки из распознанного текста'''
    lines = [
        line.strip() for line in str(text or '').splitlines()
        if 'helloworld' not in line and 'ocr.space' not in line
    ]
    return '\n'.join(lines).strip()


# Функция распознавания через OCR.Space
def _ocr_space(file_path: str, session: requests.Session) -> str:
    '''Распознаёт текст через сервис OCR.Space'''
    for engine in ('1', '2'):
        try:
            with open(file_path, 'rb') as image_file:
                response = session.post(
                    OCR_SPACE_URL,
                    data={
                        'apikey': OCR_SPACE_KEY,
                        'language': 'auto',
                        'isOverlayRequired': 'false',
                        'OCREngine': engine,
                    },
                    files={'filename': ('image.jpg', image_file, 'image/jpeg')},
                    headers={'X-Requested-With': None},
                    timeout=OCR_SPACE_TIMEOUT
                )
            if response.status_code != 200:
                continue
            data = response.json()
            if data.get('IsErroredOnProcessing'):
                continue
            results = data.get('ParsedResults') or []
            if not results:
                continue
            text = _clean_ocr_text(results[0].get('ParsedText', ''))
            if text:
                return text
        except Exception:
            continue
    return ''


# Функция загрузки изображения
def _upload_image(file_path: str, session: requests.Session) -> str:
    '''Загружает изображение и получает идентификатор поиска'''
    with open(file_path, 'rb') as image_file:
        response = session.post(
            UPLOAD_URL,
            params=UPLOAD_PARAMS,
            headers=HEADERS,
            files={'upfile': ('blob', image_file, 'image/jpeg')},
            timeout=TIMEOUT
        )
    response.raise_for_status()
    data = response.json()
    blocks = data.get('blocks', [])
    if not blocks:
        return ''
    return blocks[0].get('params', {}).get('cbirId', '')


# Функция извлечения распознанного текста
def _extract_ocr_text(page_html: str) -> str:
    '''Извлекает распознанный текст из ответа поиска'''
    content = html.unescape(page_html)

    index = content.find('"cbirOcr"')
    if index >= 0:
        start = content.find('{', index)
        if start >= 0:
            try:
                block, _ = json.JSONDecoder().raw_decode(content[start:])
                text = str(block.get('plainText', '')).strip()
                if text:
                    return text
            except Exception:
                pass

    for marker in ('"fullText":"', '"plainText":"', '"text":"'):
        pos = content.find(marker)
        if pos >= 0:
            start = pos + len(marker)
            end = content.find('"', start)
            if end > start:
                text = content[start:end].strip()
                if text:
                    return text

    return ''


# Функция распознавания через Yandex
def _yandex_ocr(file_path: str, session: requests.Session) -> str:
    '''Распознаёт текст через поиск изображений Yandex'''
    cbir_id = _upload_image(file_path, session)
    if not cbir_id:
        return ''

    params = {'rpt': 'imageview', 'cbir_id': cbir_id, 'cbir_page': 'ocr'}
    variants = (
        (SEARCH_URL, HEADERS),
        (SEARCH_URL, DESKTOP_HEADERS),
        (ALT_SEARCH_URL, DESKTOP_HEADERS),
    )
    for url, headers in variants:
        try:
            response = session.get(
                url, params=params, headers=headers, timeout=TIMEOUT
            )
            if '"type": "captcha"' in response.text or 'showcaptcha' in response.url:
                continue
            if len(response.text) < 5000:
                continue
            text = _extract_ocr_text(response.text)
            if text:
                return text
        except Exception:
            continue
    return ''


# Функция распознавания текста с фото
def get_text_from_photo(filename: str) -> str:
    '''Распознаёт текст на фото через OCR API'''
    file_path = _get_file_path(filename)
    if not file_path:
        return ''

    session = requests.Session()
    session.headers.update(HEADERS)
    text = _ocr_space(file_path, session)
    if not text:
        text = _yandex_ocr(file_path, session)
    if not text:
        return ''
    return f'The text at photo: {text}'


# Функция распознавания текста с изображения
def get_text_from_image(filename: str) -> str:
    '''Распознаёт текст на изображении'''
    return get_text_from_photo(filename)
