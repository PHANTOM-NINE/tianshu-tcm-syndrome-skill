#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Playwright 验证药食同源102项核验页：图片全加载、筛选可用、0坏链。"""
import os
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "食补方案/data/药食同源目录图片核验.html")
URL = "file://" + PAGE.replace(" ", "%20")

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    page = b.new_page(viewport={"width": 1400, "height": 900})
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(URL, wait_until="load")
    # 强制懒加载 + 滚动
    page.eval_on_selector_all("img", "els => els.forEach(e => e.loading='eager')")
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(1500)

    total = page.locator("#g .card").count()
    imgs = page.locator("#g .card img")
    n_img = imgs.count()
    loaded = page.evaluate("""() => [...document.querySelectorAll('#g .card img')]
        .filter(i => i.complete && i.naturalWidth > 0).length""")

    # 筛选测试
    page.click('.bar button[data-f="已修正"]')
    page.wait_for_timeout(300)
    shown_fixed = page.locator("#g .card:not(.hide)").count()
    page.click('.bar button[data-f="已复核正常"]')
    page.wait_for_timeout(300)
    shown_recheck = page.locator("#g .card:not(.hide)").count()
    page.click('.bar button[data-f="all"]')
    page.wait_for_timeout(200)
    shown_all = page.locator("#g .card:not(.hide)").count()

    print(f"卡片数={total} 图片数={n_img} 已加载={loaded} 坏链={n_img-loaded}")
    print(f"筛选 已修正={shown_fixed} 复核正常={shown_recheck} 全部={shown_all}")
    print(f"JS错误={len(errs)} {errs[:3]}")
    b.close()
    assert total == 102, f"卡片数异常 {total}"
    assert loaded == n_img, f"存在坏链 {n_img-loaded}"
    assert shown_fixed == 8 and shown_recheck == 8 and shown_all == 102, "筛选异常"
    assert not errs, f"JS错误 {errs}"
    print("PASS")
