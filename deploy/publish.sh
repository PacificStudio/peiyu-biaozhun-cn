#!/usr/bin/env bash
# 发布或更新国内站 https://www.peiyuzhineng.com/biaozhun/（deploy/README.md）。
#
#   deploy/publish.sh [提交号]
#
# 不填提交号就发本仓库当前检出的提交（HEAD）；填旧提交号就是回退或固定到那一版（站点取那个提交的 build/site，
# nginx 配置与 k8s 清单取当前检出的 deploy/）。本仓库必须是完整克隆（不能 --depth）：每个文件的修改时间取自 git 记录，
# 浅克隆会让视频层的 digest 变掉、整片重推。
#
# 步骤：组装镜像（视频单独一层，视频没变就只推几 KB）→ 推 SWR 广州 → kubectl apply → 等滚动更新
# → 对线上地址冒烟（不过就自动回退到上一版）。需要 git、python3、skopeo；不用 docker build。
#
# 必填环境变量（凭据不进本仓库，见 README「发布机准备」）：
#   BIAOZHUN_KUBECTL=CMD   固定指向上海集群的 kubectl（不读默认 kubeconfig，防止发到别的集群）
#   BIAOZHUN_SWR_ENV=FILE  含 SWR_CN_REGISTRY、SWR_CN_USERNAME、SWR_PASSWORD 的 env 文件（只读这三个）
# 可选：
#   BIAOZHUN_CACHE=DIR     镜像层缓存（默认 ~/.cache/biaozhun-site，每版视频约 700 MB）
#   BIAOZHUN_LOCAL_SMOKE=1 推送前先在本机 docker 里起候选容器全量冒烟（改了 deploy/image 下的配置时建议开）
#   BIAOZHUN_DRY_RUN=1     只构建与本机检查，不推镜像、不改集群（不需要上面两个必填变量）
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO=$(git -C "$HERE" rev-parse --show-toplevel)
CACHE=${BIAOZHUN_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/biaozhun-site}
# 与 www、jianyi 课程站同一个固定 digest 的非 root nginx（多架构索引，取 linux/amd64）
BASE_IMAGE=docker.io/nginxinc/nginx-unprivileged@sha256:b5047b9b76845eac124358373c6852377c52e4b05834a47647e955dd91cb8f1e
IMAGE_REPO=swr.cn-south-1.myhuaweicloud.com/pacificstudio/biaozhun-site
NS=oneai-staging
PUBLIC=https://www.peiyuzhineng.com/biaozhun/

say() { printf '[publish %s] %s\n' "$(date +%H:%M:%S)" "$*"; }
die() { say "失败：$*" >&2; exit 1; }

for tool in git python3 skopeo; do command -v "$tool" >/dev/null || die "缺 $tool"; done
DRY=${BIAOZHUN_DRY_RUN:-0}
if [[ $DRY != 1 ]]; then
  [[ -n ${BIAOZHUN_KUBECTL:-} ]] || die "没设 BIAOZHUN_KUBECTL（固定指向上海集群的 kubectl，见 README「发布机准备」）"
  [[ -n ${BIAOZHUN_SWR_ENV:-} && -r ${BIAOZHUN_SWR_ENV:-} ]] || die "BIAOZHUN_SWR_ENV 没设或读不到（SWR 凭据 env 文件，见 README）"
  K=$BIAOZHUN_KUBECTL
fi
[[ $(git -C "$REPO" rev-parse --is-shallow-repository) == false ]] || die "$REPO 是浅克隆，先 git -C $REPO fetch --unshallow"

WORK=$(mktemp -d "${TMPDIR:-/tmp}/biaozhun-publish.XXXXXX")
cleanup() { rm -rf -- "$WORK"; }
trap cleanup EXIT
mkdir -p "$CACHE"

# 1. 要发的提交；不在 GitHub main 上就提醒（国内站会和 GitHub Pages 不一致）
if [[ -n ${1:-} ]]; then
  git -C "$REPO" cat-file -e "${1}^{commit}" 2>/dev/null || git -C "$REPO" fetch --quiet origin "$1"
  COMMIT=$(git -C "$REPO" rev-parse --verify "${1}^{commit}")
else
  COMMIT=$(git -C "$REPO" rev-parse --verify HEAD)
fi
if git -C "$REPO" fetch --quiet origin main 2>/dev/null; then
  git -C "$REPO" merge-base --is-ancestor "$COMMIT" FETCH_HEAD || say "提醒：${COMMIT:0:12} 还不在 GitHub 的 main 上（没推送？）"
else
  say "提醒：读不到 GitHub 的 main，没核对 ${COMMIT:0:12} 是否已推送"
fi
[[ -z $(git -C "$REPO" status --porcelain -- deploy) ]] || say "提醒：deploy/ 有未提交的改动，这次发布会用工作区里的版本"
say "站点提交 ${COMMIT:0:12}：$(git -C "$REPO" show -s --format='%cd %s' --date=format:'%m-%d %H:%M' "$COMMIT")"

# 2. 镜像 tag：s<站点提交>-r<配方>（配方 = deploy/image 下的配置、build_image.py 与基础镜像）
RECIPE=$( { printf '%s\n' "$BASE_IMAGE"; cat "$HERE/build_image.py" "$HERE"/image/*.conf; } | sha256sum | cut -c1-12)
TAG=s${COMMIT:0:12}-r$RECIPE

# 3. 基础镜像进本地 OCI 目录（只第一次拉）
if ! grep -q '"org.opencontainers.image.ref.name":"base"' "$CACHE/oci/index.json" 2>/dev/null; then
  say "拉基础镜像"
  skopeo copy --quiet --override-os linux --override-arch amd64 "docker://$BASE_IMAGE" "oci:$CACHE/oci:base"
fi

# 4. 组装镜像
python3 "$HERE/build_image.py" --repo "$REPO" --commit "$COMMIT" --layout "$CACHE/oci" --conf "$HERE/image" --tag "$TAG" >"$WORK/build.json"
MANIFEST=$(python3 -c 'import json,sys; print(json.loads(open(sys.argv[1]).read().splitlines()[-1])["manifest"])' "$WORK/build.json")
say "镜像 $TAG（$MANIFEST）"

# 5. 可选：本机候选容器全量冒烟（和 Pod 一样：只读根、uid 101、去掉全部 capability）
if [[ ${BIAOZHUN_LOCAL_SMOKE:-0} == 1 ]]; then
  command -v docker >/dev/null || die "BIAOZHUN_LOCAL_SMOKE=1 要 docker"
  LOCAL_TAG=biaozhun-site:local-$TAG
  NAME=biaozhun-site-smoke-$$
  # skopeo 1.13 直接写 docker-daemon 会断管，改走 docker-archive
  skopeo copy --quiet "oci:$CACHE/oci:$TAG" "docker-archive:$WORK/image.tar:$LOCAL_TAG"
  docker load -q -i "$WORK/image.tar" >/dev/null && rm -f -- "$WORK/image.tar"
  docker run -d --name "$NAME" --read-only --tmpfs /tmp:size=16m --user 101:101 --cap-drop ALL \
    --security-opt no-new-privileges -p 127.0.0.1::8080 "$LOCAL_TAG" >/dev/null
  PORT=$(docker port "$NAME" 8080/tcp | head -1 | sed 's/.*://')
  sleep 2
  set +e
  python3 "$HERE/check_site.py" --base "http://127.0.0.1:$PORT/biaozhun/" --repo "$REPO" --commit "$COMMIT" --all
  rc=$?
  set -e
  docker rm -f "$NAME" >/dev/null
  docker rmi "$LOCAL_TAG" >/dev/null
  [[ $rc == 0 ]] || die "本机候选容器冒烟不过，未推送"
fi

if [[ $DRY == 1 ]]; then
  say "BIAOZHUN_DRY_RUN=1：到此为止，未推送、未改集群"
  exit 0
fi

# 6. 推 SWR 广州（凭据只进临时 authfile，退出即删）
(
  # 不 export：env 文件里的变量只在这个子 shell 里，不传给任何子进程；密码经 stdin 给 skopeo
  # shellcheck disable=SC1090
  . "$BIAOZHUN_SWR_ENV"
  [[ -n ${SWR_CN_REGISTRY:-} && -n ${SWR_CN_USERNAME:-} && -n ${SWR_PASSWORD:-} ]] || die "$BIAOZHUN_SWR_ENV 里缺 SWR_CN_REGISTRY、SWR_CN_USERNAME 或 SWR_PASSWORD"
  printf '%s' "$SWR_PASSWORD" | skopeo login --authfile "$WORK/auth.json" -u "$SWR_CN_USERNAME" --password-stdin "$SWR_CN_REGISTRY" >/dev/null
)
say "推送（已有的层会跳过）"
skopeo copy --quiet --retry-times 3 --preserve-digests --authfile "$WORK/auth.json" --digestfile "$WORK/digest" \
  "oci:$CACHE/oci:$TAG" "docker://$IMAGE_REPO:$TAG"
rm -f -- "$WORK/auth.json"
[[ $(cat "$WORK/digest") == "$MANIFEST" ]] || die "推上去的 digest $(cat "$WORK/digest") 与构建的 $MANIFEST 不一致"
IMAGE=$IMAGE_REPO:$TAG@$MANIFEST

# 7. 上线：渲染清单并 apply；滚动更新失败就回退
sed -e "s|__IMAGE__|$IMAGE|" -e "s|__REVISION__|${COMMIT:0:12}|" "$HERE/k8s/site.yaml" >"$WORK/site.yaml"
PREV=$($K -n "$NS" get deploy biaozhun-site -o jsonpath='{.spec.template.spec.containers[0].image}' 2>/dev/null || true)
$K apply -f "$WORK/site.yaml"
$K apply -f "$HERE/k8s/ingress.yaml"
# ONEAI_KUBECTL_REQUEST_TIMEOUT 给集群的 kubectl 包装脚本放宽单次请求超时；普通 kubectl 会忽略它
if ! ONEAI_KUBECTL_REQUEST_TIMEOUT=11m $K -n "$NS" rollout status deploy/biaozhun-site --timeout=10m; then
  if [[ -n $PREV ]]; then $K -n "$NS" rollout undo deploy/biaozhun-site; fi
  die "滚动更新没完成${PREV:+，已回退到 ${PREV##*/}}；看 $K -n $NS describe pod -l app.kubernetes.io/name=biaozhun-site"
fi

# 8. 线上冒烟（等首页换到新提交）；不过再试一次，仍不过就回退
smoke() { python3 "$HERE/check_site.py" --base "$PUBLIC" --repo "$REPO" --commit "$COMMIT" --wait 180; }
if ! smoke; then
  say "线上冒烟不过，30 秒后重试一次"
  sleep 30
  if ! smoke; then
    if [[ -n $PREV && $PREV != "$IMAGE" ]]; then
      $K -n "$NS" rollout undo deploy/biaozhun-site
      die "线上冒烟两次不过，已回退到 ${PREV##*/}"
    fi
    die "线上冒烟两次不过"
  fi
fi
say "完成：$PUBLIC 已是 ${COMMIT:0:12}（镜像 $TAG）"
