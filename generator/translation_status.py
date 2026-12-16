"""Что ещё не переведено: python generator/translation_status.py <код>.

Копия модуля vn.neva.beauty: правку переносить в оба сайта.
Отличия th: данные — SiteData сборки; группы ui, content, products, prices, site, privacy,
pair_exceptions (замка перевода пока нет — этап 12).

Печатает тот же список, на котором упадёт сборка языка, по группам. Пустой
перевод даёт полный список — это задание на перевод."""
import sys
from collections import defaultdict

import build
import translation
from locales import LOCALES_DIR, load_locale


def grouped(problems):
    """Проблемы по группам. Группу несёт сама проблема (translation_problem.Problem):
    её назначает стадия, нашедшая проблему, а не разбор текста сообщения."""
    groups = defaultdict(list)
    for problem in problems:
        groups[problem.group].append(problem)
    return groups


def main(code, directory=LOCALES_DIR):
    data = build.load()
    main_locale = load_locale(data.site["locales"][0], directory)
    _, problems = translation.translation_problems(load_locale(code, directory), main_locale,
                                                   data, directory)
    for group, items in sorted(grouped(problems).items()):
        print(f"## {group}: {len(items)}")
        print("\n".join(items))
    print(f"Проблем перевода {code}: {len(problems)}")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Использование: python generator/translation_status.py <код языка>")
    main(sys.argv[1])
