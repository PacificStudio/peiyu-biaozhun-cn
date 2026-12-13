# 国内部署：https://www.peiyuzhineng.com/biaozhun/

本仓库 `build/site/` 的国内站点，挂在培玉智能官网域名的子路径 `/biaozhun/`（12-13 选定：官网首页不动，不加 DNS，
不签新证书）。和 GitHub Pages 预览是同一份文件。

跑在火山引擎上海的 Kubernetes 集群里：命名空间 `oneai-staging` 里一个非 root 的 nginx 静态容器，和同集群的 jianyi、math
两个课程站做法一样。入口是一个单独的 Ingress，只接管 `www.peiyuzhineng.com` 的 `/biaozhun` 前缀，复用官网的证书 Secret；
官网自己的 Ingress 和部署一个字都不改。

视频直接打进镜像（约 750 MB），不另挂存储：节点磁盘够，拉一次约 35 秒；集群只有本地盘，挂卷会把 Pod 绑死在一台节点上，
用对象存储又要另开公开读和按流量计费。视频单独一层，视频不变时更新只推几 KB 到几 MB。

## 组成

| 路径 | 内容 |
|---|---|
| `publish.sh` | 一条命令发布或更新：构建、推送、上线、冒烟，不过自动回退 |
| `build_image.py` | 从本仓库的某个提交组装镜像（OCI 目录），只用 Python 标准库，不用 docker build |
| `check_site.py` | 冒烟：对照仓库里的文件逐个查状态、长度、类型、Range、gzip、跳转与响应头 |
| `image/` | `nginx.conf`、每个 location 共用的响应头、视频限速 |
| `k8s/site.yaml` | Deployment（1 副本）、Service、NetworkPolicy；镜像与站点提交号两个占位符由 `publish.sh` 填 |
| `k8s/ingress.yaml` | 只加 `www.peiyuzhineng.com` 的 `/biaozhun` 前缀 |
| `test_biaozhun_site.py` | 单元测试 |

镜像：`swr.cn-south-1.myhuaweicloud.com/pacificstudio/biaozhun-site:s<站点提交前 12 位>-r<配方摘要前 12 位>`
（私有仓库，节点用 `oneai-staging` 里的拉取凭据 `swr-pull`）。层：基础镜像 → 视频（mp4）→ 配置（nginx 配置与站点提交号）
→ 其余站点文件。每个文件的修改时间取它在 git 里最后一次改动的提交时间，所以同一个提交总是得到同一个 digest，
内容变了 ETag / Last-Modified 也跟着变。

## 发布机准备（一次）

发布机要能连到集群 API，并装有 `git`、`python3`、`skopeo`。

1. 本仓库的**完整**克隆（不能 `--depth`，`publish.sh` 会检查）：
   `git clone https://github.com/PacificStudio/peiyu-biaozhun-cn.git`
2. 两个环境变量指向凭据（凭据不进本仓库）：

   | 变量 | 含义 | 现在的发布机上 |
   |---|---|---|
   | `BIAOZHUN_KUBECTL` | 固定指向上海集群的 kubectl 命令 | OneAI 仓库主检出里的 `.codex/skills/volcengine-shanghai-k8s-ops/scripts/kubectl-oneai`（它锁定 kubeconfig 与 context，不会发到别的集群） |
   | `BIAOZHUN_SWR_ENV` | env 文件，含 `SWR_CN_REGISTRY`、`SWR_CN_USERNAME`、`SWR_PASSWORD` | OneAI 仓库主检出里的 `.codex/secret/swr-credentials.env` |

   不经 OneAI 仓库也行：`BIAOZHUN_KUBECTL="kubectl --kubeconfig <集群 kubeconfig> --context <context>"`，
   `BIAOZHUN_SWR_ENV` 指向任何含那三个变量的文件。不要用不带 `--kubeconfig/--context` 的裸 `kubectl`。

## 更新站点内容（一条命令）

照旧在本仓库改内容、重新生成，把 `build/site` 的改动提交并推到 `main`（GitHub Pages 另用 `pipeline/publish_pages.sh`）。
然后在发布机上：

```bash
export BIAOZHUN_KUBECTL=<OneAI 主检出>/.codex/skills/volcengine-shanghai-k8s-ops/scripts/kubectl-oneai
export BIAOZHUN_SWR_ENV=<OneAI 主检出>/.codex/secret/swr-credentials.env
cd <本仓库克隆> && git pull --ff-only && deploy/publish.sh
```

`publish.sh` 默认发当前检出的提交（HEAD），不在 GitHub 的 `main` 上时会提醒。它会：组装镜像 → 推 SWR 广州（已有的层跳过）
→ `kubectl apply` → 等滚动更新（先起新 Pod 再停旧的，不中断）→ 等线上首页的 `X-Site-Revision` 变成这个提交，再对线上冒烟。
滚动更新失败或冒烟两次不过，自动回退到上一版并以非 0 退出。视频没变时整个过程约 1 分钟。

- 改了 `deploy/image/` 下的 nginx 配置：加 `BIAOZHUN_LOCAL_SMOKE=1`，推送前在本机 docker 里起候选容器全量冒烟
  （不 build，只 `docker load`，跑完删掉）。
- 只想看能不能构建：`BIAOZHUN_DRY_RUN=1 deploy/publish.sh`（不需要凭据）。
- 回退或固定到某一版：`deploy/publish.sh <旧提交号>`（站点用那个提交的 `build/site`，配置用当前的 `deploy/`）；
  或者直接 `$BIAOZHUN_KUBECTL -n oneai-staging rollout undo deploy/biaozhun-site`。
- 镜像层缓存在 `~/.cache/biaozhun-site/oci`（`BIAOZHUN_CACHE` 可改），每版视频约 700 MB。占地方了整个删掉即可，
  下次发布会重新拉基础镜像、重新组装，推送时 SWR 上已有的层照样跳过。

## nginx 行为

- 只服务 `/biaozhun/…`：容器里站点在 `/srv/www/biaozhun/`，nginx `root /srv/www`，地址不用改写。其他路径 404。
- `/biaozhun` 301 到 `/biaozhun/`，`/biaozhun/L01` 301 到 `/biaozhun/L01/`（只写路径）；目录不列文件。
- 类型：`.mp4` `video/mp4`，`.vtt` `text/vtt; charset=utf-8`，`.js` `application/javascript; charset=utf-8`，`.docx` 为 Word 类型，
  其余见 `check_site.py`。表外的扩展名在组装镜像时就会被拒绝，先在 `build_image.py`、`check_site.py` 里登记。
- 缓存：html `no-cache`；`assets/`（带 `?v=`）7 天；其余 1 天。文本运行时 gzip；mp4 不压缩，Range 照常。
- 响应头：`X-Robots-Tag: noindex, nofollow`（与 jianyi、math 一致，不让搜索引擎收录；要收录就删 `image/headers.conf`
  里那一行再发布）、`nosniff`、`Referrer-Policy`、`X-Site-Revision`（站点提交号）。

## 限速

视频走集群的公网入口，和官网、jianyi、math 共用出口带宽，所以按 math 课程站的算法与取值只限 `.mp4`：单连接先放 128 KB、
之后 128 KB/s（视频平均约 240 kbps，约 4 倍），全站同时 24 路、单 IP 同时 12 路，全站请求 10 次/秒（HEAD 不计），
超出回 503。最坏出口 ≈ 24 × 128 KB/s + 10 × 128 KB ≈ 4.4 MB/s（约 36 Mbps）。

12-13 决定先保持这个取值。一个班在同一出口 IP 同时看，12 路可能不够；要放宽就改 `image/limits.conf` 再跑 `publish.sh`，
代价是多占公网入口的带宽。

## 首次上线（12-13）

1. 构建并推送镜像（SWR 广州首次推送时自动建私有仓库 `biaozhun-site`）。
2. 只 apply `k8s/site.yaml`，等 Pod 就绪，用 port-forward 对 Pod 全量冒烟（311 项）。
3. 记下官网、根域名、jianyi、math 的状态基线，再 apply `k8s/ingress.yaml`，对线上全量冒烟并复测基线，两次基线一致。

## 下线

```bash
K=$BIAOZHUN_KUBECTL
$K -n oneai-staging delete ingress biaozhun-site      # 先撤入口：/biaozhun/ 回到官网（官网的 404 页）
$K -n oneai-staging delete deploy,svc -l app.kubernetes.io/name=biaozhun-site
$K -n oneai-staging delete networkpolicy biaozhun-site-ingress
```

不影响官网的任何对象。SWR 上的镜像另在华为云控制台删。

## 本地验证

```bash
python3 -m unittest discover -s deploy -p 'test_*.py'
BIAOZHUN_DRY_RUN=1 BIAOZHUN_LOCAL_SMOKE=1 deploy/publish.sh   # 构建 + 本机候选容器全量冒烟，不推不改集群
```
