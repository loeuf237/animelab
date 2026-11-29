---
title: Auto-hébergement (Docker, Web & Serveur partagé)
description: Déployer AnimeLab avec Docker Compose, configurer l’accès réseau local ou reverse proxy (ANIMELAB_ALLOWED_HOSTS), installer la PWA et activer le mode multi-utilisateurs.
---

# Auto-hébergement (Docker, Web & Serveur partagé)

AnimeLab fonctionne très bien en serveur web léger sur un NAS, un serveur Linux ou un VPS via **Docker Compose** ou Python `uv`.

## Démarrage rapide avec Docker Compose

```bash
git clone https://github.com/loeuf237/animelab.git
cd animelab
docker compose up -d --build --wait
```

Ouvrez ensuite **`http://localhost:8080/app/`**. Sur ordinateur ou mobile compatible, vous pouvez installer l’interface comme **PWA** (*Installer / Ajouter à l’écran d’accueil*).

## Mode Serveur partagé & Multi-utilisateurs

Le mode personnel mono-utilisateur est actif par défaut. Pour partager une instance au sein d’un foyer ou entre amis, utilisez **`compose.shared.yaml`** :

```bash
docker compose -f compose.yaml -f compose.shared.yaml up -d --build --wait
```

Ce mode ajoute :
- **Comptes gérés par l’administrateur** avec permissions par rôle et **codes d’invitation / de récupération**
- **Bibliothèques, historiques, cookies sources et files de téléchargement strictement isolés par utilisateur**
- Protections strictes contre les accès fichiers non autorisés et attaques SSRF

## Accès réseau local (LAN) ou Reverse Proxy (`ANIMELAB_ALLOWED_HOSTS`)

Par sécurité, AnimeLab rejette (`HTTP 400`) toute requête dont l’en-tête HTTP `Host` n’est pas autorisé. Pour accéder au serveur depuis un autre appareil ou derrière **Nginx / Caddy / Traefik**, renseignez `ANIMELAB_ALLOWED_HOSTS` :

```yaml
services:
  animelab:
    environment:
      ANIMELAB_HOST: 0.0.0.0
      ANIMELAB_PORT: 8080
      ANIMELAB_ALLOWED_HOSTS: 127.0.0.1,localhost,192.168.1.50,anime.exemple.org
```

*(Les sous-domaines jokers `*.exemple.org` sont pris en charge ; évitez `*`.)*

### Exemple avec Caddy

```txt
anime.exemple.org {
    reverse_proxy 127.0.0.1:8080
}
```

## Variables d’environnement principales

| Variable | Rôle | Défaut |
| --- | --- | --- |
| `ANIMELAB_HOST` | Adresse d’écoute du serveur | `127.0.0.1` |
| `ANIMELAB_PORT` | Port d’écoute HTTP | `8080` |
| `ANIMELAB_ALLOWED_HOSTS` | En-têtes `Host` acceptés (séparés par virgule) | `127.0.0.1,localhost` |
| `ANIMELAB_DOWNLOAD_DIR` | Dossier des téléchargements | `~/Downloads/AnimeLab` |
| `ANIMELAB_RELOAD` | Rechargement automatique en développement | `true` |
| `ANIMELAB_CHROMIUM_PATH` | Binaire Chromium utilisé pour la vérification | Détection auto |

## Lancer depuis les sources (`uv`)

```bash
uv sync --locked
cd frontend && npm ci && npm run build && cd ..
ANIMELAB_HOST=127.0.0.1 ANIMELAB_RELOAD=false uv run --locked python run.py
```
