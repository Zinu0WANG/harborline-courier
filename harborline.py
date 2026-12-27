"""Simulation for Harborline Courier. Distances are in world units."""

from dataclasses import dataclass, field
from itertools import pairwise
from math import ceil, cos, dist, exp, floor, hypot, sin, tau
from random import Random


GRID = 224
ROAD_HALF = 39
COLUMNS = 9
ROWS = 7
WORLD_W = GRID * (COLUMNS - 1)
WORLD_H = GRID * (ROWS - 1)
PLAYER_RADIUS = 12
SIGNAL_STOP = 65
SIGNAL_GREEN = 8.0
SIGNAL_CLEARANCE = 1.65
DISTRICT_WIDTH = 3 * GRID
DISTRICTS = ('West Quay', 'Market Row', 'East Docks')


def district_index(x):
    return int(max(0, min(len(DISTRICTS) - 1, x // DISTRICT_WIDTH)))


@dataclass(frozen=True)
class Block:
    x: int
    y: int
    district: int
    use: str
    buildings: tuple[tuple[int, int, int, int], ...]


def build_city():
    rng = Random(339)
    blocks = []
    for row in range(ROWS - 1):
        for col in range(COLUMNS - 1):
            x, y = col * GRID + ROAD_HALF, row * GRID + ROAD_HALF
            district = district_index(x)
            park = (col * 5 + row * 3) % 11 == 3
            buildings = () if park else (
                (x + 17, y + 18, x + 62, y + rng.randint(84, 123)),
                (x + 79, y + rng.randint(15, 31), x + 127, y + 113),
            )
            blocks.append(Block(x, y, district, 'park' if park else 'built', buildings))
    return tuple(blocks)


CITY = build_city()


def hits_building(x, y):
    for block in CITY:
        for left, top, right, bottom in block.buildings:
            nearest_x = min(right, max(left, x))
            nearest_y = min(bottom, max(top, y))
            if (x - nearest_x) ** 2 + (y - nearest_y) ** 2 < PLAYER_RADIUS ** 2:
                return True
    return False


def nearest_grid_line(value):
    return round(value / GRID) * GRID


def road_position(point):
    x, y = point
    x, y = max(0, min(WORLD_W, x)), max(0, min(WORLD_H, y))
    grid_x, grid_y = nearest_grid_line(x), nearest_grid_line(y)
    if abs(y - grid_y) <= abs(x - grid_x):
        return (x, grid_y), True
    return (grid_x, y), False


def route_between(origin, destination):
    """Connect the nearest road centerlines by a shortest grid route."""
    (start_x, start_y), start_horizontal = road_position(origin)
    (end_x, end_y), end_horizontal = road_position(destination)
    points = [(start_x, start_y)]
    if start_horizontal != end_horizontal:
        points.append((end_x, start_y) if start_horizontal else (start_x, end_y))
    elif start_horizontal and start_y != end_y:
        cross_x = nearest_grid_line((start_x + end_x) / 2)
        points.extend(((cross_x, start_y), (cross_x, end_y)))
    elif not start_horizontal and start_x != end_x:
        cross_y = nearest_grid_line((start_y + end_y) / 2)
        points.extend(((start_x, cross_y), (end_x, cross_y)))
    points.append((end_x, end_y))
    return tuple(dict.fromkeys(points))


def format_delivery_time(centiseconds):
    seconds, fraction = divmod(centiseconds, 100)
    return f'{seconds}.{fraction:02d}s'


@dataclass(frozen=True)
class Job:
    cargo: str
    pickup: tuple[int, int]
    destination: tuple[int, int]
    reward: int

    @property
    def express_bonus(self):
        return self.reward // 4

    @property
    def express_limit(self):
        route = route_between(self.pickup, self.destination)
        road_distance = sum(dist(start, end) for start, end in pairwise(route))
        return 12 + road_distance / 95


JOBS = (
    Job('Radio parts', (340, 237), (1000, 461), 120),
    Job('Harbor survey', (908, 565), (1581, 1016), 180),
    Job('Market supplies', (1357, 112), (564, 909), 210),
    Job('Workshop tools', (238, 1008), (112, 237), 150),
)


@dataclass
class Car:
    x: float
    y: float
    angle: float
    speed: float
    color: str


def signal_phase(row, col, elapsed):
    half_cycle = SIGNAL_GREEN + SIGNAL_CLEARANCE
    phase = (elapsed + (col + 2 * row) * 0.9) % (2 * half_cycle)
    if phase < SIGNAL_GREEN:
        return 'east-west'
    if half_cycle <= phase < half_cycle + SIGNAL_GREEN:
        return 'north-south'
    return None


def advance_traffic(car, dt, elapsed):
    dx, dy = cos(car.angle), sin(car.angle)
    horizontal = abs(dx) > abs(dy)
    if horizontal:
        position, lane = car.x, round(car.y / GRID)
        direction, last_intersection = (1 if dx > 0 else -1), COLUMNS - 1
    else:
        position, lane = car.y, round(car.x / GRID)
        direction, last_intersection = (1 if dy > 0 else -1), ROWS - 1

    # The first stop line ahead excludes junctions the car has already entered.
    approach = (position + direction * SIGNAL_STOP) / GRID
    intersection = ceil(approach) if direction > 0 else floor(approach)
    stop_line = intersection * GRID - direction * SIGNAL_STOP
    next_position = position + direction * car.speed * dt
    if 0 < intersection < last_intersection and direction * (next_position - stop_line) > 0:
        row, col = (lane, intersection) if horizontal else (intersection, lane)
        required_phase = 'east-west' if horizontal else 'north-south'
        if signal_phase(row, col, elapsed) != required_phase:
            next_position = stop_line

    wrapped = (next_position + 32) % (last_intersection * GRID + 64) - 32
    if horizontal:
        car.x = wrapped
    else:
        car.y = wrapped


def make_traffic():
    rng = Random(221)
    colors = ('#ae879e', '#c48f72', '#78a0bc', '#9cac84', '#c0b48f')
    cars = []
    for row in range(1, ROWS - 1):
        for direction in (1, -1):
            cars.append(Car(rng.randrange(WORLD_W), row * GRID + 15 * direction,
                            0 if direction > 0 else tau / 2, rng.randrange(91, 133),
                            rng.choice(colors)))
    for col in range(1, COLUMNS - 1):
        for direction in (1, -1):
            cars.append(Car(col * GRID - 15 * direction, rng.randrange(WORLD_H),
                            tau / 4 if direction > 0 else 3 * tau / 4,
                            rng.randrange(83, 125), rng.choice(colors)))
    return cars


@dataclass
class World:
    player: Car = field(default_factory=lambda: Car(112, 237, 0, 0, '#64f3cc'))
    traffic: list[Car] = field(default_factory=make_traffic)
    deliveries: int = 0
    cash: int = 0
    carrying: bool = False
    notice: str = ''
    notice_time: float = 0
    elapsed: float = 0
    slip_angle: float = 0
    express_time: float = 0
    delivery_started: float | None = None
    best_times_cs: dict[str, int] = field(default_factory=dict)

    @property
    def job(self):
        return JOBS[self.deliveries % len(JOBS)]

    @property
    def target(self):
        return self.job.destination if self.carrying else self.job.pickup

    @property
    def distance(self):
        x, y = self.target
        return hypot(self.player.x - x, self.player.y - y)

    def announce(self, message):
        self.notice = message
        self.notice_time = 2.6

    def interact(self):
        if self.distance > 31:
            return False
        if abs(self.player.speed) > 35:
            self.announce('Slow down to stop at the marker')
            return False
        if self.carrying:
            job = self.job
            bonus = job.express_bonus if self.express_time > 0 else 0
            reward = job.reward + bonus
            record_notice = ''
            if self.delivery_started is not None:
                duration_cs = max(1, round((self.elapsed - self.delivery_started) * 100))
                previous = self.best_times_cs.get(job.cargo)
                if previous is None or duration_cs < previous:
                    self.best_times_cs[job.cargo] = duration_cs
                    record_notice = f'\nNew best   {format_delivery_time(duration_cs)}'
            self.cash += reward
            self.deliveries += 1
            self.carrying = False
            self.express_time = 0
            self.delivery_started = None
            result = 'Express delivery' if bonus else 'Delivery complete'
            self.announce(f'{result}   +${reward}{record_notice}')
        else:
            self.carrying = True
            self.delivery_started = self.elapsed
            self.express_time = self.job.express_limit
            self.announce(f'{self.job.cargo} loaded')
        return True

    def recover(self):
        car = self.player
        if abs(car.speed) > 10:
            self.announce('Stop before calling roadside recovery')
            return False

        (road_x, road_y), horizontal = road_position((car.x, car.y))
        for offset in (0, 36, -36, 72, -72):
            x, y = (road_x + offset, road_y) if horizontal else (road_x, road_y + offset)
            if not (0 <= x <= WORLD_W and 0 <= y <= WORLD_H):
                continue
            if all(hypot(x - other.x, y - other.y) >= 36 for other in self.traffic):
                break
        else:
            self.announce('Road blocked   Try recovery again shortly')
            return False

        car.x, car.y, car.speed = x, y, 0
        if horizontal:
            car.angle = 0 if cos(car.angle) >= 0 else tau / 2
        else:
            car.angle = tau / 4 if sin(car.angle) >= 0 else 3 * tau / 4
        self.slip_angle = 0
        self.express_time = 0
        self.delivery_started = None
        self.announce('Returned to the road')
        return True

    def step(self, dt, throttle=0, steer=0, brake=False, handbrake=False):
        self.elapsed += dt
        self.express_time = max(0, self.express_time - dt)
        self.notice_time = max(0, self.notice_time - dt)
        car = self.player
        sliding = handbrake and not brake and car.speed >= 75
        if brake:
            car.speed *= max(0, 1 - dt * 8)
        elif handbrake:
            damping = 0.8 if sliding else 5.5
            car.speed *= max(0, 1 - dt * damping)
        elif throttle:
            car.speed = min(330, max(-105, car.speed + throttle * 230 * dt))
        else:
            car.speed *= max(0, 1 - dt * 1.35)

        steering = min(1, abs(car.speed) / 95)
        direction = -1 if car.speed < 0 else 1
        turn_rate = 3.8 if sliding else 2.8
        turn = steer * direction * steering * turn_rate * dt
        car.angle = (car.angle + turn) % tau
        if sliding:
            # The car rotates faster than its direction of travel.
            self.slip_angle = max(-0.95, min(0.95, self.slip_angle - turn))
        recovery = 1.2 if sliding else 6
        self.slip_angle *= exp(-dt * recovery)
        if abs(self.slip_angle) < 0.01 or car.speed < 8:
            self.slip_angle = 0
        heading = car.angle + self.slip_angle
        x = max(-22, min(WORLD_W + 22, car.x + cos(heading) * car.speed * dt))
        y = max(-22, min(WORLD_H + 22, car.y + sin(heading) * car.speed * dt))

        if hits_building(x, y):
            car.speed *= -0.28
            self.slip_angle = 0
        else:
            car.x, car.y = x, y

        for other in self.traffic:
            advance_traffic(other, dt, self.elapsed)
            dx, dy = car.x - other.x, car.y - other.y
            distance = hypot(dx, dy)
            if distance < 23:
                unit_x, unit_y = (dx / distance, dy / distance) if distance else (-sin(other.angle), cos(other.angle))
                x = max(-22, min(WORLD_W + 22, other.x + unit_x * 23))
                y = max(-22, min(WORLD_H + 22, other.y + unit_y * 23))
                if not hits_building(x, y):
                    car.x, car.y = x, y
                car.speed *= -0.23
                self.slip_angle = 0
