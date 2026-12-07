# DEVLOG — qhse-analytics-demo

Одна строка на сессию. Новые записи — внизу.
Формат: `дата · сессия · что сделано · что дальше · (проблемы, если были)`

| Дата | Сессия | Сделано | Дальше | Проблемы |
| --- | --- | --- | --- | --- |
| 2026-11-23 | S0 | Подготовлены CLAUDE.md, docs/PLAN.md, DEVLOG.md | S1: инициализация репозитория | — |
| 2026-11-25 | S0 | Модель данных переработана: формы «Fin de poste», ремонт, HSE, справочники, роли → docs/data_model.md; PLAN S2–S8 обновлён | S1: инициализация репозитория | — |
| 2026-11-27 | S0 | Скелет проекта: .gitignore, папки src/qhse/generate, tests, config, data/raw; Python 3.14 вместо 3.12; S1 без gh (репозиторий через github.com) | S1: git, .venv, requirements, pyproject, README | — |
| 2026-11-28 | S1 | git + GitHub, .venv (Python 3.14), pyproject (ruff, pytest), requirements (UTF-8, только прямые зависимости), README FR/EN | S2: config/plant.yaml | requirements.txt был в UTF-16 после pip freeze в PowerShell — переписан |
| 2026-11-28 | S2 (в работе) | data_model: смена journee, поле schedule, новые операции (polissage, sablage, gravage, assemblage), раздел «Параметры»; сценарий 3 = усталость в конце смены; config/plant.yaml (22 поста, 41 сотрудник, 8 деталей, 8 типов брака); заготовка config.py (TODO human) + 15 тестов | S2: написать load_plant_config → 15 тестов зелёные, ruff чистый | тесты красные до реализации функции (ожидаемо) |
| 2026-12-03 | S3 | calendar.py (рабочие дни FR, часы смен), reference.py (справочники → CSV), shift_reports.py (staffing, part_sequence, simulate_output → 18 195 отчётов); data_model + plant.yaml: блок production (cadence, отсутствия, смена детали, простой, детали по участкам, backup_operator — 2 станка на оператора в décolletage); 78 тестов | S4: quality.py (defect_counts, measurements) | объём ~18 000 вместо ~25 000 по плану (поправить в S38); 3 функции shift_reports написаны Claude по просьбе; тест «1 человек на пост» не учитывал 2 контролёров на C02 — исправлен |
| 2026-12-07 | — (план) | План v2: с S13 анализ = интерактивный учебник «Guide statistique de l'atelier» на Streamlit (11 глав: question → intuition с ползунками → formule → application); 48 сессий, финиш ~07.03.2027; CLAUDE.md: раздел «Главы Streamlit»; [x] S1–S3 и статус перенесены; 22 поста, Python 3.14, сценарий 3 = усталость сохранены | S4: quality.py (defect_counts, measurements) | новые файлы содержали устаревшие 20 постов / Python 3.12 / ночную смену — исправлено |
