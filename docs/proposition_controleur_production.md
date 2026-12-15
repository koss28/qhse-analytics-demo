# ПРЕДЛОЖЕНИЕ (ждёт решения): роль «contrôleur qualité production» — аккаунт, метрики, база

Статус: 15.12.2026 **вариант A принят** — роль, таблицы и поля внесены в `data_model.md` (версия 2026-12-15, пометка П2 = генератор пока не создаёт). Открыто: вариант B (генерация журнала + страница 15), порог «в первые часы», судьба `koss28/stlite-pilot`. Источник: рабочий план
контролёра качества в производстве (3 стр., FR), обобщён без имён и без данных реального завода.

Суть роли: контролёр не ждёт брака на contrôle final, а каждое утро выбирает 3–5 станков по
факторам риска и проверяет их в первые часы смены (первая деталь, повторный контроль через
1–2 ч, аудит записей оператора); всё пишет в журнал «одна строка = один контроль»; KPI раз в
неделю / месяц.

## 1. Аккаунт (роль)

В `data_model.md` сейчас одна роль `controleur` (вместе с оператором: «Fin de poste»,
contrôle final C01/C02). Новая работа — другая:

| | `controleur` (есть) | `controleur_production` (новая) |
| --- | --- | --- |
| Где | пост контроля, contrôle final | у станков, по риску |
| Пишет | shift_reports, defect_counts, measurements | **control_checks** (журнал), audit_remeasures, corrective_actions |
| Читает | свои записи | ремонты, обслуживание операторов, брак и замеры **всех** постов (нужно для оценки риска) |
| HSE | кнопка «situation dangereuse» | то же |
| Смена | 2×8 / journee | journee 08:00–16:30 (в plant.yaml journee = 08:00–16:00) |

В проекте 1 это вымышленный сотрудник `C03`, role = `controleur_production`, team = `journee`.
В проекте 2 (Django) — группа прав + своя стартовая страница «Risque du jour».

## 2. Что уже считается по нынешним данным (прототип 15.12.2026)

Факторы риска из раздела 1 плана, на станках (machine + rectification), пост × день:

| Фактор | По данным? | Как | Доля пост-дней |
| --- | --- | --- | --- |
| Tolérance serrée | ✅ | 3 детали с самым узким допуском Ø1 (`parts`) | — |
| Caractéristique critique client | ❌ | нет поля | — |
| Souvent rejeté au contrôle final | ⚠️ | по **посту** (90 дней, верхние 25 %): у брака на contrôle final нет детали, только origin_workstation | 34 % |
| Réglage / changement de série aujourd'hui | ⚠️ | `operator_interventions` той же даты — но пишется в КОНЦЕ смены, утром не известно | 32 % |
| Après réparation / maintenance | ✅ | `maintenance_events` panne, конец ≤ 1 дня назад | 17 % |
| Nouvel opérateur | ✅ / ❌ | `hire_date` < 28 дней; интерим — нет поля | 0,3 % |
| Premier lancement / modif. de plan | ❌ | нет поля | — |
| Pièce chère / grand lot | ⚠️ | 2 самые дорогие детали; лотов нет | 29 % |

Результат правила «≥ 2 фактора → в первые часы» (503 рабочих дня):
- **в среднем 6,6 станка в день** с ≥ 2 факторами (медиана 7, максимум 12) и ещё 4,9 с одним
  → больше, чем 3–5 за утро: нужен порог 3 или ранжирование по весу;
- брак на посту растёт с числом факторов: 0 → 7 874 ppm, 1 → 7 662, 2 → 8 753,
  **3+ → 10 303 ppm (+31 %)**: правило работает, но различает слабо, пока нет самых сильных
  факторов (критичность, первая партия, лоты).

## 3. База: что добавить в модель данных

Колонки Action / Responsable / Échéance / Statut журнала (20–23) **не дублируем**: это
существующая `corrective_actions` с `source_type = control_check`.

**control_checks** — журнал контролёра, одна строка = один контроль (колонки 1–19 журнала)
| Поле | Тип |
| --- | --- |
| check_id | PK |
| checked_at, shift | авто |
| controller_id | авто (вход), FK employees |
| check_type | enum: premiere_piece, recontrole, audit_poste, avant_operation_irreversible, sondage |
| order_ref | str — OF / lot (см. ниже) |
| workstation_id, operator_id, part_ref | FK; operator_id и part_ref подставляются из shift_reports |
| after_setup, after_repair, new_operator, red_list | bool — **подсказка из других таблиц**, контролёр подтверждает |
| pieces_checked, measures_count | int |
| nonconforming_qty, quarantined_qty | int ≥ 0 |
| control_plan_status | enum: ok, caracteristique_absente, frequence_insuffisante |
| instrument_status | enum: ok, absent, inadapte, defectueux |
| operator_records | enum: conformes, ecart_remesure, frequence_non_respectee, non_renseignes |
| finding | text — constat / conclusions |
| linked_maintenance_id | FK, nullable (как в safety_events) |

**audit_remeasures** — пункт 4 раздела 2 («remesure de 2–3 pièces déjà OK»)
| Поле | Тип |
| --- | --- |
| check_id | FK control_checks |
| characteristic | enum: d1, d2 |
| operator_value, controller_value | float, мм |

Побочный плюс: это **повторные замеры одной детали двумя людьми** — ровно то, чего не хватает
для %R&R (вопрос S48 о повторяемости).

**hold_decisions** — «pièces en attente de décision» (слот 14:45–15:15)
| Поле | Тип |
| --- | --- |
| check_id | FK control_checks |
| qty | int |
| decision | enum: conforme, rebut, retouche, derogation |
| decided_at, decided_by | datetime, FK |

**Новые поля в существующих таблицах**
- `parts.client_critical` (bool), `parts.drawing_rev_date` (date) — факторы 2 и 7;
- `parts.red_list` или таблица `red_list(part_ref, added_on, removed_on, reason)` — история нужна;
- `employees.contract` (enum: cdi, cdd, interim) — фактор «intérimaire»;
- `shift_reports.order_ref` (OF / lot) — без лота не посчитать KPI «lots rejetés > 10 %»;
- `corrective_actions.done_at` (date) — без даты выполнения не посчитать «> 80 % в срок».

## 4. Метрики (KPI плана) — формула и источник

| KPI | Формула | Сейчас | После правки модели |
| --- | --- | --- | --- |
| Rebuts € и PPM, −20 % к базе, скользящее 3 мес. | Σ брака × unit_cost × коэффициент стадии; ppm = брак / выпуск × 10⁶ | ✅ (`costs.py`, `defect_counts`) | — |
| Lots rejetés au contrôle final (> 10 % NC) | доля лотов, где NC / контролировано > 0,10 | ❌ нет лотов | `order_ref` |
| NOK у станка, pièces arrêtées | Σ nonconforming_qty, Σ quarantined_qty за неделю | ❌ | control_checks |
| Contrôles après réglage / réparation avec NOK | доля NOK в контролях after_* против обычных (+ ДИ, χ² — глава 8) | ❌ | control_checks |
| Audits de poste: 5 / нед., % с отклонениями, % «remesure ≠ enregistrement», % «fréquence non respectée» | счёт по check_type = audit_poste и operator_records | ❌ | control_checks |
| Suivi des actions > 80 % в срок | доля actions с done_at ≤ due_date | ❌ | `done_at` |

Расчёты — в новом модуле `src/qhse/control.py` (risk_of_the_day, kpi_*), с тестами, для
проекта 2.

## 5. Варианты — решение за тобой

- **A. Только описать (минимум).** Правка `data_model.md` + раздел в `lessons_for_app.md` (S48).
  Код не пишем, срок не меняется. Всё реализуется сразу в проекте 2 (Django).
- **B. Расширить проект 1 (рекомендую).** После S48: генератор журнала `control_checks` за 2 года
  (новая закономерность 13: «после ремонта NOK ×k»), `control.py` + тесты,
  страница 15 «Tableau du contrôleur» (риск дня, KPI недели). +4 сессии (~1 неделя), финиш
  ~14.03.2027; проект 2 стартует с готовыми данными и функциями.
- **C. Инструмент для работы сейчас.** Отдельно от этого репозитория: шаблон Excel журнала
  (23 колонки, списки, формулы KPI, лист «risque du jour»). Не публичный, без данных завода.

Вопросы:
1. Вариант A / B / C (можно B + C)?
2. Что ты имел в виду под «отдельным аккаунтом»: роль в приложении (как выше), отдельный
   репозиторий или что-то ещё?
3. Порог «в первые часы»: ≥ 2 фактора (по прототипу ~7 станков в день) или ≥ 3 / топ-5 по весу?
