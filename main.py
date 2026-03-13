import random
from enum import Enum

import arcade

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720
SCREEN_TITLE = "Nonogram Runner"

GRID_WIDTH = 10
GRID_HEIGHT = 10
CELL_SIZE = 48

GRID_ORIGIN_X = 240
GRID_ORIGIN_Y = 150

CLUE_GAP = 8

CURSOR_RADIUS = 10
CURSOR_MAX_SPEED = 320.0
CURSOR_ACCEL = 1800.0
CURSOR_FRICTION = 10.0

CELL_ACTION_COOLDOWN = 0.18
ERROR_STUN_TIME = 2.0
SHAKE_TIME = 0.18
SHAKE_STRENGTH = 8.0

START_LIVES = 3

DEAD_ZONE_X = 120
DEAD_ZONE_Y = 90

UI_BUTTON_WIDTH = 180
UI_BUTTON_HEIGHT = 50
UI_BUTTON_GAP = 20
UI_PANEL_Y = 55


class Mode(Enum):
    WALK = "WALK"
    FILL = "FILL"
    MARK = "MARK"


class CellState(Enum):
    EMPTY = 0
    FILLED = 1
    MARKED = 2
    WRONG_HINT_FILLED = 3  # ошибка, но правильный ответ здесь - закрашенная клетка
    WRONG_HINT_MARKED = 4  # ошибка, но правильный ответ здесь - крестик


def clamp(value: float, min_value: float, max_value: float) -> float:
    return max(min_value, min(value, max_value))


def point_in_rect(px: float, py: float, center_x: float, center_y: float,
                  width: float, height: float) -> bool:
    left = center_x - width / 2
    right = center_x + width / 2
    bottom = center_y - height / 2
    top = center_y + height / 2
    return left <= px <= right and bottom <= py <= top


def build_clues(line: list[bool]) -> list[int]:
    groups = []
    count = 0

    for value in line:
        if value:
            count += 1
        elif count > 0:
            groups.append(count)
            count = 0

    if count > 0:
        groups.append(count)

    return groups if groups else [0]


class NonogramGameView(arcade.View):
    def __init__(self) -> None:
        super().__init__()

        self.background_color = arcade.color.DARK_SLATE_GRAY

        self.world_camera = arcade.Camera2D()
        self.ui_camera = arcade.Camera2D()

        self.mode = Mode.WALK

        self.grid: list[list[CellState]] = [
            [CellState.EMPTY for _ in range(GRID_WIDTH)]
            for _ in range(GRID_HEIGHT)
        ]

        self.solution: list[list[bool]] = self.create_random_solution()
        self.row_clues = [build_clues(row) for row in self.solution]
        self.col_clues = [
            build_clues([self.solution[y][x] for y in range(GRID_HEIGHT - 1, -1, -1)])
            for x in range(GRID_WIDTH)
        ]

        self.apply_initial_auto_marks()

        self.completed_rows: set[int] = set()
        self.completed_cols: set[int] = set()

        self.score = 0
        self.lives = START_LIVES

        self.game_over = False
        self.victory = False

        self.x = GRID_ORIGIN_X + CELL_SIZE / 2
        self.y = GRID_ORIGIN_Y + CELL_SIZE / 2
        self.vx = 0.0
        self.vy = 0.0

        self.up_pressed = False
        self.down_pressed = False
        self.left_pressed = False
        self.right_pressed = False

        self.cell_cooldown_left = 0.0
        self.stun_timer = 0.0
        self.shake_timer = 0.0

        self.last_cell: tuple[int, int] | None = None

        self.button_defs = []
        self.rebuild_ui_buttons()

    def create_random_solution(self) -> list[list[bool]]:
        fill_chance = 0.42
        solution = []

        for _ in range(GRID_HEIGHT):
            row = []
            for _ in range(GRID_WIDTH):
                row.append(random.random() < fill_chance)
            solution.append(row)

        smoothed = [[solution[y][x] for x in range(GRID_WIDTH)] for y in range(GRID_HEIGHT)]

        for y in range(GRID_HEIGHT):
            for x in range(GRID_WIDTH):
                filled_neighbors = 0

                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        if dx == 0 and dy == 0:
                            continue

                        ny = y + dy
                        nx = x + dx

                        if 0 <= nx < GRID_WIDTH and 0 <= ny < GRID_HEIGHT:
                            if solution[ny][nx]:
                                filled_neighbors += 1

                if filled_neighbors >= 5:
                    smoothed[y][x] = True
                elif filled_neighbors <= 2:
                    smoothed[y][x] = False

        return smoothed

    def rebuild_ui_buttons(self) -> None:
        total_width = UI_BUTTON_WIDTH * 3 + UI_BUTTON_GAP * 2
        start_x = SCREEN_WIDTH / 2 - total_width / 2 + UI_BUTTON_WIDTH / 2

        self.button_defs = [
            {
                "mode": Mode.WALK,
                "label": "WALK (E)",
                "center_x": start_x,
                "center_y": UI_PANEL_Y,
                "width": UI_BUTTON_WIDTH,
                "height": UI_BUTTON_HEIGHT,
            },
            {
                "mode": Mode.FILL,
                "label": "FILL (Q/F)",
                "center_x": start_x + UI_BUTTON_WIDTH + UI_BUTTON_GAP,
                "center_y": UI_PANEL_Y,
                "width": UI_BUTTON_WIDTH,
                "height": UI_BUTTON_HEIGHT,
            },
            {
                "mode": Mode.MARK,
                "label": "MARK (X)",
                "center_x": start_x + (UI_BUTTON_WIDTH + UI_BUTTON_GAP) * 2,
                "center_y": UI_PANEL_Y,
                "width": UI_BUTTON_WIDTH,
                "height": UI_BUTTON_HEIGHT,
            },
        ]

    def on_show_view(self) -> None:
        self.setup_cameras()

    def setup_cameras(self) -> None:
        self.world_camera.match_window()
        self.ui_camera.match_window()
        self.ui_camera.position = (SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2)
        self.update_camera(force_center=True)

    def on_resize(self, width: int, height: int) -> None:
        global SCREEN_WIDTH, SCREEN_HEIGHT
        SCREEN_WIDTH = width
        SCREEN_HEIGHT = height
        self.rebuild_ui_buttons()
        self.setup_cameras()

    def get_grid_bounds(self) -> tuple[float, float, float, float]:
        left = GRID_ORIGIN_X
        right = GRID_ORIGIN_X + GRID_WIDTH * CELL_SIZE
        bottom = GRID_ORIGIN_Y
        top = GRID_ORIGIN_Y + GRID_HEIGHT * CELL_SIZE
        return left, right, bottom, top

    def cell_from_position(self, px: float, py: float) -> tuple[int, int] | None:
        cell_x = int((px - GRID_ORIGIN_X) // CELL_SIZE)
        cell_y = int((py - GRID_ORIGIN_Y) // CELL_SIZE)

        if 0 <= cell_x < GRID_WIDTH and 0 <= cell_y < GRID_HEIGHT:
            return cell_x, cell_y
        return None

    def try_apply_action_on_current_cell(self) -> None:
        if self.game_over or self.victory:
            return

        if self.cell_cooldown_left > 0.0:
            return

        current_cell = self.cell_from_position(self.x, self.y)
        if current_cell is None:
            return

        self.apply_cell_action(current_cell[0], current_cell[1])
        self.cell_cooldown_left = CELL_ACTION_COOLDOWN
        self.last_cell = current_cell

    def set_mode(self, mode: Mode) -> None:
        if self.game_over or self.victory:
            return

        previous_mode = self.mode
        self.mode = mode

        if previous_mode != mode:
            self.try_apply_action_on_current_cell()

    def register_mistake(self) -> None:
        self.lives -= 1
        self.stun_timer = ERROR_STUN_TIME
        self.shake_timer = SHAKE_TIME
        self.mode = Mode.WALK

        if self.lives <= 0:
            self.lives = 0
            self.game_over = True

    def is_cell_effectively_filled(self, state: CellState) -> bool:
        return state in (CellState.FILLED, CellState.WRONG_HINT_FILLED)

    def is_cell_effectively_marked(self, state: CellState) -> bool:
        return state in (CellState.MARKED, CellState.WRONG_HINT_MARKED)

    def is_row_solved(self, row_index: int) -> bool:
        for x in range(GRID_WIDTH):
            should_fill = self.solution[row_index][x]
            state = self.grid[row_index][x]

            if should_fill:
                if not self.is_cell_effectively_filled(state):
                    return False
            else:
                if not self.is_cell_effectively_marked(state):
                    return False

        return True

    def is_col_solved(self, col_index: int) -> bool:
        for y in range(GRID_HEIGHT):
            should_fill = self.solution[y][col_index]
            state = self.grid[y][col_index]

            if should_fill:
                if not self.is_cell_effectively_filled(state):
                    return False
            else:
                if not self.is_cell_effectively_marked(state):
                    return False

        return True

    def row_required_cells_are_filled(self, row_index: int) -> bool:
        for x in range(GRID_WIDTH):
            should_fill = self.solution[row_index][x]
            state = self.grid[row_index][x]

            if should_fill and not self.is_cell_effectively_filled(state):
                return False

        return True

    def col_required_cells_are_filled(self, col_index: int) -> bool:
        for y in range(GRID_HEIGHT):
            should_fill = self.solution[y][col_index]
            state = self.grid[y][col_index]

            if should_fill and not self.is_cell_effectively_filled(state):
                return False

        return True

    def update_score_for_completed_lines(self) -> None:
        for row in range(GRID_HEIGHT):
            if row not in self.completed_rows and self.is_row_solved(row):
                self.completed_rows.add(row)
                self.score += 100

        for col in range(GRID_WIDTH):
            if col not in self.completed_cols and self.is_col_solved(col):
                self.completed_cols.add(col)
                self.score += 100

    def auto_mark_completed_lines(self) -> bool:
        changed = False

        for row in range(GRID_HEIGHT):
            if self.row_required_cells_are_filled(row):
                for x in range(GRID_WIDTH):
                    if not self.solution[row][x] and self.grid[row][x] == CellState.EMPTY:
                        self.grid[row][x] = CellState.MARKED
                        changed = True

        for col in range(GRID_WIDTH):
            if self.col_required_cells_are_filled(col):
                for y in range(GRID_HEIGHT):
                    if not self.solution[y][col] and self.grid[y][col] == CellState.EMPTY:
                        self.grid[y][col] = CellState.MARKED
                        changed = True

        return changed

    def apply_initial_auto_marks(self) -> None:
        while self.auto_mark_completed_lines():
            pass

    def check_victory(self) -> None:
        if self.game_over:
            return

        for y in range(GRID_HEIGHT):
            for x in range(GRID_WIDTH):
                should_fill = self.solution[y][x]
                state = self.grid[y][x]

                if should_fill:
                    if not self.is_cell_effectively_filled(state):
                        return
                else:
                    if not self.is_cell_effectively_marked(state):
                        return

        self.victory = True
        self.mode = Mode.WALK
        self.score += 500

    def get_row_states_left_to_right(self, row_index: int) -> list[CellState]:
        return [self.grid[row_index][x] for x in range(GRID_WIDTH)]

    def get_col_states_top_to_bottom(self, col_index: int) -> list[CellState]:
        return [self.grid[y][col_index] for y in range(GRID_HEIGHT - 1, -1, -1)]

    def count_solved_groups_from_start(self, states: list[CellState], clues: list[int]) -> int:
        if clues == [0]:
            return 1 if all(self.is_cell_effectively_marked(state) for state in states) else 0

        pos = 0
        solved = 0
        n = len(states)

        for clue in clues:
            while pos < n and self.is_cell_effectively_marked(states[pos]):
                pos += 1

            if pos >= n:
                break

            if not self.is_cell_effectively_filled(states[pos]):
                break

            run_len = 0
            while pos < n and self.is_cell_effectively_filled(states[pos]):
                run_len += 1
                pos += 1

            if run_len != clue:
                break

            if pos < n and not self.is_cell_effectively_marked(states[pos]):
                break

            solved += 1

        return solved

    def get_clue_colors_for_line(self, states: list[CellState], clues: list[int], fully_solved: bool) -> list[
        tuple[int, int, int]]:
        unresolved_color = arcade.color.WHITE
        partial_color = arcade.color.LIGHT_GRAY
        solved_color = arcade.color.LIGHT_GREEN

        if fully_solved:
            return [solved_color for _ in clues]

        left_count = self.count_solved_groups_from_start(states, clues)
        right_count = self.count_solved_groups_from_start(list(reversed(states)), list(reversed(clues)))

        colors = [unresolved_color for _ in clues]

        for i in range(left_count):
            colors[i] = partial_color

        for i in range(len(clues) - right_count, len(clues)):
            if 0 <= i < len(clues):
                colors[i] = partial_color

        return colors

    def apply_cell_action(self, cell_x: int, cell_y: int) -> None:
        if self.game_over or self.victory:
            return

        if self.stun_timer > 0.0:
            return

        if self.mode == Mode.WALK:
            return

        state = self.grid[cell_y][cell_x]
        if state != CellState.EMPTY:
            return

        should_fill = self.solution[cell_y][cell_x]

        if self.mode == Mode.FILL:
            if should_fill:
                self.grid[cell_y][cell_x] = CellState.FILLED
            else:
                self.grid[cell_y][cell_x] = CellState.WRONG_HINT_MARKED
                self.register_mistake()

        elif self.mode == Mode.MARK:
            if not should_fill:
                self.grid[cell_y][cell_x] = CellState.MARKED
            else:
                self.grid[cell_y][cell_x] = CellState.WRONG_HINT_FILLED
                self.register_mistake()

        self.auto_mark_completed_lines()
        self.update_score_for_completed_lines()
        self.check_victory()

    def update_camera(self, force_center: bool = False) -> None:
        view_w = SCREEN_WIDTH
        view_h = SCREEN_HEIGHT

        world_left, world_right, world_bottom, world_top = self.get_grid_bounds()

        current_x, current_y = self.world_camera.position

        if force_center:
            current_x = self.x
            current_y = self.y

        if self.x < current_x - DEAD_ZONE_X:
            current_x = self.x + DEAD_ZONE_X
        elif self.x > current_x + DEAD_ZONE_X:
            current_x = self.x - DEAD_ZONE_X

        if self.y < current_y - DEAD_ZONE_Y:
            current_y = self.y + DEAD_ZONE_Y
        elif self.y > current_y + DEAD_ZONE_Y:
            current_y = self.y - DEAD_ZONE_Y

        half_w = view_w / 2
        half_h = view_h / 2

        world_width = world_right - world_left
        world_height = world_top - world_bottom

        if world_width <= view_w:
            current_x = (world_left + world_right) / 2
        else:
            current_x = clamp(current_x, world_left + half_w, world_right - half_w)

        if world_height <= view_h:
            current_y = (world_bottom + world_top) / 2
        else:
            current_y = clamp(current_y, world_bottom + half_h, world_top - half_h)

        if self.shake_timer > 0:
            current_x += random.uniform(-SHAKE_STRENGTH, SHAKE_STRENGTH)
            current_y += random.uniform(-SHAKE_STRENGTH, SHAKE_STRENGTH)

        self.world_camera.position = (current_x, current_y)

    def on_key_press(self, symbol: int, modifiers: int) -> None:
        if symbol == arcade.key.W:
            self.up_pressed = True
        elif symbol == arcade.key.S:
            self.down_pressed = True
        elif symbol == arcade.key.A:
            self.left_pressed = True
        elif symbol == arcade.key.D:
            self.right_pressed = True
        elif symbol == arcade.key.E:
            self.set_mode(Mode.WALK)
        elif symbol in (arcade.key.Q, arcade.key.F):
            self.set_mode(Mode.FILL)
        elif symbol == arcade.key.X:
            self.set_mode(Mode.MARK)
        elif symbol == arcade.key.R and (self.game_over or self.victory):
            self.window.show_view(NonogramGameView())

    def on_key_release(self, symbol: int, modifiers: int) -> None:
        if symbol == arcade.key.W:
            self.up_pressed = False
        elif symbol == arcade.key.S:
            self.down_pressed = False
        elif symbol == arcade.key.A:
            self.left_pressed = False
        elif symbol == arcade.key.D:
            self.right_pressed = False

    def on_mouse_press(self, x: int, y: int, button: int, modifiers: int) -> None:
        if button != arcade.MOUSE_BUTTON_LEFT:
            return

        for button_data in self.button_defs:
            if point_in_rect(
                    x,
                    y,
                    button_data["center_x"],
                    button_data["center_y"],
                    button_data["width"],
                    button_data["height"],
            ):
                self.set_mode(button_data["mode"])
                break

    def on_update(self, delta_time: float) -> None:
        self.cell_cooldown_left = max(0.0, self.cell_cooldown_left - delta_time)
        self.stun_timer = max(0.0, self.stun_timer - delta_time)
        self.shake_timer = max(0.0, self.shake_timer - delta_time)

        if self.game_over or self.victory:
            self.vx *= 0.90
            self.vy *= 0.90
            self.update_camera()
            return

        ax = 0.0
        ay = 0.0

        if self.stun_timer <= 0.0:
            if self.right_pressed:
                ax += CURSOR_ACCEL
            if self.left_pressed:
                ax -= CURSOR_ACCEL
            if self.up_pressed:
                ay += CURSOR_ACCEL
            if self.down_pressed:
                ay -= CURSOR_ACCEL
        else:
            self.vx -= self.vx * 18.0 * delta_time
            self.vy -= self.vy * 18.0 * delta_time

        self.vx += ax * delta_time
        self.vy += ay * delta_time

        self.vx -= self.vx * CURSOR_FRICTION * delta_time
        self.vy -= self.vy * CURSOR_FRICTION * delta_time

        self.vx = clamp(self.vx, -CURSOR_MAX_SPEED, CURSOR_MAX_SPEED)
        self.vy = clamp(self.vy, -CURSOR_MAX_SPEED, CURSOR_MAX_SPEED)

        self.x += self.vx * delta_time
        self.y += self.vy * delta_time

        world_left, world_right, world_bottom, world_top = self.get_grid_bounds()

        min_x = world_left + CURSOR_RADIUS
        max_x = world_right - CURSOR_RADIUS
        min_y = world_bottom + CURSOR_RADIUS
        max_y = world_top - CURSOR_RADIUS

        if self.x < min_x:
            self.x = min_x
            self.vx = 0.0
        elif self.x > max_x:
            self.x = max_x
            self.vx = 0.0

        if self.y < min_y:
            self.y = min_y
            self.vy = 0.0
        elif self.y > max_y:
            self.y = max_y
            self.vy = 0.0

        current_cell = self.cell_from_position(self.x, self.y)
        if current_cell is not None:
            if current_cell != self.last_cell and self.cell_cooldown_left <= 0.0:
                self.apply_cell_action(current_cell[0], current_cell[1])
                self.cell_cooldown_left = CELL_ACTION_COOLDOWN
                self.last_cell = current_cell

        self.update_camera()

    def draw_world(self) -> None:
        self.draw_grid()
        self.draw_clues()
        self.draw_cursor()

    def draw_grid(self) -> None:
        for y in range(GRID_HEIGHT):
            for x in range(GRID_WIDTH):
                left = GRID_ORIGIN_X + x * CELL_SIZE
                bottom = GRID_ORIGIN_Y + y * CELL_SIZE
                center_x = left + CELL_SIZE / 2
                center_y = bottom + CELL_SIZE / 2

                state = self.grid[y][x]

                if state == CellState.EMPTY:
                    fill_color = arcade.color.LIGHT_GRAY
                elif state == CellState.FILLED:
                    fill_color = arcade.color.BLACK
                elif state == CellState.WRONG_HINT_FILLED:
                    fill_color = arcade.color.DARK_RED
                else:
                    fill_color = arcade.color.LIGHT_GRAY

                arcade.draw_lrbt_rectangle_filled(
                    left,
                    left + CELL_SIZE,
                    bottom,
                    bottom + CELL_SIZE,
                    fill_color,
                )

                if state in (CellState.MARKED, CellState.WRONG_HINT_MARKED):
                    cross_color = (
                        arcade.color.RED
                        if state == CellState.WRONG_HINT_MARKED
                        else arcade.color.DARK_BLUE
                    )
                    pad = 10
                    arcade.draw_line(
                        left + pad,
                        bottom + pad,
                        left + CELL_SIZE - pad,
                        bottom + CELL_SIZE - pad,
                        cross_color,
                        3,
                    )
                    arcade.draw_line(
                        left + pad,
                        bottom + CELL_SIZE - pad,
                        left + CELL_SIZE - pad,
                        bottom + pad,
                        cross_color,
                        3,
                    )

        total_width = GRID_WIDTH * CELL_SIZE
        total_height = GRID_HEIGHT * CELL_SIZE

        for x in range(GRID_WIDTH + 1):
            line_x = GRID_ORIGIN_X + x * CELL_SIZE
            thickness = 4 if x % 5 == 0 else 2
            arcade.draw_line(
                line_x,
                GRID_ORIGIN_Y,
                line_x,
                GRID_ORIGIN_Y + total_height,
                arcade.color.DIM_GRAY,
                thickness,
            )

        for y in range(GRID_HEIGHT + 1):
            line_y = GRID_ORIGIN_Y + y * CELL_SIZE
            thickness = 4 if y % 5 == 0 else 2
            arcade.draw_line(
                GRID_ORIGIN_X,
                line_y,
                GRID_ORIGIN_X + total_width,
                line_y,
                arcade.color.DIM_GRAY,
                thickness,
            )

    def draw_clues(self) -> None:
        for row_index, clues in enumerate(self.row_clues):
            y = GRID_ORIGIN_Y + row_index * CELL_SIZE + CELL_SIZE / 2 - 8

            row_states = self.get_row_states_left_to_right(row_index)
            row_fully_solved = self.is_row_solved(row_index)
            row_colors = self.get_clue_colors_for_line(row_states, clues, row_fully_solved)

            reversed_clues = list(reversed(clues))

            for i, value in enumerate(reversed_clues):
                original_index = len(clues) - 1 - i
                color = row_colors[original_index]

                x = GRID_ORIGIN_X - CLUE_GAP - 22 - i * 24
                arcade.draw_text(str(value), x, y, color, 16, bold=True)

        for col_index, clues in enumerate(self.col_clues):
            x = GRID_ORIGIN_X + col_index * CELL_SIZE + CELL_SIZE / 2 - 8

            col_states = self.get_col_states_top_to_bottom(col_index)
            col_fully_solved = self.is_col_solved(col_index)
            col_colors = self.get_clue_colors_for_line(col_states, clues, col_fully_solved)

            reversed_clues = list(reversed(clues))

            for i, value in enumerate(reversed_clues):
                original_index = len(clues) - 1 - i
                color = col_colors[original_index]

                y = GRID_ORIGIN_Y + GRID_HEIGHT * CELL_SIZE + CLUE_GAP + i * 22
                arcade.draw_text(str(value), x, y, color, 16, bold=True)

    def draw_cursor(self) -> None:
        arcade.draw_circle_filled(self.x, self.y, CURSOR_RADIUS, arcade.color.BLACK)
        arcade.draw_circle_outline(self.x, self.y, CURSOR_RADIUS + 2, arcade.color.WHITE, 2)

    def draw_ui(self) -> None:
        for button in self.button_defs:
            active = button["mode"] == self.mode

            width = button["width"]
            height = button["height"]
            center_x = button["center_x"]
            center_y = button["center_y"]

            if active:
                button_color = arcade.color.DARK_GRAY
                draw_height = height - 4
                draw_y = center_y - 2
            else:
                button_color = arcade.color.GRAY
                draw_height = height
                draw_y = center_y

            arcade.draw_lrbt_rectangle_filled(
                center_x - width / 2,
                center_x + width / 2,
                draw_y - draw_height / 2,
                draw_y + draw_height / 2,
                button_color,
            )
            arcade.draw_lrbt_rectangle_outline(
                center_x - width / 2,
                center_x + width / 2,
                draw_y - draw_height / 2,
                draw_y + draw_height / 2,
                arcade.color.BLACK,
                2,
            )

            arcade.draw_text(
                button["label"],
                center_x - width / 2 + 16,
                draw_y - 8,
                arcade.color.WHITE,
                14,
                bold=True,
            )

        arcade.draw_text(
            f"Mode: {self.mode.value}",
            20,
            20,
            arcade.color.WHITE,
            16,
            bold=True,
        )

        arcade.draw_text(
            f"Score: {self.score}",
            20,
            48,
            arcade.color.WHITE,
            16,
            bold=True,
        )

        arcade.draw_text(
            f"Attempts: {self.lives}/{START_LIVES}",
            SCREEN_WIDTH - 180,
            20,
            arcade.color.WHITE,
            16,
            bold=True,
        )

        if self.stun_timer > 0.0 and not self.game_over:
            arcade.draw_text(
                f"Pause: {self.stun_timer:.1f}s",
                SCREEN_WIDTH / 2 - 55,
                110,
                arcade.color.WHITE,
                18,
                bold=True,
            )

    def draw_overlay(self) -> None:
        if not self.game_over and not self.victory:
            return

        arcade.draw_lrbt_rectangle_filled(
            0,
            SCREEN_WIDTH,
            0,
            SCREEN_HEIGHT,
            (0, 0, 0, 140),
        )

        if self.victory:
            title = "VICTORY"
            subtitle = "Нажмите R для перезапуска"
        else:
            title = "GAME OVER"
            subtitle = "Нажмите R для перезапуска"

        arcade.draw_text(
            title,
            SCREEN_WIDTH / 2 - 130,
            SCREEN_HEIGHT / 2 + 40,
            arcade.color.WHITE,
            42,
            bold=True,
        )
        arcade.draw_text(
            subtitle,
            SCREEN_WIDTH / 2 - 150,
            SCREEN_HEIGHT / 2 - 10,
            arcade.color.WHITE,
            22,
            bold=True,
        )

    def on_draw(self) -> None:
        self.clear()

        self.world_camera.use()
        self.draw_world()

        self.ui_camera.use()
        self.draw_ui()
        self.draw_overlay()


def main() -> None:
    window = arcade.Window(
        SCREEN_WIDTH,
        SCREEN_HEIGHT,
        SCREEN_TITLE,
        resizable=True,
    )
    window.show_view(NonogramGameView())
    arcade.run()


if __name__ == "__main__":
    main()
