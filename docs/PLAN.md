# PLAN — qhse-analytics-demo (проект 1)

## Текущий статус
- Старт: 24.11.2026 (на неделю раньше плана: подготовка W1 и S1 начинаются сразу)
- Следующая сессия: **S4**: generate/quality.py (defect_counts, measurements)
- Блокеры: нет
- Заметки: смены matin, apres_midi (2×8) + journee (finition, assemblage, contrôle), ночь — позже при необходимости; сценарий 3 = усталость в конце смены; летней остановки завода нет (упрощение); shift_reports ≈ 18 200 строк (в décolletage 1 оператор = 2 станка, параметры в `production` plant.yaml)

## Цель проекта
К 14.02.2027: публичный репозиторий с генератором вымышленных данных завода «MicroMéca Demo»
(2 года, 22 поста, смены 2×8 + journée), анализом качества / ремонтов / охраны труда, дашбордом Streamlit
онлайн и синтезом для дирекции на французском (1 страница). Плюс `docs/lessons_for_app.md` —
входные требования для проекта 2 (приложение QHSE на Django).

Ритм: 4 сессии в неделю по 2,5–3 ч. Рождество (W5) — 2 сессии.

## Целевая структура (создаём постепенно, по мере сессий)
```text
qhse-analytics-demo/
├── CLAUDE.md · README.md · DEVLOG.md · requirements.txt · pyproject.toml · .gitignore
├── config/plant.yaml
├── data/raw/            # CSV от генератора
├── data/qhse.db         # SQLite, в .gitignore
├── src/qhse/
│   ├── generate/        # calendar, reference, shift_reports, quality, interventions, maintenance, safety, scenarios, __main__
│   ├── load.py · metrics.py · spc.py · costs.py · plots.py
├── sql/schema.sql · sql/queries/
├── notebooks/           # 01_exploration … 06_synthese
├── dashboard/app.py
├── reports/figures/ · reports/synthese_direction.pdf
├── docs/PLAN.md · data_model.md · data_dictionary.md · scenarios.md · lessons_for_app.md
└── tests/
```

## Таблицы данных
Полная спецификация полей, форм и ролей — **`docs/data_model.md`** (источник истины для обоих проектов).

| Группа | Таблицы | Объём за 2 года |
| --- | --- | --- |
| Справочники | zones, workstations (с датой карты рисков), employees, parts, defect_types | 5 · 22 · ~40 · 8 · 8 |
| Оператор «Fin de poste» | shift_reports, defect_counts, operator_interventions, measurements | ~25 000 · ~15 000 · ~20 000 · ~60 000 |
| Ремонты | maintenance_events (с LOTO, проверкой первой детали, связью с оператором) | ~1 500 |
| Охрана труда | safety_events (со связью с ремонтом) | ~150 |

Общие ключи для всех корреляций: `workstation_id`, дата-время, `shift`.

## Заложенные закономерности (ключ ответов, подробно — docs/scenarios.md)
1. M07: износ инструмента, Ø1 дрейфует вверх, брак растёт за ~10 дней до поломки.
2. M12: старый станок, MTBF ×0,5, брак ×2.
3. Усталость: последние 2 часа смены — микротравмы ×1,8 (ночной смены нет, см. data_model).
4. Корректирующий ремонт: риск травмы ×3 во время и 24 ч после (превентив — нет).
5. Новый оператор (месяц 9): брак ×3 первые 4 недели, затем кривая обучения.
6. Последние 3 рабочих дня месяца: брак +30%.
7. Смена поставщика (месяц 14): всплеск «bavure» на ébavurage.
8. Контролёр C: смещение измерения +0,003 мм.
9. Пустышка: день недели не влияет на травмы — анализ НЕ должен найти связь.
10. Замена инструмента: брак растёт, чем больше смен прошло с последней `changement_outil`; после замены — падает.
11. Ремонт без consignation (LOTO): риск травмы ×4 по сравнению с ремонтом с LOTO.
12. Detection stage: доля брака, найденного на contrôle final и у клиента, выше на рабочих местах без замеров (measurements) — стоимость позднего обнаружения.

## Сессии

### W2 — фундамент и генератор
- [x] **S1** Репозиторий: git init, репозиторий на github.com (без README) + `git remote add origin` + `git push -u origin main`, requirements.txt, pyproject.toml (ruff, pytest), README (заготовка FR/EN), .venv (Python 3.14), папки для S3–S4. (.gitignore и скелет папок готовы в S0.) → коммит `chore: initialisation du projet`
- [x] **S2** `config/plant.yaml` по `docs/data_model.md`: 5 участков с ответственными, 22 рабочих места (тип, операция, режим 2×8/journée, год, дата карты рисков), ~40 сотрудников (роль, смена, место по умолчанию), 8 деталей с допусками, типы брака, стоимости. Чтение через PyYAML + тест загрузки.
- [x] **S3** `generate/calendar.py` (рабочие дни FR, смены), `reference.py` (справочники из конфига → CSV), `shift_reports.py` (кто, где, какая деталь, сколько произвёл, простой) → CSV.
- [ ] **S4** `generate/quality.py`: `defect_counts` (по типам, origin_workstation, detection_stage) и `measurements` (Ø1/Ø2 нормальное распределение, σ под Cpk 1,0–1,8 по месту) → CSV.

### W3 — обслуживание, ремонты, охрана труда, сценарии
- [ ] **S5** `generate/interventions.py` (замена инструмента, réglage, changement de série по частотам) + `maintenance.py` (отказы по Вейбуллу, превентив, статусы, LOTO, проверка первой детали, operator_id из shift_reports).
- [ ] **S6** `generate/safety.py`: события по Пуассону, типы, часть тела, тяжесть, дни; `linked_maintenance_id`, если на этом месте шёл ремонт ±24 ч.
- [ ] **S7** `generate/scenarios.py`: закономерности 1–4 и 10.
- [ ] **S8** Закономерности 5–9, 11, 12; seed; CLI `python -m qhse.generate --seed 42 --years 2`. Описать в `docs/scenarios.md`.

### W4 — тесты, SQL
- [ ] **S9** pytest генератора: число строк, нет отрицательных, даты в диапазоне, допуски, один seed = одни данные.
- [ ] **S10** `sql/schema.sql` (FK, индексы machine_id + дата), `load.py` CSV → SQLite, проверка в DB Browser.
- [ ] **S11** 10 SQL-запросов в `sql/queries/` (% брака, топ дефектов, простои; JOIN, GROUP BY, оконные функции).
- [ ] **S12** `docs/data_dictionary.md`. Тег `v0.1-data`.

### W5 — Рождество (2 сессии)
- [ ] **S13** Чтение Pillet (контрольные карты) + `01_exploration`: загрузка SQLite → pandas.
- [ ] **S14** Проверка качества данных, describe, распределения, первые графики.

### W6 — качество и SPC
- [ ] **S15** Pareto дефектов (тип, станок, деталь) в штуках и €. `02_qualite_spc`.
- [ ] **S16** `metrics.py`: % брака; p-карта по станку и неделе + тесты.
- [ ] **S17** `spc.py`: X̄-R (A2, D3, D4), тест на примере из Pillet.
- [ ] **S18** Cp/Cpk по станку и детали по кварталам.

### W7 — ремонты и корреляции
- [ ] **S19** Правила Western Electric / Nelson; найти дрейф M07; брак × смены с последней замены инструмента (закономерность 10).
- [ ] **S20** MTBF, MTTR, доступность, Pareto причин. `03_maintenance`.
- [ ] **S21** Брак × ремонты: event study (брак за N дней до отказа vs норма). `05_correlations`.
- [ ] **S22** χ², Mann-Whitney, доверительные интервалы, осторожные формулировки.

### W8 — охрана труда и стоимость
- [ ] **S23** TF, TG, по сменам и зонам, пирамида Bird. `04_securite`.
- [ ] **S24** Травмы × ремонты: относительный риск + доверительный интервал; ремонт с LOTO vs без (закономерность 11); дата карты рисков > 12 мес. vs травмы.
- [ ] **S25** Кривая обучения нового оператора; ANOVA по контролёрам (смещение C).
- [ ] **S26** `costs.py`: стоимость некачества в €/месяц, с разбивкой по detection_stage (закономерность 12).

### W9 — дашборд
- [ ] **S27** Streamlit: каркас, фильтры (период, станок), плитки KPI.
- [ ] **S28** Страницы Qualité (Pareto, p-карта, Cpk) и Maintenance (MTBF).
- [ ] **S29** Страницы Sécurité и Corrélations, `st.cache_data`.
- [ ] **S30** Деплой на Streamlit Community Cloud.

### W10 — выводы и оформление
- [ ] **S31** Проверка по ключу: найдено / не найдено / ложная тревога.
- [ ] **S32** Синтез для дирекции (FR, 1 стр.): 5 выводов, €, 5 действий. `06_synthese`.
- [ ] **S33** Экспорт: nbconvert в HTML, синтез в PDF, графики в `reports/figures`.
- [ ] **S34** README полностью (FR + EN, скриншоты, запуск за 3 команды).

### W11 — финал (вороты G1)
- [ ] **S35** Рефакторинг: ruff, тесты metrics/spc, убрать мёртвый код.
- [ ] **S36** Релиз `v1.0`, topics, закрепить в профиле GitHub.
- [ ] **S37** Пост в LinkedIn (FR).
- [ ] **S38** `docs/lessons_for_app.md`: что подтвердилось и что поменять в `docs/data_model.md` перед проектом 2 (поля, ключи, лишнее, частота сбора).

## Что дальше
После S38 — проект 2 `qhse-app` (Django), старт W12 (15.02.2027). Отдельный репозиторий
со своими CLAUDE.md и PLAN.md.
