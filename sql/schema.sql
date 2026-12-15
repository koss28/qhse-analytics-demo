-- Schéma SQLite de l'usine fictive « MicroMéca Demo ».
-- Source de vérité des champs : docs/data_model.md. Chargement : python -m qhse.load
--
-- Conventions :
--   - dates : TEXT 'AAAA-MM-JJ' ; date-heure : TEXT ISO avec fuseau, '2024-01-02 05:30:00+01:00'.
--     Attention : date(start_at) de SQLite convertit en UTC ; pour la date locale (Paris),
--     utiliser substr(start_at, 1, 10).
--   - oui/non : INTEGER 0/1 ; texte libre vide : NULL.
--   - Les champs « enum » sont contrôlés par CHECK, les liens par FOREIGN KEY
--     (actifs seulement avec PRAGMA foreign_keys = ON, ce que fait load.py).

PRAGMA foreign_keys = ON;

-- --- Référentiels ------------------------------------------------------------

CREATE TABLE zones (
    zone_id         TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    responsible_id  TEXT NOT NULL          -- FK employees (créée après : pas de contrainte ici)
);

CREATE TABLE workstations (
    workstation_id        TEXT PRIMARY KEY,
    name                  TEXT NOT NULL,
    zone_id               TEXT NOT NULL REFERENCES zones (zone_id),
    ws_type               TEXT NOT NULL CHECK (ws_type IN ('machine', 'rectification', 'ebavurage',
                              'polissage', 'sablage', 'gravage', 'assemblage', 'controle', 'lavage')),
    operation             TEXT NOT NULL,
    schedule              TEXT NOT NULL CHECK (schedule IN ('2x8', 'journee')),
    commissioning_year    INTEGER NOT NULL,
    risk_assessment_date  TEXT NOT NULL    -- dernière révision du DUERP
);

CREATE TABLE employees (
    employee_id             TEXT PRIMARY KEY,
    role                    TEXT NOT NULL CHECK (role IN ('operateur', 'controleur',
                                'controleur_production', 'maintenance', 'hse', 'direction',
                                'admin')),
    team                    TEXT NOT NULL CHECK (team IN ('matin', 'apres_midi', 'journee', 'nuit')),
    default_workstation_id  TEXT REFERENCES workstations (workstation_id),
    hire_date               TEXT NOT NULL,
    contract                TEXT NOT NULL CHECK (contract IN ('cdi', 'cdd', 'interim'))
);

CREATE TABLE parts (
    part_ref       TEXT PRIMARY KEY,
    designation    TEXT NOT NULL,
    d1_nominal     REAL NOT NULL,          -- mm
    d1_tol_low     REAL NOT NULL,          -- relatif au nominal
    d1_tol_high    REAL NOT NULL,
    d2_nominal     REAL NOT NULL,
    d2_tol_low     REAL NOT NULL,
    d2_tol_high    REAL NOT NULL,
    unit_cost_eur     REAL NOT NULL,
    client_critical   INTEGER NOT NULL CHECK (client_critical IN (0, 1)),
    drawing_rev_date  TEXT                 -- dernière révision du plan, NULL si aucune
);

CREATE TABLE defect_types (
    code      TEXT PRIMARY KEY,
    label     TEXT NOT NULL,
    category  TEXT NOT NULL CHECK (category IN ('DIAM', 'DIM', 'ASP'))
);

-- --- Rapports « Fin de poste » --------------------------------------------------

CREATE TABLE shift_reports (
    report_id       INTEGER PRIMARY KEY,
    date            TEXT NOT NULL,
    shift           TEXT NOT NULL CHECK (shift IN ('matin', 'apres_midi', 'journee', 'nuit')),
    employee_id     TEXT NOT NULL REFERENCES employees (employee_id),
    workstation_id  TEXT NOT NULL REFERENCES workstations (workstation_id),
    part_ref        TEXT NOT NULL REFERENCES parts (part_ref),
    order_ref       TEXT,                  -- OF / lot ; NULL pour les postes de contrôle
    qty_produced    INTEGER NOT NULL CHECK (qty_produced >= 0),
    downtime_min    INTEGER NOT NULL CHECK (downtime_min >= 0),
    comment         TEXT
);

CREATE TABLE defect_counts (
    report_id              INTEGER NOT NULL REFERENCES shift_reports (report_id),
    defect_code            TEXT NOT NULL REFERENCES defect_types (code),
    origin_workstation_id  TEXT NOT NULL REFERENCES workstations (workstation_id),
    detection_stage        TEXT NOT NULL CHECK (detection_stage IN ('au_poste', 'ebavurage',
                               'controle_final', 'client')),
    qty                    INTEGER NOT NULL CHECK (qty > 0),
    PRIMARY KEY (report_id, defect_code, origin_workstation_id, detection_stage)
);

CREATE TABLE operator_interventions (
    report_id  INTEGER NOT NULL REFERENCES shift_reports (report_id),
    kind       TEXT NOT NULL CHECK (kind IN ('changement_outil', 'reglage', 'changement_serie',
                   'nettoyage', 'autre')),
    detail     TEXT,
    PRIMARY KEY (report_id, kind)
);

-- Pas de clé naturelle : SQLite numérote les lignes (rowid)
CREATE TABLE measurements (
    report_id              INTEGER NOT NULL REFERENCES shift_reports (report_id),
    origin_workstation_id  TEXT NOT NULL REFERENCES workstations (workstation_id),
    measured_at            TEXT NOT NULL,
    d1                     REAL NOT NULL,   -- mm
    d2                     REAL NOT NULL,
    instrument             TEXT
);

-- --- Maintenance ------------------------------------------------------------------

CREATE TABLE maintenance_events (
    event_id                    INTEGER PRIMARY KEY,
    workstation_id              TEXT NOT NULL REFERENCES workstations (workstation_id),
    kind                        TEXT NOT NULL CHECK (kind IN ('panne', 'preventif', 'amelioration')),
    status                      TEXT NOT NULL CHECK (status IN ('signale', 'en_cours', 'termine')),
    reported_by                 TEXT REFERENCES employees (employee_id),
    start_at                    TEXT NOT NULL,
    end_at                      TEXT,       -- NULL si en cours
    machine_stopped             INTEGER NOT NULL CHECK (machine_stopped IN (0, 1)),
    symptom                     TEXT CHECK (symptom IN ('bruit', 'fuite', 'casse', 'electrique',
                                    'precision', 'autre')),
    actions                     TEXT CHECK (actions IN ('remplacement_piece', 'reglage',
                                    'graissage', 'nettoyage', 'autre')),
    parts_replaced              TEXT,
    technician_id               TEXT NOT NULL REFERENCES employees (employee_id),
    operator_id                 TEXT REFERENCES employees (employee_id),
    lockout_done                INTEGER NOT NULL CHECK (lockout_done IN (0, 1)),
    first_piece_check_required  INTEGER NOT NULL CHECK (first_piece_check_required IN (0, 1))
);

-- --- Santé-sécurité -----------------------------------------------------------------

CREATE TABLE safety_events (
    event_id               INTEGER PRIMARY KEY,
    occurred_at            TEXT NOT NULL,
    shift                  TEXT NOT NULL CHECK (shift IN ('matin', 'apres_midi', 'journee', 'nuit')),
    reported_by            TEXT NOT NULL REFERENCES employees (employee_id),
    workstation_id         TEXT NOT NULL REFERENCES workstations (workstation_id),
    kind                   TEXT NOT NULL CHECK (kind IN ('accident_arret', 'accident_sans_arret',
                               'soins', 'presqu_accident', 'situation_dangereuse')),
    description            TEXT,
    victim_id              TEXT REFERENCES employees (employee_id),
    body_part              TEXT CHECK (body_part IN ('main_doigt', 'oeil', 'bras', 'dos', 'pied',
                               'jambe', 'tete', 'autre')),
    injury_nature          TEXT CHECK (injury_nature IN ('coupure', 'contusion',
                               'pincement_ecrasement', 'lombalgie_tms', 'brulure',
                               'corps_etranger', 'autre')),
    severity               INTEGER NOT NULL CHECK (severity BETWEEN 1 AND 4),
    days_lost              INTEGER CHECK (days_lost >= 0),
    linked_maintenance_id  INTEGER REFERENCES maintenance_events (event_id),
    immediate_actions      TEXT,
    witnesses              TEXT,
    root_cause_analysis    TEXT
);

-- --- Contrôleur qualité production : journal de contrôle -------------------------------

CREATE TABLE red_list (
    part_ref    TEXT NOT NULL REFERENCES parts (part_ref),
    added_on    TEXT NOT NULL,
    removed_on  TEXT,                       -- NULL : toujours sur la liste
    reason      TEXT NOT NULL,
    added_by    TEXT NOT NULL REFERENCES employees (employee_id),
    PRIMARY KEY (part_ref, added_on)
);

CREATE TABLE control_checks (
    check_id               INTEGER PRIMARY KEY,
    checked_at             TEXT NOT NULL,
    shift                  TEXT NOT NULL CHECK (shift IN ('matin', 'apres_midi', 'journee', 'nuit')),
    controller_id          TEXT NOT NULL REFERENCES employees (employee_id),
    check_type             TEXT NOT NULL CHECK (check_type IN ('premiere_piece', 'recontrole',
                               'audit_poste', 'avant_operation_irreversible', 'sondage')),
    workstation_id         TEXT NOT NULL REFERENCES workstations (workstation_id),
    operator_id            TEXT REFERENCES employees (employee_id),
    part_ref               TEXT REFERENCES parts (part_ref),
    order_ref              TEXT,
    after_setup            INTEGER NOT NULL CHECK (after_setup IN (0, 1)),
    after_repair           INTEGER NOT NULL CHECK (after_repair IN (0, 1)),
    new_operator           INTEGER NOT NULL CHECK (new_operator IN (0, 1)),
    red_list               INTEGER NOT NULL CHECK (red_list IN (0, 1)),
    pieces_checked         INTEGER NOT NULL CHECK (pieces_checked > 0),
    measures_count         INTEGER NOT NULL CHECK (measures_count >= 0),
    nonconforming_qty      INTEGER NOT NULL CHECK (nonconforming_qty >= 0),
    quarantined_qty        INTEGER NOT NULL CHECK (quarantined_qty >= 0),
    -- audit de poste seulement (NULL pour les autres contrôles)
    control_plan_status    TEXT CHECK (control_plan_status IN ('ok', 'caracteristique_absente',
                               'frequence_insuffisante')),
    instrument_status      TEXT CHECK (instrument_status IN ('ok', 'absent', 'inadapte',
                               'defectueux')),
    operator_records       TEXT CHECK (operator_records IN ('conformes', 'ecart_remesure',
                               'frequence_non_respectee', 'non_renseignes')),
    finding                TEXT,
    linked_maintenance_id  INTEGER REFERENCES maintenance_events (event_id)
);

CREATE TABLE audit_remeasures (
    check_id          INTEGER NOT NULL REFERENCES control_checks (check_id),
    characteristic    TEXT NOT NULL CHECK (characteristic IN ('d1', 'd2')),
    operator_value    REAL NOT NULL,        -- mm
    controller_value  REAL NOT NULL
);

CREATE TABLE hold_decisions (
    check_id    INTEGER NOT NULL REFERENCES control_checks (check_id),
    qty         INTEGER NOT NULL CHECK (qty > 0),
    decision    TEXT NOT NULL CHECK (decision IN ('conforme', 'rebut', 'retouche', 'derogation')),
    decided_at  TEXT NOT NULL,
    decided_by  TEXT NOT NULL REFERENCES employees (employee_id)
);

-- Plan d'action commun (projet 2) ; ici seulement les actions issues du journal de contrôle
CREATE TABLE corrective_actions (
    action_id    INTEGER PRIMARY KEY,
    source_type  TEXT NOT NULL CHECK (source_type IN ('shift_report', 'maintenance_event',
                     'safety_event', 'control_check')),
    source_id    INTEGER NOT NULL,
    description  TEXT NOT NULL,
    owner_id     TEXT NOT NULL REFERENCES employees (employee_id),
    due_date     TEXT NOT NULL,
    status       TEXT NOT NULL CHECK (status IN ('a_faire', 'en_cours', 'fait', 'verifie')),
    done_at      TEXT                       -- NULL tant que l'action n'est pas réalisée
);

-- --- Index : les analyses filtrent presque toujours par poste et par date -----------

CREATE INDEX idx_shift_reports_ws_date ON shift_reports (workstation_id, date);
CREATE INDEX idx_shift_reports_employee_date ON shift_reports (employee_id, date);
CREATE INDEX idx_defect_counts_origin ON defect_counts (origin_workstation_id);
CREATE INDEX idx_operator_interventions_kind ON operator_interventions (kind);
CREATE INDEX idx_measurements_report ON measurements (report_id);
CREATE INDEX idx_measurements_origin_time ON measurements (origin_workstation_id, measured_at);
CREATE INDEX idx_maintenance_ws_start ON maintenance_events (workstation_id, start_at);
CREATE INDEX idx_safety_ws_time ON safety_events (workstation_id, occurred_at);
CREATE INDEX idx_control_checks_ws_time ON control_checks (workstation_id, checked_at);
