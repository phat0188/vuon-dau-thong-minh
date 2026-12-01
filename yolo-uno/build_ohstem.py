"""Tạo bản chương trình Yolo UNO dùng máy chủ OhStem IoT (kênh V1…V20) từ bản v6 (máy chủ riêng).
Chạy: python3 build_ohstem.py <v6.json> <ra.json>"""
import json, sys, copy, random, string
import xml.etree.ElementTree as ET

NS = 'https://developers.google.com/blockly/xml'
ET.register_namespace('', NS)
q = lambda t: '{%s}%s' % (NS, t)
SAFE = string.ascii_letters + string.digits + '!#$%()*+,-./:;=?@[]^_`{|}~'
src, dst = sys.argv[1], sys.argv[2]
d = json.load(open(src))
root = ET.fromstring(d['xmlText'])
used = {e.get('id') for e in root.iter() if e.get('id')}
PREFIX = None

def nid():
    while True:
        s = ''.join(random.choice(SAFE) for _ in range(20))
        if s not in used: used.add(s); return s
def blk(t, **a): return ET.Element(q('block'), {'type': t, 'id': nid(), **a})
def field(b, n, v, **a):
    f = ET.SubElement(b, q('field'), {'name': n, **a}); f.text = str(v); return f
def value(b, n, c):
    v = ET.SubElement(b, q('value'), {'name': n}); v.append(c); return b
def stmt(b, n, first):
    if first is not None:
        s = ET.SubElement(b, q('statement'), {'name': n}); s.append(first)
    return b
def text(s): b = blk('text'); field(b, 'TEXT', s); return b
def num(n): b = blk('math_number'); field(b, 'NUM', n); return b
VARS = {v.text for v in root.find(q('variables'))}
def ensure_var(n):
    if n not in VARS:
        e = ET.SubElement(root.find(q('variables')), q('variable'), {'id': 'v_' + n}); e.text = n; VARS.add(n)
def var(n): ensure_var(n); b = blk('variables_get'); field(b, 'VAR', n, id='v_' + n); return b
def setv(n, v): ensure_var(n); b = blk('variables_set'); field(b, 'VAR', n, id='v_' + n); return value(b, 'VALUE', v)
def cmp(op, a, b_): b = blk('logic_compare'); field(b, 'OP', op); value(b, 'A', a); return value(b, 'B', b_)
def lop(op, a, b_): b = blk('logic_operation'); field(b, 'OP', op); value(b, 'A', a); return value(b, 'B', b_)
def arith(op, a, b_): b = blk('math_arithmetic'); field(b, 'OP', op); value(b, 'A', a); return value(b, 'B', b_)
def tonum(a): b = blk('math_tonum'); return value(b, 'A', a)
def msg(): return blk('uno_mqtt_get_message')
def msg_is(s): b = blk('uno_mqtt_compare_message'); return value(b, 'MESSAGE', text(s))
def runtime(): return blk('uno_basic_running_time')
def relay(n, st): b = blk('relay_toggle_control'); field(b, 'state', st); field(b, 'relay', n); return b
def relay_state(n): b = blk('relay_get_state'); field(b, 'relay', n); return b
def neo(c): b = blk('yolouno_neopixel_color'); return value(b, 'COLOR', c)
def rgb(r, g, b_): b = blk('colour_rgb'); value(b, 'RED', r); value(b, 'GREEN', g); return value(b, 'BLUE', b_)
def bcast(): b = blk('uno_scheduler_broadcast_msg'); field(b, 'MSG', '1'); return b
def pub(ch, m): b = blk('uno_mqtt_publish'); value(b, 'MESSAGE', m); field(b, 'TOPIC', ch); return b
def join1(x):
    b = blk('text_join'); ET.SubElement(b, q('mutation'), {'items': '1'}); return value(b, 'ADD0', x)
def chain(*bs):
    bs = [b for b in bs if b is not None]
    for a, b in zip(bs, bs[1:]):
        n = ET.SubElement(a, q('next')); n.append(b)
    return bs[0] if bs else None
def iff(cond, do, els=None):
    b = blk('controls_if')
    if els is not None: ET.SubElement(b, q('mutation'), {'else': '1'})
    value(b, 'IF0', cond); stmt(b, 'DO0', do)
    if els is not None: stmt(b, 'ELSE', els)
    return b
def on_ch(ch, body, x, y):
    b = blk('uno_mqtt_on_receive_message', x=str(x), y=str(y)); field(b, 'TOPIC', ch); return stmt(b, 'ACTION', body)
def timer(sec, body, x, y):
    b = blk('uno_event_timer', x=str(x), y=str(y)); value(b, 'INTERVAL', num(sec)); return stmt(b, 'ACTION', body)

def ftext(b, n):
    f = b.find(q('field') + f"[@name='{n}']"); return f.text if f is not None else None
def parents():
    return {c: p for p in root.iter() for c in p}
def get_next(b):
    n = b.find(q('next')); return n.find(q('block')) if n is not None else None

# ---------- 1. bỏ các khối nhận tin cũ (chủ đề riêng) ----------
for b in list(root.findall(q('block'))):
    if b.get('type') == 'uno_mqtt_on_receive_custom_message':
        PREFIX = PREFIX or ftext(b, 'TOPIC').split('/')[0]
        root.remove(b)
P = PREFIX + '/'

# ---------- 2. đổi các khối gửi tin sang kênh V ----------
MAP = {'trangthai/den': 'V5', 'trangthai/quat': 'V6', 'trangthai/nuoc': 'V7', 'trangthai/dd': 'V8',
       'trangthai/tuoi': 'V9', 'trangthai/phatuoi': 'V18', 'giothietbi': 'V19'}
DROP = {'online', 'trangthai/tatca', 'trangthai/mau'}
def replace_in_chain(old, new_first):
    """thay khối old trong chuỗi bằng chuỗi mới (new_first có thể None = xoá)."""
    par = parents()[old]
    nxt = get_next(old)
    if new_first is None:
        new_first = nxt
    else:
        last = new_first
        while get_next(last) is not None: last = get_next(last)
        if nxt is not None:
            n = ET.SubElement(last, q('next')); n.append(nxt)
    idx = list(par).index(old); par.remove(old)
    if new_first is not None: par.insert(idx, new_first)
    elif par.tag == q('next'): parents()[par].remove(par)
    elif par.tag == q('statement'): parents()[par].remove(par)

for b in [b for b in root.iter(q('block')) if b.get('type') == 'uno_mqtt_publish_custom']:
    tb = b.find(q('value') + "[@name='TOPIC']").find(q('block'))
    topic = ftext(tb, 'TEXT')[len(P):]
    mb = b.find(q('value') + "[@name='MESSAGE']").find(q('block'))
    if topic in MAP:
        replace_in_chain(b, pub(MAP[topic], copy.deepcopy(mb)))
    elif topic == 'cambien':
        J = lambda n: join1(var(n))
        replace_in_chain(b, chain(pub('V1', J('nhiet')), pub('V2', J('am')), pub('V3', J('dat')), pub('V4', J('sang'))))
    elif topic in DROP or topic.startswith('danhan/'):
        replace_in_chain(b, None)
    else:
        raise SystemExit('chưa ánh xạ: ' + topic)

# ---------- 3. khởi động: máy chủ OhStem, lịch đèn mặc định, biến mới ----------
start = [b for b in root.findall(q('block')) if b.get('type') == 'uno_event_start'][0]
con = [b for b in start.iter(q('block')) if b.get('type') == 'uno_mqtt_connect_custom_servers'][0]
wifi, pw = ftext(con, 'WIFI'), ftext(con, 'PASSWORD')
for f in list(con.findall(q('field'))): con.remove(f)
con.set('type', 'uno_mqtt_connect_default_servers')
nx = con.find(q('next'))
if nx is not None: con.remove(nx)
field(con, 'WIFI', wifi); field(con, 'PASSWORD', pw); field(con, 'USER', 'TEN_USERNAME_OHSTEM')
if nx is not None: con.append(nx)
DEF = {'lich_den': '360', 'giay_den': '57600', 'lich_den_mau': '#ffffff'}
for vs in start.iter(q('block')):
    if vs.get('type') == 'variables_set' and ftext(vs, 'VAR') in DEF:
        inp = vs.find(q('value')).find(q('block')).find(q('value') + "[@name='INPUT']").find(q('block'))
        inp.find(q('field')).text = DEF[ftext(vs, 'VAR')]
# chèn biến mới ngay trước khối kết nối
newvars = chain(setv('r_den', num(100)), setv('g_den', num(100)), setv('b_den', num(100)), setv('san_sang', num(0)),
                setv('t_nuoc', num(0)), setv('t_dd', num(0)), setv('t_tuoi', num(0)))
par = parents()[con]; idx = list(par).index(con); par.remove(con)
last = newvars
while get_next(last) is not None: last = get_next(last)
ET.SubElement(last, q('next')).append(con); par.insert(idx, newvars)
# bỏ báo V5, V6 lúc khởi động (giá trị giữ lại trên bảng sẽ quyết định đèn, quạt)
for b in [b for b in start.iter(q('block')) if b.get('type') == 'uno_mqtt_publish' and ftext(b, 'TOPIC') in ('V5', 'V6')]:
    replace_in_chain(b, None)
# sau khi kết nối: báo chế độ tự động lên V12, trạng thái rỗi V18
tail = con
while get_next(tail) is not None and get_next(tail).get('type') == 'uno_mqtt_publish': tail = get_next(tail)
after = get_next(tail)
for n in tail.findall(q('next')): tail.remove(n)
ET.SubElement(tail, q('next')).append(chain(pub('V12', text('1')), *( [after] if after is not None else [])))

# ---------- 4. khối nhận lệnh từ bảng điều khiển ----------
X, Y = 3000, 0
H = []
def add(b):
    global Y
    root.append(b); Y += 260
# V5 đèn, V6 quạt: chỉ đổi khi khác trạng thái hiện tại (tránh vòng lặp khi mạch tự báo lại cùng kênh)
def toggle_handler(ch, state_expr_on, state_expr_off, do_on, do_off):
    on_part = iff(state_expr_on(), chain(*do_on))
    off_part = iff(state_expr_off(), chain(*do_off))
    return iff(msg_is('1'), on_part, off_part)
add(on_ch('V5', toggle_handler('V5',
    lambda: cmp('EQ', var('den_bat'), num(0)), lambda: cmp('EQ', var('den_bat'), num(1)),
    [neo(var('mau_den')), setv('den_bat', num(1)), pub('V5', text('1'))],
    [neo(text('#000000')), setv('den_bat', num(0)), pub('V5', text('0'))]), X, Y))
add(on_ch('V6', toggle_handler('V6',
    lambda: cmp('EQ', var('quat_bat'), num(0)), lambda: cmp('EQ', var('quat_bat'), num(1)),
    [relay(1, 1), setv('quat_bat', num(1)), pub('V6', text('1'))],
    [relay(1, 0), setv('quat_bat', num(0)), pub('V6', text('0'))]), X, Y))
# V7–V9 bơm: chỉ nhận sau 5 giây khởi động, chỉ bật khi đang tắt, ghi thời điểm bật
for ch, r, tv in (('V7', 2, 't_nuoc'), ('V8', 3, 't_dd'), ('V9', 4, 't_tuoi')):
    body = toggle_handler(ch,
        lambda r=r: cmp('EQ', relay_state(r), num(0)), lambda r=r: cmp('EQ', relay_state(r), num(1)),
        [relay(r, 1), setv(tv, runtime()), pub(ch, text('1'))],
        [relay(r, 0), pub(ch, text('0'))])
    add(on_ch(ch, iff(cmp('EQ', var('san_sang'), num(1)), body), X, Y))
# V10 pha và tưới ngay (nút nhấn gửi 1, thả gửi 0)
add(on_ch('V10', iff(lop('AND', cmp('EQ', var('san_sang'), num(1)), msg_is('1')), bcast()), X, Y))
# V12 chế độ
add(on_ch('V12', iff(msg_is('1'), setv('che_do', text('tudong')), setv('che_do', text('thucong'))), X, Y))
# V13–V15 màu đèn theo % đỏ, xanh lá, xanh dương
for ch, vn in (('V13', 'r_den'), ('V14', 'g_den'), ('V15', 'b_den')):
    add(on_ch(ch, chain(setv(vn, tonum(msg())), setv('mau_den', rgb(var('r_den'), var('g_den'), var('b_den'))),
        iff(cmp('EQ', var('den_bat'), num(1)), neo(var('mau_den')))), X, Y))
# V20 màu có sẵn: nút nhấn gửi số màu, thả gửi 0 (bỏ qua). Bật đèn ngay và báo lại V5, V13–V15
PRESETS = [(1, 100, 100, 100),  # Trắng
           (2, 100, 12, 55),    # Hồng tím trồng cây
           (3, 100, 0, 0),      # Đỏ
           (4, 0, 19, 100),     # Xanh dương
           (5, 0, 100, 19),     # Xanh lá
           (6, 100, 63, 19)]    # Vàng ấm
add(on_ch('V20', chain(*[iff(msg_is(str(k)), chain(
    setv('r_den', num(r)), setv('g_den', num(g)), setv('b_den', num(b_)),
    setv('mau_den', rgb(var('r_den'), var('g_den'), var('b_den'))),
    neo(var('mau_den')), setv('den_bat', num(1)),
    pub('V5', text('1')), pub('V13', text(str(r))), pub('V14', text(str(g))), pub('V15', text(str(b_)))))
    for k, r, g, b_ in PRESETS]), X, Y))
# V16 ngưỡng độ ẩm đất, V17 ngưỡng nhiệt độ bật quạt
add(on_ch('V16', setv('dat_min', tonum(msg())), X, Y))
add(on_ch('V17', setv('nhiet_max', tonum(msg())), X, Y))

# ---------- 5. hẹn giờ an toàn: sẵn sàng sau 5 giây, bơm bật tay tự tắt ----------
safe = [setv('san_sang', num(1))]
for ch, r, tv, lim in (('V7', 2, 't_nuoc', 60000), ('V8', 3, 't_dd', 20000), ('V9', 4, 't_tuoi', 90000)):
    safe.append(iff(lop('AND', lop('AND', cmp('EQ', relay_state(r), num(1)), cmp('EQ', var('dang_pha'), num(0))),
                         cmp('GT', arith('MINUS', runtime(), var(tv)), num(lim))),
                    chain(relay(r, 0), pub(ch, text('0')))))
add(timer(5, chain(*safe), X + 700, 0))

for c in [b for b in root.iter(q('block')) if b.get('type') == 'yolouno_neopixel_color']:
    v = c.find(q('value')); inner = v.find(q('block'))
    if inner.get('type') == 'lists_getIndex':
        v.remove(inner); v.append(var('mau_den'))
d['xmlText'] = ET.tostring(root, encoding='unicode')
d['name'] = 'vuon_dau_thong_minh_ohstem_iot'
json.dump(d, open(dst, 'w'), ensure_ascii=False)
print('xong; tiền tố cũ:', PREFIX)
