import json
import os
import tempfile
from typing import Dict, Optional


class SeenStore:
    def __init__(self, file_path: str) -> None:
        self.file_path = file_path
        os.makedirs(os.path.dirname(self.file_path), exist_ok=True)
        if not os.path.exists(self.file_path):
            self._atomic_write({})

    def _atomic_write(self, data: Dict[str, dict]) -> None:
        directory = os.path.dirname(self.file_path)
        os.makedirs(directory, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".seen_tmp_", text=True)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, self.file_path)
        finally:
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except Exception:
                pass

    def _read(self) -> Dict[str, dict]:
        try:
            with open(self.file_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return {}

    def has(self, key: str) -> bool:
        data = self._read()
        return key in data

    def get(self, key: str) -> Optional[dict]:
        data = self._read()
        return data.get(key)

    def set(self, key: str, value: dict) -> None:
        data = self._read()
        data[key] = value
        self._atomic_write(data)


