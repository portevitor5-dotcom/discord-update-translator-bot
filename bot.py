"""
Bot tradutor de update logs (Discord) — 24/7, token gratuito.

Arquitetura (modo "follow", recomendado):
  Canal de ANUNCIOS do jogo (ex.: State of Anarchy #update-log)
    -> botao "Seguir" nativo do Discord
    -> canal de ANUNCIOS "raw" no SEU servidor (ex.: #soa-updates-raw)
    -> ESTE BOT le os posts que chegam la, traduz EN->PT-BR
       preservando girias de jogos (loot, stash, bunker, trader...)
    -> posta traduzido no canal de TEXTO final (ex.: #update-logs-state)

O bot so precisa estar no SEU servidor (onde voce e admin).
Ele NAO precisa estar no servidor do jogo.

Modo alternativo ("direct"): se os admins do servidor do jogo
convidarem o bot para la, ele le o canal de origem diretamente.
Veja config.example.json e o README.md.
"""

import asyncio
import json
import os
import re
import sys
from pathlib import Path

import discord
from discord.ext import commands

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = Path(os.getenv("CONFIG_PATH", BASE_DIR / "config.json"))
STATE_PATH = BASE_DIR / "state.json"

try:
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env")
except Exception:
    pass  # sem python-dotenv: usa variaveis de ambiente do sistema

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "").strip()
TRANSLATE_API_URL = os.getenv("TRANSLATE_API_URL", "https://libretranslate.com").rstrip("/")
TRANSLATE_API_KEY = os.getenv("TRANSLATE_API_KEY", "").strip()

# Girias / termos de jogos que NUNCA sao traduzidos (mantidos como no original)
GLOSSARY_KEEP = [
    "loot", "looting", "looted",
    "stash",
    "bunker", "bunkers",
    "trader", "traders",
    "spawn", "spawns", "spawning", "respawn",
    "hitreg", "hit registration",
    "deploy", "deploying", "deployment",
    "vault", "vaulting",
    "killstreak",
    "roster",
    "wipe", "wipes",
    "raid", "raids",
    "pvp", "pve",
    "quest", "quests",
    "boss", "bosses",
    "grind", "grinding", "farm", "farming",
    "nerf", "nerfed", "buff", "buffed",
    "patch",
    "lobby",
    "extract", "extraction", "extraction shooter",
    "kit", "kits",
    "base",  # bases de jogador (manteremos via glossario; traduzir so se fizer sentido)
]

# remove "base" (palavra comum demais em ingles) para nao bloquear traducoes boas
GLOSSARY_KEEP = [w for w in GLOSSARY_KEEP if w != "base"]

URL_RE = re.compile(r"https?://\S+")
VERSION_RE = re.compile(r"\b\d+\.\d+(?:\.\d+){1,4}(?:-[A-Za-z0-9]+)?\b")
MENTION_RE = re.compile(r"@\S+")


def log(*args):
    print(f"[bot] {' '.join(str(a) for a in args)}", flush=True)


def load_config():
    if not CONFIG_PATH.exists():
        print(f"ERRO: config.json nao encontrado em {CONFIG_PATH}", file=sys.stderr)
        print("Copie config.example.json para config.json e preencha os IDs.", file=sys.stderr)
        sys.exit(1)
    data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    entries = {}
    for e in data.get("games", []):
        if not e.get("enabled", True):
            continue
        listen_id = str(e.get("listen_channel_id", "")).strip()
        target_id = str(e.get("target_channel_id", "")).strip()
        if not listen_id.isdigit() or not target_id.isdigit():
            log(f"AVISO: entrada '{e.get('name')}' com IDs invalidos, ignorada.")
            continue
        entries[int(listen_id)] = {
            "name": e.get("name", "?"),
            "label": e.get("label", e.get("name", "?")),
            "mode": (e.get("mode") or "follow").lower(),
            "only_webhooks": bool(e.get("only_webhooks", True)),
            # delete_original (listen == target): apos postar a traducao,
            # apaga o original EN do webhook. Exige Manage Messages do bot.
            "delete_original": bool(e.get("delete_original", False)),
            "target_channel_id": int(target_id),
        }
    return data, entries


def load_state():
    if STATE_PATH.exists():
        try:
            return set(json.loads(STATE_PATH.read_text(encoding="utf-8")).get("seen", []))
        except Exception:
            return set()
    return set()


def save_state(seen):
    keep = list(seen)[-1000:]
    STATE_PATH.write_text(json.dumps({"seen": keep}), encoding="utf-8")


def protect_terms(text):
    """Troca girias/URLs/versoes por placeholders antes de traduzir."""
    placeholders = {}

    def stash(value):
        key = f"\u27e6{len(placeholders)}\u27e7"  # ⟦0⟧
        placeholders[key] = value
        return key

    # URLs primeiro
    text = URL_RE.sub(lambda m: stash(m.group(0)), text)
    # versoes (ex.: 2.27.107.280, 2.27.107.279-METROFIXES)
    text = VERSION_RE.sub(lambda m: stash(m.group(0)), text)
    # mencoes (@Update Ping etc.) viram texto puro, sem ping no destino
    text = MENTION_RE.sub(lambda m: stash(m.group(0)), text)
    # glossario (palavra inteira, case-insensitive)
    for word in sorted(set(GLOSSARY_KEEP), key=len, reverse=True):
        pat = re.compile(rf"\b{re.escape(word)}\b", re.IGNORECASE)
        text = pat.sub(lambda m: stash(m.group(0)), text)
    return text, placeholders


def restore_terms(text, placeholders):
    for key, value in placeholders.items():
        text = text.replace(key, value)
    return text


def chunk_text(text, limit=1400):
    """Quebra o texto em pedacos <= limit respeitando linhas."""
    chunks, current = [], ""
    for line in text.splitlines(True):
        if len(current) + len(line) > limit and current.strip():
            chunks.append(current)
            current = ""
        while len(line) > limit:
            chunks.append(line[:limit])
            line = line[limit:]
        current += line
    if current.strip():
        chunks.append(current)
    return chunks or [text[:limit]]


async def translate_chunk_libre(session, text):
    url = f"{TRANSLATE_API_URL}/translate"
    payload = {"q": text, "source": "en", "target": "pt", "format": "text"}
    headers = {"Content-Type": "application/json"}
    if TRANSLATE_API_KEY:
        headers["X-Api-Key"] = TRANSLATE_API_KEY
        payload["api_key"] = TRANSLATE_API_KEY
    async with session.post(url, json=payload, headers=headers, timeout=25) as resp:
        if resp.status >= 400:
            # libretranslate.com sem chave retorna 400 exigindo chave do portal
            raise RuntimeError(f"HTTP {resp.status}: {(await resp.text())[:300]}")
        data = await resp.json()
    translated = data.get("translatedText")
    if not translated:
        raise RuntimeError(f"resposta inesperada do tradutor: {str(data)[:200]}")
    return translated


def _subchunk(text, limit=450):
    """MyMemory aceita ~500 caracteres por chamada; quebra respeitando linhas."""
    out, cur = [], ""
    for word in text.split(" "):
        piece = (cur + " " + word).strip() if cur else word
        if len(piece) > limit and cur:
            out.append(cur)
            cur = word
        else:
            cur = piece
    if cur:
        out.append(cur)
    return out or [text[:limit]]


async def translate_chunk_mymemory(session, text):
    """Reserva gratuita sem chave (api.mymemory.translated.net)."""
    parts = []
    for sub in _subchunk(text):
        url = "https://api.mymemory.translated.net/get"
        params = {"q": sub, "langpair": "en|pt-BR"}
        async with session.get(url, params=params, timeout=25) as resp:
            if resp.status >= 400:
                raise RuntimeError(f"MyMemory HTTP {resp.status}: {(await resp.text())[:300]}")
            data = await resp.json()
        body = data.get("responseData") or {}
        translated = (body.get("translatedText") or "").strip()
        if (
            data.get("quotaFinished")
            or str(data.get("responseStatus")) != "200"
            or not translated
            or "MYMEMORY WARNING" in translated.upper()
            or "QUOTA" in translated.upper()
        ):
            raise RuntimeError(f"MyMemory recusou o trecho: {str(data)[:250]}")
        parts.append(translated)
    return " ".join(parts)


def _missing_placeholders(translated, expected_keys):
    if not expected_keys:
        return []
    return [k for k in expected_keys if k not in translated]


async def translate_chunk(session, text, expected_keys=None):
    # Saida do tradutor que come/mutila placeholder (versao, mencao, URL,
    # giria) esta quebrada: rejeita e tenta o proximo provedor.
    try:
        translated = await translate_chunk_libre(session, text)
        missing = _missing_placeholders(translated, expected_keys)
        if missing:
            raise RuntimeError(f"LibreTranslate perdeu placeholders {missing}")
        return translated
    except Exception as exc:
        log(f"AVISO: LibreTranslate falhou ({exc}); tentando MyMemory (gratuito, sem chave)...")
        translated = await translate_chunk_mymemory(session, text)
        missing = _missing_placeholders(translated, expected_keys)
        if missing:
            raise RuntimeError(f"MyMemory perdeu placeholders {missing}")
        return translated


async def translate_text(session, text):
    protected, placeholders = protect_terms(text)
    parts = []
    for chunk in chunk_text(protected):
        chunk = chunk.strip()
        expected_keys = [k for k in placeholders if k in chunk]
        try:
            parts.append(await translate_chunk(session, chunk, expected_keys))
        except Exception as exc:
            log(f"AVISO: traducao falhou ({exc}); usando texto original neste trecho.")
            parts.append(chunk)
    return restore_terms("\n".join(parts), placeholders)


def split_for_discord(text, limit=1950):
    return chunk_text(text, limit=limit)


intents = discord.Intents.default()
intents.message_content = True  # PRIVILEGIADO: ligar no Developer Portal (gratis)
intents.guilds = True
intents.messages = True

bot = commands.Bot(command_prefix="?", intents=intents, help_command=None)
CONFIG, ROUTES = load_config()
SEEN = load_state()
SKIP_BACKLOG = bool(CONFIG.get("skip_backlog_on_start", True))


@bot.event
async def on_ready():
    log(f"logado como {bot.user} (id={bot.user.id})")
    log(f"canais escutados: {sorted(ROUTES.keys())}")
    try:
        await bot.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.watching,
                name="update logs traduzidos",
            )
        )
    except Exception:
        pass
    if SKIP_BACKLOG:
        # Marca a mensagem mais recente de cada canal como "ja vista"
        # para nao repostar o historico inteiro ao ligar o bot.
        for channel_id in ROUTES:
            channel = bot.get_channel(channel_id)
            if channel is None:
                try:
                    channel = await bot.fetch_channel(channel_id)
                except Exception as exc:
                    log(f"aviso: canal {channel_id} nao acessivel ({exc})")
                    continue
            try:
                async for msg in channel.history(limit=1):
                    SEEN.add(str(msg.id))
            except Exception as exc:
                log(f"aviso: sem acesso ao historico de {channel_id} ({exc})")
        save_state(SEEN)
        log("backlog marcado como visto (skip_backlog_on_start=true).")


@bot.event
async def on_message(message: discord.Message):
    if message.author.id == bot.user.id:
        return
    entry = ROUTES.get(message.channel.id)
    if entry is None:
        return
    if entry["mode"] == "follow" and entry["only_webhooks"] and not message.webhook_id:
        return  # no modo follow, so interessam posts do webhook do "Seguir canal"
    if str(message.id) in SEEN:
        return

    content = (message.content or "").strip()
    embed_texts = []
    for emb in message.embeds:
        for piece in (emb.title, emb.description):
            if piece:
                embed_texts.append(piece.strip())
    full_text = "\n".join([content, *embed_texts]).strip()
    if not full_text and not message.attachments:
        SEEN.add(str(message.id))
        save_state(SEEN)
        return

    target = bot.get_channel(entry["target_channel_id"])
    if target is None:
        try:
            target = await bot.fetch_channel(entry["target_channel_id"])
        except Exception as exc:
            log(f"ERRO: canal destino {entry['target_channel_id']} inacessivel ({exc})")
            return

    try:
        import aiohttp

        async with aiohttp.ClientSession() as session:
            translated = await translate_text(session, full_text) if full_text else ""

        header = f"**📃 {entry['label']} — novo post traduzido**"
        body = f"{header}\n{translated}".strip() if translated else header

        files, extra_links = [], []
        for att in message.attachments:
            try:
                if att.size <= 8 * 1024 * 1024:  # limite seguro de envio
                    data = await att.read()
                    files.append(discord.File(fp=__import__("io").BytesIO(data), filename=att.filename))
                else:
                    extra_links.append(att.url)
            except Exception as exc:
                log(f"aviso: falha ao baixar anexo {att.filename} ({exc}); enviando link.")
                extra_links.append(att.url)
        if extra_links:
            body += "\n" + "\n".join(extra_links)

        no_pings = discord.AllowedMentions.none()
        parts = split_for_discord(body)
        for i, part in enumerate(parts):
            await target.send(
                content=part,
                files=files if i == 0 else None,
                allowed_mentions=no_pings,
            )
        log(f"encaminhado: '{entry['name']}' msg {message.id} -> #{target.name}")

        # Modo delete_original (listen == target): traducao postada, apaga o
        # original EN do webhook no mesmo canal. Falha (ex.: sem MANAGE
        # MESSAGES) so vira aviso; o ID ja entra em SEEN no finally abaixo.
        if (
            entry.get("delete_original")
            and str(message.channel.id) == str(entry["target_channel_id"])
            and message.webhook_id
        ):
            try:
                await message.delete()
                log(f"original em ingles apagado (msg {message.id}).")
            except Exception as exc:
                log(
                    f"AVISO: nao consegui apagar o original {message.id} ({exc}). "
                    "Confira se o bot tem 'Gerenciar Mensagens' no servidor/canal."
                )
    except Exception as exc:
        log(f"ERRO ao encaminhar msg {message.id} ({entry['name']}): {exc}")
    finally:
        SEEN.add(str(message.id))
        save_state(SEEN)


@bot.command(name="ping")
async def _ping(ctx):
    if ctx.author.guild_permissions.administrator:
        await ctx.send("pong! bot de traducao de updates online ✅")


if __name__ == "__main__":
    if not DISCORD_TOKEN:
        print("ERRO: DISCORD_TOKEN vazio. Preencha o arquivo .env (veja .env.example).", file=sys.stderr)
        sys.exit(1)
    bot.run(DISCORD_TOKEN)
