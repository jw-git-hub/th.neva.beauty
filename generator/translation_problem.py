"""Проблема перевода: строка сообщения, к которой приложена группа.

Копия модуля vn.neva.beauty: правку переносить в оба сайта.
Отличия th: группа products — проблемы витрины косметики (products.yml); группа lock
называется по-английски, как остальные, и пока без проверки: замок перевода — этап 12.

Группа задаётся там, где проблема найдена (стадия проверки), а не угадывается по тексту
сообщения. Problem — подкласс str: сборка и тесты по-прежнему видят обычный текст,
а translation_status.py группирует по полю group.
"""
UI, SITE, PRICES, PRIVACY, LOCK, PAIR_EXCEPTIONS, CONTENT, PRODUCTS = (
    "ui", "site", "prices", "privacy", "lock", "pair_exceptions", "content", "products")


class Problem(str):
    def __new__(cls, text, group):
        problem = super().__new__(cls, text)
        problem.group = group
        return problem


def tag(group, texts):
    """Список проблем одной группы из списка сообщений."""
    return [Problem(text, group) for text in texts]
