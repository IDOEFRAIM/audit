"""Jeux de qualification SYNTHÉTIQUES, reproductibles (graine fixe), indépendants des jeux de développement.

Chaque dossier : balance N-1, balance N DÉRIVÉE du journal (cohérente), journal équilibré, et un MANIFESTE des situations
plantées (à détecter) et des situations normales (qui ne doivent pas produire d'alerte injustifiée). Les montants sont en XOF.
Convention : montants signés, débit positif. Aucune valeur n'est ajustée pour faire passer un test : les faux positifs et
signaux manqués sont documentés dans le rapport, pas masqués."""

import random
from dataclasses import dataclass, field
from datetime import date, timedelta

Entry = tuple[str, date, list[tuple[str, int]], str]  # (pièce, date, [(compte, montant signé)], libellé)


@dataclass
class Dossier:
    name: str
    bs0: dict[str, int]  # bilan d'ouverture N (hors plug), débit positif
    pl1: dict[str, int]  # comptes de gestion N-1 (annuels)
    entries: list[Entry] = field(default_factory=list)
    planted: dict[str, str] = field(default_factory=dict)  # clé -> description
    normal: dict[str, str] = field(default_factory=dict)
    labels: dict[str, str] = field(default_factory=dict)

    def add(self, pid: str, d: date, lines: list[tuple[str, int]], label: str = "") -> None:
        assert sum(m for _, m in lines) == 0, (pid, lines)
        self.entries.append((pid, d, lines, label))

    # ----- sorties -----
    def balances(self) -> tuple[list[tuple[str, int, int, int, int, int, int]], list[tuple[str, int, int, int, int, int, int]]]:
        plug = -(sum(self.bs0.values()) + sum(self.pl1.values()))
        bs0 = {**self.bs0, "121000": self.bs0.get("121000", 0) + plug}
        n1 = {**bs0, **self.pl1}
        mov: dict[str, int] = {}
        for _, _, lines, _ in self.entries:
            for a, m in lines:
                mov[a] = mov.get(a, 0) + m
        bsn = {a: bs0.get(a, 0) + mov.get(a, 0) for a in set(bs0) | {a for a in mov if a[0] not in "67"}}
        bsn["121000"] = bsn.get("121000", 0) + sum(self.pl1.values())  # affectation du résultat N-1 en capitaux propres
        pln = {a: m for a, m in mov.items() if a[0] in "67"}
        n = {**bsn, **pln}
        assert sum(n.values()) == 0 and sum(n1.values()) == 0, (sum(n.values()), sum(n1.values()))
        row = lambda a, v: (a, 0, 0, 0, 0, max(v, 0), max(-v, 0))  # noqa: E731
        return ([row(a, v) for a, v in sorted(n1.items()) if v], [row(a, v) for a, v in sorted(n.items()) if v])

    def journal_csv(self) -> bytes:
        out = ["entry_id,entry_date,account_code,debit,credit,currency,description"]
        for pid, d, lines, label in sorted(self.entries, key=lambda e: (e[1], e[0])):
            for a, m in lines:
                out.append(f"{pid},{d.isoformat()},{a},{m if m > 0 else ''},{-m if m < 0 else ''},XOF,{label}")
        return ("\n".join(out) + "\n").encode()


def _workday(d: date) -> date:
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def _monthly(ds: Dossier, rng: random.Random, prefix: str, debit: str, credit: str, base: int, spread: float, label: str,
             counter: list[int], skip: set[int] | None = None, per_month: int = 1, rounded: bool = False) -> None:
    for m in range(1, 13):
        for k in range(per_month):
            counter[0] += 1
            if skip and counter[0] in skip:
                continue
            amt = int(base * (1 + rng.uniform(-spread, spread)))
            if rounded:
                amt = round(amt, -5)
            ds.add(f"{prefix}-2024-{counter[0]:04d}", _workday(date(2024, m, 3 + 9 * k)), [(debit, amt), (credit, -amt)], label)


def commercial(seed: int = 11) -> Dossier:
    """Négoce : ventes, créances, stocks, dettes, trésorerie. Situations plantées : doublon, écriture de week-end,
    vente importante de fin d'exercice, rupture de numérotation, compte d'attente, découvert."""
    rng = random.Random(seed)
    ds = Dossier("commercial", bs0={"311000": 90_000_000, "411000": 140_000_000, "521000": 55_000_000, "241000": 180_000_000,
                                    "284100": -70_000_000, "401000": -95_000_000, "421000": -8_000_000, "431000": -6_000_000,
                                    "441000": -12_000_000, "164000": -60_000_000, "101000": -100_000_000},
                 pl1={"701000": -700_000_000, "601000": 450_000_000, "622000": 24_000_000, "661000": 78_000_000,
                      "681000": 25_000_000, "671000": 6_000_000, "641000": 9_000_000})
    c = [0]
    _monthly(ds, rng, "VT", "411000", "701000", 31_000_000, 0.15, "Facture client", c, skip={7}, per_month=2)  # VT-0007 absent : rupture
    c = [0]
    _monthly(ds, rng, "RC", "521000", "411000", 29_500_000, 0.12, "Encaissement client", c, per_month=2)
    c = [0]
    _monthly(ds, rng, "AC", "601000", "401000", 19_000_000, 0.20, "Achat de marchandises", c, per_month=2)
    c = [0]
    _monthly(ds, rng, "RF", "401000", "521000", 18_000_000, 0.15, "Règlement fournisseur", c, per_month=2)
    c = [0]
    _monthly(ds, rng, "PA", "661000", "421000", 6_700_000, 0.02, "Salaires", c)
    c = [0]
    _monthly(ds, rng, "PR", "421000", "521000", 6_600_000, 0.02, "Règlement des salaires", c)
    c = [0]
    _monthly(ds, rng, "LO", "622000", "521000", 2_000_000, 0.0, "Loyer", c, rounded=True)  # montants ronds LÉGITIMES (loyer)
    ds.add("DO-2024-0001", date(2024, 12, 31), [("681000", 26_000_000), ("284100", -26_000_000)], "Dotation aux amortissements")
    ds.add("IN-2024-0001", date(2024, 12, 31), [("311000", 32_000_000), ("603000", -32_000_000)], "Variation de stock")
    ds.add("IM-2024-0001", date(2024, 6, 28), [("641000", 9_500_000), ("441000", -9_500_000)], "Impôts et taxes")
    # --- situations plantées ---
    ds.add("AC-2024-0025", date(2024, 5, 14), [("601000", 21_345_678), ("401000", -21_345_678)], "Achat de marchandises")
    ds.add("AC-2024-0025", date(2024, 5, 14), [("601000", 21_345_678), ("401000", -21_345_678)], "Achat de marchandises")  # doublon
    ds.add("WE-2024-0001", date(2024, 8, 17), [("601000", 4_650_000), ("401000", -4_650_000)], "Achat samedi")  # week-end (samedi)
    ds.add("VT-2024-0025", date(2024, 12, 30), [("411000", 64_000_000), ("701000", -64_000_000)], "Facture client fin d'exercice")
    ds.add("DV-2024-0001", date(2024, 9, 9), [("471000", 18_000_000), ("521000", -18_000_000)], "Virement à imputer")  # attente
    ds.add("RF-2024-0025", date(2024, 11, 22), [("401000", 220_000_000), ("521000", -220_000_000)], "Règlement exceptionnel")  # découvert
    ds.planted = {"duplicate_lines": "AC-2024-0025 saisie deux fois", "weekend_entries": "écriture du samedi 17/08",
                  "period_end": "vente de 64 M le 30/12", "sequence_gaps": "VT-2024-0007 absent",
                  "variation:471000": "compte d'attente 471000 apparu (18 M)", "unusual_balance:521000": "banque créditrice (découvert)"}
    ds.normal = {"payroll": "charges de personnel stables", "rent": "loyers ronds mensuels (faux positif attendu des montants ronds)"}
    return ds


def services(seed: int = 22) -> Dossier:
    """Cabinet de services : prestations, personnel, créances, immobilisations, fiscalité. Dossier volontairement PROPRE :
    peu ou pas d'alerte attendue (vérifie l'absence d'alertes injustifiées)."""
    rng = random.Random(seed)
    ds = Dossier("services", bs0={"411000": 62_000_000, "521000": 48_000_000, "244000": 35_000_000, "284400": -14_000_000,
                                  "401000": -18_000_000, "421000": -9_000_000, "431000": -7_500_000, "441000": -11_000_000,
                                  "101000": -40_000_000},
                 pl1={"706000": -310_000_000, "661000": 175_000_000, "622000": 30_000_000, "624000": 12_000_000,
                      "681000": 7_000_000, "641000": 6_000_000})
    c = [0]
    _monthly(ds, rng, "FA", "411000", "706000", 27_000_000, 0.06, "Honoraires facturés", c)
    c = [0]
    _monthly(ds, rng, "EN", "521000", "411000", 26_500_000, 0.05, "Encaissement", c)
    c = [0]
    _monthly(ds, rng, "SA", "661000", "421000", 15_200_000, 0.01, "Salaires", c)
    c = [0]
    _monthly(ds, rng, "RS", "421000", "521000", 15_000_000, 0.01, "Règlement des salaires", c)
    c = [0]
    _monthly(ds, rng, "CS", "661000", "431000", 3_900_000, 0.01, "Charges sociales", c)
    c = [0]
    _monthly(ds, rng, "RC", "431000", "521000", 3_850_000, 0.01, "Règlement charges sociales", c)
    c = [0]
    _monthly(ds, rng, "SF", "622000", "401000", 2_650_000, 0.08, "Sous-traitance et loyers", c)
    c = [0]
    _monthly(ds, rng, "RG", "401000", "521000", 2_600_000, 0.05, "Règlement fournisseur", c)
    c = [0]
    _monthly(ds, rng, "TR", "624000", "521000", 1_020_000, 0.10, "Déplacements", c)
    ds.add("DO-2024-0001", date(2024, 12, 31), [("681000", 7_000_000), ("284400", -7_000_000)], "Dotation aux amortissements")
    ds.add("IM-2024-0001", date(2024, 6, 28), [("641000", 6_200_000), ("441000", -6_200_000)], "Impôts et taxes")
    ds.add("IN-2024-0001", date(2024, 3, 4), [("244000", 4_200_000), ("401000", -4_200_000)], "Acquisition matériel informatique")
    ds.planted = {}
    ds.normal = {"all": "dossier cohérent : aucune anomalie plantée ; toute alerte forte est un faux positif à documenter"}
    return ds


def industrial(seed: int = 33) -> Dossier:
    """Industrie : matières premières, production, stocks, immobilisations, financement. Plantés : emprunt non justifié
    par une variation, forte variation de stock de matières, écriture de clôture, montants ronds de subvention."""
    rng = random.Random(seed)
    ds = Dossier("industrial", bs0={"311000": 40_000_000, "321000": 60_000_000, "411000": 95_000_000, "521000": 38_000_000,
                                    "231000": 300_000_000, "284100": -120_000_000, "401000": -85_000_000, "421000": -12_000_000,
                                    "431000": -9_000_000, "164000": -150_000_000, "101000": -120_000_000},
                 pl1={"701000": -520_000_000, "601000": 230_000_000, "602000": 70_000_000, "661000": 95_000_000,
                      "622000": 18_000_000, "681000": 40_000_000, "671000": 14_000_000})
    c = [0]
    _monthly(ds, rng, "VT", "411000", "701000", 45_000_000, 0.18, "Vente de produits finis", c)
    c = [0]
    _monthly(ds, rng, "EN", "521000", "411000", 43_000_000, 0.10, "Encaissement client", c)
    c = [0]
    _monthly(ds, rng, "MP", "602000", "401000", 9_500_000, 0.25, "Achat de matières premières", c)
    c = [0]
    _monthly(ds, rng, "AM", "601000", "401000", 17_500_000, 0.20, "Achat d'approvisionnements", c)
    c = [0]
    _monthly(ds, rng, "RF", "401000", "521000", 25_500_000, 0.10, "Règlement fournisseur", c)
    c = [0]
    _monthly(ds, rng, "SA", "661000", "421000", 8_300_000, 0.02, "Salaires", c)
    c = [0]
    _monthly(ds, rng, "RS", "421000", "521000", 8_200_000, 0.02, "Règlement des salaires", c)
    c = [0]
    _monthly(ds, rng, "EL", "622000", "521000", 1_700_000, 0.05, "Énergie et locations", c)
    ds.add("DO-2024-0001", date(2024, 12, 31), [("681000", 41_000_000), ("284100", -41_000_000)], "Dotation aux amortissements")
    ds.add("IN-2024-0001", date(2024, 12, 31), [("321000", 55_000_000), ("603200", -55_000_000)], "Variation de stock matières")
    ds.add("EM-2024-0001", date(2024, 4, 15), [("521000", 90_000_000), ("164000", -90_000_000)], "Nouvel emprunt bancaire")
    ds.add("IN-2024-0002", date(2024, 12, 31), [("671000", 15_000_000), ("521000", -15_000_000)], "Intérêts d'emprunt")
    ds.add("EQ-2024-0001", date(2024, 9, 18), [("231000", 70_000_000), ("401000", -70_000_000)], "Acquisition d'une ligne de production")
    ds.planted = {"variation:164000": "emprunt +60 %", "variation:321000": "matières +92 %", "variation:231000": "immobilisations +23 %"}
    ds.normal = {"sales": "ventes stables"}
    return ds


DOSSIERS = {"commercial": commercial, "services": services, "industrial": industrial}
