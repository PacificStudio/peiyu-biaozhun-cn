#!/usr/bin/env python3
"""把 peiyu-biaozhun-cn 某个提交的 build/site 组装成 OCI 镜像（deploy/README.md），只用标准库，不用 docker build。

  build_image.py --repo DIR --commit SHA --layout DIR --conf DIR --tag TAG

--layout 是一个 OCI 镜像目录（skopeo 的 oci: 格式），里面先放好基础镜像（ref 名 base，publish.sh 用 skopeo 拉）。
本脚本在基础镜像上加三层，写进同一目录，ref 名为 --tag：

  1. 视频：build/site 下所有 .mp4（约 700 MB）
  2. 配置：image/ 下的 nginx.conf、headers.conf、limits.conf，加上写有站点提交号的 revision.conf
  3. 其余站点文件（网页、脚本、字幕、数据、docx，约 10 MB）

每层都可复现：文件按路径排序，属主 root、权限 0644/0755，修改时间取该文件在 git 里最后一次改动的提交时间，gzip 不写时间。
所以视频没变时第 1 层的 digest 不变，推送和节点拉取都只走变了的小层；文件内容变了修改时间跟着变，nginx 的 ETag 与
Last-Modified 也跟着变，浏览器不会拿到旧缓存。

站点文件直接从 git 对象读，不需要检出工作区。拒绝符号链接、子模块、未登记的扩展名和怪字符文件名；跳过 . 开头的文件
（.nojekyll 只对 GitHub Pages 有用）。

输出：最后一行是 JSON（tag、manifest digest、各层大小），publish.sh 读它。
退出码：0 成功；2 前置条件不满足。
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

SITE_PREFIX = "build/site/"
IMAGE_ROOT = "srv/www/biaozhun"  # 镜像里的站点目录；nginx root 是 /srv/www，地址前缀 /biaozhun/ 原样对应
# 允许进镜像的扩展名（与 nginx.conf 和 check_site.py 的类型表一致）；表外的先登记再发布
ALLOWED_EXT = {".html", ".js", ".css", ".json", ".txt", ".vtt", ".svg", ".mp4", ".docx", ".png", ".jpg", ".webp", ".ico"}
BAD_CHARS = set('\\"<>|*?\x7f') | {chr(c) for c in range(32)}
CONF_FILES = {  # image/ 里的文件 → 镜像里的路径
    "nginx.conf": "etc/nginx/nginx.conf",
    "headers.conf": "etc/nginx/biaozhun-headers.conf",
    "limits.conf": "etc/nginx/biaozhun-limits.conf",
}
REVISION_PATH = "etc/nginx/biaozhun-revision.conf"
OCI_MANIFEST = "application/vnd.oci.image.manifest.v1+json"
OCI_CONFIG = "application/vnd.oci.image.config.v1+json"
OCI_LAYER_GZIP = "application/vnd.oci.image.layer.v1.tar+gzip"
SOURCE_URL = "https://github.com/PacificStudio/peiyu-biaozhun-cn"


class Precondition(Exception):
    pass


def git(repo: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(repo), "-c", "core.quotePath=false", *args], check=True, capture_output=True).stdout


# ---------- 站点文件 ----------

def site_entries(repo: Path, commit: str) -> list[dict]:
    """build/site 下的普通文件：路径（相对 build/site）、blob、大小。"""
    out = []
    for rec in git(repo, "ls-tree", "-r", "-z", "-l", "--full-tree", commit, "--", SITE_PREFIX).split(b"\0"):
        if not rec:
            continue
        meta, path = rec.split(b"\t", 1)
        mode, kind, blob, size = meta.decode().split()
        rel = path.decode("utf-8")[len(SITE_PREFIX):]
        if any(part.startswith(".") for part in rel.split("/")):
            print(f"[build] 跳过隐藏文件 {rel}", file=sys.stderr)
            continue
        if kind != "blob" or mode not in ("100644", "100755"):
            raise Precondition(f"build/site/{rel} 不是普通文件（{mode} {kind}），拒绝")
        if BAD_CHARS & set(rel):
            raise Precondition(f"文件名含不允许的字符：{rel!r}")
        ext = os.path.splitext(rel)[1].lower()
        if ext not in ALLOWED_EXT:
            raise Precondition(f"未登记的扩展名 {ext or '（无）'}：{rel}；先在 build_image.py、check_site.py 与 nginx.conf 里登记")
        out.append({"rel": rel, "blob": blob, "size": int(size)})
    if not out:
        raise Precondition(f"{commit} 的 build/site 下没有文件")
    for need in ("index.html", "L01/index.html"):
        if need not in {e["rel"] for e in out}:
            raise Precondition(f"build/site 缺 {need}")
    return sorted(out, key=lambda e: e["rel"])


def last_change_times(repo: Path, commit: str) -> dict[str, int]:
    """每个文件最后一次改动所在提交的时间（提交者时间，秒）。浅克隆找不到的由调用方退回提交时间。"""
    times: dict[str, int] = {}
    current = None
    for line in git(repo, "log", "--format=@@%ct", "--name-only", "--no-renames", commit, "--", SITE_PREFIX).decode("utf-8").splitlines():
        if line.startswith("@@"):
            current = int(line[2:])
        elif line and current is not None and line.startswith(SITE_PREFIX):
            times.setdefault(line[len(SITE_PREFIX):], current)
    return times


# ---------- 可复现的层 ----------

class Hashing(io.RawIOBase):
    """边写边算 sha256 与字节数，再转给下游（可为 None）。"""

    def __init__(self, sink=None):
        self.sink, self.h, self.n = sink, hashlib.sha256(), 0

    def writable(self):
        return True

    def write(self, b):
        self.h.update(b)
        self.n += len(b)
        if self.sink is not None:
            self.sink.write(b)
        return len(b)


def tar_info(name: str, *, size: int = 0, mtime: int, is_dir: bool = False) -> tarfile.TarInfo:
    ti = tarfile.TarInfo(name + ("/" if is_dir else ""))
    ti.type = tarfile.DIRTYPE if is_dir else tarfile.REGTYPE
    ti.mode = 0o755 if is_dir else 0o644
    ti.uid = ti.gid = 0
    ti.uname = ti.gname = ""
    ti.mtime = mtime
    ti.size = 0 if is_dir else size
    return ti


# 基础镜像里已有、属主与权限要保持原样的目录（nginx-unprivileged 的 /etc/nginx 属 101:0），层里不写它们的目录项
KEEP_BASE_DIRS = {"etc", "etc/nginx"}


def layer_dirs(paths: list[tuple[str, int]]) -> list[tuple[str, int]]:
    """各文件的上级目录（不含根与 KEEP_BASE_DIRS），修改时间取目录下最新的文件。"""
    dirs: dict[str, int] = {}
    for path, mtime in paths:
        parts = path.split("/")[:-1]
        for i in range(1, len(parts) + 1):
            d = "/".join(parts[:i])
            if d not in KEEP_BASE_DIRS:
                dirs[d] = max(dirs.get(d, 0), mtime)
    return sorted(dirs.items())


def write_layer(layout: Path, name: str, items: list[dict], level: int) -> dict:
    """items：{path, mtime, size, data() → 可读流或 bytes}。同样的 items 得到同样的 digest；按 items 摘要缓存，命中就不再压缩。"""
    key = hashlib.sha256(json.dumps([[i["path"], i["mtime"], i["size"], i["key"]] for i in items] + [level]).encode()).hexdigest()
    cache = layout / "biaozhun-layer-cache" / f"{key}.json"
    if cache.is_file():
        desc = json.loads(cache.read_text())
        if (layout / "blobs" / "sha256" / desc["digest"].split(":", 1)[1]).is_file():
            print(f"[build] 层 {name}：沿用 {desc['digest'][:19]}（{desc['size'] / 2**20:.1f} MiB）", file=sys.stderr)
            return desc
    tmp = layout / "blobs" / "sha256" / f".tmp-{key}"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    with open(tmp, "wb") as raw:
        packed = Hashing(raw)
        with gzip.GzipFile(filename="", mode="wb", fileobj=packed, mtime=0, compresslevel=level) as gz:
            plain = Hashing(gz)
            with tarfile.open(fileobj=plain, mode="w|", format=tarfile.PAX_FORMAT, encoding="utf-8") as tar:
                for d, mtime in layer_dirs([(i["path"], i["mtime"]) for i in items]):
                    tar.addfile(tar_info(d, mtime=mtime, is_dir=True))
                for i in items:
                    src = i["data"]()
                    if isinstance(src, bytes):
                        tar.addfile(tar_info(i["path"], size=len(src), mtime=i["mtime"]), io.BytesIO(src))
                    else:
                        with src as proc:
                            tar.addfile(tar_info(i["path"], size=i["size"], mtime=i["mtime"]), proc.stdout)
                            leftover = proc.stdout.read(1)
                        if proc.returncode or leftover:
                            raise Precondition(f"读 git 对象 {i['key']} 出错（{i['path']}）")
    digest = "sha256:" + packed.h.hexdigest()
    tmp.replace(layout / "blobs" / "sha256" / packed.h.hexdigest())
    desc = {"digest": digest, "diff_id": "sha256:" + plain.h.hexdigest(), "size": packed.n, "plain": plain.n}
    cache.parent.mkdir(exist_ok=True)
    cache.write_text(json.dumps(desc))
    print(f"[build] 层 {name}：{digest[:19]}（{packed.n / 2**20:.1f} MiB）", file=sys.stderr)
    return desc


# ---------- OCI 目录 ----------

def read_blob(layout: Path, digest: str) -> bytes:
    return (layout / "blobs" / "sha256" / digest.split(":", 1)[1]).read_bytes()


def put_blob(layout: Path, data: bytes) -> str:
    h = hashlib.sha256(data).hexdigest()
    path = layout / "blobs" / "sha256" / h
    if not path.is_file():
        path.write_bytes(data)
    return "sha256:" + h


def find_ref(index: dict, ref: str) -> dict:
    for m in index.get("manifests", []):
        if m.get("annotations", {}).get("org.opencontainers.image.ref.name") == ref:
            return m
    raise Precondition(f"OCI 目录里没有 ref {ref}；先用 skopeo 把基础镜像拉成 oci:<layout>:base")


def build(args) -> dict:
    repo, layout, conf = Path(args.repo), Path(args.layout), Path(args.conf)
    commit = git(repo, "rev-parse", "--verify", f"{args.commit}^{{commit}}").decode().strip()
    commit_time = int(git(repo, "show", "-s", "--format=%ct", commit).decode().strip())
    index = json.loads((layout / "index.json").read_text())
    base_manifest = json.loads(read_blob(layout, find_ref(index, "base")["digest"]))
    if base_manifest.get("mediaType", OCI_MANIFEST) != OCI_MANIFEST:
        raise Precondition(f"基础镜像 manifest 类型是 {base_manifest.get('mediaType')}，要 OCI（skopeo copy 到 oci: 时会转换）")
    base_config = json.loads(read_blob(layout, base_manifest["config"]["digest"]))

    entries = site_entries(repo, commit)
    times = last_change_times(repo, commit)

    def site_item(e: dict) -> dict:
        blob = e["blob"]
        return {
            "path": f"{IMAGE_ROOT}/{e['rel']}",
            "mtime": times.get(e["rel"], commit_time),
            "size": e["size"],
            "key": blob,
            "data": lambda: subprocess.Popen(["git", "-C", str(repo), "cat-file", "blob", blob], stdout=subprocess.PIPE),
        }

    videos = [site_item(e) for e in entries if e["rel"].lower().endswith(".mp4")]
    others = [site_item(e) for e in entries if not e["rel"].lower().endswith(".mp4")]
    conf_items = []
    for src, dst in sorted(CONF_FILES.items()):
        data = (conf / src).read_bytes()
        conf_items.append({"path": dst, "mtime": commit_time, "size": len(data), "key": hashlib.sha256(data).hexdigest(), "data": (lambda d=data: d)})
    rev = f'add_header X-Site-Revision "{commit[:12]}" always;\n'.encode()
    conf_items.append({"path": REVISION_PATH, "mtime": commit_time, "size": len(rev), "key": hashlib.sha256(rev).hexdigest(), "data": (lambda: rev)})
    conf_items.sort(key=lambda i: i["path"])

    layers = [
        ("视频", write_layer(layout, "视频", videos, 1), f"{len(videos)} 个 mp4"),
        ("配置", write_layer(layout, "配置", conf_items, 6), "nginx 配置与站点提交号"),
        ("站点", write_layer(layout, "站点", others, 6), f"{len(others)} 个网页、脚本、字幕与数据文件"),
    ]

    created = dt.datetime.fromtimestamp(commit_time, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    config = json.loads(json.dumps(base_config))
    config["created"] = created
    config.setdefault("config", {}).setdefault("Labels", {})
    config["config"]["Labels"] = {
        **(config["config"]["Labels"] or {}),
        "org.opencontainers.image.source": SOURCE_URL,
        "org.opencontainers.image.revision": commit,
        "org.opencontainers.image.title": "biaozhun-site",
    }
    config["config"].pop("Healthcheck", None)
    config["rootfs"]["diff_ids"] = list(config["rootfs"]["diff_ids"]) + [d["diff_id"] for _, d, _ in layers]
    config["history"] = list(config.get("history", [])) + [
        {"created": created, "created_by": f"biaozhun-site build_image.py: {name}（{note}）"} for name, _, note in layers
    ]
    config_bytes = json.dumps(config, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    config_digest = put_blob(layout, config_bytes)

    manifest = {
        "schemaVersion": 2,
        "mediaType": OCI_MANIFEST,
        "config": {"mediaType": OCI_CONFIG, "digest": config_digest, "size": len(config_bytes)},
        "layers": list(base_manifest["layers"]) + [
            {"mediaType": OCI_LAYER_GZIP, "digest": d["digest"], "size": d["size"]} for _, d, _ in layers
        ],
        "annotations": {"org.opencontainers.image.revision": commit, "org.opencontainers.image.source": SOURCE_URL},
    }
    manifest_bytes = json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    manifest_digest = put_blob(layout, manifest_bytes)

    index["manifests"] = [m for m in index.get("manifests", []) if m.get("annotations", {}).get("org.opencontainers.image.ref.name") != args.tag]
    index["manifests"].append({
        "mediaType": OCI_MANIFEST,
        "digest": manifest_digest,
        "size": len(manifest_bytes),
        "annotations": {"org.opencontainers.image.ref.name": args.tag},
    })
    tmp = layout / "index.json.tmp"
    tmp.write_text(json.dumps(index, separators=(",", ":")))
    tmp.replace(layout / "index.json")
    return {
        "tag": args.tag,
        "commit": commit,
        "manifest": manifest_digest,
        "files": len(entries),
        "bytes": sum(e["size"] for e in entries),
        "layers": {name: d["size"] for name, d, _ in layers},
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--repo", required=True, help="本仓库的完整克隆（要有完整历史，用于取每个文件的修改时间）")
    ap.add_argument("--commit", required=True)
    ap.add_argument("--layout", required=True, help="OCI 目录，已含 ref 为 base 的基础镜像")
    ap.add_argument("--conf", required=True, help="deploy/image")
    ap.add_argument("--tag", required=True)
    args = ap.parse_args()
    try:
        result = build(args)
    except Precondition as exc:
        print(f"[build] 前置条件不满足：{exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
