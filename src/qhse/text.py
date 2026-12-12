"""Nombres écrits à la française, pour les pages du guide, la vérification et la synthèse.

Pourquoi un module à part : la même règle (virgule décimale, espace des milliers) servait à
trois endroits (plots, verification, synthesis) en plus des pages. Un seul endroit = une seule
règle ; le projet 2 (Django) la réutilise pour ses rapports.

Règle d'or : ne formater que le NOMBRE, jamais une phrase entière (ses points deviendraient des
virgules).

Exemples :
    fr(1234.5)                         -> '1 234,5'
    fr(0.15, 0, sign=True, unit=" %")  -> '+0 %'
    fr_p(0.0004)                       -> '< 0,001'
    k_euros(29381)                     -> '29,4 k€'
"""


def fr(value: float, decimals: int = 1, sign: bool = False, unit: str = "") -> str:
    """Nombre écrit à la française : virgule décimale, espace des milliers, unité éventuelle.

    Étapes : A. format Python anglais « 1,234.5 » (virgule = milliers, point = décimale) ;
             B. on échange : virgule -> espace, point -> virgule ; C. on colle l'unité.
    Entrée : nombre, nombre de décimales, signe « + » forcé ou non, unité (avec son espace).
    Sortie : texte.
    Exemple : fr(-2.25, 2, unit=" µm") -> '-2,25 µm'
    """
    text = f"{value:{'+' if sign else ''},.{decimals}f}"            # A
    return text.replace(",", " ").replace(".", ",") + unit           # B, C


def fr_p(p: float) -> str:
    """p-value écrite à la française, sans faux zéro : 0.0004 -> '< 0,001' ; 0.0123 -> '0,012'.

    Pourquoi : « p = 0,000 » laisse croire à une certitude ; une p-value n'est jamais nulle.
    """
    return "< 0,001" if p < 0.001 else fr(p, 3)


def k_euros(euros: float) -> str:
    """Euros en milliers, à la française : 29381 -> '29,4 k€' (synthèse pour la direction)."""
    return fr(euros / 1000, 1, unit=" k€")
