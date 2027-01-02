"""Write complete JSON files before replacing local game data."""

import json
from pathlib import Path
from tempfile import NamedTemporaryFile


def write_json_atomically(path, data):
    save_file = NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                   prefix=f'{path.stem}-', suffix='.tmp', delete=False)
    temporary_path = Path(save_file.name)
    try:
        with save_file:
            json.dump(data, save_file)
        temporary_path.replace(path)
    finally:
        temporary_path.unlink(missing_ok=True)
