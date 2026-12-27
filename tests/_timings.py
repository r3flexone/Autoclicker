"""Modulzeiten eines Testprozesses, getrennt von der normalen Testausgabe."""
from collections import Counter
from contextlib import contextmanager
import json
from pathlib import Path
from time import perf_counter


class ModuleTimes:
    def __init__(self, target: Path):
        self.target = target
        self.values = Counter()

    @contextmanager
    def measure(self, name: str):
        start = perf_counter()
        try:
            yield
        finally:
            self.values[name] += perf_counter() - start

    def save(self):
        self.target.write_text(json.dumps(self.values), encoding="utf-8")
