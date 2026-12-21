#!/usr/bin/env python3
"""전남포스트 사이트를 Cloudflare Pages 로 올린다 (Direct Upload).

GitHub Pages 대신 Cloudflare Pages(무료)로 옮기면서, 저장소를 비공개로 바꿔도
사이트가 계속 나가도록 만든 배포기다. 빌드는 이미 만들어진 결과물 폴더
(gh-pages 와 같은 구성: 지면 루트 + /desk + /helper + /data)를 그대로 올린다.

준비물
  CLOUDFLARE_API_TOKEN  Cloudflare API 토큰 (권한: Account > Cloudflare Pages > Edit)
  CLOUDFLARE_ACCOUNT_ID 계정 ID (기본값: 이 계정)

쓰는 법
  python3 collector/deploy_pages.py <사이트폴더> [--project jeonnam-post] [--branch main]

동작
  1) 파일마다 sha256(hex 32자) 해시를 매긴다 — wrangler 와 같은 방식
  2) 서버에 없는 해시만 골라(check-missing) 올린다(upload) → 두 번째부터는 바뀐 파일만 전송
     - _headers·_redirects·_routes.json 은 자산이 아니라 배포 필드라 매니페스트에서 뺀다(아래 3-1)
  3) manifest(경로 → 해시)로 배포를 만든다(deployments)
  3-1) _headers·_redirects·_routes.json 이 폴더에 있으면 배포 만들기 요청의 폼 필드로 같이 보낸다.
      자산으로 올리면 Pages 가 그 파일을 그냥 서빙할 뿐 규칙을 적용하지 않는다(2026-12-13 확인).
  4) 배포가 success 가 될 때까지 확인하고 주소를 출력한다
"""
import argparse
import base64
import hashlib
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.request

API = "https://api.cloudflare.com/client/v4"
DEFAULT_ACCOUNT = "20aa4d1d83f1cfcc85f5b42f144302f7"
DEFAULT_PROJECT = "academy-archive"
# 배포 필드로 보내는 설정 파일들(정적 자산 아님)
DEPLOY_FIELDS = ("_headers", "_redirects", "_routes.json")
# 한 번에 올리는 양 — 서버·프록시 한도 안쪽으로 넉넉히 잡는다
BATCH_FILES = 40
BATCH_BYTES = 8 * 1024 * 1024  # base64 로 부풀리기 전 원본 크기 합


def token():
    t = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
    if not t:
        sys.exit("CLOUDFLARE_API_TOKEN 이 없습니다.")
    return t


def call(method, path, tok, body=None, raw=None, content_type=None, timeout=120):
    url = API + path
    data = raw
    headers = {"Authorization": f"Bearer {tok}"}
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    elif content_type:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        text = e.read().decode(errors="replace")[:800]
        raise SystemExit(f"{method} {path} 실패 {e.code}: {text}")


def hash_bytes(b):
    return hashlib.sha256(b).hexdigest()[:32]


def collect(site_dir):
    files = {}
    for root, _dirs, names in os.walk(site_dir):
        for n in names:
            rel = os.path.relpath(os.path.join(root, n), site_dir).replace(os.sep, "/")
            if rel in DEPLOY_FIELDS:  # 정적 자산이 아니라 배포 필드로 따로 보낸다
                continue
            with open(os.path.join(root, n), "rb") as f:
                files["/" + rel] = f.read()
    return files


def read_fields(site_dir):
    """_headers·_redirects·_routes.json — 매니페스트에 넣으면 자산으로 올라가 규칙이 적용되지 않는다.
    wrangler 처럼 배포 만들기 요청의 폼 필드(name=파일 이름)로 보내야 Pages 가 읽는다."""
    out = {}
    for name in DEPLOY_FIELDS:
        p = os.path.join(site_dir, name)
        if os.path.isfile(p):
            with open(p, "rb") as f:
                out[name] = f.read()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("site_dir")
    ap.add_argument("--project", default=os.environ.get("CF_PAGES_PROJECT", DEFAULT_PROJECT))
    ap.add_argument("--branch", default="main")
    ap.add_argument("--account", default=os.environ.get("CLOUDFLARE_ACCOUNT_ID", DEFAULT_ACCOUNT))
    ap.add_argument("--message", default="")
    args = ap.parse_args()

    if not os.path.isdir(args.site_dir):
        sys.exit(f"폴더가 없습니다: {args.site_dir}")
    tok = token()
    files = collect(args.site_dir)
    if not files:
        sys.exit("올릴 파일이 없습니다.")

    manifest = {}
    by_hash = {}
    for path, data in files.items():
        h = hash_bytes(data)
        manifest[path] = h
        by_hash.setdefault(h, (data, path))
    print(f"파일 {len(files)}개 / 고유 자산 {len(by_hash)}개 / 원본 {sum(len(d) for d, _ in by_hash.values())/1048576:.1f}MB")

    base = f"/accounts/{args.account}/pages/projects/{args.project}"
    # 프로젝트가 없으면 만든다(직접 업로드 방식).
    names, _page = [], 1
    while True:
        projects = call("GET", f"/accounts/{args.account}/pages/projects?page={_page}", tok)
        names += [p["name"] for p in projects.get("result", [])]
        _info = projects.get("result_info") or {}
        if _page >= int(_info.get("total_pages") or 1):
            break
        _page += 1
    if args.project not in names:
        print(f"프로젝트 생성: {args.project}")
        call("POST", f"/accounts/{args.account}/pages/projects",
             tok, {"name": args.project, "production_branch": args.branch})

    # 자산 저장소 호출은 짧은 수명의 업로드 JWT 로 한다(권한: Pages Write).
    jwt = call("GET", f"{base}/upload-token", tok)["result"]["jwt"]

    hashes = list(by_hash.keys())
    missing = set()
    for i in range(0, len(hashes), 500):
        r = call("POST", "/pages/assets/check-missing", jwt, {"hashes": hashes[i:i + 500]})
        missing.update(r.get("result") or [])
    print(f"서버에 없는 자산 {len(missing)}개")

    todo = [h for h in missing]
    batch, size = [], 0
    done = 0

    def flush(batch):
        nonlocal done
        if not batch:
            return
        payload = []
        for h in batch:
            data, path = by_hash[h]
            ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
            payload.append({
                "key": h,
                "value": base64.b64encode(data).decode(),
                "metadata": {"contentType": ctype},
                "base64": True,
            })
        call("POST", "/pages/assets/upload", jwt, payload, timeout=180)
        done += len(batch)
        print(f"  업로드 {done}/{len(todo)}")

    for h in todo:
        data, _p = by_hash[h]
        batch.append(h)
        size += len(data)
        if len(batch) >= BATCH_FILES or size >= BATCH_BYTES:
            flush(batch)
            batch, size = [], 0
    flush(batch)

    if todo:
        call("POST", "/pages/assets/upsert-hashes", jwt, {"hashes": todo})

    # 배포 만들기 — manifest 는 multipart/form-data 로 보낸다
    boundary = "----jp-pages-" + str(int(time.time()))
    parts = []
    field = json.dumps(manifest)

    def add_text(name, value):
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        )

    def add_file(name, data, ctype="application/octet-stream"):
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{name}"\r\n'
            f"Content-Type: {ctype}\r\n\r\n".encode() + data + b"\r\n"
        )

    add_text("manifest", field)
    add_text("branch", args.branch)
    if args.message:
        add_text("commit_message", args.message)
    fields = read_fields(args.site_dir)
    for name in DEPLOY_FIELDS:
        if name in fields:
            ctype = "application/json" if name.endswith(".json") else "text/plain"
            add_file(name, fields[name], ctype)
            print(f"설정 필드: {name} ({len(fields[name])}바이트)")
    body = b"".join(parts) + f"--{boundary}--\r\n".encode()
    r = call("POST", f"{base}/deployments", tok, raw=body,
             content_type=f"multipart/form-data; boundary={boundary}", timeout=180)
    dep = r["result"]
    dep_id = dep["id"]
    print(f"배포 생성: {dep_id} · {dep.get('url')}")

    for _ in range(40):
        time.sleep(3)
        d = call("GET", f"{base}/deployments/{dep_id}", tok)["result"]
        stage = (d.get("latest_stage") or {}).get("name")
        status = (d.get("latest_stage") or {}).get("status")
        if status in ("success", "failure"):
            print(f"배포 상태: {stage} {status}")
            if status != "success":
                sys.exit("배포가 실패했습니다.")
            break
    print("주소:", dep.get("url") or f"https://{args.project}.pages.dev")
    for a in dep.get("aliases") or []:
        print("  별칭:", a)


if __name__ == "__main__":
    main()
