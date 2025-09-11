import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import time
from bs4 import BeautifulSoup


def _default_headers(user_agent: str | None, url: str) -> dict:
    ua = user_agent or "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0 Safari/537.36"
    return {
        "User-Agent": ua,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": url,
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
    }


def fetch_html(url, user_agent=None, timeout=20):
    """Fetch and return the raw HTML of the page at the given URL.

    Tries multiple strategies to avoid simple 403 blocks:
    - requests with reasonable headers and retries
    - rotate a few common user-agents
    - if installed, fallback to cloudscraper
    Raises requests.HTTPError on persistent failures.
    """
    # prepare session with retries
    session = requests.Session()
    retries = Retry(total=2, backoff_factor=0.5, status_forcelist=(429, 500, 502, 503, 504))
    session.mount("https://", HTTPAdapter(max_retries=retries))

    user_agents = [
        user_agent,
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/116.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Safari/605.1.15",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0 Safari/537.36",
    ]

    last_exc = None
    for ua in user_agents:
        # pause between subsequent requests to avoid rate-limits / captcha
        time.sleep(5)
        headers = _default_headers(ua, url)
        try:
            resp = session.get(url, headers=headers, timeout=timeout)
            if resp.status_code == 403:
                last_exc = requests.HTTPError(f"403 Forbidden for url: {url}")
                # try next user-agent
                continue
            resp.raise_for_status()
            return resp.text
        except requests.HTTPError as e:
            last_exc = e
            # try next UA
            continue
        except Exception as e:
            last_exc = e
            continue

    # cloudscraper fallback if available (bypasses some anti-bot protections)
    try:
        import cloudscraper

        scraper = cloudscraper.create_scraper()
        resp = scraper.get(url, timeout=timeout)
        resp.raise_for_status()
        return resp.text
    except Exception as e:
        if isinstance(last_exc, Exception):
            # raise the most relevant exception
            raise last_exc
        raise


def extract_css_at9mc1_evys1bk0_content(html_content):
    """
    Извлекает контент из элементов с CSS классом 'css-at9mc1 evys1bk0'.
    
    Args:
        html_content (str): HTML контент для парсинга
    
    Returns:
        list: Список текстового контента из найденных элементов
    """
    soup = BeautifulSoup(html_content, 'html.parser')
    
    # Ищем элементы с классом 'css-at9mc1 evys1bk0'
    elements = soup.find_all(class_='css-at9mc1 evys1bk0')
    
    # Извлекаем текстовый контент из каждого элемента
    content_list = []
    for element in elements:
        # Получаем весь текст из элемента, удаляя лишние пробелы
        text = element.get_text(strip=True)
        if text:  # Добавляем только непустой текст
            content_list.append(text)
    
    return content_list


def extract_css_at9mc1_evys1bk0_from_url(url, user_agent=None, timeout=20):
    """
    Извлекает контент из элементов с CSS классом 'css-at9mc1 evys1bk0' с веб-страницы.
    
    Args:
        url (str): URL веб-страницы
        user_agent (str, optional): Пользовательский User-Agent
        timeout (int): Таймаут запроса в секундах
    
    Returns:
        list: Список текстового контента из найденных элементов
    """
    # Keep retrying on fetch or parsing failures with 5s delay (handles captchas / transient blocks)
    while True:
        try:
            html_content = fetch_html(url, user_agent, timeout)
        except Exception as e:
            print(f"Ошибка при загрузке HTML: {e}. Повтор через 5s...")
            time.sleep(5)
            continue

        try:
            contents = extract_css_at9mc1_evys1bk0_content(html_content)
            if contents:
                return contents
            # no content found -> likely captcha or blocked page
            print("Парсинг не вернул элементов (возможно капча). Повтор через 5s...")
            time.sleep(5)
        except Exception as e:
            print(f"Ошибка при парсинге HTML: {e}. Повтор через 5s...")
            time.sleep(5)
            continue


def save_content_to_txt(content_list, filename="extracted_content.txt"):
    """
    Сохраняет список контента в текстовый файл.
    
    Args:
        content_list (list): Список текстового контента
        filename (str): Имя файла для сохранения (по умолчанию "extracted_content.txt")
    
    Returns:
        bool: True если сохранение прошло успешно, False в противном случае
    """
    try:
        with open(filename, "w", encoding="utf-8") as f:
            for text in content_list:
                f.write(text + "\n")
        
        print(f"Контент успешно сохранен в файл: {filename}")
        return True
    except Exception as e:
        print(f"Ошибка при сохранении в файл {filename}: {e}")
        return False


if __name__ == "__main__":
    url = input("Введите URL: ")
    html = fetch_html(url)

    content = extract_css_at9mc1_evys1bk0_content(html)
    save_content_to_txt(content, "extracted_content.txt")
    