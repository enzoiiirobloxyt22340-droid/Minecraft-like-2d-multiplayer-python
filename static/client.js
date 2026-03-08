const canvas = document.getElementById("game");
const ctx = canvas.getContext("2d");
const joinBtn = document.getElementById("join");
const nameInput = document.getElementById("name");
const chatInput = document.getElementById("chatInput");
const sendChatBtn = document.getElementById("sendChat");
const chatLog = document.getElementById("chatLog");
const stats = document.getElementById("stats");
const inventoryEl = document.getElementById("inventory");
const hotbarEl = document.getElementById("hotbar");

const TILE = 24;
const HOTBAR_BLOCKS = ["dirt", "stone", "wood"];
const keys = new Set();
let ws = null;
let myId = null;
let world = [];
let worldW = 0;
let worldH = 0;
let players = [];
let me = { hp: 100, hunger: 100, inventory: { dirt: 0, stone: 0, wood: 0, food: 0 }, selected: "dirt" };
let dayTime = 0;
let camX = 0;
let camY = 0;
let viewW = 960;
let viewH = 540;
let fps = 0;
let frameCount = 0;
let fpsTimer = performance.now();

ctx.imageSmoothingEnabled = false;

function resizeCanvas() {
  const rect = canvas.getBoundingClientRect();
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  viewW = Math.max(1, Math.floor(rect.width));
  viewH = Math.max(1, Math.floor(rect.height));
  canvas.width = Math.floor(viewW * dpr);
  canvas.height = Math.floor(viewH * dpr);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
}

function blockColor(type) {
  switch (type) {
    case "grass": return "#3b9b45";
    case "dirt": return "#6f4e37";
    case "stone": return "#666d78";
    case "wood": return "#8a5a2f";
    case "leaves": return "#2f7f42";
    default: return null;
  }
}

function systemChat(msg) {
  const line = document.createElement("div");
  line.textContent = msg;
  line.style.color = "#a9bed8";
  chatLog.appendChild(line);
  chatLog.scrollTop = chatLog.scrollHeight;
}

function userChat(name, msg) {
  const line = document.createElement("div");
  line.innerHTML = `<b>${name}</b>: ${msg}`;
  chatLog.appendChild(line);
  chatLog.scrollTop = chatLog.scrollHeight;
}

function send(obj) {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify(obj));
  }
}

function updateHud() {
  stats.textContent = `HP: ${me.hp} | Faim: ${Math.round(me.hunger)} | FPS: ${fps}`;
  inventoryEl.textContent = `Food: ${me.inventory.food || 0}`;

  hotbarEl.innerHTML = "";
  HOTBAR_BLOCKS.forEach((block, idx) => {
    const slot = document.createElement("button");
    slot.className = `slot${me.selected === block ? " active" : ""}`;
    slot.textContent = `${idx + 1} ${block}: ${me.inventory[block] || 0}`;
    slot.onclick = () => send({ type: "select", block });
    hotbarEl.appendChild(slot);
  });
}

function connect() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws`);

  ws.onopen = () => {
    send({ type: "join", name: nameInput.value.trim() || "Player" });
  };

  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.type === "init") {
      myId = msg.id;
      world = msg.world;
      worldW = msg.worldW;
      worldH = msg.worldH;
      systemChat("Connecte. Bienvenue dans MiniCraft 2D.");
      updateHud();
    } else if (msg.type === "state") {
      players = msg.players;
      dayTime = msg.dayTime;
      const mine = players.find((p) => p.id === myId);
      if (mine) {
        camX = mine.x * TILE - viewW / 2;
        camY = (mine.y - 1) * TILE - viewH / 2;
      }
    } else if (msg.type === "self") {
      me = msg;
      updateHud();
    } else if (msg.type === "block") {
      if (world[msg.y]) world[msg.y][msg.x] = msg.block;
    } else if (msg.type === "chat") {
      if (msg.system) systemChat(msg.text);
      else userChat(msg.name, msg.text);
    }
  };

  ws.onclose = () => systemChat("Deconnecte du serveur.");
}

joinBtn.onclick = () => {
  if (!ws || ws.readyState !== WebSocket.OPEN) connect();
};

sendChatBtn.onclick = () => {
  const text = chatInput.value.trim();
  if (!text) return;
  send({ type: "chat", text });
  chatInput.value = "";
};

chatInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") sendChatBtn.click();
});

window.addEventListener("keydown", (e) => {
  if (["w", "a", "s", "d", "z", "q", " ", "ArrowLeft", "ArrowRight", "ArrowUp", "e", "1", "2", "3"].includes(e.key)) {
    e.preventDefault();
  }
  keys.add(e.key.toLowerCase());

  if (e.key === "e" || e.key === "E") {
    send({ type: "eat" });
  }
  if (e.key === "1") send({ type: "select", block: "dirt" });
  if (e.key === "2") send({ type: "select", block: "stone" });
  if (e.key === "3") send({ type: "select", block: "wood" });
});

window.addEventListener("keyup", (e) => {
  keys.delete(e.key.toLowerCase());
});

canvas.addEventListener("contextmenu", (e) => e.preventDefault());
canvas.addEventListener("mousedown", (e) => {
  if (!myId || worldW === 0) return;
  const mine = players.find((p) => p.id === myId);
  if (!mine) return;

  const rect = canvas.getBoundingClientRect();
  const screenX = e.clientX - rect.left;
  const screenY = e.clientY - rect.top;
  const wx = screenX + camX;
  const wy = screenY + camY;
  const bx = Math.floor(wx / TILE);
  const by = Math.floor(wy / TILE);

  if (bx < 0 || by < 0 || bx >= worldW || by >= worldH) return;

  if (e.button === 0) send({ type: "break", x: bx, y: by });
  if (e.button === 2) send({ type: "place", x: bx, y: by });
});

setInterval(() => {
  if (!ws || ws.readyState !== WebSocket.OPEN) return;
  send({
    type: "input",
    left: keys.has("a") || keys.has("q") || keys.has("arrowleft"),
    right: keys.has("d") || keys.has("arrowright"),
    jump: keys.has("w") || keys.has("z") || keys.has(" ") || keys.has("arrowup"),
  });
}, 50);

function drawBackground() {
  const brightness = 0.3 + Math.sin(dayTime * Math.PI * 2) * 0.25 + 0.45;
  const sky = `rgba(${Math.floor(120 * brightness)}, ${Math.floor(170 * brightness)}, ${Math.floor(235 * brightness)}, 1)`;
  ctx.fillStyle = sky;
  ctx.fillRect(0, 0, viewW, viewH);
}

function drawWorld() {
  const startX = Math.max(0, Math.floor(camX / TILE));
  const endX = Math.min(worldW - 1, Math.ceil((camX + viewW) / TILE));
  const startY = Math.max(0, Math.floor(camY / TILE));
  const endY = Math.min(worldH - 1, Math.ceil((camY + viewH) / TILE));

  for (let y = startY; y <= endY; y++) {
    for (let x = startX; x <= endX; x++) {
      const type = world[y]?.[x];
      const color = blockColor(type);
      if (!color) continue;
      const px = x * TILE - camX;
      const py = y * TILE - camY;

      ctx.fillStyle = color;
      ctx.fillRect(px, py, TILE, TILE);
      if (type === "grass") {
        ctx.fillStyle = "rgba(255,255,255,0.1)";
        ctx.fillRect(px, py, TILE, 4);
      }
    }
  }
}

function drawPlayers() {
  for (const p of players) {
    const px = p.x * TILE - camX;
    const py = p.y * TILE - camY;
    ctx.fillStyle = p.id === myId ? "#ffd36a" : "#e86d6d";
    ctx.fillRect(px - 8, py - 43, 16, 43);

    ctx.fillStyle = "#111";
    ctx.font = "12px sans-serif";
    ctx.fillText(`${p.name} (${Math.max(0, p.hp)})`, px - 30, py - 48);
  }
}

function drawCrosshair() {
  const cx = viewW / 2;
  const cy = viewH / 2;
  ctx.strokeStyle = "rgba(0,0,0,0.45)";
  ctx.beginPath();
  ctx.moveTo(cx - 8, cy);
  ctx.lineTo(cx + 8, cy);
  ctx.moveTo(cx, cy - 8);
  ctx.lineTo(cx, cy + 8);
  ctx.stroke();
}

function loop(ts) {
  frameCount += 1;
  if (ts - fpsTimer >= 1000) {
    fps = frameCount;
    frameCount = 0;
    fpsTimer = ts;
    updateHud();
  }

  drawBackground();
  drawWorld();
  drawPlayers();
  drawCrosshair();
  requestAnimationFrame(loop);
}

window.addEventListener("resize", resizeCanvas);
resizeCanvas();
updateHud();
requestAnimationFrame(loop);
