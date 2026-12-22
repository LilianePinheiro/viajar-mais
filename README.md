# Viajar mais em Família

Procura passagens baratas em dinheiro e em milhas, com prioridade para Rio (GIG, SDU) e São Paulo (GRU, CGH, VCP). Roda sozinho em um servidor, guarda histórico e avisa por painel, Telegram e e-mail.

O sistema nunca inventa preço: sem credenciais, o painel fica vazio e diz o que falta.

## Começar

Precisa de Docker com Compose.

```sh
./deploy/configurar.sh          # cria o .env e mostra a senha do painel
nano .env                       # cole as chaves das fontes
docker compose up -d --build
```

Abra http://localhost. A primeira coleta começa em instantes. Mudou o `.env`? Rode `docker compose up -d` de novo.

Comece pelo `TRAVELPAYOUTS_TOKEN`, que é grátis e já alimenta busca, calendário, oportunidades e alertas em dinheiro. Para milhas, acrescente `SEATS_AERO_API_KEY` (US$ 9,99 por mês).

## Sem servidor e sem custo

O arquivo `.github/workflows/diario.yml` busca uma vez por dia no GitHub Actions, atualiza uma página para a família (`pagina/`) e manda um resumo no Telegram. Usa os mesmos conectores e regras, sem o painel completo. Veja [como ativar](docs/modo-diario.md).

## Documentação

- [Fontes, custos e como obter cada credencial](docs/fontes-e-credenciais.md)
- [Colocar em um servidor, com HTTPS, backup e atualização](docs/implantacao.md)
- [Arquitetura e como adicionar uma fonte](docs/arquitetura.md)
- [Como os preços são comparados e pontuados](docs/metodologia.md)

## O que o sistema não faz

- Não raspa sites, não compra, não reserva e não transfere pontos.
- Não guarda senha de programa de fidelidade nem dado bancário.
- Não cobre todas as companhias. Cada resultado diz de quais fontes veio.

## Desenvolvimento

Backend (Python 3.12 ou mais novo, [uv](https://docs.astral.sh/uv/), PostgreSQL e Redis locais):

```sh
cd backend && uv sync
export ENVIRONMENT=development DATABASE_URL=postgresql+psycopg://usuario:senha@localhost:5432/viajar REDIS_URL=redis://localhost:6379/0
uv run alembic upgrade head && uv run python -m app.seed
uv run uvicorn app.main:app --reload
uv run celery -A app.tasks worker --beat --loglevel=INFO   # em outro terminal
```

Painel: `cd frontend && npm ci && npm run dev`, em http://localhost:3000.

Testes, sempre em um banco separado, porque eles o apagam (o nome precisa conter `test`):

```sh
cd backend
TEST_DATABASE_URL=postgresql+psycopg://usuario:senha@localhost:5432/viajar_test TEST_REDIS_URL=redis://localhost:6379/1 uv run pytest
uv run ruff check .
```

Os testes usam uma API falsa (`backend/tests/fake_upstream.py`). Ela não entra na imagem de produção.
