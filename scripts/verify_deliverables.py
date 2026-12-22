#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Playwright 验证所有交付页：能打开、无控制台报错、图片加载正常、筛选交互可用。"""
import os
from playwright.sync_api import sync_playwright

ROOT = "/Users/nine/Downloads/中医skill制作/中医辨证问诊"
PAGES = [
    ("药材图文核验页", "药材图文核验页.html", ".card"),
    ("食补图片核验页", "养生功法/media/食补图片核验页.html", ".card"),
    ("药材交付-小儿眼胞痰核", "病例档案/小儿眼胞痰核_问诊交付.html", None),
    ("药材交付-鼻鼽虚寒型", "病例档案/鼻鼽虚寒型_问诊交付.html", None),
]

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()
    for label, rel, card_sel in PAGES:
        path = os.path.join(ROOT, rel)
        url = "file://" + path
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)[:120]))
        resp = page.goto(url, wait_until="load", timeout=30000)
        page.wait_for_timeout(400)
        title = page.title()
        # 卡片数、图片加载统计
        n_cards = page.locator(card_sel).count() if card_sel else "-"
        img_stat = page.evaluate("""() => {
            const imgs = Array.from(document.images);
            const ok = imgs.filter(i => i.complete && i.naturalWidth > 0).length;
            const bad = imgs.filter(i => i.complete && i.naturalWidth === 0).length;
            const pend = imgs.filter(i => !i.complete).length;
            return {total: imgs.length, ok, bad, pend};
        }""")
        print(f"[{label}]")
        print(f"   标题: {title[:50]!r}")
        print(f"   卡片: {n_cards} | 图片: 总{img_stat['total']} 正常{img_stat['ok']} 损坏{img_stat['bad']} 未加载{img_stat['pend']}")
        print(f"   JS错误: {len(errors)}" + (" -> " + errors[0] if errors else ""))
        # 筛选交互测试（核验页）
        if card_sel:
            btns = page.locator(".bar button")
            if btns.count() > 1:
                btns.nth(1).click()
                page.wait_for_timeout(150)
                visible = page.locator(card_sel + ":visible").count()
                print(f"   筛选测试: 点击第2个按钮后可见卡片 {visible}")
        print()
    browser.close()
print("Playwright 验证完成")
