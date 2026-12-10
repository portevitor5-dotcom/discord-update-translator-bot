# Modo GitHub Actions (24/7 grátis, sem aparelho ligado, sem cartão)

O bot gateway (`bot.py`) precisa de um servidor sempre ligado. **Sem** servidor
grátis com cartão, a alternativa é o **polling**: de tempos em tempos um
script roda no GitHub, busca mensagens novas no canal raw via API do Discord,
traduz e posta no canal final. Atraso típico: ~10–20 min (o agendamento do
GitHub pode atrasar) — ok para update log.

## 1) Criar o repositório

1. Crie um repositório **público** no GitHub (grátis e Actions sem limite de
   minutos para repos públicos; o código não tem segredo nenhum).
2. Suba o conteúdo desta pasta (`bot.py`, `poll_once.py`, `config.json`,
   `config.example.json`, `requirements.txt`, `README.md`, pasta `.github/`,
   pasta `deploy/` se quiser).
   - **Nunca** suba `.env`, `state.json` (pode ir, não tem segredo, mas o
     workflow recria), nem a pasta `.ssh/`.
3. Methodo simples pelo site: **Add file → Upload files** arrastando os
   arquivos (mantendo a pasta `.github/workflows/`).

## 2) Cadastrar o token como Secret (nunca no código/chat)

1. Abra o token em discord.com/developers/applications → seu app → **Bot →
   Redefinir token → Copiar**
2. No GitHub: repositório → **Settings → Secrets and variables → Actions →
   New repository secret**
3. Nome: `DISCORD_TOKEN` — Valor: cole o token — **Add secret**

## 3) Ligar e testar

1. Aba **Actions** → workflow **“Poll Discord updates translator”**
2. **Run workflow** (manual, 1ª vez) e acompanhe o log:
   - 1ª execução só salva a baseline (não reposta histórico)
   - Depois, a cada 10 min busca posts novos nos canais raw
3. O workflow comita o `state.json` de volta no repo (é assim que ele lembra
   onde parou entre execuções).

## 4) Pré-requisitos no Discord (iguais ao modo bot)

- Servidor **Community** habilitado no Grupo dos guris
- Canais de anúncios raw `#soa-updates-raw` / `#soa-leaks-raw`
- **Seguir** `#📃update-log` → `#soa-updates-raw` e `#👁teasers` →
  `#soa-leaks-raw`
- **Intents**: em polling via REST o Message Content Intent **não** é
  necessário (a leitura é pela API HTTP), mas pode deixar ligado.
- IDs dos canais raw preenchidos no `config.json`
  (`listen_channel_id`), destinos já preenchidos:
  `#update-logs-state` = `1580644587297575013`,
  `#leaks-do-state` = `1580644345831358604`.

## Limites honestos

- Não é tempo real: posts aparecem com atraso de minutos.
- Agendamentos do GitHub podem atrasar ou ser pulados em horários de pico.
- Se o repositório ficar 60 dias sem atividade, o GitHub desativa o
  agendamento (os commits de `state.json` mantêm atividade enquanto houver
  posts novos; se ficar muito tempo sem post, rode o workflow manual 1x).
- A tradução usa a instância pública do LibreTranslate (grátis, pode ter
  limite/falha ocasional — nesses trechos o script posta o original e loga o
  aviso, sem travar).

## Alternar depois para gateway 24/7

Quando conseguir um servidor 24/7 (VM gratuita etc.), basta rodar o `bot.py`
normal (tempo real) e desligar este workflow.
