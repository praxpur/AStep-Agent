from pathlib import Path
import json,time,urllib.request
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]
with sync_playwright() as pw:
 b=pw.chromium.connect_over_cdp('http://127.0.0.1:19222')
 p=b.contexts[0].pages[0]
 print(p.title());print(p.locator('details pre').text_content())
 p.locator('.view-lines').click(position={'x':170,'y':100})
 p.keyboard.press('Control+End');p.keyboard.insert_text('\n<!-- 中文输入验证：李白 D:\\学习\\前端 -->')
 assert '中文输入验证' in p.locator('.view-lines').inner_text()
 p.get_by_role('button',name='独立 Chromium 截图').click()
 p.locator('img.preview').wait_for(timeout=20000)
 assert p.locator('img.preview').get_attribute('src').startswith('data:image/png;base64,')
 shot_path=root/'artifacts/screenshots/desktop-chinese-path.png';shot_path.parent.mkdir(parents=True,exist_ok=True);p.screenshot(path=str(shot_path),full_page=True)
 targets=json.loads(urllib.request.urlopen('http://127.0.0.1:19222/json/list').read())
 result={'title':p.title(),'health':p.locator('details pre').text_content(),'report':p.locator('section pre').inner_text(),'chinese_text_inserted':True,'workers':[t['url'] for t in targets if t['type']=='worker'],'path':'artifacts/中文路径样机','ime_physical_composition':'not_tested'}
 report_path=root/'artifacts/reports/desktop-smoke.json';report_path.parent.mkdir(parents=True,exist_ok=True);report_path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({k:v for k,v in result.items() if k!='health'},ensure_ascii=False))
 b.close()
