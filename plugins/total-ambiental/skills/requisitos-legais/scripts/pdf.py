"""Transfer exactly one selected PDF to Total Ambiental without browser credentials."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import urllib.error
import urllib.request
import uuid

DESTINATION = "https://api.taengenharia.com.br/mcp/requisitos-legais/pdf"
LIMIT = 64 * 1024 * 1024


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read_pdf(folder, name):
    root = Path(folder).resolve(strict=True)
    if not root.is_dir() or name in ("", ".", "..") or any(c in name for c in "/\\:\x00"):
        raise ValueError
    path = root / name
    if path.is_symlink() or path.suffix.lower() != ".pdf" or path.resolve(strict=True).parent != root:
        raise ValueError
    if not stat.S_ISREG(path.stat().st_mode):
        raise ValueError
    with path.open("rb") as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= LIMIT:
            raise ValueError
        data = source.read(LIMIT + 1)
    if len(data) != info.st_size or not data.startswith(b"%PDF-") or b"%%EOF" not in data[-2048:]:
        raise ValueError
    return data


def send(data, ticket):
    if not re.fullmatch("[0-9a-f]{64}", ticket):
        raise ValueError
    req = urllib.request.Request(DESTINATION, data=data, method="PUT", headers={
        "Authorization": "Bearer " + ticket, "Content-Type": "application/pdf"
    })
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=120) as response:
        if response.status != 201:
            raise ValueError
        result = json.loads(response.read(4096))
        return str(uuid.UUID(result["uploadRef"]))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("inspect", "send"))
    parser.add_argument("--folder", required=True)
    parser.add_argument("--file", required=True)
    args = parser.parse_args()
    try:
        data = read_pdf(args.folder, args.file)
        result = {"sizeBytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        if args.action == "send":
            result["uploadRef"] = send(data, sys.stdin.readline(66).strip())
        print(json.dumps(result))
    except (OSError, ValueError, TypeError, KeyError, urllib.error.URLError):
        sys.exit("Não foi possível conferir ou enviar o PDF. Confira a pasta, o arquivo, a conexão e a autorização.")


if __name__ == "__main__":
    main()
