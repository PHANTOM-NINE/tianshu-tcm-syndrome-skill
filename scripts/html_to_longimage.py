# -*- coding: utf-8 -*-
"""把问诊交付 HTML 全页截成一张长图（适合微信查看/转发）。
用法: ocr_env/bin/python scripts/html_to_longimage.py <html路径> [输出png] [宽度px]
"""
import sys, pathlib
from playwright.sync_api import sync_playwright
from PIL import Image

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

html = pathlib.Path(sys.argv[1]).resolve()
if len(sys.argv) > 2 and sys.argv[2]:
    out = pathlib.Path(sys.argv[2]).resolve()
else:
    out = html.with_name(html.stem + "_长图.png")
width = int(sys.argv[3]) if len(sys.argv) > 3 else 960

with sync_playwright() as p:
    browser = p.chromium.launch(
        executable_path=CHROME,
        headless=True,
        args=["--no-sandbox", "--disable-dev-shm-usage", "--font-render-hinting=none"],
    )
    page = browser.new_page(
        viewport={"width": width, "height": 1200},
        device_scale_factor=1,
    )
    page.goto(html.as_uri(), wait_until="load")
    page.evaluate("document.fonts && document.fonts.ready")
    # 去掉 sticky 定位，避免长图里导航条悬在顶部遮挡
    page.add_style_tag(content="nav.toc{position:static !important}")
    page.screenshot(path=str(out), full_page=True)
    browser.close()

im = Image.open(out)
print(f"输出: {out}")
print(f"尺寸: {im.size[0]} x {im.size[1]} px")
print(f"大小: {out.stat().st_size/1024/1024:.2f} MB")
