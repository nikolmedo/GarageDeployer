#!/usr/bin/env bash
set -euo pipefail

# GarageDeployer one-command installer.
# Usage: curl -fsSL <install-script-url> | bash -s -- <git-repo-url>
#    or: run this script from inside an already-cloned GarageDeployer repo.

REPO_URL="${1:-}"

if [[ -f "./pyproject.toml" ]]; then
    echo "Detected existing GarageDeployer checkout in $(pwd) -- skipping clone."
elif [[ -z "$REPO_URL" ]]; then
    echo "Usage: curl -fsSL <install-script-url> | bash -s -- <git-repo-url>" >&2
    echo "   or: run this script from inside an already-cloned GarageDeployer repo." >&2
    exit 1
else
    if [[ -f /etc/os-release ]]; then
        . /etc/os-release
        case "$ID" in
            debian|ubuntu|raspbian) ;;
            *) echo "Warning: this installer targets Debian/Ubuntu/Raspberry Pi OS. Detected: $ID. Continuing anyway." >&2 ;;
        esac
    fi
    if ! command -v docker &>/dev/null; then
        echo "Docker not found -- installing via the official convenience script..."
        curl -fsSL https://get.docker.com | sh
    fi
    git clone "$REPO_URL" garagedeployer
    cd garagedeployer
fi

if [[ ! -f .env ]]; then
    echo "Generating .env from .env.example..."
    cp .env.example .env
    SECRET_KEY="$(openssl rand -hex 32)"
    sed -i.bak "s#^GARAGEDEPLOYER_SECRET_KEY=.*#GARAGEDEPLOYER_SECRET_KEY=${SECRET_KEY}#" .env
    rm -f .env.bak
    echo "A random GARAGEDEPLOYER_SECRET_KEY was generated. GARAGEDEPLOYER_API_KEY is left blank (auth disabled by default) -- set it in .env to enable API-key auth."
fi

docker compose up -d

echo ""
echo "GarageDeployer is starting. Once ready, open http://localhost/ in your browser."
