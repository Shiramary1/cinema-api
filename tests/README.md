# Юнит-тесты Cinema API
Из корня проекта в виртуальном окружении Python 3.11 или 3.12 выполните

    python -m pip install -r requirements.txt -r requirements-test.txt
    python -m pytest tests -v

Каждый тест запускается отдельно для films и halls. На каждый ресурс приходится 9 проверок обработчиков и 13 проверок моделей ввода. Обработчики вызываются напрямую. Вместо соединения с базой применяется unittest.mock. Запросы SQLAlchemy компилируются без выполнения. PostgreSQL, Render и npm для тестов не нужны.
