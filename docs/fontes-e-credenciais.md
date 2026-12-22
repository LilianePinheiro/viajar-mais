# Fontes e credenciais

Pesquisa feita em dezembro de 2026. Preços e regras mudam: confira no site antes de assinar.

## Fontes implementadas

| Fonte | O que entrega | Tipo de dado | Custo | Limite aplicado aqui |
|---|---|---|---|---|
| Travelpayouts (Aviasales) | Tarifas em dinheiro, só econômica | Cache de buscas de usuários | Grátis | 5.000 consultas por dia |
| Seats.aero Pro | Milhas em mais de 20 programas, inclusive Smiles e Azul | Cache | US$ 9,99 por mês ou US$ 99,99 por ano | 900 por dia (o plano dá 1.000) |
| Duffel | Confirmação de tarifa em rota e data exatas | Ao vivo | Por uso: buscas além de 1.500 por reserva, cerca de US$ 0,005 cada | 60 por dia |
| Banco Central (PTAX) | Câmbio | Oficial do dia | Grátis, sem chave | 4 vezes por dia |
| Feeds RSS à sua escolha | Promoções de milhas | Título e link | Grátis | De hora em hora |

Este sistema não faz reservas, então toda busca no Duffel tende a ser cobrada. Com o limite de 60 por dia, o teto é de cerca de US$ 9 por mês. Mude os limites com as variáveis `*_DAILY_LIMIT`.

## Fontes avaliadas que ficaram de fora

| Fonte | Motivo |
|---|---|
| Amadeus Self-Service | Encerrado em 17/07/2026. Resta o Enterprise, com contrato comercial. |
| Google Flights | Sem API oficial. Serviços de terceiros raspam a página. Só geramos um link de conferência. |
| Kiwi Tequila | Novos parceiros só por convite. |
| Skyscanner | Só parceiros comerciais aprovados. |
| LATAM Pass, TAP Miles&Go, British Airways Club | Sem API pública nem cobertura confirmada no Seats.aero. |
| Livelo | Sem API pública. Cadastre os bônus à mão na tela Milhas. |

## O que cada plano libera

| Você configura | Funciona |
|---|---|
| Nada | Painel, câmbio, calculadora de milhas, bônus cadastrados à mão |
| Travelpayouts (grátis) | Também busca, descoberta, calendário, origens alternativas, histórico e alertas em dinheiro |
| + Seats.aero (US$ 9,99 por mês) | Também emissões com milhas e comparação automática |
| + Duffel (por uso) | Também botão de confirmação ao vivo e alerta "confirmado" |

## Como obter cada chave

Grave tudo no `.env` do servidor. Não envie chaves por chat nem as coloque no código.

**Travelpayouts.** Crie a conta em travelpayouts.com. Abra o menu, toque no seu e-mail, troque "Personal data" por "API token" e copie o código longo para `TRAVELPAYOUTS_TOKEN`. O ID curto embaixo do e-mail não serve.

**Seats.aero.** Assine o Pro em seats.aero. A chave aparece nas configurações da conta, na parte de API. Grave em `SEATS_AERO_API_KEY`. A chave Pro é para uso pessoal, não comercial: se o site virar um serviço para terceiros, é preciso acordo com eles.

**Duffel.** Crie a conta em app.duffel.com. Gere um token com acesso de leitura e grave em `DUFFEL_TOKEN`. Tokens de teste (`duffel_test_`) devolvem voos fictícios, que o sistema descarta. O token de produção depende da ativação da conta.

**Telegram.** Fale com o @BotFather, use `/newbot` e grave o token em `TELEGRAM_BOT_TOKEN`. Mande uma mensagem ao seu bot, abra `https://api.telegram.org/bot<TOKEN>/getUpdates` e copie `chat.id` para `TELEGRAM_CHAT_ID`. Para a família toda, coloque o bot em um grupo e use o id do grupo, que é negativo.

**E-mail.** Preencha `SMTP_*` e `ALERT_EMAIL_TO`. No Gmail: `smtp.gmail.com`, porta 587, `starttls` e uma senha de app, não a senha da conta.

**Feeds.** Em `PROMO_FEED_URLS`, liste os RSS que você quer acompanhar. Verifique se o site permite esse uso.

Depois, rode `docker compose up -d`, veja o estado na tela Fontes e envie um teste na tela Alertas.

## O que já foi testado com serviços reais

Em 22/12/2026, com respostas verdadeiras:

- **Banco Central:** câmbio de seis moedas.
- **Travelpayouts:** cerca de 4.800 tarifas em reais, além de busca, calendário, origens alternativas e alertas. A cobertura varia muito: em 6 meses havia 89 idas e voltas de São Paulo a Lisboa e só 3 do Rio.

Seats.aero, Duffel, Telegram e e-mail foram testados só contra serviços simulados. No Seats.aero, confira se as taxas vêm em centavos: compare uma emissão com o site do programa, porque um erro de escala não gera mensagem.
