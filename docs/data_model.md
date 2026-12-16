# DATA MODEL — формы, таблицы, роли

Единая спецификация для обоих проектов:
- проект 1 (`qhse-analytics-demo`): генератор создаёт ровно эти таблицы;
- проект 2 (`qhse-app`, Django): эти же сущности становятся моделями.

Версия: 2026-12-16 (уроки проекта 1, `docs/lessons_for_app.md`: **(П2)** origin_order_ref в defect_counts и measurements, étude R&R msa_studies / msa_measurements, hours_worked, risk_weights, параметры control.go_live_date и порог лота). Предыдущая: 2026-12-15 (роль controleur_production: журнал контроля control_checks, audit_remeasures, hold_decisions, red_list; поля employees.contract, parts.client_critical / drawing_rev_date, shift_reports.order_ref, corrective_actions.done_at). Предыдущая: 2026-12-07 (measurements.origin_workstation_id; значения body_part / injury_nature; параметры quality, interventions, maintenance, safety).

Пометка **(П2)** = поле или таблица есть в модели, но генератор проекта 1 их не создаёт. С 15.12.2026 (S49) генерируются все поля и таблицы роли controleur_production; corrective_actions — только из журнала контроля. С 16.12.2026 (S48) — новые пометки П2: правки П-1…П-5 из `docs/lessons_for_app.md`.

## Главные принципы
1. **Минимум трения.** Каждая форма для оператора и ремонтника заполняется ≤ 60 секунд после смены.
2. **Справочники вместо ввода.** Человек выбирает только рабочее место (или сканирует QR).
   Участок, ответственный, тип операции, дата карты рисков подставляются из справочников.
3. **Авто-поля.** Автор, дата, время и смена заполняются автоматически и не показываются в форме.
4. **Общие ключи для корреляций:** `workstation_id`, дата-время, `shift`.
5. **Кнопки и счётчики вместо текста.** Свободный текст всегда по желанию.

---

## Справочники (заполняются один раз)

### zones — участки
| Поле | Тип | Пример |
| --- | --- | --- |
| zone_id | str, PK | Z1 |
| name | str | Décolletage |
| responsible_id | FK employees | E003 |

### workstations — рабочие места
| Поле | Тип | Пример |
| --- | --- | --- |
| workstation_id | str, PK | M07 |
| name | str | Tour CN Citizen L20 n°7 |
| zone_id | FK zones | Z1 |
| ws_type | enum | machine, rectification, ebavurage, polissage, sablage, gravage, assemblage, controle, lavage |
| operation | enum | tournage, fraisage, décolletage, rectification, ébavurage, polissage, sablage, gravage, assemblage, contrôle |
| schedule | enum | `2x8` (matin + apres_midi) или `journee` — в каком режиме работает пост |
| commissioning_year | int | 2009 |
| risk_assessment_date | date | 2026-03-15 — последний пересмотр карты рисков (DUERP) |

### employees — сотрудники (в проекте 1 — вымышленные коды)
| Поле | Тип | Пример |
| --- | --- | --- |
| employee_id | str, PK | E017 |
| role | enum | operateur, controleur, controleur_production, maintenance, hse, direction, admin |
| team | enum | matin, apres_midi, journee, nuit (nuit пока не используется) |
| default_workstation_id | FK workstations, nullable | M07 |
| hire_date | date | 2025-09-01 |
| contract | enum | cdi, cdd, interim — фактор риска «intérimaire» |

### parts — детали
| Поле | Тип | Пример |
| --- | --- | --- |
| part_ref | str, PK | AX-1042 |
| designation | str | Axe Ø4 |
| d1_nominal, d1_tol_low, d1_tol_high | float, мм | 4.000, -0.010, +0.010 |
| d2_nominal, d2_tol_low, d2_tol_high | float, мм | 2.500, -0.008, +0.008 |
| unit_cost_eur | float | 1.80 |
| client_critical | bool | true — есть характеристика, критичная для клиента |
| drawing_rev_date | date, nullable | 2026-11-20 — последняя ревизия чертежа; первый запуск = дата первого shift_reports с этой деталью |

### red_list — «liste rouge» деталей контролёра производства
| Поле | Тип | Пример |
| --- | --- | --- |
| part_ref | FK parts | GO-2010 |
| added_on, removed_on | date, removed_on nullable | 2027-01-05 |
| reason | text | допуск ±5 µm, частый брак Ø1 на contrôle final |
| added_by | FK employees | C03 |

Таблица, а не флаг в parts: нужна история (деталь была в списке в момент контроля?).

### defect_types — типы брака
| Поле | Тип | Пример |
| --- | --- | --- |
| code | str, PK | BAV |
| label | str | Bavure |
| category | enum | DIAM (Ø), DIM (autre dimension), ASP (aspect) |

Начальный список: DIAM1, DIAM2, LONG, BAV (bavure), RAY (rayure), CHOC, OXY (oxydation), AUTRE.

---

## Формы и таблицы событий

### 1. Оператор / контролёр — «Fin de poste» (≤ 60 с)

**shift_reports** — одна запись на человека × рабочее место × смену
| Поле | Ввод | Тип / значения |
| --- | --- | --- |
| report_id | авто | PK |
| date, shift | авто | дата; matin / apres_midi / journee / nuit — **= team автора**, не из времени |
| employee_id | авто (вход) | FK |
| workstation_id | QR или «как вчера» | FK |
| zone, responsible, operation | авто из справочника | не хранить, вычислять |
| part_ref | по умолчанию последний | FK |
| order_ref | по умолчанию последний | str — OF / лот (у постов контроля пусто); нужен для KPI «lots rejetés» и прослеживаемости, задним числом не восстанавливается |
| qty_produced | число | int ≥ 0 |
| downtime_min | да/нет → минуты | int ≥ 0 |
| comment, photo | по желанию | text, file |

**defect_counts** — брак по типам, строки к shift_reports (счётчики +/−)
| Поле | Тип |
| --- | --- |
| report_id | FK shift_reports |
| defect_code | FK defect_types |
| origin_workstation_id | FK workstations — откуда брак; у оператора = его место, у контролёра выбирается |
| origin_order_ref **(П2)** | str, nullable — лот, откуда брак; у оператора = order_ref его отчёта (авто), у контролёра — выбор из лотов поста происхождения за день (1–3). Точный KPI «lots > 10 % NC», прослеживаемость |
| detection_stage | enum: au_poste, ebavurage, controle_final, client — авто из поста того, кто нашёл |
| qty | int > 0 |

**operator_interventions** — обслуживание за смену (галочки)
| Поле | Тип |
| --- | --- |
| report_id | FK shift_reports |
| kind | enum: changement_outil, reglage, changement_serie, nettoyage, autre |
| detail | text, по желанию (например «fraise Ø3 changée») |

**measurements** — замеры Ø1/Ø2, по желанию, для SPC: автоконтроль оператора на своём посту
и выборочный контроль контролёра (детали с разных станков)
| Поле | Тип |
| --- | --- |
| report_id | FK shift_reports |
| origin_workstation_id | FK workstations — где сделана деталь; у оператора = его место, у контролёра выбирается (как в defect_counts) |
| origin_order_ref **(П2)** | str, nullable — лот детали, как в defect_counts; деталь происхождения = part_ref этого лота (не из отчёта контролёра) |
| measured_at | datetime, авто |
| d1, d2 | float, мм |
| instrument | str, по желанию |

**Быстрые кнопки в любой момент смены:**
- «Signaler une panne» → создаёт `maintenance_events` со статусом `signale`, уходит ремонтникам.
- «Situation dangereuse» → создаёт `safety_events` с типом `situation_dangereuse`, уходит в HSE.

### 2. Ремонтник (≤ 60 с, кнопки «Commencer» / «Terminer»)

**maintenance_events**
| Поле | Ввод | Тип / значения |
| --- | --- | --- |
| event_id | авто | PK |
| workstation_id | QR или из заявки «panne» | FK |
| zone, responsible | авто | вычислять |
| kind | выбор | panne, preventif, amelioration |
| status | авто по кнопкам | signale → en_cours → termine |
| reported_by | авто (если заявка от оператора) | FK employees |
| start_at, end_at | кнопки | datetime |
| machine_stopped | да/нет | bool |
| symptom | список + текст | enum: bruit, fuite, casse, electrique, precision, autre |
| actions | список + текст | enum: remplacement_piece, reglage, graissage, nettoyage, autre |
| parts_replaced | по желанию | text |
| technician_id | авто (вход) | FK |
| operator_id | авто из shift_reports этой смены, иначе выбор | FK, nullable |
| lockout_done | да/нет | bool — consignation (LOTO), связь с HSE |
| first_piece_check_required | да/нет | bool — создаёт задачу контролёру, связь с качеством |
| photo | по желанию | file |

### 3. Охрана труда

**safety_events**
| Поле | Ввод | Тип / значения |
| --- | --- | --- |
| event_id | авто | PK |
| occurred_at | выбор, по умолчанию «сейчас» | datetime |
| shift | авто: team автора; если автора нет — по времени и `schedule` поста | enum |
| reported_by | авто | FK |
| workstation_id | выбор / QR | FK |
| zone, responsible, risk_assessment_date | авто, показываются в карточке | вычислять; подсветка, если > 12 мес. |
| kind | выбор | accident_arret, accident_sans_arret, soins, presqu_accident, situation_dangereuse |
| description | текст + фото | text |
| victim_id | выбор из списка, видит только HSE | FK, nullable |
| body_part, injury_nature | списки | enum: body_part — main_doigt, oeil, bras, dos, pied, jambe, tete, autre; injury_nature — coupure, contusion, pincement_ecrasement, lombalgie_tms, brulure, corps_etranger, autre |
| severity | шкала | 1–4 |
| days_lost | дописывается позже | int, nullable |
| linked_maintenance_id | авто-подсказка: ремонт на этом месте ±24 ч, подтвердить | FK, nullable |
| immediate_actions, witnesses | текст | text |
| root_cause_analysis | позже (arbre des causes) | text |

### 4. Контролёр производства — журнал контроля

Роль `controleur_production`: каждое утро выбирает 3–5 станков по факторам риска, проверяет их
в первые часы (первая деталь, повторный контроль через 1–2 ч, аудит записей оператора).
Одна запись = один контроль, в том числе без отклонений (тогда видно, сколько проверено).
Действия, ответственный, срок, статус — в `corrective_actions` (`source_type = control_check`).

**control_checks**
| Поле | Ввод | Тип / значения |
| --- | --- | --- |
| check_id | авто | PK |
| checked_at, shift | авто | datetime; shift = team автора |
| controller_id | авто (вход) | FK employees |
| check_type | выбор | enum: premiere_piece, recontrole, audit_poste, avant_operation_irreversible, sondage |
| workstation_id | QR / выбор | FK |
| operator_id, part_ref, order_ref | авто из shift_reports этой смены, иначе выбор | FK, FK, str |
| after_setup, after_repair, new_operator | авто-подсказка, подтвердить | bool: reglage / changement_serie в этой смене; ремонт на посту ≤ 24 ч; hire_date < 28 дней или contract = interim |
| red_list | авто | bool: part_ref в red_list на дату контроля |
| pieces_checked, measures_count | число | int > 0 |
| nonconforming_qty, quarantined_qty | число | int ≥ 0; quarantined — «en attente de décision» |
| control_plan_status | выбор (только audit_poste, иначе пусто) | enum: ok, caracteristique_absente, frequence_insuffisante |
| instrument_status | выбор (только audit_poste) | enum: ok, absent, inadapte, defectueux |
| operator_records | выбор (только audit_poste) | enum: conformes, ecart_remesure, frequence_non_respectee, non_renseignes |
| finding | по желанию | text — constat / conclusions |
| linked_maintenance_id | авто-подсказка (как в safety_events) | FK, nullable |

**audit_remeasures** — перемер 2–3 деталей, которые оператор уже записал как OK
| Поле | Тип |
| --- | --- |
| check_id | FK control_checks |
| characteristic | enum: d1, d2 |
| operator_value, controller_value | float, мм |

Повторные замеры одной детали двумя людьми — воспроизводимость (оператор против контролёра).
Повторяемость прибора (один человек, одна деталь, несколько замеров) здесь не видна → étude R&R ниже.

**msa_studies (П2)** — étude R&R: отдельная форма, раз в квартал на прибор (не в ежедневные 60 с)
| Поле | Тип |
| --- | --- |
| study_id | PK, авто |
| study_date | date |
| workstation_id | FK workstations — пост, чьи детали меряют |
| characteristic | enum: d1, d2 |
| instrument | str |
| tolerance_mm | float — ширина допуска (для %R&R / T) |
| created_by | FK employees, авто |

**msa_measurements (П2)** — замеры исследования: обычно 10 деталей × 2–3 человека × 2–3 повтора
| Поле | Тип |
| --- | --- |
| study_id | FK msa_studies |
| part_no | int 1–10 — номер детали в исследовании |
| appraiser_id | FK employees |
| trial | int 1–3 — номер повтора |
| value | float, мм |

Уникально: (study_id, part_no, appraiser_id, trial). Расчёт %R&R (повторяемость + воспроизводимость) — глава 11.

**hold_decisions** — решение по изолированным деталям
| Поле | Тип |
| --- | --- |
| check_id | FK control_checks |
| qty | int > 0 |
| decision | enum: conforme, rebut, retouche, derogation |
| decided_at, decided_by | datetime, FK employees |

### Общее для всех: corrective_actions (план действий, проект 2)
| Поле | Тип |
| --- | --- |
| action_id | PK, авто |
| source_type, source_id | ссылка на любое событие |
| description, owner_id, due_date | text, FK, date |
| status | a_faire, en_cours, fait, verifie |
| done_at | date, nullable — когда выполнено; KPI «> 80 % в срок» = done_at ≤ due_date |

source_type: shift_report, maintenance_event, safety_event, control_check.

### Таблицы без формы (импорт или расчёт приложения)

**hours_worked (П2)** — отработанные часы, импорт из учёта времени (не ручной ввод)
| Поле | Тип |
| --- | --- |
| employee_id | FK employees |
| month | date — 1-е число месяца |
| hours | float ≥ 0 |

Уникально: (employee_id, month). Нужна для TF / TG всего персонала, включая ремонтников (в проекте 1 часов ремонтников нет → TF / TG только по производству).

**risk_weights (П2)** — веса факторов риска для «machines du jour» (считает приложение, раз в год)
| Поле | Тип |
| --- | --- |
| version | int — номер обучения |
| factor | enum: tight_tolerance, client_critical, often_rejected, after_setup, after_repair, new_operator, first_run, expensive_part, worn_tool, recent_scrap |
| rate_ratio, ci_low, ci_high | float — регрессия Пуассона (`qhse.control.factor_effects`) |
| weight | float — ln(rate_ratio), если ci_low > 1, иначе 0; факторы тяжести (client_critical, expensive_part) — 0 |
| trained_from, trained_until | date — период обучения |
| valid_from | date — с какого дня действует |

Уникально: (version, factor). Список «машин дня» за любой день считается с весами, действовавшими в тот день; новая версия — только если на новых данных она лучше случайного выбора (`compare_rules`).

---

## Роли и видимость

| Роль | Свои записи | Ремонты | Обслуживание операторов | Брак | HSE |
| --- | --- | --- | --- | --- | --- |
| Оператор / контролёр | создать, править 24 ч | — | свои | свои | только кнопка «situation dangereuse» |
| Контролёр производства | журнал контроля: создать, править 24 ч; corrective_actions: создать | чтение (риск дня) | чтение, все посты | чтение, все посты | только кнопка «situation dangereuse» |
| Ремонтник | создать, вести статус | все | заявки «panne» | — | только кнопка «situation dangereuse» |
| HSE | все инциденты | чтение | чтение | — | полный доступ |
| Direction | — | чтение | чтение | чтение | чтение без имён пострадавших |
| Admin | всё | всё | всё | всё | всё |

Персональные данные (пострадавшие) — минимум: код сотрудника, имя видит только HSE.

---

## Параметры (не таблицы, хранятся в `config/plant.yaml`)

| Параметр | Тип | Значение / пример |
| --- | --- | --- |
| period.start, period.years | date, int | начало периода данных, число лет (2) |
| shifts.active | list[enum] | проект 1: `matin`, `apres_midi`, `journee`. `nuit` остаётся в enum, включается позже при необходимости |
| shifts.hours | start–end по смене | matin 05:00–13:00, apres_midi 13:00–21:00, journee 08:00–16:00. journee пересекается с 2×8, поэтому смена = team сотрудника, время — только запасной вариант |
| costs.downtime_eur_per_hour | float | стоимость часа простоя станка |
| costs.detection_stage_factor | dict | множитель к `unit_cost_eur` по месту обнаружения брака: au_poste 1 · ebavurage 1.5 · controle_final 3 · client 10 |
| production.rate_per_hour | dict ws_type → int | деталей в час без простоя: machine 120, rectification 200, ebavurage 400… (у контроля — проверено деталей) |
| production.net_hours_per_shift | float | 7.0 — чистое время смены (8 ч минус перерыв) |
| production.qty_cv | float | 0.08 — разброс выпуска (коэффициент вариации) |
| production.absence_rate | float | 0.05 — вероятность, что сотрудник отсутствует в рабочий день |
| production.part_change_prob | float | 0.05 — вероятность смены детали на посту за смену (→ `changement_serie`) |
| production.downtime_prob, production.downtime_mean_min | float | 0.15 и 30 — базовый простой (без ремонтов, они добавляются отдельно) |
| production.parts_by_zone | dict zone_id → list[part_ref] | какие детали обрабатываются на участке |
| production.backup_operator | dict team → {workstation_id: employee_id} | кто ведёт пост, если основного оператора этой смены нет (не нанят / отсутствует); в décolletage один оператор ведёт 2 станка |
| quality.scrap_rate | dict ws_type → float | доля брака, которую оператор находит на своём посту: machine 0.006, rectification 0.004… → `defect_counts` au_poste / ebavurage, Binomial(qty_produced, rate) |
| quality.defect_mix | dict ws_type → {defect_code: вес} | какие типы брака даёт пост (сумма весов = 1) |
| quality.detection_stage_by_ws_type | dict ws_type → enum | detection_stage по посту того, кто нашёл: ebavurage → ebavurage, controle → controle_final, остальные → au_poste |
| quality.controller_find_rate, quality.controlled_zones | float, dict | контролёр находит «ушедший» брак: Poisson(проверено × 0.002); origin — посты зон, которые проверяет C01 (Z1–Z3) / C02 (все), в тот же день |
| quality.client_return_prob, quality.client_return_mean_qty | float, int | возврат от клиента: 2 % отчётов C02, партия 1 + Poisson(20), detection_stage = client, origin — производство за 30 дней до |
| quality.capability | dict workstation_id → {cp, k} | какие посты делают автоконтроль Ø1/Ø2 (остальные не измеряют) и с какой воспроизводимостью: σ = T/(6·cp), μ = центр допуска + k·T/2, Cpk = cp·(1−\|k\|) |
| quality.measurements_per_shift, measurement_decimals, instrument | int, int, str | 5 замеров за смену, равномерно по смене; точность 0,0001 мм; «Comparateur électronique» |
| quality.controller_measurements | dict workstation_id → int | выборочный контроль: C01 измеряет 8 деталей за смену со станков с автоконтролем, работавших в ту же смену (`origin_workstation_id`) |
| interventions.tool_life_shifts, tool_life_cv | dict ws_type → float, float | срок жизни инструмента в сменах (гамма: machine 6, rectification 12, gravage 40; CV 0.3) → `changement_outil` |
| interventions.reglage_prob, nettoyage_prob, nettoyage_end_of_week_prob, autre_prob | dict, float | вероятности за смену; уборка в последний рабочий день недели 0.8. `changement_serie` не тянется случайно — выводится из смены `part_ref` |
| maintenance.failure_weibull | dict ws_type → {shape, scale_h} | наработка между поломками в часах смен (Вейбулл); после ремонта — как новый. Контроль (C01/C02) не ломается |
| maintenance.preventive_every_weeks, amelioration_per_year | dict, float | профилактика каждые N недель (сдвиг графика свой у каждого поста); улучшения ~ Poisson |
| maintenance.response_mean_min, duration_min | float, dict kind → {median, sigma} | задержка до начала ремонта (экспонента) и длительность (лог-нормальная) |
| maintenance.machine_stopped_prob, lockout_prob, symptom_weights, action_weights, spare_parts, first_piece_check_actions | dict, list | содержание ремонта; проверка первой детали — после reglage / remplacement_piece или при симптоме precision. Остановки станка добавляются в `shift_reports.downtime_min`, `qty_produced` уменьшается пропорционально |
| safety.base_rate_per_shift, risk_by_ws_type | float, dict | события на смену человека на посту ~ Poisson(0.007 × риск поста: ebavurage 1.4 … controle 0.3) |
| safety.technician_rate_per_intervention | float | 0.02 — событие с техником во время ремонта |
| safety.kind_weights, injury_kinds, self_reported_kinds | dict, list | пирамида Бёрда; травма (victim, body_part, injury_nature) только у soins / accident_sans_arret / accident_arret; оператор сам вводит только situation_dangereuse, остальное — HSE |
| safety.body_part_weights, injury_nature_weights, severity_weights, days_lost | dict | характер травмы; тяжесть 1–4 (для presqu_accident / situation_dangereuse — потенциальная); дни нетрудоспособности: accident_arret — лог-нормальная (медиана 10), soins / sans_arret — 0 |
| safety.link_window_hours | float | 24 — `linked_maintenance_id`: ремонт на этом посту в окне ±24 ч (ближайший по началу) |
| control.* | dict | параметры журнала контролёра и факторов риска (пороги, веса по умолчанию, объёмы) — описание в `config/plant.yaml`, блок `control` |
| control.kpi.base_months | int | 3 — база KPI «брак € и PPM»: среднее за N месяцев; в проекте 2 — N месяцев **до** go_live_date |
| control.kpi.rejected_lot_threshold | float | 0.10 из плана работы; в проекте 1 не срабатывает ни разу (брак ~0,7 %, худший лот 2,7 %) → в проекте 2 подбирать по истории лотов завода (карта p по размеру лота) |
| control.go_live_date **(П2)** | date | дата начала работы контролёра производства: граница «до / после» для KPI 1 (цель −20 %) |

---

## Что генерирует проект 1
Те же таблицы: справочники + `shift_reports`, `defect_counts`, `operator_interventions`,
`measurements`, `maintenance_events`, `safety_events`.
Объёмы за 2 года (22 рабочих места, 42 сотрудника, смены 2×8 + journee), seed 43:
shift_reports 18 192 · defect_counts 61 032 · operator_interventions 8 478 ·
measurements 65 070 · maintenance_events 1 230 · safety_events 199.
Описание каждой колонки опубликованных данных и их профиль — `docs/data_dictionary.md`.
Журнал контролёра производства (S49, seed 43): red_list 8 · control_checks 5 840 · audit_remeasures 1 049 · hold_decisions 435 · corrective_actions 596 (только source_type = control_check). Сотрудников 42 (+ E042, controleur_production). Журнал строится последним, своим потоком случайных чисел: остальные таблицы те же, что до S49 (проверено по контрольным суммам).
