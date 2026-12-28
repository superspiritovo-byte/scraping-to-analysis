"""在已登录、当前显示淘宝搜索结果的 Windows Chrome 中采集。"""
import argparse
import csv
from datetime import datetime
from email import message_from_bytes
from pathlib import Path
import tempfile
import time
from pywinauto import Desktop
from taobao_pages import parse_cards, html, EXTRA_FIELDS

def wait_for(fn, seconds=45):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        result = fn()
        if result:
            return result
        time.sleep(.5)
    raise RuntimeError(f'{fn.__name__} 等待超时，检查登录、验证或保存窗口。')

def capture(win, number, folder):
    path = folder / f'page{number}.mhtml'
    dialog = win.child_window(title='另存为', control_type='Window')
    if dialog.exists(timeout=.3):
        raise RuntimeError('请先关闭已有另存为窗口')
    win.set_focus()
    win.type_keys('^s')
    dialog.wait('visible', timeout=10)
    if not any('*.mhtml' in c.iface_value.CurrentValue.lower() for c in dialog.descendants(control_type='ComboBox')):
        raise RuntimeError('请在另存为中选择“网页（单个文件）”格式。')
    edit = dialog.child_window(auto_id='1001', control_type='Edit')
    edit.set_edit_text(str(path))
    dialog.child_window(auto_id='1', control_type='Button').invoke()
    def saved():
        if not path.exists():
            return
        msg = message_from_bytes(path.read_bytes())
        if msg.defects:
            return
        for part in msg.walk():
            if part.get_content_type() == 'text/html':
                return part.get_payload(decode=True).decode('utf8','replace')
    source = wait_for(saved,90)
    doc = html.fromstring(source)
    if f'下一页，当前第{number}页' not in doc.xpath('//button/@aria-label'):
        raise RuntimeError('保存页面的页码不符')
    ids = doc.xpath('//a[starts-with(@id,"item_id_")]/@id')
    rows = parse_cards(source)
    if not rows or len(rows) != len(set(ids)):
        raise RuntimeError(f'已解析 {len(rows)} 条，页面有 {len(set(ids))} 个商品编号，请检查字段。')
    return rows

def run(args):
    title = args.keyword + '_淘宝搜索 - Google Chrome'
    desktop = Desktop(backend='uia')
    windows = desktop.windows(title=title)
    if len(windows)!=1:
        raise RuntimeError(f'请只在一个 Chrome 窗口中显示 {title}')
    win = desktop.window(handle=windows[0].handle)
    if win.is_minimized():
        win.restore()
    win.set_focus()
    dest = Path(__file__).resolve().parent/'outputs'/'taobao'
    dest.mkdir(parents=True,exist_ok=True)
    out = args.resume or dest / datetime.now().strftime('chrome_%Y%m%d_%H%M%S.csv')
    fields = ['名称','页面展示价格（元）','价格说明','商品链接','商品ID','页码','关键词','采集时间', *EXTRA_FIELDS]
    data = []
    if args.resume:
        with out.open(encoding='utf-8-sig',newline='') as f:
            reader = csv.DictReader(f)
            if reader.fieldnames != fields:
                raise ValueError('续采需要新版 12 列文件，旧版请保留并另起一批')
            data = [list(row.values()) for row in reader]
        if any(r[6]!=args.keyword for r in data):
            raise ValueError('关键词不同')
    seen = {r[4] for r in data}
    print(out,flush=True)
    def buttons():
        if win.window_text()!=title:
            return []
        return win.descendants(control_type='Button')
    with tempfile.TemporaryDirectory() as temp:
        for n in range(max((int(r[5]) for r in data),default=0)+1,args.pages+1):
            def ready():
                return any(b.window_text()==f'下一页，当前第{n}页' for b in buttons()) and sum('¥' in a.window_text() for a in win.descendants(control_type='Hyperlink'))>0
            if not ready():
                def target():
                    return next((b for b in buttons() if b.window_text().startswith(f'第{n}页，共') or b.window_text()==f'下一页，当前第{n-1}页'),None)
                wait_for(target,120).invoke()
            wait_for(ready,120)
            time.sleep(3)
            rows = capture(win,n,Path(temp))
            fresh = rows.keys()-seen
            if not fresh:
                raise RuntimeError('无新增商品，停止以免重复采集')
            stamp = datetime.now().isoformat(timespec='seconds')
            for key,(name,price,note,href,*extra) in rows.items():
                if key in fresh:
                    data.append([name,price,note,'https://item.taobao.com/item.htm?id='+key,key,n,args.keyword,stamp,*extra])
            tmp=out.with_suffix('.csv.part')
            with tmp.open('w',encoding='utf-8-sig',newline='') as f:
                writer=csv.writer(f)
                writer.writerow(fields)
                writer.writerows(data)
            tmp.replace(out)
            seen.update(fresh)
            print(f'第{n}页 {len(rows)} 条，新增 {len(fresh)}，累计 {len(data)}',flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--keyword',default='笔记本电脑')
    parser.add_argument('--pages',type=int,default=3,choices=range(1,101),metavar='1-100')
    parser.add_argument('--resume',type=Path)
    run(parser.parse_args())
