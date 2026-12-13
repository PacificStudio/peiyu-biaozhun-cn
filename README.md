# 食品标准与法规 · AI 视频课程与互动课程网站

《食品标准与法规》（余以刚主编，中国轻工业出版社，第三版）配套的 14 堂整课视频和互动课程网站。依据教材第三版和原课件，用 AI 生成讲稿、幻灯片、配音和视频；凡教材出版后修订、替代、废止或新发布的标准法规，都在视频和讲义里标出并附来源。

| | |
|---|---|
| 视频 | 14 堂整课，约 6.5 小时，中英双语字幕 |
| 讲稿 | 2297 句，逐句对应视频时间，可全文搜索 |
| 标准法规更新 | 271 条，均附来源链接（截至 2026-12-13） |
| 习题 | 选择题 203 道（随堂一问 + 课末小测），教材思考题 63 道及参考要点 |

## 目录

```
build/site/        网站全部文件，直接放到静态服务器上即可（约 710 MB，大部分是视频）
build/docs/        给教材修订用的两份 Word 文档
  第四版修订参考：标准与法规更新清单.docx
  习题库与课堂小测（含参考答案）.docx
content/LNN.json   每章的课程源文件（讲稿、幻灯片、讲义、练习、更新条目），格式见 SCHEMA.md
content/LNN.updates.md  每章标准法规核对的工作记录
pipeline/          生成工具：幻灯片渲染、配音、视频合成、网站与文档生成
web/               网站前端（页面模板、脚本、样式）
deploy/            国内站部署：镜像、nginx 配置、k8s 清单、一键发布脚本（见 deploy/README.md）
```

## 网站

纯静态网站，没有后端和数据库，不依赖境外 CDN，全站相对路径。

- 首页：课程目录、全文搜索、标准法规更新速览、现行标准法规查询入口
- `L01/` … `L14/`：每课一页，视频、逐句讲稿、小节讲义、互动练习、更新对照卡、随堂一问、课末小测、教材思考题
- `updates/`：全部标准法规更新，可按章节、状态（修订 / 替代 / 废止 / 新发布 / 更名）筛选
- `bank/`：题库，可按章节练习或随机组一套 10 题小测

部署要求：服务器支持 HTTP Range 请求（视频拖动进度条要用）；`.vtt` 返回 `text/vtt`，`.mp4` 返回 `video/mp4`，`.js` 返回 `application/javascript`。Nginx、对象存储（OSS / COS）默认都满足。本地预览：

```bash
node pipeline/serve.mjs build/site 3130   # 打开 http://127.0.0.1:3130/
```

## 在线预览（GitHub Pages）

https://pacificstudio.github.io/peiyu-biaozhun-cn/

Pages 从 `gh-pages` 分支发布，该分支只含 `build/site` 的内容。更新网站：在 main 上提交 `build/site` 的改动后运行 `pipeline/publish_pages.sh`。

## 国内部署

https://www.peiyuzhineng.com/biaozhun/

火山引擎上海集群里的 nginx 静态容器，挂在培玉智能官网域名的子路径下，和 GitHub Pages 是同一份 `build/site`。
在 main 上提交并推送 `build/site` 的改动后，在发布机上运行 `deploy/publish.sh`，约 1 分钟换到新版（不过冒烟会自动回退）。
发布机准备、凭据环境变量、回退与下线见 [deploy/README.md](deploy/README.md)。

## 修改内容后重新生成

改 `content/LNN.json` 后：

```bash
cd pipeline
python build_lesson.py L05 --check   # 只校验并渲染幻灯片
python build_lesson.py L05           # 重新配音、合成视频、生成该课网站数据
python build_site.py                 # 汇总首页、更新对照页、题库、搜索索引
python build_docs.py                 # 重新生成两份 Word 文档
```

依赖：Python 3（edge-tts、python-docx、Pillow）、Node.js（playwright + Chromium）、ffmpeg、Noto CJK 字体。配音用 edge-tts 的 zh-CN-XiaoxiaoNeural。

## 说明

- 标准法规以官方最新发布为准。查询现行状态可用[食品伙伴网](https://www.foodmate.net/)、[食品安全国家标准数据检索平台](https://sppt.cfsa.net.cn:8086/db)、[国家法律法规数据库](https://flk.npc.gov.cn/)。
- 课程内容依据教材第三版改编，版权归原著作权人所有。
- 页面样式沿用《动植物检验检疫学》互动课程网站。powered by 培玉智能。
