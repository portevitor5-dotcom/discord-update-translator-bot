# Discord Update Translator Bot (token gratuito, 24/7)

Encaminha posts de canais de **anúncios** de jogos (ex.: State of Anarchy
`#update-log` e `#👁teasers`) para o seu servidor **Grupo dos guris**,
**traduzindo EN → PT-BR** e mantendo as gírias de jogos
(**loot, stash, bunker, trader, spawn, hitreg, deploy, vault, killstreak…**).

## Resposta rápida: OpenCode mantém isso com o PC desligado?

**Não.** O OpenCode roda **localmente no seu PC** (serviço local + seu navegador
com a extensão do browse). Agendamentos/automações do OpenCode também executam
nessa máquina. Com o PC desligado ou em suspensão:

- o OpenCode não roda nada;
- o browse não tem navegador para controlar;
- nenhuma mensagem nova é lida/traduzida/enviada.

Para funcionar **24/7 com o PC desligado**, o trabalho tem que rodar **fora do
seu PC** — por isso este bot (que roda num servidor gratuito na nuvem, ver
"Hosting 24/7 gratuito" abaixo). O token do Discord é gratuito; quem mantém o
bot online é a hospedagem gratuita.

## Como funciona (e por que precisa de um canal "raw")

O recurso **"Seguir este canal"** do Discord só permite seguir um canal de
**anúncios** de origem para um canal de **anúncios** de destino, e entrega as
mensagens **no idioma original** (sem tradução).

Seus canais finais (`#update-logs-state` e `#leaks-do-state`) são canais de
**texto**, então o caminho que funciona é:

```
State of Anarchy #📃update-log  (anúncios, servidor do jogo)
        │  Seguir (nativo)
        ▼
#soa-updates-raw                (anúncios, Grupo dos guris)  ← posts originais chegam aqui
        │  este bot lê, traduz PT-BR mantendo gírias
        ▼
#update-logs-state              (texto, Grupo dos guris)     ← posts traduzidos

State of Anarchy #👁teasers     (anúncios, servidor do jogo)
        │  Seguir (nativo)
        ▼
#soa-leaks-raw                  (anúncios, Grupo dos guris)
        │  este bot traduz (legenda + anexos/vídeos)
        ▼
#leaks-do-state                 (texto, Grupo dos guris)
```

O bot só precisa estar **no seu servidor** (onde você é admin). Ele **não**
precisa entrar no servidor do jogo.

## Passo a passo (feito por você, uma única vez)

### 1) Criar os canais "raw" de anúncios no Grupo dos guris

No seu servidor: botão direito na categoria → **Criar canal** → tipo
**Canal de anúncios**. Crie:

- `#soa-updates-raw`
- `#soa-leaks-raw`

### 2) Seguir os canais de origem

1. Abra `#📃update-log` no servidor **State of Anarchy** → botão **Seguir**
   (no topo do canal).
2. Em **Enviar para**, escolha **Grupo dos guris** e selecione o canal
   **`#soa-updates-raw`** → **Seguir**.
3. Repita para `#👁teasers` → **`#soa-leaks-raw`**.

Depois dá para gerenciar em: Configurações do Servidor → Integrações →
Canais Seguidos.

### 3) Criar o bot (token 100% gratuito, fica com você)

1. Acesse https://discord.com/developers/applications e faça login.
2. **New Application** → nome (ex.: `UpdateTranslator`) → Create.
3. Menu **Bot** → **Add Bot** → **Reset Token** → copie o token.
   - ⚠️ Nunca cole o token em chat/GitHub. Ele vai só no arquivo `.env` local.
   - Se vazar um dia: volte aqui e faça **Reset Token** de novo.
4. No mesmo menu **Bot**, em **Privileged Gateway Intents**, ligue
   **MESSAGE CONTENT INTENT** (gratuito; necessário para ler o conteúdo
   dos posts seguidos).
5. Menu **OAuth2 → URL Generator**:
   - Scopes: **bot**
   - Bot Permissions: **View Channels**, **Read Message History**,
     **Send Messages**, **Embed Links**, **Attach Files**
   - Abra a URL gerada e adicione o bot **somente no Grupo dos guris**.

### 3b) Links do Developer Portal (o que preencher em General Information)

| Campo | O que colocar | Por quê |
|---|---|---|
| **URL de endpoint de interações** | **Deixar em branco** | Este bot usa o **gateway** (`commands.Bot` + `?ping` em `bot.py`), não interações via HTTP. Se preencher, o Discord vai validar esse endereço (assinatura/PING) e a app quebra. Só preencha se um dia converter o app para o modo HTTP/interactions-only. |
| **URL de verificação de cargos vinculados** | **Deixar em branco** | Este bot não usa *Linked Roles*. Só preencha se ele um dia oferecer cargos vinculados com verificação OAuth2. |
| **URL dos termos de serviço** | `https://portevitor5-dotcom.github.io/discord-update-translator-bot/terms-of-service.html` | Já publicada via GitHub Pages (fonte: raiz do repo). |
| **URL da política de privacidade** | `https://portevitor5-dotcom.github.io/discord-update-translator-bot/privacy-policy.html` | Já publicada via GitHub Pages (fonte: raiz do repo). |

As páginas estão em `docs/` (index, termos e privacidade, já adaptadas
ao que este bot realmente faz: lê só os canais configurados, traduz via
LibreTranslate, não pinga menções, guarda só IDs de mensagens vistos) e
publicadas na raiz do repositório via GitHub Pages (contato:
`portevitor5@gmail.com`). Não use o domínio de exemplo do Discord
(`my-cool-app.com`): é só placeholder e não existe.

### 4) Pegar os IDs e preencher a configuração

No Discord do PC: **Configurações do Usuário → Avançado → Modo Desenvolvedor**
(ON). Depois, botão direito no canal → **Copiar ID**.

IDs que você já tem (canais finais):

| Canal final | ID |
|---|---|
| Grupo dos guris (guild) | `1493420589552111756` |
| `#update-logs-state` | `1580644587297575013` |
| `#leaks-do-state` | `1580644345831358604` |

IDs de origem (para o passo "Seguir", não vão no bot):

| Origem | Guild | Canal |
|---|---|---|
| State of Anarchy `#📃update-log` | `1546877198114492466` | `1550311959545516072` |
| State of Anarchy `#👁teasers` | `1546877198114492466` | `1554573777294069882` |

Preencha no `config.json` (copie de `config.example.json`) o
`listen_channel_id` de cada entrada com o **ID do canal raw** criado no
passo 1 (`#soa-updates-raw` / `#soa-leaks-raw`). Os `target_channel_id`
já estão preenchidos acima.

### 5) Testar localmente (antes de colocar 24/7)

Requer Python 3.10+:

```bash
cd discord-update-translator-bot
cp .env.example .env        # Windows: copy .env.example .env
# edite .env e cole o DISCORD_TOKEN
cp config.example.json config.json
# edite config.json com os IDs dos canais raw
pip install -r requirements.txt
python bot.py
```

Deve aparecer `logado como UpdateTranslator#...`. Faça um post de teste no
canal raw (ou aguarde um post novo seguido) e veja a tradução no canal final.
Comando no Discord (só admin): `?ping`.

> Na primeira subida, `skip_backlog_on_start=true` marca o post mais recente
> de cada canal raw como "já visto" para não repostar o histórico inteiro.

## Hosting 24/7 gratuito (para funcionar com o PC desligado)

O bot precisa de conexão permanente (gateway do Discord). Opções:

1. **Oracle Cloud Always Free (recomendado, realmente 24/7 grátis)**
   - Conta grátis em cloud.oracle.com → criar VM **Always Free**
     (ARM `VM.Standard.A1.Flex` 2 OCPU/12 GB ou Micro x86).
   - SSH na VM, instale Python 3, `git clone`/copie esta pasta, crie
     `.env`/`config.json`, `pip install -r requirements.txt`.
   - Rode como serviço (systemd) para reiniciar sozinho se cair:

     ```ini
     # /etc/systemd/system/update-translator.service
     [Unit]
     Description=Discord Update Translator Bot
     After=network.target
     [Service]
     WorkingDirectory=/opt/discord-update-translator-bot
     ExecStart=/usr/bin/python3 bot.py
     Restart=always
     [Install]
     WantedBy=multi-user.target
     ```

     Depois: `sudo systemctl enable --now update-translator` e
     `sudo journalctl -u update-translator -f` para ver logs.

2. **Fly.io / Railway / Koyeb** — têm planos/credits gratuitos limitados que
   podem expirar ou pedir cartão; confira as condições atuais antes.
3. **Render free** — o serviço "dorme" após ~15 min sem tráfego; bot de
   gateway tende a cair. Não recomendado para 24/7.
4. **Seu PC / Raspberry Pi** — funciona, mas **não** atende "PC desligado".
5. **GitHub Actions** — não serve: jobs têm limite de horas e não mantêm
   gateway permanente.

## Adicionar mais jogos/canais

Para cada novo jogo:

1. Se o canal de updates dele for de **anúncios**, use **Seguir** para um
   novo canal raw de anúncios no seu servidor (um raw por jogo/canal, ou
   reuse um raw e diferencie pelo nome do webhook).
2. Adicione uma entrada em `games` no `config.json`:
   `listen_channel_id` = raw novo, `target_channel_id` = canal final.
3. Reinicie o bot.

Se o canal do jogo for de **texto** (não anúncios), o "Seguir" não existe.
Nesse caso só há duas saídas honestas:

- os admins daquele servidor convidarem o bot para lá (modo `direct`:
  `mode: "direct"`, `only_webhooks: false`, `listen_channel_id` = canal de
  origem no servidor do jogo); ou
- acompanhar manualmente / pelo canal oficial de anúncios do jogo (se houver).

Automatizar com **token de usuário (self-bot)** viola os Termos do Discord e
risca banimento da conta — este projeto **não** faz isso.

## Tradução e gírias

- Padrão: LibreTranslate (`TRANSLATE_API_URL` no `.env`) — mas atenção: o
  `libretranslate.com` **não traduz mais sem chave** (exige chave paga do
  portal). Sem chave funcionando, o bot cai automaticamente para o
  **MyMemory gratuito** (`api.mymemory.translated.net`, `en|pt-BR`, sem
  chave; serve para o volume baixo de anúncios). Para uso pesado, suba sua
  própria instância gratuita (Docker `libretranslate/libretranslate`) e
  aponte `TRANSLATE_API_URL` para ela — aí não precisa de chave nenhuma.
- Antes de traduzir, o bot **protege** (troca por placeholders e restaura
  depois): URLs, números de versão, menções e a lista `GLOSSARY_KEEP` em
  `bot.py` — loot, stash, bunker, trader, spawn, hitreg, deploy, vault,
  killstreak, roster, wipe, raid, PvP/PvE, quest, boss, grind, farm, nerf,
  buff, patch, lobby, extraction etc. Edite a lista como quiser.
- Se o tradutor falhar num trecho, o bot posta o original naquele trecho e
  registra o aviso no log (nada fica travando a fila).
- Menções são sempre enviadas com `allowed_mentions` desligado no destino
  (sem pingar cargos/usuários do servidor de origem).

## Problemas comuns

- **Bot online mas ignora posts**: MESSAGE CONTENT INTENT desligado no
  portal, `listen_channel_id` errado, ou o raw não é o canal para onde o
  "Seguir" está apontando. Confira também se o post veio via webhook
  (`only_webhooks: true` no modo follow).
- **Bot não enxerga o canal raw/canale final**: permissões do cargo do bot
  no servidor (Ver canal / Ler histórico / Enviar mensagens).
- **Original em inglês continua no canal (modo `delete_original`)**: esse
  modo apaga o post do Seguir depois de publicar a tradução, mas exige a
  permissão **Gerenciar Mensagens** do bot. Sem ela, o log mostra o aviso
  e o original fica. O anexo/vídeo é re-enviado junto da tradução
  (até 8 MiB) antes de apagar, para não sumir com o link.
- **Tradução não acontece**: veja o log do poll/workflow. O `libretranslate.com`
  sem chave retorna erro (exige chave paga); o bot então tenta o MyMemory
  gratuito. Se os dois falharem, o trecho vai no original com aviso no log.
  Para garantir, suba uma instância própria do LibreTranslate (Docker) e
  aponte `TRANSLATE_API_URL` para ela.
- **Token vazou**: Developer Portal → Bot → **Reset Token** imediatamente.

## Estrutura

```
bot.py               # o bot (gateway, traducao, encaminhamento, dedup)
config.example.json  # modelo de configuracao (copie para config.json)
.env.example         # modelo de segredos (copie para .env)
requirements.txt
state.json           # criado em runtime (IDs ja encaminhados) - nao versionar
```
