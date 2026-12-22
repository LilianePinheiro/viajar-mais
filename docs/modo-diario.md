# Modo diário, sem servidor

O GitHub Actions executa a busca todo dia perto das 7h, atualiza a página da família e envia o resumo ao Telegram.

O repositório precisa ser **público** para a página ser gratuita. Ficam visíveis o código, os preços e a página. Os tokens ficam nos segredos do GitHub, e o número da conversa do Telegram é guardado cifrado.

## Ativar

1. Crie um repositório **público** e envie este projeto.
2. Em Settings, Pages, no campo Source, escolha **GitHub Actions**.
3. Em Settings, Secrets and variables, Actions, New repository secret, crie `TRAVELPAYOUTS_TOKEN`.
4. No Telegram, fale com o @BotFather, envie `/newbot` e grave o token como segredo `TELEGRAM_BOT_TOKEN`.
5. Crie um grupo com a família, adicione o bot e envie `/start` no grupo. Para receber sozinho, mande um "oi" ao bot.
6. Em Actions, abra "Ofertas do dia" e clique em Run workflow, até 24 horas depois do passo 5. O bot descobre a conversa e guarda para as próximas vezes.

A página fica em `https://SEU-USUARIO.github.io/NOME-DO-REPOSITORIO/`. No celular, use "Adicionar à tela inicial".

Sem o Telegram, a página funciona do mesmo jeito. Para milhas no resumo, defina `SEATS_AERO_API_KEY`.

## Como escolhe

Até 3 ofertas de ida e volta por seção (Rio e São Paulo, exterior e Brasil), de 3 a 30 noites, pelo menos 15% abaixo da referência da rota. A mesma rota só volta em 7 dias, ou antes se cair 5%. Ajuste no início de `backend/app/daily.py`.

A página mostra até 12 datas por rota, com ida nos próximos 11 meses. Os destinos da lista `POPULAR` têm busca detalhada, com todas as datas que a fonte conhece.

O histórico de preços fica no ramo `dados`, que guarda só a versão mais recente.

## Limites

- Uma busca por dia: promoção que dura poucas horas pode escapar.
- O GitHub pode atrasar o horário.
- A página mostra o que a busca da manhã encontrou, sem busca sob demanda. Para isso, use a [instalação completa](implantacao.md).
