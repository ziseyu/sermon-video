#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""给工作台截图（开发用）：python tools/shot_ui.py [url]"""
import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8975/"


async def main() -> None:
    async with async_playwright() as p:
        browser = await p.chromium.launch(args=["--no-sandbox"])
        page = await browser.new_page(viewport={"width": 1500, "height": 940})
        errs: list[str] = []
        page.on("console", lambda m: errs.append(f"{m.type}: {m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))

        await page.goto(URL, wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(2500)
        await page.screenshot(path=str(ROOT / "out" / "ui_1_materials.png"))
        print("素材库卡片:", await page.eval_on_selector_all("#library .card", "e => e.length"))

        await page.click('button[data-tab="generate"]')
        await page.wait_for_timeout(1200)
        await page.screenshot(path=str(ROOT / "out" / "ui_2_generate.png"))
        print("AI 图卡片:", await page.eval_on_selector_all("#ai-library .card", "e => e.length"))

        # 搜索流程：搜 → 选中两条 → 出现底部下载条
        await page.click('button[data-tab="materials"]')
        await page.fill("#q", "candle flame")
        await page.click("#btn-search")
        await page.wait_for_selector("#results .card", timeout=30000)
        await page.wait_for_timeout(400)
        cards = await page.query_selector_all("#results .card")
        print("搜索结果:", len(cards))
        for c in cards[:2]:
            await c.click()
        await page.wait_for_timeout(300)
        await page.screenshot(path=str(ROOT / "out" / "ui_4_search.png"))
        print("选择条可见:", await page.is_visible("#selbar"))

        await page.click('button[data-tab="compose"]')
        try:
            await page.wait_for_selector("#compose-editor .scene", timeout=15000)
        except Exception as exc:  # noqa: BLE001
            print("等镜头超时:", exc)
        await page.wait_for_timeout(800)
        await page.screenshot(path=str(ROOT / "out" / "ui_3_compose.png"))
        print("镜头卡片:", await page.eval_on_selector_all("#compose-editor .scene", "e => e.length"))

        print("JS 错误:", errs[:8] if errs else "无")
        await browser.close()


asyncio.run(main())
