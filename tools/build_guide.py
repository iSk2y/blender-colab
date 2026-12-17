"""Rebuild the offline HTML guide with Python-Markdown 3.7."""

import re
from pathlib import Path

from markdown import markdown

root = Path(__file__).resolve().parents[1] / "skills" / "blender-colab-starter"


def md(text):
    return markdown(text, extensions=["tables", "fenced_code", "sane_lists"], output_format="html5")


def block(topic):
    content = (root / "guide" / f"{topic}.md").read_text().split("\n", 4)[-1]

    def local(m):
        target = m.group(1)
        if target.startswith("https://"):
            new = target
        elif target == "../README.md":
            new = "#start"
        elif target in ("steps.md", "project.md", "resume.md"):
            new = "#" + target[:-3]
        elif target.startswith("../"):
            new = target[3:]
        else:
            new = "guide/" + target
        return f"]({new})"

    return md(re.sub(r"\]\(([^)]+)\)", local, content))


html = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer"><title>红梅与赛车 · Blender Colab Starter 入门</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f9f7f1;color:#142e36;font:16px/1.8 -apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif}
main,header,footer{width:min(1080px,92%);margin:auto}header,footer{padding:19px 0;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;border-bottom:1px solid #ced6d1}a{color:#246169;text-decoration-thickness:1px;text-underline-offset:4px}a:hover{color:#ab263d}nav{display:flex;flex-wrap:wrap;gap:20px}nav a{text-decoration:none;font-weight:600;font-size:14px}.hero{display:grid;grid-template-columns:1fr 1.16fr;gap:4%;align-items:center;padding:48px 0 30px}.label{font-size:12px;letter-spacing:.19em;font-weight:700;color:#a62d3f}h1,h2{font-family:Georgia,'Songti SC',STSong,serif;text-wrap:balance}h1{margin:.22em 0 .4em;font-size:clamp(34px,4.15vw,53px);line-height:1.22;letter-spacing:-.035em}h2{font-size:clamp(26px,3.35vw,38px);line-height:1.4;margin:0 0 18px}h3{font-size:21px;margin:34px 0 12px}h4{font-size:18px}p{margin:10px 0 15px}figure{margin:0}video,img{max-width:100%;height:auto;border-radius:9px}video{display:block;background:#123f48;width:100%;aspect-ratio:16/9}figcaption,footer{font-size:14px;color:#51676b}figcaption{margin-top:8px}.btn{display:inline-block;color:#fff;background:#973348;border-radius:7px;padding:9px 17px;text-decoration:none;font-weight:600;margin:8px 12px 8px 0}.btn:hover{color:white;background:#78273b}
aside{background:#f5e6dc;border-left:4px solid #9d3040;padding:16px 22px;border-radius:0 8px 8px 0}section{margin-top:40px;border-top:1px solid #cdd7cd;padding-top:30px}section p,section li{max-width:820px}section img{display:block;width:auto;max-width:100%;margin:16px 0 22px}li{margin:8px 0}ol,ul{padding-left:1.45em}strong{font-weight:650}code,pre{font-family:ui-monospace,monospace;font-size:.92em;word-break:break-word}code{padding:2px 5px;background:#e6ece8;border-radius:4px}pre{padding:14px;background:#e6ece8;white-space:pre-wrap;border-radius:8px}table{width:100%;border-collapse:collapse;font-size:15px;margin:15px 0 26px}td,th{padding:12px 15px;border-bottom:1px solid #ced6d1;vertical-align:top;text-align:left;overflow-wrap:anywhere}th{background:#e0ebe6}td:first-child{width:30%;font-weight:550}.quick{display:grid;grid-template-columns:repeat(3,1fr);gap:24px;margin:26px 0}.quick b{border-top:2px solid #598386;padding-top:10px;display:block;font-size:17px}.quick p{font-size:15px}footer{border-top:1px solid #ced6d1;margin-top:40px}section:target{border-top-color:#a82a49}a:focus-visible{outline:3px solid #bd632b;outline-offset:4px}
@media(max-width:760px){.quick,.hero{grid-template-columns:1fr;gap:14px}.hero{padding:22px 0}.quick p{margin:3px 0 6px}nav{gap:13px}th,td{padding:9px 7px}table{font-size:14px}h1{font-size:38px}aside{padding:12px 14px}}@media print{nav,.btn{display:none}.hero{grid-template-columns:1fr}img,video{max-height:300px}h2,h3{break-after:avoid}}
</style></head>
<body><header id="start"><strong>Blender Colab Starter</strong><nav><a href="#steps">图解步骤</a><a href="#project">自己的工程</a><a href="#resume">画质与续渲</a><a href="#records">实测数据</a></nav></header>
<main><div class="hero"><div><span class="label">RC3　/　浏览器入门</span>
<h1>先用云端 GPU<br>渲一枝红梅</h1>
<p>从一张 PNG 开始，试试你的 Google 账号能否用 Colab 跑通 Blender Cycles。示例无需在本机安装软件或上传个人工程。</p>
<a class="btn" href="https://colab.research.google.com/" target="_blank" rel="noopener noreferrer">打开 Google Colab ↗</a><a href="#steps">看图解 ↓</a></div>
<figure><video poster="guide/t4.png" src="guide/example-12.mp4" controls muted playsinline loop preload="none" aria-label="雪中红梅，十二帧动画，点击播放循环预览"></video><figcaption>RC2 网页实测 · Tesla T4 · 640 × 360 · 12 帧，0.5 秒循环播放</figcaption></figure></div>
<aside><strong>连接 GPU 就可能开始计量。</strong> 先确认自己的额度、费率和时间预算。只接受免费且无法确认时请保持断开。此页面只展示离线材料，打开页面不会连接 Colab。</aside>
<div class="quick"><div><b>01　选笔记本</b><p>用桌面浏览器登录 Colab，点「上传笔记本 → 浏览」。只选解压后 assets 目录里的 <a href="assets/Blender_Colab.ipynb" download="Blender_Colab.ipynb">Blender_Colab.ipynb</a>。</p></div>
<div><b>02　先跑一帧</b><p>检查预算，选标准 GPU。保留 <code>demo / 1 / 0</code>，点一次播放，核对连接费率后在下方输入 <code>GO</code> 并回车。</p></div>
<div><b>03　取件并释放</b><p>下载后打开 ZIP，核实 PNG。结束时选择「断开连接并删除运行时」。<a href="guide/example-1.zip" download>查看单帧样本包</a></p></div></div>
<p>RC3 新增高清画质、已打包的 PNG / JPEG、分批续渲与合片。<a href="guide/plum-720p.png">看 720p 原图</a> · <a href="guide/plum-1080p.png">看 1080p 原图</a> · <a href="guide/texture-25.mp4">看 25 帧贴图测试</a>。三项均来自本地 CPU 测试。</p>
<section id="racer"><h2>从线框到车漆</h2>
<video poster="guide/racer-720p.png" src="guide/racer-48.mp4" controls muted playsinline loop preload="none" aria-label="赛车绕拍，48 帧，2 秒"></video>
<p>选 <code>mode=racer</code>，无需上传文件。先看第 1 帧，或跳到第 48 帧看完整车漆。<a href="#resume">分批试渲</a> · <a href="scripts/racer.py" download>下载 Blender 建模脚本</a></p></section>
<section id="steps"><span class="label">01　/　RC2 网页实测截图</span><h2>从上传到取回文件</h2>@@STEPS@@</section>
<section id="project"><span class="label">02　/　可选</span><h2>自己的工程能用吗？</h2>@@PROJECT@@</section>
<section id="resume"><span class="label">03　/　分批</span><h2>高清预设、断点和合片</h2>@@RESUME@@</section>
<section id="records"><span class="label">04　/　参考</span><h2>测试结果与预算</h2>@@DATA@@</section>
</main><footer><span>Blender 4.5.9 LTS · Cycles OptiX · AgX</span><a href="#start">回到顶部 ↑</a></footer></body></html>
"""
for tag, section in [
    ("@@STEPS@@", block("steps")),
    ("@@PROJECT@@", block("project")),
    ("@@RESUME@@", block("resume")),
]:
    html = html.replace(tag, section.replace("<h2>", "<h3>").replace("</h2>", "</h3>"))
data = (root / "README.md").read_text().split("## 预算和预期")[1].split("## 下一步")[0]
html = html.replace("@@DATA@@", md(data))
if "@@" in html:
    raise RuntimeError("Unexpanded guide template")
(root / "开始使用.html").write_text(html, encoding="utf8")
