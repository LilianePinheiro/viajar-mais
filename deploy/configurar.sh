#!/bin/sh
# Cria o .env com senhas aleatórias. Não sobrescreve um .env existente.
set -eu
cd "$(dirname "$0")/.."
[ -e .env ] && { echo ".env já existe; nada foi alterado."; exit 1; }
umask 077
painel=$(openssl rand -hex 8)
sed -e "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(openssl rand -hex 24)/" \
    -e "s/^SESSION_SECRET=.*/SESSION_SECRET=$(openssl rand -hex 32)/" \
    -e "s/^APP_PASSWORD=.*/APP_PASSWORD=$painel/" .env.example > .env
echo "Criado .env. Senha do painel: $painel"
echo "Agora preencha as chaves das fontes no .env e rode: docker compose up -d --build"
