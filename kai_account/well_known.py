"""kailab.co.jp/.well-known の2つのファイルを、内緒の場所の well_known_atai.json から作り直す。

使い方: python -I -X utf8 kai_account\\well_known.py [値の JSON]
  既定の値の JSON ＝ C:\\cl\\kai_shain_private\\kai_account\\well_known_atai.json（公開してよい値だけを入れる）
  作る物：docs/.well-known/apple-app-site-association（拡張子なし・中身は JSON）・docs/.well-known/assetlinks.json
  アプリを足す時は、値の JSON に足してからこれを流し、2つのファイルをコミットする。

  iPhone：webcredentials.apps に「チームID.バンドルID」（アプリとサイトでパスワードを分け合う）
  Android：relation delegate_permission/common.get_login_creds・パッケージ名と署名の指紋（SHA-256・大文字の XX:XX:…）
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

KOKO = Path(__file__).resolve().parent
DOCS = KOKO.parent / "docs" / ".well-known"
NAISHO = Path(os.environ.get("KAI_NAISHO", r"C:\cl\kai_shain_private"))
ATAI = NAISHO / "kai_account" / "well_known_atai.json"

IOS = re.compile(r"^[A-Z0-9]{10}\.[A-Za-z0-9.-]+$")
PKG = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z0-9_]+)+$")
YUBI = re.compile(r"^([0-9A-F]{2}:){31}[0-9A-F]{2}$")


def tsukuru(atai: dict) -> tuple[dict, list]:
    ios = list(dict.fromkeys(atai.get("ios_webcredentials", [])))
    for a in ios:
        if not IOS.match(a):
            raise ValueError(f"iPhone の値の形が違う：{a}")
    aasa = {"webcredentials": {"apps": ios}}
    links, mita = [], set()
    for x in atai.get("android", []):
        p, f = x.get("package_name", ""), [y.upper() for y in x.get("sha256_cert_fingerprints", [])]
        if not PKG.match(p) or p in mita or not f or not all(YUBI.match(y) for y in f):
            raise ValueError(f"Android の値の形が違う：{p}")
        mita.add(p)
        links.append({"relation": ["delegate_permission/common.get_login_creds"],
                      "target": {"namespace": "android_app", "package_name": p, "sha256_cert_fingerprints": f}})
    return aasa, links


def main() -> int:
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else ATAI
    aasa, links = tsukuru(json.loads(src.read_text(encoding="utf-8")))
    DOCS.mkdir(parents=True, exist_ok=True)
    (DOCS / "apple-app-site-association").write_text(json.dumps(aasa, indent=2) + "\n", encoding="utf-8", newline="\n")
    (DOCS / "assetlinks.json").write_text(json.dumps(links, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"作りました：iPhone {len(aasa['webcredentials']['apps'])}・Android {len(links)}（docs/.well-known/）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
