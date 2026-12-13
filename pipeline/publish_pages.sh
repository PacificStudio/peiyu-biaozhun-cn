#!/usr/bin/env bash
# 把 build/site 拆成 gh-pages 分支并推送，GitHub Pages 从该分支根目录发布。
# 用法：先提交 main 上的 build/site 改动，再运行 pipeline/publish_pages.sh
set -euo pipefail
cd "$(dirname "$0")/.."
git subtree split --prefix=build/site -b gh-pages-tmp >/dev/null
git push -f origin gh-pages-tmp:gh-pages
git branch -D gh-pages-tmp >/dev/null
