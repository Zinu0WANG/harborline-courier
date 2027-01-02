"""Play Harborline Courier with Python's built-in Tk interface."""

import tkinter as tk
from math import ceil, cos, sin
from time import perf_counter

from checkpoint import DEFAULT_CHECKPOINT, load_checkpoint, save_checkpoint
from courier_audio import CourierAudio
from harborline import (
    CITY, COLUMNS, DISTRICTS, DISTRICT_WIDTH, GRID, ROAD_HALF, ROWS,
    SIGNAL_STOP, WORLD_H, WORLD_W, World, district_index, format_delivery_time,
    route_between, signal_phase,
)


INK = '#e5f3ed'
MUTED = '#9bb3b5'
PANEL = '#101b24'
STROKE = '#314851'
ACCENT = '#64f3cc'
AMBER = '#ffd183'
RED = '#ff827d'
ROOF = ('#505e66', '#695b59', '#465e68')
FONT = 'Segoe UI'


class Game:
    def __init__(self, root, checkpoint=DEFAULT_CHECKPOINT):
        self.root = root
        root.title('Harborline Courier')
        root.minsize(720, 460)
        root.geometry('1040x680')
        self.canvas = tk.Canvas(root, background='#173540', highlightthickness=0)
        self.canvas.pack(fill='both', expand=True)
        self.canvas.focus_set()
        self.keys = set()
        self.paused = False
        self.map_open = False
        self.last_tick = perf_counter()
        self.world = World()
        self.audio = CourierAudio(checkpoint.with_name('courier-audio.json'))
        self.checkpoint = checkpoint
        self.checkpoint_error = ''
        try:
            load_checkpoint(self.world, checkpoint)
        except (OSError, ValueError):
            self.checkpoint = None
            self.checkpoint_error = 'Save unreadable · autosave off'
        self.width, self.height = 1040, 680
        self.camera_x = self.camera_y = 0
        root.bind('<KeyPress>', self.key_down)
        root.bind('<KeyRelease>', lambda event: self.keys.discard(event.keysym.lower()))
        root.bind('<FocusOut>', self.focus_lost)
        root.bind('<Unmap>', self.focus_lost)
        self.tick()

    def focus_lost(self, _event):
        self.keys.clear()
        # A focus change between widgets still leaves the game window active.
        self.root.after_idle(self.pause_if_unfocused)

    def pause_if_unfocused(self):
        focused = self.root.focus_get()
        if not self.root.winfo_viewable() or focused is None or focused.winfo_toplevel() != self.root:
            self.paused = True

    def key_down(self, event):
        key = event.keysym.lower()
        if key in self.keys:
            return
        self.keys.add(key)
        if key == 'm':
            self.map_open = not self.map_open
        elif key in ('escape', 'p'):
            if self.map_open:
                self.map_open = False
            else:
                self.paused = not self.paused
        elif key == 'f2':
            try:
                self.audio.toggle()
            except OSError:
                self.world.announce('Could not save sound setting')
        elif key == 'r' and not (self.paused or self.map_open):
            self.world.recover()
        elif key == 'e' and not (self.paused or self.map_open):
            if not self.world.interact():
                return
            self.audio.cue('pickup' if self.world.carrying else 'delivery')
            if self.checkpoint is not None:
                try:
                    save_checkpoint(self.world, self.checkpoint)
                except OSError:
                    self.checkpoint_error = 'Could not save checkpoint'
                else:
                    self.checkpoint_error = ''

    def held(self, *keys):
        return any(key in self.keys for key in keys)

    def tick(self):
        now = perf_counter()
        dt = min(0.045, now - self.last_tick)
        self.last_tick = now
        if not (self.paused or self.map_open):
            throttle = int(self.held('w', 'up')) - int(self.held('s', 'down'))
            steer = int(self.held('d', 'right')) - int(self.held('a', 'left'))
            self.world.step(dt, throttle, steer, brake=self.held('space'),
                            handbrake=self.held('shift_l', 'shift_r'))
        self.draw(now)
        self.root.after(16, self.tick)

    def rectangle(self, x0, y0, x1, y1, **style):
        return self.canvas.create_rectangle(x0 - self.camera_x, y0 - self.camera_y,
                                            x1 - self.camera_x, y1 - self.camera_y, **style)

    def line(self, x0, y0, x1, y1, **style):
        return self.canvas.create_line(x0 - self.camera_x, y0 - self.camera_y,
                                       x1 - self.camera_x, y1 - self.camera_y, **style)

    def oval(self, x, y, radius, **style):
        x, y = x - self.camera_x, y - self.camera_y
        return self.canvas.create_oval(x - radius, y - radius, x + radius, y + radius, **style)

    def label(self, x, y, message, size=12, color=INK, weight='normal', anchor='nw'):
        return self.canvas.create_text(x, y, text=message, font=(FONT, size, weight),
                                       fill=color, anchor=anchor)

    def draw(self, now):
        canvas = self.canvas
        canvas.delete('all')
        self.width, self.height = canvas.winfo_width(), canvas.winfo_height()
        color = AMBER if self.world.carrying else ACCENT
        if self.map_open:
            self.draw_city_map(color)
            return

        car = self.world.player
        self.camera_x = car.x - self.width / 2
        self.camera_y = car.y - self.height / 2
        self.draw_city()
        self.draw_signals()
        tx, ty = self.world.target
        self.oval(tx, ty, 19, fill='#192d36', outline=color, width=2)
        self.oval(tx, ty, 24 + sin(now * 5) * 4, outline=color, width=1)
        canvas.create_text(tx - self.camera_x, ty - self.camera_y, fill=color,
                           text='D' if self.world.carrying else 'P', font=(FONT, 12, 'bold'))
        for other in self.world.traffic:
            self.draw_car(other)
        self.draw_car(car, is_player=True)
        self.draw_hud(color)

    def draw_city(self):
        self.rectangle(-39, -39, WORLD_W + 39, WORLD_H + 39, fill='#293743', outline='')
        self.line(-43, -44, WORLD_W + 44, -44, fill='#557881', width=4)
        self.line(-43, WORLD_H + 44, WORLD_W + 44, WORLD_H + 44, fill='#557881', width=4)
        for row in range(1, ROWS - 1):
            for col in range(COLUMNS - 1):
                self.line(col * GRID + 45, row * GRID, (col + 1) * GRID - 45, row * GRID,
                          fill='#899078', dash=(12, 13), width=2)
        for col in range(1, COLUMNS - 1):
            for row in range(ROWS - 1):
                self.line(col * GRID, row * GRID + 45, col * GRID, (row + 1) * GRID - 45,
                          fill='#899078', dash=(12, 13), width=2)

        span = GRID - 2 * ROAD_HALF
        for block in CITY:
            x, y = block.x, block.y
            sx, sy = x - self.camera_x, y - self.camera_y
            if sx + span < 0 or sy + span < 0 or sx > self.width or sy > self.height:
                continue
            self.rectangle(x, y, x + span, y + span, fill='#747e7c', outline='')
            ground = '#394f44' if block.use == 'park' else '#424d50'
            self.rectangle(x + 7, y + 7, x + span - 7, y + span - 7, fill=ground, outline='')
            if block.use == 'park':
                self.line(x + 16, y + 121, x + 126, y + 25, fill='#7e8366', width=8)
                for dx, dy, radius in ((30, 37, 16), (66, 35, 11), (52, 75, 13), (98, 99, 16), (120, 74, 12)):
                    self.oval(x + dx + 4, y + dy + 5, radius, fill='#283a36', outline='')
                    self.oval(x + dx, y + dy, radius, fill='#56785f', outline='#6e8e6c')
            for left, top, right, bottom in block.buildings:
                self.rectangle(left + 5, top + 7, right + 7, bottom + 8, fill='#26313a', outline='')
                self.rectangle(left, top, right, bottom, fill=ROOF[block.district], outline='#8b9899')
                self.rectangle(left + 5, top + 6, right - 5, top + 16, fill='#738182', outline='')
                for window_y in range(top + 25, bottom - 5, 13):
                    self.line(right - 5, window_y, right - 5, window_y + 5, fill='#b5af96', width=2)

    def draw_signals(self):
        paint_distance = SIGNAL_STOP - 18
        margin = paint_distance + 5
        for row in range(1, ROWS - 1):
            y = row * GRID
            if not -margin <= y - self.camera_y <= self.height + margin:
                continue
            for col in range(1, COLUMNS - 1):
                x = col * GRID
                if not -margin <= x - self.camera_x <= self.width + margin:
                    continue
                phase = signal_phase(row, col, self.world.elapsed)
                east_west = ACCENT if phase == 'east-west' else RED
                north_south = ACCENT if phase == 'north-south' else RED
                for direction in (1, -1):
                    stop_x = x - direction * paint_distance
                    stop_y = y - direction * paint_distance
                    self.line(stop_x, y + direction * 3, stop_x, y + direction * 27,
                              fill='#8a9697', width=2)
                    self.line(x - direction * 3, stop_y, x - direction * 27, stop_y,
                              fill='#8a9697', width=2)
                    self.oval(stop_x, y + direction * 33, 4, fill=east_west, outline=PANEL,
                              tags=('traffic-signal',))
                    self.oval(x - direction * 33, stop_y, 4, fill=north_south, outline=PANEL,
                              tags=('traffic-signal',))

    def draw_car(self, car, is_player=False):
        x, y = car.x - self.camera_x, car.y - self.camera_y
        if not (-26 < x < self.width + 26 and -26 < y < self.height + 26):
            return
        forward_x, forward_y = cos(car.angle), sin(car.angle)

        def polygon(points, **style):
            screen_points = []
            for forward, side in points:
                screen_points.extend((x + forward * forward_x - side * forward_y,
                                      y + forward * forward_y + side * forward_x))
            self.canvas.create_polygon(screen_points, **style)

        body = ((17, -5), (13, -9), (-13, -9), (-16, -6), (-16, 6), (13, 9), (17, 5))
        polygon(body, fill=car.color, outline='#d6fff2' if is_player else '#27333b', width=2)
        polygon(((8, -6), (-8, -6), (-8, 6), (8, 6)), fill='#1d2a37')
        polygon(((3, -6), (-4, -6), (-4, 6), (3, 6)), fill=car.color)
        if is_player:
            polygon(((25, 0), (20, -4), (20, 4)), fill=ACCENT)

    def draw_hud(self, color):
        c, world = self.canvas, self.world
        best = world.best_times_cs.get(world.job.cargo)
        hud_bottom = 150 + 23 * sum((world.carrying, best is not None, bool(self.checkpoint_error)))
        c.create_rectangle(20, 20, 320, hud_bottom, fill=PANEL, outline=STROKE)
        self.label(36, 32, 'HARBORLINE COURIER', 15, ACCENT, 'bold')
        action = 'Deliver' if world.carrying else 'Collect'
        self.label(36, 64, f'{action} · {world.job.cargo}', 14, INK, 'bold')
        destination = DISTRICTS[district_index(world.target[0])]
        self.label(36, 93, f'{destination} · {world.distance:.0f} m', 11, MUTED)
        self.draw_destination_bearing(color)
        self.label(36, 118, f'${world.cash}       {world.deliveries} delivered', 11, INK)
        extra_row = 143
        if world.carrying:
            if world.express_time > 0:
                self.label(36, extra_row, f'Express  {ceil(world.express_time)}s    +${world.job.express_bonus}',
                           11, AMBER, 'bold')
            else:
                status = 'Recovery · Base pay' if world.delivery_started is None else 'Express time expired'
                self.label(36, extra_row, status, 11, MUTED)
            extra_row += 23
        if best is not None:
            self.label(36, extra_row, f'Personal best  {format_delivery_time(best)}', 11, MUTED)
            extra_row += 23
        if self.checkpoint_error:
            self.label(36, extra_row, self.checkpoint_error, 10, AMBER)

        if abs(world.slip_angle) >= 0.18 and not self.paused:
            self.label(self.width / 2, self.height / 2 - 43, 'Drifting', 12, AMBER, 'bold', 'n')
        if world.distance <= 31 and not self.paused:
            self.label(self.width / 2, self.height / 2 + 42, f'E  {action} cargo', 13, color, 'bold', 'n')
        if world.notice_time > 0:
            c.create_text(self.width - 24, 32, text=world.notice, font=(FONT, 14, 'bold'),
                          fill=AMBER, anchor='ne', justify='right')

        c.create_rectangle(20, self.height - 102, 399, self.height - 20, fill=PANEL, outline=STROKE)
        self.label(36, self.height - 93, 'WASD  Drive     SPACE  Brake     SHIFT  Drift', 11, INK)
        self.label(36, self.height - 70, 'E  Cargo     R  Recover     M  Map', 11, INK)
        controls = 'ESC  Pause'
        if self.audio.available:
            controls += '     F2  Mute' if self.audio.enabled else '     F2  Unmute'
        self.label(36, self.height - 47, controls, 11, INK)
        self.draw_minimap(color)

        if self.paused:
            middle_x, middle_y = self.width / 2, self.height / 2
            c.create_rectangle(middle_x - 128, middle_y - 49, middle_x + 128, middle_y + 49,
                               fill=PANEL, outline=ACCENT)
            self.label(middle_x, middle_y - 29, 'Paused', 20, INK, 'bold', 'n')
            self.label(middle_x, middle_y + 10, 'Press Esc to continue', 11, MUTED, anchor='n')

    def draw_destination_bearing(self, color):
        world = self.world
        target_x, target_y = world.target
        dx, dy = target_x - world.player.x, target_y - world.player.y
        if abs(dx) <= self.width / 2 and abs(dy) <= self.height / 2:
            return

        center_x, center_y = 288, 103
        distance = world.distance
        forward_x, forward_y = dx / distance, dy / distance
        self.canvas.create_oval(center_x - 15, center_y - 15, center_x + 15, center_y + 15,
                                fill='#192d36', outline=color)
        self.canvas.create_line(center_x - 8 * forward_x, center_y - 8 * forward_y,
                                center_x + 9 * forward_x, center_y + 9 * forward_y,
                                fill=color, width=2, arrow=tk.LAST, arrowshape=(7, 9, 4),
                                tags=('destination-bearing',))

    def draw_minimap(self, color):
        c = self.canvas
        left, top = self.width - 190, self.height - 155
        c.create_rectangle(left, top, left + 170, top + 135, fill=PANEL, outline=STROKE)
        district = DISTRICTS[district_index(self.world.player.x)]
        self.label(left + 11, top + 6, district.upper(), 9, MUTED, 'bold')
        self.draw_route_map(left + 12, top + 29, 144, 90, color)

    def draw_city_map(self, color):
        midpoint = self.width / 2
        c = self.canvas
        title = self.label(midpoint, 12, 'Harbor Map', 24, INK, 'bold', 'n')
        action = 'Deliver' if self.world.carrying else 'Collect'
        destination = DISTRICTS[district_index(self.world.target[0])]
        objective = self.label(midpoint, c.bbox(title)[3] + 4,
                               f'{action} · {self.world.job.cargo} · {destination}',
                               12, color, 'bold', 'n')
        legend = self.label(midpoint, self.height - 12,
                            'White arrow  Your car     Colored dot  Current stop     M / Esc  Close',
                            10, INK, anchor='s')

        top, bottom = c.bbox(objective)[3] + 38, c.bbox(legend)[1] - 30
        available_height = max(1, bottom - top)
        width = max(1, min(self.width - 80, available_height * WORLD_W / WORLD_H))
        height = width * WORLD_H / WORLD_W
        x, y = midpoint - width / 2, top + (available_height - height) / 2
        c.create_rectangle(x - 18, y - 28, x + width + 18, y + height + 18, fill=PANEL, outline=STROKE)
        self.draw_route_map(x, y, width, height, color, overview=True)

    def draw_route_map(self, x, y, width, height, color, overview=False):
        c = self.canvas

        def map_point(point):
            wx, wy = point
            return x + width * wx / WORLD_W, y + height * wy / WORLD_H

        if overview:
            current = district_index(self.world.player.x)
            for index, name in enumerate(DISTRICTS):
                left = index * DISTRICT_WIDTH
                right = min(WORLD_W, left + DISTRICT_WIDTH)
                center, _ = map_point(((left + right) / 2, 0))
                label_color = INK if index == current else MUTED
                self.label(center, y - 5, name, 10, label_color, 'bold', 's')

            span = GRID - 2 * ROAD_HALF
            for block in CITY:
                left, top = map_point((block.x, block.y))
                right, bottom = map_point((block.x + span, block.y + span))
                ground = '#354b42' if block.use == 'park' else ROOF[block.district]
                c.create_rectangle(left, top, right, bottom, fill=ground, outline='')

        for col in range(COLUMNS):
            road = col * GRID
            cx, _ = map_point((road, 0))
            boundary = overview and 0 < road < WORLD_W and road % DISTRICT_WIDTH == 0
            c.create_line(cx, y, cx, y + height, fill='#597479' if boundary else STROKE,
                          width=2 if boundary else 1)
        for row in range(ROWS):
            _, cy = map_point((0, row * GRID))
            c.create_line(x, cy, x + width, cy, fill=STROKE)

        player = self.world.player
        player_position = (player.x, player.y)
        route = route_between(player_position, self.world.target)
        if len(route) > 1:
            points = [coordinate for waypoint in route for coordinate in map_point(waypoint)]
            c.create_line(points, fill=color, width=3 if overview else 2, dash=(4, 2),
                          tags=('mission-route',))

        target_x, target_y = map_point(self.world.target)
        radius = 7 if overview else 4
        c.create_oval(target_x - radius, target_y - radius, target_x + radius, target_y + radius,
                      fill=color, outline=PANEL, tags=('map-target',))

        px, py = map_point(player_position)
        if overview:
            dx, dy = cos(player.angle), sin(player.angle)
            c.create_polygon(px + 12 * dx, py + 12 * dy,
                             px - 7 * dx + 6 * dy, py - 7 * dy - 6 * dx,
                             px - 3 * dx, py - 3 * dy,
                             px - 7 * dx - 6 * dy, py - 7 * dy + 6 * dx,
                             fill=INK, outline=PANEL, tags=('map-player',))
        else:
            c.create_oval(px - 3, py - 3, px + 3, py + 3, fill=INK, outline='',
                          tags=('map-player',))


def main():
    root = tk.Tk()
    Game(root)
    root.mainloop()


if __name__ == '__main__':
    main()
