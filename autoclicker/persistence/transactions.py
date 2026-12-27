"""Gemeinsamer Schreibschutz, Ordnerwechsel und vollständige Studio-Sicherungen."""

import filecmp
import logging
import os
import re
import shutil
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from ..utils import atomic_write, sanitize_filename

logger = logging.getLogger("autoclicker")


@contextmanager
def sequence_write_lock(root: Path):
    """Ein Schreiber pro Sequenzbestand, auch bei einem Prozessabbruch freigegeben."""
    root.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        flags = os.O_CREAT | os.O_EXCL | os.O_TEMPORARY | os.O_RDWR
        fd = os.open(root / ".studio.lock", flags)
    else:
        import fcntl
        fd = os.open(root, os.O_RDONLY)
    try:
        if os.name != "nt":
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def _plain(path):
    return not path.is_symlink() and not path.is_junction()


def _snapshot(folder):
    """Vor dem Kopieren und vor dem Austausch auch fremde Änderungen erkennen."""
    if not _plain(folder):
        raise ValueError(f"Verknüpfung im Sequenzordner: {folder}")
    if not folder.exists():
        return None
    result = {}
    for path in folder.rglob("*"):
        if not _plain(path):
            raise ValueError(f"Verknüpfung im Sequenzordner: {path}")
        stat = path.stat()
        result[path.relative_to(folder)] = (stat.st_ino, stat.st_size, stat.st_mtime_ns)
    return result


def _archive(root):
    folder = root.parent / "backups" / "automatisch"
    if os.name == "nt":
        # Die Arbeitskopie hat längere Pfade als das Original, gerade bei
        # Temp-Dateien des atomaren Schreibens in tiefen Projektordnern.
        path = str(folder.absolute())
        if not path.startswith("\\\\?\\"):
            folder = Path("\\\\?\\UNC\\" + path[2:] if path.startswith("\\\\") else "\\\\?\\" + path)
    if not _plain(folder.parent) or not _plain(folder):
        raise ValueError("Verknüpfung im Sicherungspfad.")
    return folder


def _entries(root):
    for job in _archive(root).glob("*"):
        if not re.fullmatch(r"\d{8}-\d{6}-[0-9a-f]{8}", job.name):
            continue
        marker, before = job / "source", job / "before"
        if not all(map(_plain, (job, marker, before))) or not before.is_dir():
            continue
        try:
            name = marker.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        if re.fullmatch(r"[\w-]+", name) and sanitize_filename(name) == name.lower():
            yield job, name


def list_backups(root):
    """Nur abgeschlossene Sicherungen mit eigener Sequenz anbieten."""
    items = []
    for job, name in _entries(root):
        seq = job / "before" / "sequence.json"
        if not (job / "new").exists() and _plain(seq) and seq.is_file():
            stamp = job.name
            date = f"{stamp[6:8]}.{stamp[4:6]}.{stamp[:4]} {stamp[9:11]}:{stamp[11:13]}:{stamp[13:15]}"
            items.append(dict(id=stamp, name=name, date=date))
    return sorted(items, key=lambda item: item["id"], reverse=True)


def backup_folder(root, key):
    if not any(item["id"] == key for item in list_backups(root)):
        raise ValueError("Sicherung fehlt oder ist unvollständig.")
    return _archive(root) / key / "before"


def _create_job(root):
    job = _archive(root) / (datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:8])
    job.mkdir(parents=True)
    return job


def backup_sequence(target: Path):
    """Der Import hält die Schreibsperre von der Sicherung bis zum Ende des Austauschs."""
    initial = _snapshot(target)
    job = _create_job(target.parent)
    try:
        shutil.copytree(target, job / "new")
        if initial != _snapshot(target):
            raise OSError("Sequenzordner wurde während der Sicherung geändert.")
        atomic_write(job / "source", target.name)
        (job / "new").rename(job / "before")
    except (OSError, ValueError):
        shutil.rmtree(job, ignore_errors=True)
        raise


def _recover(root):
    # Nur zwischen beiden rename-Aufrufen existieren 'before' UND 'new'.
    for job, name in _entries(root):
        old = root / name
        if (job / "new").is_dir() and not old.exists() and _plain(old):
            (job / "before").rename(old)
            logger.warning("Unterbrochenes Speichern rückgängig gemacht: %s", old)


def recover_pending(root):
    try:
        root = Path(root)
        if _archive(root).is_dir():
            with sequence_write_lock(root):
                _recover(root)
    except (ValueError, OSError) as exc:
        logger.warning("Offene Studio-Sicherungen konnten nicht geprüft werden: %s", exc)


def _unchanged(old, staged, initial):
    if initial is None or initial.keys() != _snapshot(staged).keys():
        return False
    return all((old / path).is_dir() or filecmp.cmp(old / path, staged / path, shallow=False)
               for path in initial)


def _install(staged, target):
    if target.exists() or not _plain(target):
        raise FileExistsError(f"Zielordner bereits belegt: {target}")
    staged.rename(target)


def _commit(job, old, target, initial):
    staged, before = job / "new", job / "before"
    if old == target and _unchanged(old, staged, initial):
        return
    if _snapshot(old) != initial:
        raise OSError("Sequenzordner wurde während des Speicherns geändert.")
    if initial is not None:
        atomic_write(job / "source", old.name)
        old.rename(before)
    try:
        _install(staged, target)
    except OSError:
        if before.exists() and not old.exists():
            before.rename(old)
        raise


@contextmanager
def sequence_transaction(old, target, *, copy_from=None):
    """Alle Dateien vorbereiten. Erst nach Erfolg den bisherigen Ordner sichern und wechseln."""
    root = target.parent
    with sequence_write_lock(root):
        _recover(root)
        if old.parent.resolve() != root.resolve():
            old = target  # Ein flacher Altpfad besitzt niemals den gesamten Bestand.
        if (old != target or copy_from is not None) and target.exists():
            raise FileExistsError(f"Ordner '{target.name}' existiert bereits.")
        initial = _snapshot(old)
        source = old
        if copy_from is not None:
            source = backup_folder(root, copy_from)
            _snapshot(source)
        job = _create_job(root)
        staged = job / "new"
        try:
            if source.exists():
                shutil.copytree(source, staged)
            else:
                staged.mkdir()
            yield staged
            _commit(job, old, target, initial)
        finally:
            # Wenn selbst das Zurückbenennen scheitert, bleibt das Original für
            # den nächsten Start erhalten. Nur unsere eigene Arbeitskopie aufräumen.
            if not (job / "before").exists():
                shutil.rmtree(job, ignore_errors=True)
