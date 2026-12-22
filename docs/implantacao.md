# Implantação

Um servidor Linux pequeno basta: em teste, todos os contêineres somaram cerca de 550 MB de memória. Recomendo 2 GB, porque a compilação do painel usa mais. Qualquer provedor com Docker serve.

## Passo a passo

1. Aponte um domínio (registro A) para o IP do servidor e libere só as portas 80 e 443, além do SSH.
2. Instale o Docker e copie esta pasta para o servidor.
3. Rode `./deploy/configurar.sh` e guarde a senha do painel.
4. No `.env`, defina `SITE_ADDRESS=viagens.seudominio.com.br`, `PUBLIC_URL=https://viagens.seudominio.com.br` e as chaves das [fontes](fontes-e-credenciais.md).
5. Rode `docker compose up -d --build`. O Caddy obtém e renova o certificado HTTPS.
6. Confira `docker compose ps` e a tela Fontes.

Sem domínio, o endereço `:80` usa HTTP e a senha trafega sem proteção. Use assim só na rede de casa.

## Operação

| Tarefa | Comando |
|---|---|
| Ver logs | `docker compose logs -f worker api` |
| Aplicar mudança no `.env` | `docker compose up -d` |
| Atualizar o código | `./deploy/backup.sh && docker compose up -d --build` |
| Backup | `./deploy/backup.sh` (mantém 14 cópias em `backups/`) |
| Parar | `docker compose down` (os dados ficam) |

`docker compose down -v` apaga o banco inteiro.

Backup diário às 3h, no `crontab -e`: `0 3 * * * /caminho/viajar-mais/deploy/backup.sh`. Copie os arquivos para fora do servidor.

Restaurar, substituindo os dados atuais:

```sh
docker compose stop api worker beat
docker compose exec -T db pg_restore -U viajar -d viajar --clean --if-exists < backups/ARQUIVO.dump
docker compose start api worker beat
```

## Segurança

- Só o Caddy abre portas. Banco e Redis ficam na rede interna.
- Painel com senha, cookie assinado (`HttpOnly`, `Secure` em HTTPS, `SameSite`) e 15 tentativas de login a cada 15 minutos. O limite vale para todos juntos: um ataque pode bloquear a sua entrada por 15 minutos.
- Trocar `APP_PASSWORD` encerra todas as sessões.
- API e painel rodam sem root, e tokens não aparecem nos logs.
- Mantenha uma única instância de `beat`: duas duplicariam o relógio das rotinas.

## Crescer

Aumente `--concurrency` do worker ou rode `docker compose up -d --scale worker=3`. Para serviços gerenciados, aponte `DATABASE_URL` e `REDIS_URL` para eles no `docker-compose.yml`. O gargalo real costuma ser o limite das APIs, não o servidor.
