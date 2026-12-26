from __future__ import annotations

import io
import ipaddress
import json
import os
import re
import socket
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from uuid import uuid4

from providers.llm import candidate_providers_for, _provider_credentials

MAX_TEXT_CHARS = 30_000
MAX_URL_BYTES = 2 * 1024 * 1024  # 2 MB HTML máximo
MAX_PDF_BYTES = 15 * 1024 * 1024  # 15 MB PDF máximo
MAX_AUDIO_BYTES = 25 * 1024 * 1024  # 25 MB audio máximo
MAX_PDF_PAGES = 60
MAX_REDIRECTS = 3

BLOCKED_HOSTNAMES = {"localhost", "0.0.0.0", "metadata.google.internal"}


class SourceError(ValueError):
    """Error controlado y legible al procesar una fuente de entrada."""


def _normalize_whitespace(text: str) -> str:
    lines = [re.sub(r"[ \t\r\f\v]+", " ", ln).strip() for ln in text.splitlines()]
    compact = "\n".join(ln for ln in lines if ln)
    return compact[:MAX_TEXT_CHARS].strip()


def _is_ip_safe(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return bool(ip.is_global) and not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_public_url(raw_url: str) -> str:
    """Bloquea esquemas no HTTP(S), credenciales, hosts locales y cualquier IP no pública."""
    url = raw_url.strip()
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise SourceError("Solo se admiten enlaces http:// o https://.")
    if parsed.username or parsed.password:
        raise SourceError("El enlace no puede incluir usuario ni contraseña.")
    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise SourceError("Enlace inválido: falta el dominio.")
    if (
        hostname in BLOCKED_HOSTNAMES
        or hostname.endswith(".localhost")
        or hostname.endswith(".local")
        or hostname.endswith(".internal")
    ):
        raise SourceError("Por seguridad no se pueden descargar direcciones locales ni de red interna.")

    # Si es literal IP, validarla directamente antes de DNS
    parsed_ip: ipaddress.IPv4Address | ipaddress.IPv6Address | None = None
    try:
        parsed_ip = ipaddress.ip_address(hostname)
    except ValueError:
        parsed_ip = None

    if parsed_ip is not None:
        if not _is_ip_safe(hostname):
            raise SourceError("Por seguridad no se permiten direcciones IP locales o privadas.")
        return url

    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise SourceError(f"No se pudo resolver el dominio '{hostname}'.") from exc

    if not infos:
        raise SourceError("El dominio no devolvió ninguna dirección válida.")

    for info in infos:
        sockaddr = info[4]
        resolved_ip = str(sockaddr[0])
        if not _is_ip_safe(resolved_ip):
            raise SourceError(
                "Por seguridad se bloqueó el enlace porque apunta a una red local o privada."
            )
    return url


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, max_redirects: int = MAX_REDIRECTS) -> None:
        self._count = 0
        self._max = max_redirects

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self._count += 1
        if self._count > self._max:
            raise SourceError("El enlace hizo demasiadas redirecciones.")
        absolute = urllib.parse.urljoin(req.full_url, newurl)
        validate_public_url(absolute)
        return super().redirect_request(req, fp, code, msg, headers, absolute)


class _TextExtractorHTMLParser(HTMLParser):
    _SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "aside", "iframe"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._in_title = False
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS:
            self._skip_depth += 1
            return
        if t == "title" and self._skip_depth == 0:
            self._in_title = True
        if t in ("p", "br", "div", "li", "h1", "h2", "h3", "h4", "article", "section", "tr"):
            self.text_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
        elif t == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        cleaned = data.strip()
        if not cleaned:
            return
        if self._in_title:
            self.title_parts.append(cleaned)
        else:
            self.text_parts.append(cleaned)


def _http_fetch_url_bytes(url: str, timeout: float = 10.0) -> tuple[bytes, str, str]:
    opener = urllib.request.build_opener(_SafeRedirectHandler(MAX_REDIRECTS))
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "MiEstudio/1.0 (local-first reader)",
            "Accept": "text/html,text/plain,application/xhtml+xml;q=0.9,*/*;q=0.1",
        },
        method="GET",
    )
    try:
        with opener.open(req, timeout=timeout) as resp:
            content_type = str(resp.headers.get("Content-Type") or "text/html").lower()
            final_url = str(resp.geturl() or url)
            chunks: list[bytes] = []
            total = 0
            while True:
                chunk = resp.read(65_536)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_URL_BYTES:
                    raise SourceError("La página supera el tamaño máximo permitido (2 MB).")
                chunks.append(chunk)
            return b"".join(chunks), content_type, final_url
    except SourceError:
        raise
    except urllib.error.HTTPError as exc:
        raise SourceError(f"La página respondió con error HTTP {exc.code}.") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SourceError("No se pudo descargar el enlace (tiempo agotado o sin conexión).") from exc


def extract_text_from_url(raw_url: str) -> dict[str, Any]:
    safe_url = validate_public_url(raw_url)
    body, content_type, final_url = _http_fetch_url_bytes(safe_url)
    if not (
        "text/html" in content_type
        or "text/plain" in content_type
        or "application/xhtml" in content_type
        or "text/markdown" in content_type
    ):
        raise SourceError(
            f"Tipo de contenido no soportado ({content_type.split(';')[0]}). Usa una página web o texto plano."
        )

    charset = "utf-8"
    m = re.search(r"charset=([a-zA-Z0-9_\-]+)", content_type)
    if m:
        charset = m.group(1)
    try:
        decoded = body.decode(charset, errors="replace")
    except LookupError:
        decoded = body.decode("utf-8", errors="replace")

    if "text/plain" in content_type or "text/markdown" in content_type:
        text = _normalize_whitespace(decoded)
        title = urllib.parse.urlparse(final_url).hostname or "Enlace"
    else:
        parser = _TextExtractorHTMLParser()
        parser.feed(decoded)
        text = _normalize_whitespace(" ".join(parser.text_parts))
        title = _normalize_whitespace(" ".join(parser.title_parts))[:120] or (
            urllib.parse.urlparse(final_url).hostname or "Página web"
        )

    if len(text) < 20:
        raise SourceError("No se encontró texto legible suficiente en ese enlace.")
    return {"title": title, "text": text, "origin": final_url, "meta": {"contentType": content_type.split(";")[0]}}


def extract_text_from_pdf(pdf_bytes: bytes, filename: str) -> dict[str, Any]:
    if not pdf_bytes:
        raise SourceError("El PDF está vacío.")
    if len(pdf_bytes) > MAX_PDF_BYTES:
        raise SourceError("El PDF supera el límite de 15 MB.")
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(pdf_bytes))
    except Exception as exc:  # noqa: BLE001
        raise SourceError("No pudimos leer este archivo como un PDF válido.") from exc

    pages_text: list[str] = []
    total_pages = len(reader.pages)
    for page in reader.pages[:MAX_PDF_PAGES]:
        try:
            extracted = page.extract_text() or ""
            if extracted.strip():
                pages_text.append(extracted.strip())
        except Exception:
            continue

    combined = _normalize_whitespace("\n\n".join(pages_text))
    if len(combined) < 10:
        raise SourceError(
            "El PDF no contiene texto extraíble (puede estar escaneado como imagen)."
        )
    stem = Path(filename).stem.replace("_", " ").replace("-", " ").strip()
    return {
        "title": (stem or "Documento PDF")[:120],
        "text": combined,
        "origin": Path(filename).name,
        "meta": {"pages": total_pages, "extractedPages": min(total_pages, MAX_PDF_PAGES)},
    }


def normalize_pasted_text(raw_text: str, title: str | None = None) -> dict[str, Any]:
    cleaned = _normalize_whitespace(raw_text)
    if len(cleaned) < 15:
        raise SourceError("Pega al menos 15 caracteres de texto para armar el carrusel.")
    first_line = cleaned.splitlines()[0][:80].strip()
    final_title = (title or "").strip()[:120] or first_line or "Notas pegadas"
    return {"title": final_title, "text": cleaned, "origin": "texto-pegado", "meta": {"chars": len(cleaned)}}


def _build_multipart_body(
    fields: dict[str, str],
    file_field: str,
    filename: str,
    mime_type: str,
    file_bytes: bytes,
) -> tuple[bytes, str]:
    boundary = f"----MiEstudioBoundary{uuid4().hex}"
    parts: list[bytes] = []
    for k, v in fields.items():
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{k}"\r\n\r\n'
            f"{v}\r\n".encode("utf-8")
        )
    safe_name = Path(filename).name.replace('"', "_")
    parts.append(
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{file_field}"; filename="{safe_name}"\r\n'
        f"Content-Type: {mime_type}\r\n\r\n".encode("utf-8")
        + file_bytes
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def transcribe_audio_bytes(
    audio_bytes: bytes,
    filename: str,
    mime_type: str = "audio/webm",
) -> tuple[str, str]:
    """Transcribe audio con el proveedor configurado (OpenAI, Groq, Deepgram o faster-whisper local)."""
    if not audio_bytes:
        raise SourceError("El audio está vacío.")
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise SourceError("El audio supera el límite de 25 MB.")

    candidates = candidate_providers_for("transcribe", allow_frames=False)
    errors: list[str] = []

    for pid, mid in candidates:
        if pid == "local":
            try:
                from faster_whisper import WhisperModel  # type: ignore[import-not-found]
            except ImportError:
                errors.append("faster-whisper no está instalado en este equipo.")
                continue
            model_name = mid.replace("faster-whisper-", "").strip() or "base"
            suffix = Path(filename).suffix or ".webm"
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
                tmp.write(audio_bytes)
                tmp_path = Path(tmp.name)
            try:
                model = WhisperModel(model_name, compute_type="int8")
                segments, _info = model.transcribe(str(tmp_path), language="es")
                text = _normalize_whitespace(" ".join(seg.text for seg in segments))
                if text:
                    return text, f"local/{model_name}"
                errors.append("No se detectó voz en la grabación.")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"Error en faster-whisper: {str(exc)[:120]}")
            finally:
                tmp_path.unlink(missing_ok=True)
            continue

        base_url, api_key = _provider_credentials(pid)
        if not base_url or not api_key:
            errors.append(f"{pid} no tiene clave API configurada.")
            continue

        if pid in ("openai", "groq"):
            body, ctype = _build_multipart_body(
                {"model": mid, "language": "es"},
                "file",
                filename or "nota.webm",
                mime_type or "audio/webm",
                audio_bytes,
            )
            req = urllib.request.Request(
                f"{base_url}/audio/transcriptions",
                data=body,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": ctype},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=45.0) as resp:
                    payload = json.loads(resp.read().decode("utf-8", errors="replace"))
                    text = _normalize_whitespace(str(payload.get("text") or ""))
                    if text:
                        return text, f"{pid}/{mid}"
                    errors.append(f"{pid} devolvió una transcripción vacía.")
            except urllib.error.HTTPError as exc:
                errors.append(f"{pid} respondió HTTP {exc.code}.")
            except (urllib.error.URLError, TimeoutError, OSError):
                errors.append(f"No se pudo conectar con {pid}.")
            continue

        if pid == "deepgram":
            req = urllib.request.Request(
                f"{base_url}/listen?language=es&smart_format=true&model={urllib.parse.quote(mid)}",
                data=audio_bytes,
                headers={"Authorization": f"Token {api_key}", "Content-Type": mime_type or "audio/webm"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=45.0) as resp:
                    payload = json.loads(resp.read().decode("utf-8", errors="replace"))
                    text = _normalize_whitespace(
                        str(
                            payload.get("results", {})
                            .get("channels", [{}])[0]
                            .get("alternatives", [{}])[0]
                            .get("transcript", "")
                        )
                    )
                    if text:
                        return text, f"deepgram/{mid}"
                    errors.append("Deepgram devolvió una transcripción vacía.")
            except urllib.error.HTTPError as exc:
                errors.append(f"Deepgram respondió HTTP {exc.code}.")
            except (urllib.error.URLError, TimeoutError, OSError):
                errors.append("No se pudo conectar con Deepgram.")
            continue

    detail = f" ({errors[-1]})" if errors else ""
    raise SourceError(
        "No hay un motor de transcripción listo"
        f"{detail}. Configura OpenAI, Groq o Deepgram en Ajustes → Transcripción de audio "
        "o instala faster-whisper local, o pega el texto manualmente."
    )


def split_source_excerpts(text: str, count: int = 4) -> list[str]:
    """Reparte un texto en fragmentos ordenados para atribuir de dónde salió cada diapositiva."""
    cleaned = _normalize_whitespace(text)
    if not cleaned:
        return []
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", cleaned) if len(s.strip()) >= 12]
    if not sentences:
        sentences = [cleaned]
    chunks: list[str] = []
    if len(sentences) <= count:
        chunks = list(sentences)
    else:
        step = len(sentences) / count
        for i in range(count):
            start = int(i * step)
            end = max(start + 1, int((i + 1) * step))
            chunks.append(" ".join(sentences[start:end]).strip())
    return [c[:260] for c in chunks if c]
