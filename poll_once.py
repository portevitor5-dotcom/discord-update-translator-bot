"""
Consulta UNICA (polling) aos canais raw e encaminha traduzido.

Feito para rodar no GitHub Actions a cada poucos minutos:
  le mensagens novas (GET /channels/{listen}/messages?after=...)
  -> traduz EN->PT-BR mantendo girias (loot, stash, bunker, trader...)
  -> posta no canal destino (POST /channels/{target}/messages)

Uso local (teste):
  DISCORD_TOKEN=... python poll_once.py
No GitHub Actions o token vem do Secret DISCORD_TOKEN (env var).

Estado (ultimo ID lido por canal) fica em state.json, que o workflow
comita de volta no repositorio a cada execucao.
"""

import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"
STATE_PATH = BASE_DIR / "state.json"
API = "https://discord.com/api/v10"

# --- .env manual (sem dependencias) -------------------------------------
def load_env_file():
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


load_env_file()
TOKEN = os.getenv("DISCORD_TOKEN", "").strip()
TRANSLATE_API_URL = os.getenv("TRANSLATE_API_URL", "https://libretranslate.com").rstrip("/")
TRANSLATE_API_KEY = os.getenv("TRANSLATE_API_KEY", "").strip()

GLOSSARY_KEEP = [
    "loot", "looting", "looted", "stash", "bunker", "bunkers",
    "trader", "traders", "spawn", "spawns", "spawning", "respawn",
    "hitreg", "hit registration", "deploy", "deploying", "deployment",
    "vault", "vaulting", "killstreak", "roster", "wipe", "wipes",
    "raid", "raids", "pvp", "pve", "quest", "quests", "boss", "bosses",
    "grind", "grinding", "farm", "farming", "nerf", "nerfed",
    "buff", "buffed", "patch", "lobby", "kit", "kits",
]

URL_RE = re.compile(r"https?://\S+")
VERSION_RE = re.compile(r"\b\d+\.\d+(?:\.\d+){1,4}(?:-[A-Za-z0-9]+)?\b")
MENTION_RE = re.compile(r"@\S+")


def log(*args):
    print(f"[poll] {' '.join(str(a) for a in args)}", flush=True)


def protect_terms(text):
    placeholders = {}

    def stash(value):
        key = f"\u27e6{len(placeholders)}\u27e7"
        placeholders[key] = value
        return key

    text = URL_RE.sub(lambda m: stash(m.group(0)), text)
    text = VERSION_RE.sub(lambda m: stash(m.group(0)), text)
    text = MENTION_RE.sub(lambda m: stash(m.group(0)), text)
    for word in sorted(set(GLOSSARY_KEEP), key=len, reverse=True):
        pat = re.compile(rf"\b{re.escape(word)}\b", re.IGNORECASE)
        text = pat.sub(lambda m: stash(m.group(0)), text)
    return text, placeholders


def restore_terms(text, placeholders):
    for key, value in placeholders.items():
        text = text.replace(key, value)
    return text


def chunk_text(text, limit=1400):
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


def http_json(method, url, payload=None, headers_extra=None, timeout=30):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bot {TOKEN}")
    req.add_header("User-Agent", "discord-update-translator-poll/1.0")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    for k, v in (headers_extra or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:400] if exc.fp else ""
        if exc.code == 429:
            try:
                retry = float(json.loads(detail).get("retry_after", 2))
            except Exception:
                retry = 2.0
            log(f"rate limit 429, aguardando {retry}s...")
            time.sleep(retry)
            return http_json(method, url, payload, headers_extra, timeout)
        raise RuntimeError(f"HTTP {exc.code} em {method} {url}: {detail}") from exc


def _http_error_detail(exc):
    try:
        return exc.read().decode("utf-8", "replace")[:300]
    except Exception:
        return ""


def translate_chunk_libre(text):
    headers = {"Content-Type": "application/json"}
    if TRANSLATE_API_KEY:
        headers["X-Api-Key"] = TRANSLATE_API_KEY
    payload = {"q": text, "source": "en", "target": "pt", "format": "text"}
    if TRANSLATE_API_KEY:
        payload["api_key"] = TRANSLATE_API_KEY
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{TRANSLATE_API_URL}/translate", data=data, method="POST", headers=headers
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            result = json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        # libretranslate.com sem chave retorna 400 "Visit portal.libretranslate.com..."
        raise RuntimeError(f"HTTP {exc.code}: {_http_error_detail(exc)}") from exc
    translated = result.get("translatedText")
    if not translated:
        raise RuntimeError(f"resposta inesperada do tradutor: {str(result)[:200]}")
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


def translate_chunk_mymemory(text):
    """Reserva gratuita sem chave (api.mymemory.translated.net).

    Necessario porque o libretranslate.com passou a exigir chave paga;
    sem isto o bot postava o texto ORIGINAL em ingles como fallback.
    """
    parts = []
    for sub in _subchunk(text):
        qs = urllib.parse.urlencode({"q": sub, "langpair": "en|pt-BR"})
        url = f"https://api.mymemory.translated.net/get?{qs}"
        try:
            with urllib.request.urlopen(url, timeout=25) as resp:
                result = json.loads(resp.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as exc:
            raise RuntimeError(
                f"MyMemory HTTP {exc.code}: {_http_error_detail(exc)}"
            ) from exc
        data = result.get("responseData") or {}
        translated = (data.get("translatedText") or "").strip()
        if (
            result.get("quotaFinished")
            or str(result.get("responseStatus")) != "200"
            or not translated
            or "MYMEMORY WARNING" in translated.upper()
            or "QUOTA" in translated.upper()
        ):
            raise RuntimeError(f"MyMemory recusou o trecho: {str(result)[:250]}")
        parts.append(translated)
    return " ".join(parts)


def _missing_placeholders(translated, expected_keys):
    if not expected_keys:
        return []
    return [k for k in expected_keys if k not in translated]


def translate_chunk(text, expected_keys=None):
    # Se o tradutor DO LOCAL (LibreTranslate) comer/mutilar um placeholder
    # (versao, mencao, URL, giria protegida), aquela saida esta quebrada:
    # rejeita e tenta o proximo provedor em vez de postar texto sem o termo.
    try:
        translated = translate_chunk_libre(text)
        missing = _missing_placeholders(translated, expected_keys)
        if missing:
            raise RuntimeError(f"LibreTranslate perdeu placeholders {missing}")
        return translated
    except Exception as exc:
        log(f"AVISO: LibreTranslate falhou ({exc}); tentando MyMemory (gratuito, sem chave)...")
        translated = translate_chunk_mymemory(text)
        missing = _missing_placeholders(translated, expected_keys)
        if missing:
            raise RuntimeError(f"MyMemory perdeu placeholders {missing}")
        return translated


def translate_text(text):
    protected, placeholders = protect_terms(text)
    parts = []
    for chunk in chunk_text(protected):
        chunk = chunk.strip()
        expected_keys = [k for k in placeholders if k in chunk]
        try:
            parts.append(translate_chunk(chunk, expected_keys))
        except Exception as exc:
            log(f"AVISO: traducao falhou ({exc}); mantendo original neste trecho.")
            parts.append(chunk)
    return restore_terms("\n".join(parts), placeholders)


def load_config():
    data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    entries = []
    for e in data.get("games", []):
        if not e.get("enabled", True):
            continue
        listen_id = str(e.get("listen_channel_id", "")).strip()
        target_id = str(e.get("target_channel_id", "")).strip()
        if not listen_id.isdigit() or not target_id.isdigit():
            log(f"AVISO: entrada '{e.get('name')}' sem IDs validos, ignorada.")
            continue
        entries.append(
            {
                "name": e.get("name", "?"),
                "label": e.get("label", e.get("name", "?")),
                "mode": (e.get("mode") or "follow").lower(),
                "only_webhooks": bool(e.get("only_webhooks", True)),
                # "delete_original": true (so faz sentido com listen == target):
                # depois de postar a traducao, apaga o original EN do webhook
                # no mesmo canal. Exige permissao Manage Messages do bot.
                "delete_original": bool(e.get("delete_original", False)),
                "listen_channel_id": listen_id,
                "target_channel_id": target_id,
            }
        )
    return data, entries


def load_state():
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text(encoding="utf-8")).get("channels", {})
        except Exception:
            return {}
    return {}


def save_state(state):
    STATE_PATH.write_text(
        json.dumps({"channels": state}, indent=2), encoding="utf-8"
    )


def fetch_messages(channel_id, after=None, limit=100):
    qs = urllib.parse.urlencode(
        {"limit": limit, **({"after": after} if after else {})}
    )
    msgs = http_json("GET", f"{API}/channels/{channel_id}/messages?{qs}")
    return msgs if isinstance(msgs, list) else []


def send_message(channel_id, content):
    return http_json(
        "POST",
        f"{API}/channels/{channel_id}/messages",
        {"content": content, "allowed_mentions": {"parse": []}},
    )


def delete_message(channel_id, message_id):
    return http_json(
        "DELETE", f"{API}/channels/{channel_id}/messages/{message_id}"
    )


def http_raw(method, url, data_bytes, content_type, timeout=60):
    req = urllib.request.Request(url, data=data_bytes, method=method)
    req.add_header("Authorization", f"Bot {TOKEN}")
    req.add_header("User-Agent", "discord-update-translator-poll/1.0")
    req.add_header("Content-Type", content_type)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:400] if exc.fp else ""
        if exc.code == 429:
            try:
                retry = float(json.loads(detail).get("retry_after", 2))
            except Exception:
                retry = 2.0
            log(f"rate limit 429, aguardando {retry}s...")
            time.sleep(retry)
            return http_raw(method, url, data_bytes, content_type, timeout)
        raise RuntimeError(f"HTTP {exc.code} em {method} {url}: {detail}") from exc


def build_multipart(content, files):
    """files: lista de (filename, bytes, content_type|None)."""
    boundary = "----poll" + secrets.token_hex(12)
    payload = {
        "content": content,
        "allowed_mentions": {"parse": []},
        "attachments": [
            {"id": i, "filename": fn} for i, (fn, _data, _ct) in enumerate(files)
        ],
    }
    chunks = [
        (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="payload_json"\r\n'
            "Content-Type: application/json\r\n\r\n"
        ).encode("utf-8")
        + json.dumps(payload).encode("utf-8")
        + b"\r\n"
    ]
    for i, (fn, data, ctype) in enumerate(files):
        chunks.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="files[{i}]"; filename="{fn}"\r\n'
                f"Content-Type: {ctype or 'application/octet-stream'}\r\n\r\n"
            ).encode("utf-8")
            + data
            + b"\r\n"
        )
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def send_message_with_files(channel_id, content, files):
    body, ctype = build_multipart(content, files)
    return http_raw(
        "POST", f"{API}/channels/{channel_id}/messages", body, ctype, timeout=60
    )


def download_attachment(url, limit=8 * 1024 * 1024):
    """Baixa o anexo p/ repostar junto da traducao. None se falhar/grande demais.

    Necessario no modo delete_original: se so colassemos o link do CDN e
    depois apagassemos o original, o video/anexo poderia sumir junto.
    """
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": "discord-update-translator-poll/1.0"}
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = resp.read(limit + 1)
        if len(data) > limit:
            log(f"AVISO: anexo grande demais p/ repostar ({len(data)}+ bytes); usando link.")
            return None
        return data
    except Exception as exc:
        log(f"AVISO: falha ao baixar anexo ({exc}); usando link.")
        return None


def safe_filename(att):
    name = att.get("filename") or Path(urllib.parse.urlparse(att.get("url", "")).path).name
    name = re.sub(r'[\r\n"]', "_", name).strip() or "attachment"
    return name


def message_plain_text(msg):
    parts = []
    if (msg.get("content") or "").strip():
        parts.append(msg["content"].strip())
    for emb in msg.get("embeds", []) or []:
        for piece in (emb.get("title"), emb.get("description")):
            if piece:
                parts.append(piece.strip())
    return "\n".join(parts).strip()


def main():
    if not TOKEN or TOKEN == "COLE_SEU_TOKEN_AQUI":
        print(
            "ERRO: DISCORD_TOKEN vazio. Local: preencha o .env. "
            "GitHub Actions: cadastre o Secret DISCORD_TOKEN.",
            file=sys.stderr,
        )
        return 1
    if not CONFIG_PATH.exists():
        print("ERRO: config.json nao encontrado.", file=sys.stderr)
        return 1

    config, entries = load_config()

    # Valida o token primeiro (util para testar a credencial isoladamente)
    me = http_json("GET", f"{API}/users/@me")
    bot_id = str(me.get("id", ""))
    log(f"logado como {me.get('username')} (id={bot_id})")

    if not entries:
        log("nenhuma entrada valida em config.json; nada a fazer.")
        return 0
    skip_backlog = bool(config.get("skip_backlog_on_start", True))
    state = load_state()

    for entry in entries:
        listen_id = entry["listen_channel_id"]
        last_id = state.get(listen_id)
        if last_id is None:
            if skip_backlog:
                latest = fetch_messages(listen_id, limit=1)
                state[listen_id] = str(latest[0]["id"]) if latest else "0"
                save_state(state)
                log(f"[{entry['name']}] baseline salva (sem repostar historico).")
                continue
            last_id = "0"
            state[listen_id] = "0"

        msgs = fetch_messages(listen_id, after=last_id, limit=100)
        msgs.sort(key=lambda m: int(m["id"]))
        if msgs:
            log(f"[{entry['name']}] {len(msgs)} mensagem(ns) nova(s).")
        for msg in msgs:
            msg_id = str(msg["id"])
            author = msg.get("author", {}) or {}
            if str(author.get("id", "")) == bot_id:
                state[listen_id] = msg_id
                continue
            if entry["mode"] == "follow" and entry["only_webhooks"] and not msg.get("webhook_id"):
                state[listen_id] = msg_id
                continue

            text = message_plain_text(msg)
            attachments = msg.get("attachments", []) or []
            if not text and not attachments:
                state[listen_id] = msg_id
                continue

            translated = translate_text(text) if text else ""
            header = f"**📃 {entry['label']} — novo post traduzido**"
            body = f"{header}\n{translated}".strip() if translated else header
            # Anexos: baixa e reposta o arquivo junto (ate 8 MiB); o que nao
            # der vai como link no texto, como antes.
            files, extra_links = [], []
            for att in attachments:
                url = att.get("url")
                if not url:
                    continue
                data = download_attachment(url)
                if data is not None:
                    files.append(
                        (safe_filename(att), data, att.get("content_type"))
                    )
                else:
                    extra_links.append(url)
            if extra_links:
                body += "\n" + "\n".join(extra_links)

            for i, part in enumerate(chunk_text(body, limit=1950)):
                if i == 0 and files:
                    send_message_with_files(entry["target_channel_id"], part, files)
                else:
                    send_message(entry["target_channel_id"], part)
                time.sleep(1)
            log(f"[{entry['name']}] encaminhado msg {msg_id} -> canal {entry['target_channel_id']}")

            # Modo "delete_original" (listen == target): publica a traducao e
            # apaga o original EN do webhook no mesmo canal, deixando so o PT.
            # Falha aqui (ex.: sem permissao Manage Messages) NAO pode travar a
            # fila: so registra o aviso e segue (o estado avanca igual).
            if (
                entry["delete_original"]
                and entry["listen_channel_id"] == entry["target_channel_id"]
                and msg.get("webhook_id")
            ):
                try:
                    delete_message(listen_id, msg_id)
                    log(f"[{entry['name']}] original em ingles apagado (msg {msg_id}).")
                except Exception as exc:
                    log(
                        f"AVISO: nao consegui apagar o original {msg_id} ({exc}). "
                        "Confira se o cargo do bot tem a permissao "
                        "'Gerenciar Mensagens' (Manage Messages) no servidor/canal."
                    )
            state[listen_id] = msg_id
            save_state(state)
    save_state(state)
    log("poll concluido.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
