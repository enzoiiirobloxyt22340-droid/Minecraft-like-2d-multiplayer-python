# MiniCraft 2D (Python + Web)

Mini jeu type Minecraft 2D, multijoueur, jouable dans le navigateur.

## Features
- Monde 2D genere (terrain + arbres)
- Multijoueur en temps reel via WebSocket
- Deplacement, saut, gravite, collisions
- Casser/poser des blocs
- Inventaire simple
- Survie: points de vie + faim
- Chat global

## Installation
```bash
python -m venv .venv
.venv\\Scripts\\activate
pip install -r requirements.txt
```

## Lancer le serveur
```bash
python server.py
```

Puis ouvrir: http://localhost:8000

## Controles
- Deplacement: `ZQSD` ou `WASD` + `Espace` pour sauter
- Clic gauche: casser un bloc
- Clic droit: poser le bloc selectionne
- `1/2/3`: changer bloc (`dirt/stone/wood`)
- `E`: manger (si nourriture)
