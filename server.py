import asyncio
import json
import math
import random
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

WORLD_W = 160
WORLD_H = 80
TICK_RATE = 20
GRAVITY = 0.08
MOVE_ACC = 0.12
MAX_SPEED_X = 0.5
JUMP_SPEED = -1.15
FRICTION = 0.75
PLAYER_W = 0.8
PLAYER_H = 1.8
REACH = 5.5

SOLID_BLOCKS = {"dirt", "grass", "stone", "wood", "leaves"}
PLACEABLE = ["dirt", "stone", "wood"]


def clamp(v: float, a: float, b: float) -> float:
    return max(a, min(b, v))


def now() -> float:
    return time.time()


@dataclass
class Player:
    pid: str
    name: str
    ws: WebSocket
    x: float = 0.0
    y: float = 0.0
    vx: float = 0.0
    vy: float = 0.0
    hp: int = 100
    hunger: float = 100.0
    on_ground: bool = False
    last_input: dict = field(default_factory=lambda: {"left": False, "right": False, "jump": False})
    inventory: Dict[str, int] = field(default_factory=lambda: {"dirt": 20, "stone": 0, "wood": 10, "food": 2})
    selected: str = "dirt"


class GameServer:
    def __init__(self) -> None:
        self.players: Dict[str, Player] = {}
        self.block_map: List[List[str]] = [["air" for _ in range(WORLD_W)] for _ in range(WORLD_H)]
        self.spawn = (WORLD_W // 2, 20)
        self.day_time = 0.0
        self._lock = asyncio.Lock()
        self._generate_world()

    def _generate_world(self) -> None:
        base = WORLD_H // 2
        heights = []
        h = base
        for _ in range(WORLD_W):
            h += random.choice([-1, 0, 0, 1])
            h = int(clamp(h, WORLD_H // 3, (WORLD_H * 2) // 3))
            heights.append(h)

        for x, ground in enumerate(heights):
            for y in range(ground, WORLD_H):
                depth = y - ground
                if depth == 0:
                    self.block_map[y][x] = "grass"
                elif depth < 4:
                    self.block_map[y][x] = "dirt"
                else:
                    self.block_map[y][x] = "stone"

            if random.random() < 0.08 and 2 < x < WORLD_W - 3:
                trunk_h = random.randint(3, 5)
                for i in range(trunk_h):
                    ty = ground - 1 - i
                    if ty >= 0:
                        self.block_map[ty][x] = "wood"
                top = ground - trunk_h
                for lx in range(x - 2, x + 3):
                    for ly in range(top - 2, top + 2):
                        if 0 <= lx < WORLD_W and 0 <= ly < WORLD_H and random.random() < 0.75:
                            if self.block_map[ly][lx] == "air":
                                self.block_map[ly][lx] = "leaves"

        spawn_x = WORLD_W // 2
        spawn_y = heights[spawn_x] - 3
        self.spawn = (spawn_x + 0.5, spawn_y)

    def get_block(self, x: int, y: int) -> str:
        if 0 <= x < WORLD_W and 0 <= y < WORLD_H:
            return self.block_map[y][x]
        return "stone"

    def set_block(self, x: int, y: int, block: str) -> None:
        if 0 <= x < WORLD_W and 0 <= y < WORLD_H:
            self.block_map[y][x] = block

    def _is_solid_at(self, x: int, y: int) -> bool:
        return self.get_block(x, y) in SOLID_BLOCKS

    def _player_collides(self, px: float, py: float) -> bool:
        left = math.floor(px - PLAYER_W / 2)
        right = math.floor(px + PLAYER_W / 2)
        top = math.floor(py - PLAYER_H)
        bottom = math.floor(py)
        for by in range(top, bottom + 1):
            for bx in range(left, right + 1):
                if self._is_solid_at(bx, by):
                    return True
        return False

    def _safe_spawn(self, p: Player) -> None:
        p.x, p.y = self.spawn
        p.vx = 0.0
        p.vy = 0.0

    def _player_center(self, p: Player) -> tuple[float, float]:
        return p.x, p.y - (PLAYER_H / 2)

    def _in_reach(self, p: Player, bx: int, by: int) -> bool:
        cx, cy = self._player_center(p)
        return math.hypot((bx + 0.5) - cx, (by + 0.5) - cy) <= REACH

    def _block_overlaps_player(self, p: Player, bx: int, by: int) -> bool:
        left = p.x - PLAYER_W / 2
        right = p.x + PLAYER_W / 2
        top = p.y - PLAYER_H
        bottom = p.y
        return (bx + 1) > left and bx < right and (by + 1) > top and by < bottom

    def apply_input(self, p: Player) -> None:
        left = p.last_input.get("left", False)
        right = p.last_input.get("right", False)
        jump = p.last_input.get("jump", False)

        if left and not right:
            p.vx -= MOVE_ACC
        elif right and not left:
            p.vx += MOVE_ACC
        else:
            p.vx *= FRICTION

        p.vx = clamp(p.vx, -MAX_SPEED_X, MAX_SPEED_X)

        if jump and p.on_ground:
            p.vy = JUMP_SPEED
            p.on_ground = False

    def step_player(self, p: Player) -> None:
        old_vy = p.vy
        self.apply_input(p)
        p.vy += GRAVITY
        p.vy = clamp(p.vy, -2.5, 2.5)

        next_x = p.x + p.vx
        if not self._player_collides(next_x, p.y):
            p.x = next_x
        else:
            step = 0.05 * (1 if p.vx > 0 else -1)
            while abs(step) > 0 and not self._player_collides(p.x + step, p.y):
                p.x += step
                step *= 0.5
            p.vx = 0.0

        next_y = p.y + p.vy
        if not self._player_collides(p.x, next_y):
            p.y = next_y
            p.on_ground = False
        else:
            if p.vy > 0:
                p.on_ground = True
                if old_vy > 1.2:
                    p.hp -= int((old_vy - 1.2) * 14)
            p.vy = 0.0

        p.x = clamp(p.x, 1, WORLD_W - 2)
        if p.y > WORLD_H + 5:
            p.hp -= 35
            self._safe_spawn(p)

        p.hunger = max(0.0, p.hunger - 0.01)
        if p.hunger <= 0:
            p.hp -= 1

        if p.hp <= 0:
            p.hp = 100
            p.hunger = 100
            self._safe_spawn(p)

    def snapshot(self) -> dict:
        players = []
        for p in self.players.values():
            players.append(
                {
                    "id": p.pid,
                    "name": p.name,
                    "x": round(p.x, 3),
                    "y": round(p.y, 3),
                    "hp": p.hp,
                    "hunger": round(p.hunger, 1),
                    "selected": p.selected,
                }
            )
        return {
            "type": "state",
            "players": players,
            "dayTime": round(self.day_time, 3),
        }

    async def broadcast(self, payload: dict, skip: Optional[Set[str]] = None) -> None:
        if not self.players:
            return
        msg = json.dumps(payload)
        targets = [p for p in self.players.values() if not skip or p.pid not in skip]
        for p in targets:
            try:
                await p.ws.send_text(msg)
            except Exception:
                pass

    async def send_self(self, p: Player) -> None:
        await p.ws.send_text(
            json.dumps(
                {
                    "type": "self",
                    "hp": p.hp,
                    "hunger": round(p.hunger, 1),
                    "inventory": p.inventory,
                    "selected": p.selected,
                }
            )
        )

    async def add_player(self, ws: WebSocket, name: str) -> Player:
        pid = f"p{int(now() * 1000)}{random.randint(10,99)}"
        p = Player(pid=pid, name=name[:16] or "Player", ws=ws)
        self._safe_spawn(p)
        async with self._lock:
            self.players[pid] = p
        return p

    async def remove_player(self, pid: str) -> None:
        async with self._lock:
            self.players.pop(pid, None)


game = GameServer()
app = FastAPI(title="MiniCraft 2D")
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
async def root() -> FileResponse:
    return FileResponse("static/index.html")


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    await ws.accept()
    player: Optional[Player] = None
    try:
        hello = json.loads(await ws.receive_text())
        if hello.get("type") != "join":
            await ws.close(code=1003)
            return

        player = await game.add_player(ws, str(hello.get("name", "Player")))

        await ws.send_text(
            json.dumps(
                {
                    "type": "init",
                    "id": player.pid,
                    "world": game.block_map,
                    "worldW": WORLD_W,
                    "worldH": WORLD_H,
                    "placeable": PLACEABLE,
                }
            )
        )
        await game.send_self(player)
        await game.broadcast({"type": "chat", "system": True, "text": f"{player.name} a rejoint la partie."})

        while True:
            msg = json.loads(await ws.receive_text())
            mtype = msg.get("type")

            if mtype == "input":
                player.last_input = {
                    "left": bool(msg.get("left")),
                    "right": bool(msg.get("right")),
                    "jump": bool(msg.get("jump")),
                }
            elif mtype == "select":
                b = msg.get("block")
                if b in PLACEABLE:
                    player.selected = b
                    await game.send_self(player)
            elif mtype == "eat":
                if player.inventory.get("food", 0) > 0:
                    player.inventory["food"] -= 1
                    player.hunger = min(100.0, player.hunger + 35.0)
                    await game.send_self(player)
            elif mtype == "break":
                bx = int(msg.get("x", -1))
                by = int(msg.get("y", -1))
                if 0 <= bx < WORLD_W and 0 <= by < WORLD_H and game._in_reach(player, bx, by):
                    block = game.get_block(bx, by)
                    if block in SOLID_BLOCKS:
                        game.set_block(bx, by, "air")
                        if block in ("grass", "dirt"):
                            player.inventory["dirt"] = player.inventory.get("dirt", 0) + 1
                        elif block == "leaves":
                            if random.random() < 0.18:
                                player.inventory["food"] = player.inventory.get("food", 0) + 1
                        else:
                            player.inventory[block] = player.inventory.get(block, 0) + 1
                        await game.broadcast({"type": "block", "x": bx, "y": by, "block": "air"})
                        await game.send_self(player)
            elif mtype == "place":
                bx = int(msg.get("x", -1))
                by = int(msg.get("y", -1))
                block = player.selected
                if (
                    0 <= bx < WORLD_W
                    and 0 <= by < WORLD_H
                    and game._in_reach(player, bx, by)
                    and game.get_block(bx, by) == "air"
                    and block in PLACEABLE
                    and not game._block_overlaps_player(player, bx, by)
                ):
                    if player.inventory.get(block, 0) > 0:
                        game.set_block(bx, by, block)
                        player.inventory[block] -= 1
                        await game.broadcast({"type": "block", "x": bx, "y": by, "block": block})
                        await game.send_self(player)
            elif mtype == "chat":
                text = str(msg.get("text", "")).strip()
                if text:
                    await game.broadcast({"type": "chat", "name": player.name, "text": text[:140]})
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        if player:
            await game.remove_player(player.pid)
            await game.broadcast({"type": "chat", "system": True, "text": f"{player.name} a quitte la partie."})


async def game_loop() -> None:
    tick_sleep = 1.0 / TICK_RATE
    broadcast_acc = 0.0
    while True:
        t0 = now()
        for p in list(game.players.values()):
            game.step_player(p)

        game.day_time = (game.day_time + 0.0008) % 1.0
        broadcast_acc += tick_sleep

        if broadcast_acc >= 0.1:
            state = game.snapshot()
            await game.broadcast(state)
            for p in list(game.players.values()):
                try:
                    await game.send_self(p)
                except Exception:
                    pass
            broadcast_acc = 0.0

        dt = now() - t0
        await asyncio.sleep(max(0.0, tick_sleep - dt))


@app.on_event("startup")
async def startup_event() -> None:
    asyncio.create_task(game_loop())


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("server:app", host="0.0.0.0", port=8000, reload=False)
