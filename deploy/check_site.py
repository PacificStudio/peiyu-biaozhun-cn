#!/usr/bin/env python3
"""课程站 biaozhun-site 的冒烟检查（deploy/README.md），只用标准库。

  check_site.py --base URL --repo DIR --commit SHA [--all] [--wait SECONDS]

--base 是站点地址，以 /biaozhun/ 结尾：本机候选容器 http://127.0.0.1:18080/biaozhun/，线上 https://www.peiyuzhineng.com/biaozhun/。
对照 peiyu-biaozhun-cn 那个提交的 build/site（直接读 git 对象）检查：

- 首页、/L01/ 正文与仓库一致，html 不缓存；/biaozhun 与 /biaozhun/L01 301 到带斜杠的地址（只写路径）
- 每个文件（--all）或每类扩展名一个：状态 200、长度、Content-Type（HEAD）
- mp4 开头与中间两段 Range 回 206，Content-Range 与字节都对；越界 Range 回 416
- 目录不列文件；文本 gzip；noindex、nosniff 与 X-Site-Revision 响应头
--wait 先等首页的 X-Site-Revision 变成这个提交（换版要拉镜像，几分钟）。

退出码：0 全过；1 有项不过；2 前置条件不满足。
"""
from __future__ import annotations

import argparse
import gzip
import subprocess
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import quote, urlsplit

# 扩展名 → 应返回的 Content-Type（与 image/nginx.conf、build_image.py 的 ALLOWED_EXT 一致）
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".vtt": "text/vtt; charset=utf-8",
    ".svg": "image/svg+xml; charset=utf-8",
    ".mp4": "video/mp4",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
}
GZIP_TYPES = {".js", ".css", ".json", ".txt", ".vtt", ".svg", ".html"}
SITE_PREFIX = "build/site/"
UA = "biaozhun-site-smoke/1"


class Precondition(Exception):
    pass


def git(repo: str, *args: str) -> bytes:
    return subprocess.run(["git", "-C", repo, "-c", "core.quotePath=false", *args], check=True, capture_output=True).stdout


def site_files(repo: str, commit: str) -> dict[str, tuple[str, int]]:
    out = {}
    for rec in git(repo, "ls-tree", "-r", "-z", "-l", "--full-tree", commit, "--", SITE_PREFIX).split(b"\0"):
        if not rec:
            continue
        meta, path = rec.split(b"\t", 1)
        _, kind, blob, size = meta.decode().split()
        rel = path.decode("utf-8")[len(SITE_PREFIX):]
        if kind == "blob" and not any(p.startswith(".") for p in rel.split("/")):
            out[rel] = (blob, int(size))
    if not out:
        raise Precondition(f"{commit} 的 build/site 下没有文件")
    return out


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def fetch(url: str, method: str = "GET", headers: dict | None = None, timeout: float = 15, attempts: int = 3):
    """GET/HEAD 都是幂等的：建连或等响应超时（12-13 从发布机打公网偶发建连卡住，请求根本没到 ingress）就重试，
    最多 attempts 次，每次重试打印地址；HTTP 状态码（含 4xx/5xx）原样返回，不重试。"""
    req = urllib.request.Request(url, method=method, headers={"User-Agent": UA, "Accept-Encoding": "identity", **(headers or {})})
    for attempt in range(1, attempts + 1):
        try:
            try:
                resp = OPENER.open(req, timeout=timeout)
            except urllib.error.HTTPError as exc:
                resp = exc
            with resp:
                body = b"" if method == "HEAD" else resp.read()
                return resp.status, {k.lower(): v for k, v in resp.headers.items()}, body
        except (urllib.error.URLError, OSError) as exc:
            if attempt == attempts:
                raise OSError(f"{method} {url}：{exc}") from exc
            print(f"  重试 {method} {url}（第 {attempt} 次：{getattr(exc, 'reason', exc)}）")
            time.sleep(2)
    raise AssertionError("unreachable")


class Report:
    def __init__(self) -> None:
        self.passed = 0
        self.failed = 0

    def check(self, ok: bool, label: str, detail: str = "") -> bool:
        if ok:
            self.passed += 1
        else:
            self.failed += 1
            print(f"  不过 {label}{'：' + detail if detail else ''}")
        return ok


def common_headers(rep: Report, label: str, headers: dict, revision: str) -> None:
    rep.check("noindex" in headers.get("x-robots-tag", ""), f"{label} 有 X-Robots-Tag noindex", headers.get("x-robots-tag", "（无）"))
    rep.check(headers.get("x-content-type-options") == "nosniff", f"{label} 有 nosniff")
    rep.check(headers.get("x-site-revision") == revision, f"{label} 站点提交号是 {revision}", headers.get("x-site-revision", "（无）"))


def wait_revision(base: str, revision: str, seconds: int) -> None:
    deadline = time.monotonic() + seconds
    seen = None
    while True:
        try:
            status, headers, _ = fetch(base, "HEAD", timeout=15)
            seen = f"{status} {headers.get('x-site-revision', '（无）')}"
            if status == 200 and headers.get("x-site-revision") == revision:
                print(f"[smoke] 线上已是 {revision}")
                return
        except (OSError, urllib.error.URLError) as exc:
            seen = type(exc).__name__
        if time.monotonic() > deadline:
            print(f"[smoke] 等了 {seconds} 秒仍不是 {revision}（最后一次：{seen}），照常检查")
            return
        time.sleep(10)


def run(args) -> int:
    base = args.base if args.base.endswith("/") else args.base + "/"
    prefix = urlsplit(base).path  # /biaozhun/
    commit = git(args.repo, "rev-parse", "--verify", f"{args.commit}^{{commit}}").decode().strip()
    revision = commit[:12]
    files = site_files(args.repo, commit)
    blob_cache: dict[str, bytes] = {}

    def local(rel: str) -> bytes:
        blob = files[rel][0]
        if blob not in blob_cache:
            blob_cache[blob] = git(args.repo, "cat-file", "blob", blob)
        return blob_cache[blob]

    def url(rel: str) -> str:
        return base + quote(rel)

    if args.wait:
        wait_revision(base, revision, args.wait)
    rep = Report()

    # 首页与 L01 正文
    for rel, page in (("index.html", ""), ("L01/index.html", "L01/")):
        status, headers, body = fetch(base + page)
        label = f"GET {prefix}{page}"
        if rep.check(status == 200, f"{label} 回 200", str(status)):
            rep.check(body == local(rel), f"{label} 正文与仓库 {rel} 一致", f"{len(body)} 字节 vs {len(local(rel))}")
            rep.check(headers.get("content-type") == CONTENT_TYPES[".html"], f"{label} 类型", headers.get("content-type", ""))
            rep.check("no-cache" in headers.get("cache-control", ""), f"{label} 不缓存", headers.get("cache-control", ""))
            common_headers(rep, label, headers, revision)

    # 补斜杠
    for path, want in ((prefix.rstrip("/"), prefix), (prefix + "L01", prefix + "L01/")):
        root = base[: -len(prefix)]
        status, headers, _ = fetch(root + path, "HEAD")
        rep.check(status == 301 and headers.get("location") == want, f"HEAD {path} 301 到 {want}", f"{status} {headers.get('location')}")

    # 目录不列文件
    status, _, _ = fetch(base + "videos/", "HEAD")
    rep.check(status in (403, 404), f"HEAD {prefix}videos/ 不列目录", str(status))

    # 每个文件或每类一个：状态、长度、类型
    picked: dict[str, str] = {}
    for rel in sorted(files):
        ext = "." + rel.rsplit(".", 1)[-1].lower() if "." in rel else ""
        if args.all or ext not in picked:
            picked.setdefault(ext, rel)
            if ext not in CONTENT_TYPES:
                rep.check(False, f"{rel} 的扩展名已登记", ext)
                continue
            status, headers, _ = fetch(url(rel), "HEAD")
            label = f"HEAD {prefix}{rel}"
            if rep.check(status == 200, f"{label} 回 200", str(status)):
                rep.check(headers.get("content-length") == str(files[rel][1]), f"{label} 长度", f"{headers.get('content-length')} vs {files[rel][1]}")
                rep.check(headers.get("content-type") == CONTENT_TYPES[ext], f"{label} 类型", headers.get("content-type", ""))
    print(f"[smoke] 检查了 {'全部 ' + str(len(files)) if args.all else '每类一个，共 ' + str(len(picked))} 个文件；类型：{'、'.join(sorted(picked))}")

    # 视频 Range：开头 1 KB、中间 64 KB、越界
    mp4 = picked.get(".mp4")
    if mp4:
        data, size = local(mp4), files[mp4][1]
        for start, end in ((0, 1023), (size // 2, size // 2 + 65535)):
            status, headers, body = fetch(url(mp4), headers={"Range": f"bytes={start}-{end}"})
            label = f"Range bytes={start}-{end} {mp4.rsplit('/', 1)[-1]}"
            if rep.check(status == 206, f"{label} 回 206", str(status)):
                rep.check(headers.get("content-range") == f"bytes {start}-{end}/{size}", f"{label} Content-Range", headers.get("content-range", ""))
                rep.check(body == data[start : end + 1], f"{label} 字节一致")
                rep.check(headers.get("content-type") == "video/mp4", f"{label} 类型", headers.get("content-type", ""))
                rep.check(headers.get("accept-ranges") in (None, "bytes"), f"{label} Accept-Ranges", str(headers.get("accept-ranges")))
                common_headers(rep, label, headers, revision)
        status, _, _ = fetch(url(mp4), headers={"Range": f"bytes={size + 10}-"})
        rep.check(status == 416, "越界 Range 回 416", str(status))

    # 文本 gzip
    for ext in sorted(GZIP_TYPES & set(picked)):
        rel = picked[ext]
        if files[rel][1] < 1024:
            continue
        status, headers, body = fetch(url(rel), headers={"Accept-Encoding": "gzip"})
        label = f"gzip {prefix}{rel}"
        if rep.check(status == 200 and headers.get("content-encoding") == "gzip", f"{label} 压缩", f"{status} {headers.get('content-encoding')}"):
            rep.check(gzip.decompress(body) == local(rel), f"{label} 解压后一致")

    print(f"[smoke] {base}：通过 {rep.passed} 项，不过 {rep.failed} 项")
    return 1 if rep.failed else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--base", required=True)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--commit", required=True)
    ap.add_argument("--all", action="store_true", help="逐个文件检查（默认每类扩展名一个）")
    ap.add_argument("--wait", type=int, default=0, help="先等线上换到这个提交，最多等多少秒")
    args = ap.parse_args()
    try:
        return run(args)
    except Precondition as exc:
        print(f"[smoke] 前置条件不满足：{exc}", file=sys.stderr)
        return 2
    except (OSError, urllib.error.URLError) as exc:
        print(f"[smoke] 连不上 {args.base}：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
