"""Ligne de commande : génère toutes les tables de l'usine en CSV.

Exemples (depuis la racine du projet, environnement activé) :
    python -m qhse.generate                         # graine de plant.yaml (period.seed), 2 ans
    python -m qhse.generate --seed 7 --years 1
    python -m qhse.generate --no-scenarios --output data/raw_normal

Le paquet doit être trouvable : `pip install -e .` ou PYTHONPATH=src.
"""

import argparse
import copy
import time
from pathlib import Path

from qhse.config import DEFAULT_CONFIG_PATH, load_plant_config
from qhse.generate.pipeline import generate_all, write_all
from qhse.generate.reference import DEFAULT_OUTPUT_DIR


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Lit les options de la ligne de commande (argv = None : celles du terminal)."""
    parser = argparse.ArgumentParser(
        prog="python -m qhse.generate",
        description="Génère les données fictives de l'usine MicroMéca Demo (CSV).",
    )
    parser.add_argument("--seed", type=int, default=None,
                        help="graine aléatoire (défaut : period.seed de plant.yaml)")
    parser.add_argument("--years", type=int, default=None,
                        help="nombre d'années (défaut : period.years de plant.yaml)")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH,
                        help="fichier de configuration (défaut : config/plant.yaml)")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_DIR,
                        help="dossier des CSV (défaut : data/raw)")
    parser.add_argument("--no-scenarios", action="store_true",
                        help="usine « normale », sans les scénarios cachés")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    """Charge la configuration, génère les tables, écrit les CSV, affiche un résumé."""
    args = parse_args(argv)
    cfg = load_plant_config(args.config)
    if args.years is not None:
        cfg = copy.deepcopy(cfg)
        cfg["period"]["years"] = args.years

    seed = args.seed if args.seed is not None else cfg["period"].get("seed", 42)
    start = time.perf_counter()
    tables = generate_all(cfg, seed=seed, with_scenarios=not args.no_scenarios)
    paths = write_all(tables, args.output)

    print(f"Seed {seed}, {cfg['period']['years']} an(s), "
          f"scénarios {'non' if args.no_scenarios else 'oui'} -> {args.output}")
    for path, (name, df) in zip(paths, tables.items()):
        print(f"  {name:<24} {len(df):>7} lignes   {path.name}")
    print(f"Terminé en {time.perf_counter() - start:.0f} s.")


if __name__ == "__main__":
    main()
