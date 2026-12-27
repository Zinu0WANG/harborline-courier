"""Load and atomically replace the local delivery checkpoint."""

import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from harborline import JOBS


DEFAULT_CHECKPOINT = Path(__file__).resolve().with_name('courier-save.json')


def load_checkpoint(world, path):
    try:
        progress = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return
    if not isinstance(progress, dict):
        raise ValueError('Invalid courier checkpoint')
    deliveries = progress.get('deliveries')
    cash = progress.get('cash')
    carrying = progress.get('carrying')
    if (type(deliveries) is not int or deliveries < 0
            or type(cash) is not int or cash < 0 or type(carrying) is not bool):
        raise ValueError('Invalid courier progress')

    best_times = progress.get('best_times_cs', {})
    if (not isinstance(best_times, dict)
            or any(type(value) is not int or value <= 0 for value in best_times.values())):
        raise ValueError('Invalid courier records')

    world.deliveries, world.cash, world.carrying = deliveries, cash, carrying
    world.best_times_cs = best_times
    world.delivery_started = world.elapsed if carrying else None
    world.express_time = world.job.express_limit if carrying else 0
    if carrying:
        world.player.x, world.player.y = world.job.pickup
    elif deliveries:
        world.player.x, world.player.y = JOBS[(deliveries - 1) % len(JOBS)].destination


def save_checkpoint(world, path):
    progress = {
        'deliveries': world.deliveries,
        'cash': world.cash,
        'carrying': world.carrying,
        'best_times_cs': world.best_times_cs,
    }
    save_file = NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                   prefix=f'{path.stem}-', suffix='.tmp', delete=False)
    temporary_path = Path(save_file.name)
    try:
        with save_file:
            json.dump(progress, save_file)
        temporary_path.replace(path)
    finally:
        temporary_path.unlink(missing_ok=True)
