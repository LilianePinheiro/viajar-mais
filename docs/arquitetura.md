# Arquitetura

```
navegador -> Caddy (HTTPS) -> web (Next.js)
                           -> api (FastAPI) -> PostgreSQL, Redis
beat (relógio) -> Redis (fila) -> worker (Celery) -> fontes externas
                                                 -> Telegram, SMTP
```

| Parte | Onde | Função |
|---|---|---|
| Conectores | `backend/app/connectors` | Falam com cada API e devolvem `RawOffer` |
| Serviços | `backend/app/services` | Busca, calendário, milhas, origens alternativas, nota, alertas, entrega |
| API | `backend/app/api` | Rotas HTTP e validação |
| Tarefas | `backend/app/tasks.py` | Rotinas agendadas |
| Painel | `frontend` | Telas |

## Rotinas

| Quando | O que faz |
|---|---|
| A cada 5 min | Executa as rotinas de busca vencidas e avalia os alertas |
| A cada 1 min | Entrega Telegram e e-mail, com até 5 tentativas |
| De hora em hora | Lê os feeds de promoções |
| 8h, 11h, 14h e 18h | Atualiza o câmbio |
| 4h40 | Apaga ofertas antigas (30 dias). O histórico diário de preços fica |

As rotinas padrão buscam Rio e São Paulo a cada 6 horas e as outras capitais uma vez por dia. Mude na tela Alertas.

## Garantias sobre os dados

- Toda oferta guarda fonte, hora da consulta e situação: ao vivo, em cache ou estimativa.
- Se uma fonte falha, as outras respondem e a tela informa a falha.
- Cada chamada externa conta no limite diário e aparece na tela Fontes.
- Ofertas de teste do Duffel são descartadas.

## Adicionar uma fonte

1. Crie `connectors/nova.py` com uma classe que herda de `Connector` e implementa `configured()` e `search()`. Use `self.request()`, que cuida de limite, registro e nova tentativa.
2. Acrescente token, endereço e limite em `config.py` e no `.env.example`.
3. Registre a classe em `FARE_CONNECTORS` e descreva-a em `INFO`, no `registry.py`.
4. Acrescente a resposta da API ao `tests/fake_upstream.py` e um teste.

Busca, ranking, alertas e painel passam a usá-la sem outra mudança. Só entram APIs oficiais ou autorizadas.
