"""Regenerate the illustrations for MCP clients and check the standalone demo."""
from pathlib import Path
import os
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parent
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
    page = browser.new_page(viewport={'width':1180,'height':900})
    errors=[]
    page.on('pageerror',lambda e:errors.append(e))
    page.goto((ROOT/'Cutline.html').as_uri())
    for width in (1180,390,320):
        page.set_viewport_size({'width':width,'height':900})
        for key in ('signal','plate','press'):
            page.click('nav [data-id='+key+']')
            page.evaluate('pause()')
            for ms in (0,720,2000):
                page.evaluate('t=>frame(t)',ms)
                if width==1180:
                    page.locator('#scene').screenshot(path=ROOT/'frames'/f'{key}-{ms}.png')
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            assert page.locator('#brief').text_content().find('MOTION.md')>0
    page.click('#play')
    page.wait_for_function("current===2000 && !playing", timeout=5500)
    page.click('#play')
    page.wait_for_function("playing && current>0 && current<2000")
    page.click('#play')
    assert page.evaluate("!playing && current<2000")
    page.emulate_media(reduced_motion='reduce')
    page.wait_for_function('document.querySelector("#play").disabled')
    assert page.evaluate('current===2000 && !playing')
    page.click('summary')
    page.fill('#product','<img src=x>')
    assert page.locator('#brand').text_content()=='<img src=x>'
    with page.expect_download() as info:
        page.click('#save')
    assert 'Static direction' in info.value.path().read_text()
    assert not errors, errors
    browser.close()
print('Demo checks passed')
