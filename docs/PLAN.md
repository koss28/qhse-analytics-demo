# PLAN — qhse-analytics-demo (проект 1)

## Текущий статус
- Старт: 24.11.2026 (на неделю раньше плана: подготовка W1 и S1 начинаются сразу)
- Следующая сессия: **S48** (`lessons_for_app.md`). 15.12.2026: S46 — push, Pages (GitHub Actions), Reboot, тег v1.0 сделаны; осталось пользователю: Release, topics, закрепить (`docs/release_v1.0.md`); серия LinkedIn (запуск + 13 постов) — `docs/linkedin_post.md`, публикует пользователь после релиза. Сайт: https://qhse-analytics-demo-bra2wcwc3pxeumzkajhe3x.streamlit.app/ (после любого push в main — Reboot app; прямой адрес для проверки: …/~/+/); без сервера: https://koss28.github.io/qhse-analytics-demo/. Остаток S44: скриншоты/GIF (снимает пользователь) → раскомментировать блок в README
- Решение 12.12.2026: браузерная версия на stlite (без сервера). S45: перенесена в main — папка `stlite/` (описание `stlite/README.md`, история пилота `docs/stlite_pilot_results.md`); сейчас сайт https://koss28.github.io/stlite-pilot/ ещё собран из ветки exp/stlite-pilot (там же /chapitre08/, исчезнет при автопубликации S46)
- Блокеры: нет
- Решение 15.12.2026: роль `controleur_production` (вводит свои данные, как остальные роли) — в `data_model.md` (вариант A: control_checks, audit_remeasures, hold_decisions, red_list + 5 полей, пометка П2). Решения 15.12.2026: **вариант B** (журнал контролёра в проекте 1 + страница 15, сессии S49–S52, финиш ~14.03.2027); риск дня = **топ-5 станков по весу факторов** (веса — по данным, S50); старый сайт `koss28/stlite-pilot` → переадресация на новый адрес (сделано, коммит d330a49) + архив (делает пользователь: Settings → Archive) — `docs/proposition_controleur_production.md`
- Вопрос на S48 (повторяемость): генератор не моделирует разброс прибора (замер = истинный размер + смещение контролёра + округление 0,1 мкм) → %R&R по данным не посчитать; для проекта 2 — повторные замеры (étude R&R) в модели данных?
- Решение 11.12.2026: сценарий 6 (конец месяца) не изучается в главах; страница 13 показывает «non étudié» как урок
- Вопрос на S48 (lessons_for_app / модель данных): брак DIAM1 (~0,3 % на капабельных станках) не связан с замерами (~0 ppm вне допуска) — генератор задаёт брак отдельно; объяснимо (наладка, поломка инструмента), но заметно
- Заметки: смены matin, apres_midi (2×8) + journee (finition, assemblage, contrôle), ночь — позже при необходимости; сценарий 3 = усталость в конце смены; летней остановки завода нет (упрощение); shift_reports ≈ 18 200 строк (в décolletage 1 оператор = 2 станка, параметры в `production` plant.yaml); defect_counts ≈ 61 000 строк (брак 0,6 % на станке, 7 типов), measurements ≈ 65 000 (автоконтроль оператора на 12 постах + 8 замеров C01 за смену, M09/M10 не измеряют); operator_interventions ≈ 8 500, maintenance_events ≈ 1 230, safety_events ≈ 199 (со сценариями, seed 43; точные числа — профиль в docs/data_dictionary.md); публикуемые данные: seed 43 (`period.seed`), `python -m qhse.generate`; вся цепочка — `pipeline.generate_all(cfg, seed, with_scenarios)`; `checks.py` — целостность + индикаторы 12 сценариев; база: `python -m qhse.load` → data/qhse.db, запросы: `python -m qhse.queries [NN]` (sql/queries, параметры из plant.yaml) (даты TEXT ISO с поясом, локальная дата = substr(x,1,10)), сценарии = модификаторы генераторов (scenarios.py); пакет ставится `pip install -r requirements.txt` (там `-e .`), команды `python -m qhse.…` работают из любой папки
- План v2 (07.12.2026): с S13 анализ = интерактивный учебник «Guide statistique de l'atelier» (11 глав), 48 сессий, финиш ~07.03.2027; с 15.12.2026 + S49–S52 (роль контролёра производства), финиш ~14.03.2027

## Цель проекта
К ~07.03.2027: публичный репозиторий с генератором вымышленных данных завода «MicroMéca Demo»
(2 года, 22 рабочих места, смены 2×8 + journée) и интерактивным учебником **«Guide statistique de l'atelier»** на Streamlit:
11 глав статистики (от σ до MSA), каждая с ползунками на симуляции и применением к данным завода.
Каждая глава находит одну или несколько заложенных закономерностей. Плюс синтез для дирекции (FR, 1 стр.). Плюс `docs/lessons_for_app.md` —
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
├── notebooks/           # лаборатория: черновики глав, исследования (не витрина)
├── dashboard/
│   ├── app.py           # главная, оглавление
│   ├── _template.py     # шаблон главы
│   └── pages/           # 01_Moyenne_et_dispersion.py … 13_Verification.py
├── data/app/            # parquet для онлайн-приложения (коммитится)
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
- [x] **S4** `generate/quality.py`: `defect_counts` (по типам, origin_workstation, detection_stage) и `measurements` (Ø1/Ø2 нормальное распределение, σ под Cpk 1,0–1,8 по месту) → CSV.

### W3 — обслуживание, ремонты, охрана труда, сценарии
- [x] **S5** `generate/interventions.py` (замена инструмента, réglage, changement de série по частотам) + `maintenance.py` (отказы по Вейбуллу, превентив, статусы, LOTO, проверка первой детали, operator_id из shift_reports).
- [x] **S6** `generate/safety.py`: события по Пуассону, типы, часть тела, тяжесть, дни; `linked_maintenance_id`, если на этом месте шёл ремонт ±24 ч.
- [x] **S7** `generate/scenarios.py`: закономерности 1–4 и 10.
- [x] **S8** Закономерности 5–9, 11, 12; seed; CLI `python -m qhse.generate --seed 42 --years 2`. Описать в `docs/scenarios.md`.

### W4 — тесты, SQL
- [x] **S9** pytest генератора: число строк, нет отрицательных, даты в диапазоне, допуски, один seed = одни данные.
- [x] **S10** `sql/schema.sql` (FK, индексы machine_id + дата), `load.py` CSV → SQLite, проверка в DB Browser.
- [x] **S11** 10 SQL-запросов в `sql/queries/` (% брака, топ дефектов, простои; JOIN, GROUP BY, оконные функции).
- [x] **S12** `docs/data_dictionary.md`. Тег `v0.1-data`.

### W5 — Рождество (2 сессии): данные для приложения
- [x] **S13** Чтение Pillet (контрольные карты) + `notebooks/01_exploration.ipynb`: загрузка SQLite → pandas, проверка качества данных.
- [x] **S14** `src/qhse/data.py`: экспорт таблиц в `data/app/*.parquet` (сжато, коммитится в git) + функция загрузки для Streamlit с `st.cache_data`.

### W6 — каркас «Guide statistique de l'atelier»
- [x] **S15** `dashboard/app.py` (главная: о проекте, оглавление), шаблон главы `dashboard/_template.py` (4 блока: question atelier → intuition avec curseurs → formule → application aux données), `requirements.txt` для Streamlit.
- [x] **S16** **Ранний деплой** на Streamlit Community Cloud (пустой каркас уже онлайн) + `src/qhse/plots.py` (единый стиль графиков Plotly, подписи FR).
- [x] **S17** Глава 1 `01_Moyenne_et_dispersion.py` — интуиция: ползунки σ и сдвиг среднего на симуляции.
- [x] **S18** Глава 1 — `metrics.py` (среднее, σ, % брака) + тесты + «два станка с одинаковым средним, разный брак» на данных завода.

### W7 — главы 2–3
- [x] **S19** Глава 2 `02_Capabilite_Cp_Cpk.py` — интуиция: ползунки σ, центр, допуски → Cp/Cpk в реальном времени.
- [x] **S20** Глава 2 — `spc.capability()` + тесты + таблица Cpk по рабочим местам и деталям.
- [x] **S21** Глава 3 `03_Echantillonnage_TCL.py` — ползунок размера подгруппы n, распределение средних.
- [x] **S22** Глава 3 — применение: почему границы X̄-карты уже допусков; подготовка к главе 4.

### W8 — глава 4 (контрольные карты) и начало 5
- [x] **S23** Глава 4 `04_Cartes_de_controle.py` — `spc.xbar_r()` (A2, D3, D4) + тест на примере из Pillet.
- [x] **S24** Глава 4 — правила чтения (Pillet: 7 точек; WE/Nelson — 8–9), ползунок величины сдвига → через сколько подгрупп карта сработает (ARL). p-карта: функции `spc.p_chart`, `simulation.simulate_defectives` готовы, на странице — в главе 8 (решение 08.12.2026).
- [x] **S25** Глава 4 — данные завода: дрейф M07 (закономерность 1), сигнал до поломок шпинделя. (Брак × смены после замены инструмента (10) — в главах 8 и 10.)
- [x] **S26** Глава 5 `05_Correlation.py` — интуиция: ползунок r, добавление выбросов, «корреляция ≠ причина».

### W9 — главы 5–6
- [x] **S27** Глава 5 — данные завода: брак до отказа (event study), M12 (2), пустышка «день недели × травмы» (9).
- [x] **S28** Глава 6 `06_Loi_de_Student_IC.py` — ползунки n и уровня доверия, t против нормального закона.
- [x] **S29** Глава 6 — доверительный интервал для % брака M12 и для Cpk; функции в `metrics.py` + тесты.
- [x] **S30** Глава 7 `07_Tests_et_p_value.py` — интуиция: ползунки эффекта, n, α; что такое p-value на пальцах.

### W10 — главы 7–8
- [x] **S31** Глава 7 — данные завода: усталость в конце смены (3), ремонт × травмы (4), LOTO (11); t-test, Mann-Whitney.
- [x] **S32** Глава 7 — ловушка p-hacking: симуляция 20 тестов на шуме, поправка Бонферрони.
- [x] **S33** Глава 8 `08_Proportions_Chi2.py` — интуиция: две доли брака, ползунки объёма; χ²; p-карта (перенесена из главы 4, `spc.p_chart` готова).
- [x] **S34** Глава 8 — смена поставщика (7), detection stage (12), новый оператор (5) как сравнение долей; p-карта брака × смены после замены инструмента (10).

### W11 — главы 9–10
- [x] **S35** Глава 9 `09_Loi_de_Poisson.py` — ползунок λ, редкие события, почему 3 травмы в месяц ≠ тренд.
- [x] **S36** Глава 9 — TF, TG, MTBF по рабочим местам; доверительный интервал для частоты.
- [x] **S37** Глава 10 `10_Regression.py` — ползунки наклона и шума, R², остатки.
- [x] **S38** Глава 10 — брак ~ смены после замены инструмента (10); кривая обучения нового оператора (5).

### W12 — глава 11, стоимость, проверка
- [x] **S39** Глава 11 `11_MSA_erreur_de_mesure.py` — ползунки смещения и разброса прибора → ложные NOK/OK.
- [x] **S40** Глава 11 — сравнение контролёров (ANOVA), смещение контролёра C (8).
- [x] **S41** Страница `12_Cout_de_non_qualite.py` + `costs.py`: € в месяц, по стадии обнаружения.
- [x] **S42** Проверка по ключу ответов: таблица «найдено / не найдено / ложная тревога» → страница `13_Verification.py`.

### W13 — синтез и оформление
- [x] **S43** Синтез для дирекции (FR, 1 стр.): 5 выводов, €, 5 действий → PDF в `reports/` + страница в приложении.
- [~] **S44** README полностью (FR + EN): ссылка на приложение, скриншоты/GIF, запуск за 3 команды. (Текст готов; ждём скриншоты/GIF в docs/img/, затем раскомментировать блок в README.)
- [x] **S45** Рефакторинг: ruff, тесты на все функции `metrics/spc/costs`, удалить мёртвый код, проверить все главы онлайн.
  + stlite (решение 12.12.2026): перенести `stlite_pilot/` из ветки `exp/stlite-pilot` в main (сборка из main, `dashboard/style.css` уже общий), сверка 15/15 страниц со Streamlit.
- [~] **S46** Релиз `v1.0`, topics на GitHub, закрепить в профиле.
  + версия stlite на GitHub Pages обновляется автоматически при push в main (GitHub Actions); ссылка «sans serveur» в README рядом со Streamlit Cloud.
  (15.12.2026: workflow `.github/workflows/stlite-pages.yml` работает, сайт без сервера https://koss28.github.io/qhse-analytics-demo/ проверен в headless Chrome (блок недели, меню 15 страниц), Streamlit Cloud после Reboot — тоже; тег v1.0 → 29aefb8 запушен. Осталось пользователю: Release на GitHub, topics, закрепить в профиле — `docs/release_v1.0.md`.)

### W14 — финал (вороты G1, ~07.03.2027)
- [~] **S47** Пост в LinkedIn (FR): «Guide statistique de l'atelier — interactif», ссылка, 3 находки. (Решение 15.12.2026: вместо одного поста — запуск + серия, по главе в неделю по вторникам, 14 постов с 05.01 по 06.04.2027; черновики и календарь — `docs/linkedin_post.md`, цифры сверены со страницами; на главной — блок «Chapitre de la semaine» по тому же календарю (`chapters.chapter_of_the_week`, предпросмотр `?jour=2027-01-19`), главы не скрываются; публикует пользователь после релиза.)
- [ ] **S48** `docs/lessons_for_app.md`: что подтвердилось и что поменять в `docs/data_model.md` перед проектом 2.

### W15 — роль «contrôleur qualité production» (вариант B, решение 15.12.2026)
Спецификация: `docs/data_model.md` (П2) и `docs/proposition_controleur_production.md`.
- [x] **S49** Генератор: `employees.contract`, `parts.client_critical` / `drawing_rev_date`, `shift_reports.order_ref`, `red_list`, сотрудник C03 (`controleur_production`, journee), `control_checks` + `audit_remeasures` + `hold_decisions` (C03 выбирает станки по риску), `corrective_actions` с `done_at`; закономерность 13 «после ремонта / наладки NOK чаще»; параметры в `plant.yaml`; checks, parquet, data_dictionary, тесты.
- [x] **S50** `src/qhse/control.py`: факторы риска пост × день, веса по данным (насколько фактор повышает брак), `risk_of_the_day` → топ-5; тесты; сравнение с правилом «≥ 2 фактора». (15.12.2026: веса = регрессия Пуассона по 2024, проверка на 2025; + 2 фактора из данных — «outil en fin de vie», «rebut du poste en hausse 10 j»; факторы тяжести — цена, критичность — не взвешиваются (вероятность ≠ тяжесть). 2025, 5 станков/день: правило «число факторов» 8 744 ppm / 37,6 % брака дня, взвешенное 10 265 ppm / 43,0 %, наугад 8 481 ppm / 36,0 %.)
- [x] **S51** `control.py`: 6 KPI плана (rebuts € и PPM скользящие 3 мес., lots > 10 % NC, NOK у станка, NOK после наладки / ремонта, аудиты поста, действия в срок) + тесты. (15.12.2026: `scrap_kpi_monthly`, `lot_quality` + `rejected_lots_monthly`, `checks_weekly`, `after_intervention_nok` (Wilson), `actions_on_time`; цели в `plant.yaml` control.kpi. Честно: брак не падает — генератор не моделирует эффект контролёра; лотов > 10 % NC нет, худший 2,7 % (M12); действия в срок 75 % в среднем, ≥ 80 % лишь в 4 месяцах из 24.)
- [ ] **S52** Страница 15 «Tableau du contrôleur» (риск дня, KPI недели) + проверка закономерности 13 на странице 13 + stlite + README.

## Что дальше
После S52 — проект 2 `qhse-app` (Django), старт ~15.03.2027. Отдельный репозиторий
со своими CLAUDE.md и PLAN.md.
