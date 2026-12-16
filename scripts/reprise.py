"""Reprise d'un run interrompu : chaque champ décodé est gardé sur disque (valeurs aux points des communes, ~26 Ko).

Un run demande une dizaine d'heures sous le quota Météo-France : sans cela, le moindre arrêt le faisait repartir de zéro.
Dossier donné par PEARP_REPRISE (rien n'est gardé sans cette variable) : <dossier>/<AAAAMMJJHH>/<champ>_<membre>_<échéance>.npy
"""
from __future__ import annotations

import os
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

AGE_MAX = timedelta(hours=36)


class Reprise:
    def __init__(self, racine: str | None):
        self.racine = Path(racine) if racine else None

    def _dossier(self, run: datetime) -> Path:
        assert self.racine is not None
        return self.racine / run.strftime("%Y%m%d%H")

    def run_en_cours(self, maintenant: datetime | None = None) -> datetime | None:
        """Le run le plus récent déjà entamé et pas trop vieux."""
        if self.racine is None or not self.racine.is_dir():
            return None
        limite = (maintenant or datetime.now(timezone.utc)) - AGE_MAX
        runs = []
        for d in self.racine.iterdir():
            try:
                run = datetime.strptime(d.name, "%Y%m%d%H").replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            if run >= limite and any(d.glob("*.npy")):
                runs.append(run)
        return max(runs, default=None)

    def lire(self, run: datetime, champ: str, membre: int, heure: int, n_pts: int) -> np.ndarray | None:
        if self.racine is None:
            return None
        try:
            v = np.load(self._dossier(run) / f"{champ}_{membre}_{heure}.npy", allow_pickle=False)
        except (OSError, ValueError, EOFError):
            return None
        return v.astype(np.float64) if v.shape == (n_pts,) and np.isfinite(v).all() else None

    def garder(self, run: datetime, champ: str, membre: int, heure: int, valeurs: np.ndarray) -> None:
        if self.racine is None:
            return
        d = self._dossier(run)
        d.mkdir(parents=True, exist_ok=True)
        provisoire = d / f"{champ}_{membre}_{heure}.tmp"
        with open(provisoire, "wb") as f:
            np.save(f, valeurs.astype(np.float32))
        os.replace(provisoire, d / f"{champ}_{membre}_{heure}.npy")  # jamais de fichier à moitié écrit

    def oublier(self, sauf: datetime | None = None) -> None:
        """Efface les runs gardés, sauf celui donné (seuls les dossiers nommés AAAAMMJJHH sont touchés)."""
        if self.racine is None or not self.racine.is_dir():
            return
        garde = sauf.strftime("%Y%m%d%H") if sauf else None
        for d in self.racine.iterdir():
            if d.is_dir() and d.name.isdigit() and len(d.name) == 10 and d.name != garde:
                shutil.rmtree(d, ignore_errors=True)
