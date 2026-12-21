"""Collect public evidence from independent government sites. No citizen information is used."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
from html import unescape
import ipaddress
import json
from pathlib import Path
import re
import socket
import ssl
import subprocess
import sys
import time
from urllib.parse import urlsplit, urljoin, unquote
from urllib.request import build_opener, HTTPSHandler, ProxyHandler, Request
from urllib.robotparser import RobotFileParser
from urllib.error import HTTPError

import truststore
from bs4 import BeautifulSoup

from evidence import official, _DirectOnly

AGENT = "SchemeSathi/1.0 (public scheme catalogue verification)"
LIMIT = 8_000_000
BLOCKED = re.compile(r"(?i)(?:login|sign-?in|logout|session|password|captcha|secret|token|api[_-]?key|auth|register|registration|submit|delete|payment|nonce|signature|printreceipt|redirect=|[?&]url=)")


def public_url(value):
    if not isinstance(value, str):
        return None
    value = unescape(value).strip().split("#", 1)[0]
    if not official(value) or len(value) > 1000 or any(ord(c) < 32 for c in value):
        return None
    u = urlsplit(value)
    if (u.hostname == "myscheme.gov.in" or u.hostname.endswith(".myscheme.gov.in")
            or BLOCKED.search(unquote(u.path + "?" + u.query))
            or len(u.query) > 240 or re.search(r"(?i)\.(exe|zip|rar|docx?|xlsx?|pptx?|jpe?g|png|mp4)$", u.path)):
        return None
    return "https://" + u.hostname + (u.path or "/") + ("?" + u.query if u.query else "")


def candidate_links(doc):
    data = doc["data"]
    links = [doc.get("source_url"), data.get("official_link"), data.get("apply_link"), data.get("url")]
    links.extend(data.get("apply_links") or [])
    for field in ("description", "application_process", "eligibility", "benefits", "documents_required"):
        links.extend(x.rstrip(".,;") for x in re.findall(r"https://[^\s<>\[\]\"')]+", unescape(str(data.get(field) or ""))))
    return sorted({url for value in links if (url := public_url(value))})


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def compact(text):
    return " ".join(text.split())


def extract_html(raw, url):
    soup = BeautifulSoup(raw, "html.parser")
    for tag in soup.select("script,style,noscript,template,svg"):
        tag.decompose()
    title = compact(soup.title.get_text(" ", strip=True))[:400] if soup.title else ""
    text = compact(soup.get_text(" ", strip=True))
    if len(text) < 20 or re.search(r"(?i)access denied|page not found|403 forbidden|404 not found|request (?:rejected|blocked)|site under construction", title + " " + text[:200]):
        raise ValueError("not_content")
    # Links and headings are useful pinpoint anchors when verifying an official directory.
    entries = []
    for tag in soup.select("h1,h2,h3,h4,h5,h6,a,td,th,li,strong"):
        name = compact(tag.get_text(" ", strip=True))
        if not 6 <= len(name) <= 500:
            continue
        href = tag.get("href")
        try:
            target = public_url(urljoin(url, href)) if href else None
        except ValueError:
            target = None
        entries.append([name, target, tag.name])
    return {"title": title, "pages": [text[:1_000_000]], "entries": entries[:5000]}


def extract_pdf(raw):
    # Isolate document parsing, bound output and abandon unreadable scans.
    process = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--pdf"],
                             input=raw, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=25)
    if process.returncode:
        raise ValueError("pdf_unreadable")
    pages = json.loads(process.stdout)
    if not any(pages):
        raise ValueError("pdf_without_text")
    return {"title": "", "pages": pages, "entries": [], "pdf": True}


class Host:
    def __init__(self, hostname):
        self.hostname = hostname
        self.opener = build_opener(ProxyHandler({}), _DirectOnly(),
                                   HTTPSHandler(context=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)))
        self.delay = 1.0
        self.last = 0
        self.robots = None
        self.blocked = False

    def get(self, url, size=LIMIT, redirects=3):
        if public_url(url) != url or urlsplit(url).hostname != self.hostname:
            raise ValueError("unsafe_url")
        time.sleep(max(0, self.last + self.delay - time.monotonic()))
        self.last = time.monotonic()
        for address in socket.getaddrinfo(self.hostname, 443, type=socket.SOCK_STREAM):
            if not ipaddress.ip_address(address[4][0]).is_global:
                raise ValueError("private_address")
        try:
            with self.opener.open(Request(url, headers={"User-Agent": AGENT}), timeout=9) as r:
                if r.status != 200:
                    raise ValueError("unexpected_response")
                body = r.read(size + 1)
                if len(body) > size:
                    raise ValueError("too_large")
                return body, r.headers.get_content_type()
        except HTTPError as e:
            if e.code in (301, 302, 303, 307, 308) and redirects and e.headers.get("Location"):
                target = public_url(urljoin(url, e.headers["Location"]))
                e.close()
                if target and size == LIMIT:
                    target_host = urlsplit(target).hostname
                    if target_host == self.hostname and self.robots.can_fetch(AGENT, target):
                        return self.get(target, size, redirects - 1)
                    if target_host and target_host != self.hostname and official(target):
                        # Follow legitimate cross-host .gov.in/.nic.in redirects using the target host's own robots/IP/TLS guards.
                        other = Host(target_host)
                        other.robots = RobotFileParser()
                        try:
                            raw_r, _ = other.get(f"https://{target_host}/robots.txt", 500000, redirects=1)
                            other.robots.parse(raw_r.decode("utf-8-sig", errors="replace").splitlines())
                            other.delay = max(other.delay, other.robots.crawl_delay(AGENT) or 0)
                        except HTTPError as rexc:
                            if rexc.code not in (404, 410):
                                raise ValueError("unsafe_redirect") from None
                            other.robots.parse([])
                        if not other.robots.can_fetch(AGENT, target):
                            raise ValueError("robots_disallow") from None
                        return other.get(target, size, redirects - 1)
                elif target and size != LIMIT and urlsplit(target).hostname == self.hostname and urlsplit(target).path == "/robots.txt":
                    return self.get(target, size, redirects - 1)
                raise ValueError("unsafe_redirect") from None
            if e.code in (429, 503):
                self.blocked = True
            raise

    def read(self, url):
        if self.blocked:
            raise ValueError("source_paused")
        if self.robots is None:
            robots = RobotFileParser()
            self.blocked = True
            try:
                raw, _ = self.get(f"https://{self.hostname}/robots.txt", 500000)
                robots.parse(raw.decode("utf-8-sig", errors="replace").splitlines())
                self.delay = max(self.delay, robots.crawl_delay(AGENT) or 0)
            except HTTPError as exc:
                if exc.code not in (404, 410):
                    raise
                robots.parse([])
            self.robots = robots
            self.blocked = False
        if not self.robots.can_fetch(AGENT, url):
            raise ValueError("robots_disallow")
        raw, mime = self.get(url)
        if raw.startswith(b"%PDF"):
            return extract_pdf(raw)
        if mime not in ("text/html", "application/xhtml+xml", "text/plain"):
            raise ValueError("unsupported_content")
        return extract_html(raw, url)


def fetch_all(urls, cache, *, max_hours=24, workers=10, cached_only=False):
    """One serial queue per host. Failures are retried on the next invocation."""
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    groups, found = {}, {}
    for url in sorted(set(urls)):
        if not url or url != public_url(url):
            continue
        path = cache / (sha(url) + ".json")
        if path.exists():
            try:
                old = json.loads(path.read_text(encoding="utf8"))
                age = time.time() - datetime.fromisoformat(old["checked_at"]).timestamp()
                if (old["url"] == url and 0 <= age < max_hours * 3600
                        and (cached_only or not old.get("error"))):
                    found[url] = old
                    continue
            except (KeyError, ValueError, OSError, TypeError):
                pass
        if not cached_only:
            groups.setdefault(urlsplit(url).hostname, []).append(url)

    def collect(items):
        host = Host(urlsplit(items[0]).hostname)
        result = {}
        for url in items:
            record = dict(url=url, checked_at=datetime.now(timezone.utc).isoformat())
            try:
                record.update(host.read(url))
                record["sha256"] = sha("\n".join(record["pages"]))
            except HTTPError as exc:
                record["error"] = f"http_{exc.code}"
            except ValueError as exc:
                record["error"] = str(exc) if re.fullmatch("[a-z_]+", str(exc)) else "invalid_content"
            except Exception as exc:
                record["error"] = type(exc).__name__
            path = cache / (sha(url) + ".json")
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(record, ensure_ascii=False), encoding="utf8")
            tmp.replace(path)
            result[url] = record
        return result

    print(f"{len(found)} cached, {sum(map(len, groups.values()))} URLs to check on {len(groups)} hosts", flush=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(collect, batch) for batch in sorted(groups.values(), key=len, reverse=True)]
        for n, task in enumerate(as_completed(futures), 1):
            found.update(task.result())
            if n % 50 == 0 or n == len(futures):
                print(f"Completed {n}/{len(groups)} hosts, {len(found)} results", flush=True)
    return found


if __name__ == "__main__" and sys.argv[1:] == ["--pdf"]:
    import pypdfium2 as pdfium
    with pdfium.PdfDocument(sys.stdin.buffer.read(LIMIT)) as document:
        if len(document) > 200:
            raise ValueError("document_too_long")
        print(json.dumps([compact(p.get_textpage().get_text_bounded())[:30000] for p in document]))
