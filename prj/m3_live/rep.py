import re, sys
t = re.sub(r'<[^>]*>', ' ', open('impl/pnr/m3_live_tr_content.html', encoding='utf-8', errors='ignore').read())
t = re.sub(r'\s+', ' ', t)
g = lambda p: (re.search(p, t) or type('x', (), {'group': lambda s, i: '?'})()).group(1)
cls = re.search(r'CLS\s+\|\s+(\d+)/2304', open('impl/pnr/m3_live.rpt.txt').read()).group(1)
print('%-26s CLS=%s SETUP=%s HOLD=%s mem_hclk=%s PIXCLK=%s' % (sys.argv[1], cls,
      g(r'Numbers of Setup Violated Endpoints (\d+)'), g(r'Numbers of Hold Violated Endpoints (\d+)'),
      g(r'mem_hclk 79\.498\(MHz\) ([0-9.]+)'), g(r'PIXCLK 41\.667\(MHz\) ([0-9.]+)')), flush=True)
