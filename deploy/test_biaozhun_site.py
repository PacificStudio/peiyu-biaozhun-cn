"""biaozhun-site 的单元测试（deploy/README.md）：python3 -m unittest discover -s deploy -p 'test_*.py'

用临时 git 仓库和一个假的基础镜像目录跑 build_image.py，不联网、不用 docker。
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import build_image  # noqa: E402
import check_site  # noqa: E402

T1, T2 = 1765000000, 1765100000  # 两次提交的时间


def run(*args, cwd, env=None):
    subprocess.run(args, cwd=cwd, check=True, capture_output=True, env={**os.environ, **(env or {})})


def commit(repo: Path, when: int, msg: str) -> str:
    stamp = f"@{when} +0800"
    env = {"GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
    run("git", "add", "-A", cwd=repo)
    run("git", "commit", "-q", "-m", msg, cwd=repo, env=env)
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def write(repo: Path, rel: str, data: bytes) -> None:
    path = repo / "build" / "site" / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def fake_base(layout: Path) -> None:
    """一个只有一层空 tar 的 OCI 基础镜像，ref 名 base。"""
    blobs = layout / "blobs" / "sha256"
    blobs.mkdir(parents=True)

    def put(data: bytes) -> str:
        h = hashlib.sha256(data).hexdigest()
        (blobs / h).write_bytes(data)
        return "sha256:" + h

    plain = io.BytesIO()
    with tarfile.open(fileobj=plain, mode="w", format=tarfile.PAX_FORMAT):
        pass
    layer = gzip.compress(plain.getvalue(), mtime=0)
    config = json.dumps({"architecture": "amd64", "os": "linux", "config": {"User": "101", "Cmd": ["nginx", "-g", "daemon off;"]},
                         "rootfs": {"type": "layers", "diff_ids": ["sha256:" + hashlib.sha256(plain.getvalue()).hexdigest()]},
                         "history": [{"created_by": "base"}]}).encode()
    manifest = json.dumps({"schemaVersion": 2, "mediaType": build_image.OCI_MANIFEST,
                           "config": {"mediaType": build_image.OCI_CONFIG, "digest": put(config), "size": len(config)},
                           "layers": [{"mediaType": build_image.OCI_LAYER_GZIP, "digest": put(layer), "size": len(layer)}]}).encode()
    (layout / "index.json").write_text(json.dumps({"schemaVersion": 2, "manifests": [
        {"mediaType": build_image.OCI_MANIFEST, "digest": put(manifest), "size": len(manifest),
         "annotations": {"org.opencontainers.image.ref.name": "base"}}]}))
    (layout / "oci-layout").write_text('{"imageLayoutVersion":"1.0.0"}')


class BuildImageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="biaozhun-test-"))
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        run("git", "init", "-q", "-b", "main", cwd=self.repo)
        write(self.repo, "index.html", b"<a href=L01/>v1</a>")
        write(self.repo, "L01/index.html", b"<p>L01</p>")
        write(self.repo, "assets/site.js", b"console.log(1)")
        write(self.repo, "videos/L01-第一章.mp4", os.urandom(200_000))
        write(self.repo, "videos/L01-第一章.zh.vtt", b"WEBVTT\n")
        write(self.repo, ".nojekyll", b"")
        self.c1 = commit(self.repo, T1, "one")
        write(self.repo, "index.html", b"<a href=L01/>v2</a>")
        self.c2 = commit(self.repo, T2, "two")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def build(self, rev: str, name: str, layout: Path | None = None) -> tuple[dict, Path]:
        if layout is None:
            layout = self.tmp / name
            fake_base(layout)
        args = type("A", (), {"repo": str(self.repo), "commit": rev, "layout": str(layout), "conf": str(HERE / "image"), "tag": name})
        return build_image.build(args), layout

    def layers(self, layout: Path, result: dict) -> list[tarfile.TarFile]:
        manifest = json.loads(build_image.read_blob(layout, result["manifest"]))
        out = []
        for desc in manifest["layers"][1:]:
            out.append(tarfile.open(fileobj=io.BytesIO(gzip.decompress(build_image.read_blob(layout, desc["digest"])))))
        return out

    def test_same_commit_same_digest_without_cache(self):
        a, _ = self.build(self.c2, "a")
        b, _ = self.build(self.c2, "b")
        self.assertEqual(a["manifest"], b["manifest"])

    def test_video_layer_unchanged_when_only_pages_change(self):
        old, lo = self.build(self.c1, "old")
        new, ln = self.build(self.c2, "new")
        mo = json.loads(build_image.read_blob(lo, old["manifest"]))["layers"]
        mn = json.loads(build_image.read_blob(ln, new["manifest"]))["layers"]
        self.assertEqual(mo[1]["digest"], mn[1]["digest"], "视频层应不变")
        self.assertNotEqual(mo[3]["digest"], mn[3]["digest"], "站点层应变")

    def test_layer_contents_modes_and_mtimes(self):
        result, layout = self.build(self.c2, "x")
        videos, conf, site = self.layers(layout, result)
        root = build_image.IMAGE_ROOT
        names = {m.name: m for t in (videos, conf, site) for m in t.getmembers()}
        mp4 = f"{root}/videos/L01-第一章.mp4"
        self.assertIn(mp4, [m.name for m in videos.getmembers()])
        self.assertEqual(names[mp4].mtime, T1)  # 视频没改，修改时间是第一次提交
        self.assertEqual(names[f"{root}/index.html"].mtime, T2)  # 改过的网页跟着变，ETag 也会变
        self.assertNotIn(f"{root}/.nojekyll", names)
        for m in names.values():
            self.assertEqual((m.uid, m.gid), (0, 0), m.name)
            self.assertEqual(m.mode, 0o755 if m.isdir() else 0o644, m.name)
        conf_names = [m.name for m in conf.getmembers()]
        self.assertNotIn("etc", conf_names)
        self.assertNotIn("etc/nginx", conf_names)  # 保留基础镜像里 /etc/nginx 的属主
        rev = conf.extractfile(build_image.REVISION_PATH).read().decode()
        self.assertIn(f'X-Site-Revision "{self.c2[:12]}"', rev)
        self.assertEqual(result["files"], 5)

    def test_rejects_symlink_and_unknown_extension(self):
        os.symlink("index.html", self.repo / "build" / "site" / "link.html")
        bad = commit(self.repo, T2 + 1, "link")
        with self.assertRaises(build_image.Precondition):
            self.build(bad, "sym")
        os.unlink(self.repo / "build" / "site" / "link.html")
        write(self.repo, "tool.exe", b"MZ")
        bad = commit(self.repo, T2 + 2, "exe")
        with self.assertRaises(build_image.Precondition):
            self.build(bad, "exe")

    def test_layer_cache_hit_gives_same_manifest(self):
        layout = self.tmp / "cached"
        fake_base(layout)
        a, _ = self.build(self.c2, "t1", layout)
        b, _ = self.build(self.c2, "t2", layout)
        self.assertEqual(a["manifest"], b["manifest"])


class ConsistencyTest(unittest.TestCase):
    def test_every_allowed_extension_has_a_content_type(self):
        self.assertLessEqual(build_image.ALLOWED_EXT, set(check_site.CONTENT_TYPES))

    def test_nginx_includes_match_image_paths(self):
        conf = (HERE / "image" / "nginx.conf").read_text()
        headers = (HERE / "image" / "headers.conf").read_text()
        for path in ("etc/nginx/biaozhun-headers.conf", "etc/nginx/biaozhun-limits.conf"):
            self.assertIn(f"include /{path};", conf)
        self.assertIn(f"include /{build_image.REVISION_PATH};", headers)
        self.assertEqual(set(build_image.CONF_FILES.values()) - {"etc/nginx/nginx.conf"},
                         {"etc/nginx/biaozhun-headers.conf", "etc/nginx/biaozhun-limits.conf"})
        self.assertIn("root /srv/www;", conf)
        self.assertEqual(build_image.IMAGE_ROOT, "srv/www/biaozhun")

    def test_ingress_only_adds_the_subpath(self):
        ing = (HERE / "k8s" / "ingress.yaml").read_text()
        self.assertIn("host: www.peiyuzhineng.com", ing)
        self.assertIn("path: /biaozhun\n", ing)
        self.assertIn("pathType: Prefix", ing)
        self.assertIn("secretName: www-peiyuzhineng-com-tls", ing)
        self.assertNotIn("path: /\n", ing)
        annotations = re.findall(r"nginx\.ingress\.kubernetes\.io/([a-z-]+):", ing)
        # 只用 location 级注解；server 级的（from-to-www-redirect、server-snippet 等）会和 www 的 Ingress 抢
        self.assertEqual(sorted(annotations), ["proxy-body-size", "proxy-buffering", "proxy-read-timeout"])

    def test_site_manifest_placeholders(self):
        site = (HERE / "k8s" / "site.yaml").read_text()
        self.assertIn("image: __IMAGE__", site)
        self.assertIn('"__REVISION__"', site)
        self.assertIn("namespace: oneai-staging", site)
        self.assertNotIn("argocd.argoproj.io", site)


class PortabilityTest(unittest.TestCase):
    """本目录在公开仓库里：不写死本机路径，不依赖别的仓库的文件；凭据只经环境变量。"""

    def test_no_machine_paths_or_other_repo_paths(self):
        for path in sorted(HERE.rglob("*")):
            if path.is_file() and path.suffix in {".py", ".sh", ".conf", ".yaml", ".md"} and path.name != Path(__file__).name:
                text = path.read_text()
                self.assertNotIn("/home/", text, path.name)
                self.assertNotIn("infra/biaozhun-site", text, path.name)
                if path.suffix != ".md":  # README 可以写明凭据在哪里
                    self.assertNotIn(".codex", text, path.name)

    def test_publish_needs_credentials_from_env(self):
        sh = (HERE / "publish.sh").read_text()
        for var in ("BIAOZHUN_KUBECTL", "BIAOZHUN_SWR_ENV"):
            self.assertIn(var, sh)
        self.assertNotIn("set -a", sh)  # 不把 env 文件里的变量 export 给子进程


if __name__ == "__main__":
    unittest.main()
