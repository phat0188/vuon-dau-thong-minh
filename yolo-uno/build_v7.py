"""Tạo chương trình Yolo UNO v7 (bản gọn) cho Vườn Dâu Thông Minh.
- Mọi cài đặt gửi từ web qua MQTT ở chế độ giữ lại (retained): mạch khởi động lại là nhận lại.
- Lịch tưới kiểu đồng hồ báo thức: 3 mốc giờ, so với giờ của module RTC.
- Mạch gửi 1 gói trạng thái JSON mỗi 10 giây và mỗi khi có thay đổi.
Chạy: python3 build_v7.py <v6.json (lấy danh sách thư viện)> <ra.json>"""
import json, sys, random, string
import xml.etree.ElementTree as ET

NS = 'https://developers.google.com/blockly/xml'
ET.register_namespace('', NS)
q = lambda t: '{%s}%s' % (NS, t)
SAFE = string.ascii_letters + string.digits + '!#$%()*+,-./:;=?@[]^_`{|}~'
src, dst = sys.argv[1], sys.argv[2]
v6 = json.load(open(src))
PREFIX = 'dautay_0k1i15w2'
P = PREFIX + '/'

root = ET.Element(q('xml'))
VARS_EL = ET.SubElement(root, q('variables'))
VARS = []
used = set()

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
def ensure_var(n):
    if n not in VARS:
        e = ET.SubElement(VARS_EL, q('variable'), {'id': 'v_' + n}); e.text = n; VARS.append(n)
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
def bcast(m): b = blk('uno_scheduler_broadcast_msg'); field(b, 'MSG', m); return b
def pub(topic, m): b = blk('uno_mqtt_publish_custom'); value(b, 'MESSAGE', m); return value(b, 'TOPIC', text(P + topic))
def rtc(part): b = blk('pcf8563_gettime'); field(b, 'DATA', part); return b
def sched_time(i): b = blk('uno_scheduler_get_time'); field(b, 'get_time', i); return b
def sleep(v): b = blk('uno_event_sleep'); return value(b, 'duration', v)
def join(*parts):
    b = blk('text_join'); ET.SubElement(b, q('mutation'), {'items': str(len(parts))})
    for i, p in enumerate(parts): value(b, 'ADD%d' % i, text(p) if isinstance(p, str) else p)
    return b
def tail(b):
    while True:
        n = b.find(q('next'))
        if n is None: return b
        b = n.find(q('block'))
def chain(*bs):
    bs = [b for b in bs if b is not None]
    for a, b in zip(bs, bs[1:]):
        n = ET.SubElement(tail(a), q('next')); n.append(b)
    return bs[0] if bs else None
def iff(cond, do, els=None):
    b = blk('controls_if')
    if els is not None: ET.SubElement(b, q('mutation'), {'else': '1'})
    value(b, 'IF0', cond); stmt(b, 'DO0', do)
    if els is not None: stmt(b, 'ELSE', els)
    return b
def AND(*cs):
    c = cs[0]
    for x in cs[1:]: c = lop('AND', c, x)
    return c
def OR(*cs):
    c = cs[0]
    for x in cs[1:]: c = lop('OR', c, x)
    return c
EQ = lambda a, b: cmp('EQ', a, b)

COL = {'x': 0, 'y': 0}
def place(b, x, y):
    b.set('x', str(x)); b.set('y', str(y)); root.append(b); return b
def on_topic(topic, body, x, y):
    b = blk('uno_mqtt_on_receive_custom_message'); field(b, 'TOPIC', P + topic); stmt(b, 'ACTION', body)
    return place(b, x, y)
def on_bcast(m, body, x, y):
    b = blk('uno_scheduler_on_receive_message'); field(b, 'MSG', m); stmt(b, 'ACTION', body); return place(b, x, y)
def timer(sec, body, x, y):
    b = blk('uno_event_timer'); value(b, 'INTERVAL', num(sec)); stmt(b, 'ACTION', body); return place(b, x, y)

# Mã tin nội bộ: '1' = chạy pha và tưới, '2' = gửi trạng thái, '3' = gửi cài đặt đang dùng
PHA, BAO, CAIDAT, NUOC = '1', '2', '3', '4'
# '4' = tưới bù bằng nước sạch (không bơm dinh dưỡng)

# ================= 1. KHỞI ĐỘNG =================
def led_on(): return chain(neo(var('mau_den')), setv('den', num(1)))
def led_off(): return chain(neo(text('#000000')), setv('den', num(0)))

conn = blk('uno_mqtt_connect_custom_servers')
for k, v in (('SERVER', 'broker.emqx.io'), ('PORT', '1883'), ('WIFI', 'TEN_WIFI'), ('PASSWORD', 'MAT_KHAU_WIFI'), ('USERNAME', ''), ('KEY', '')):
    field(conn, k, v)
neo_setup = blk('yolouno_neopixel_setup'); field(neo_setup, 'pin', 'D3'); value(neo_setup, 'neo', num(60))
onboard = blk('uno_basic_onboard_rgb_led'); cp = blk('colour_picker'); field(cp, 'COLOUR', '#ff0000'); value(onboard, 'COLOR', cp)
onboard2 = blk('uno_basic_onboard_rgb_led'); cp2 = blk('colour_picker'); field(cp2, 'COLOUR', '#00ff00'); value(onboard2, 'COLOR', cp2)
start = blk('uno_event_start')
stmt(start, 'ONSTART', chain(
    onboard, neo_setup, neo(text('#000000')), relay(0, 0),
    # cài đặt mặc định, sẽ được thay bằng cài đặt web gửi xuống
    setv('gio1', num(-1)), setv('gio2', num(-1)), setv('gio3', num(-1)),
    setv('giay_dd', num(3)), setv('giay_nuoc', num(10)), setv('giay_tron', num(20)), setv('giay_tuoi', num(30)),
    setv('den_bat_luc', num(600)), setv('den_tat_luc', num(2200)), setv('mau_lich', text('#ffffff')),
    setv('dat_min', num(40)), setv('nhiet_max', num(32)),
    # trạng thái
    setv('mau_den', var('mau_lich')), setv('den', num(0)), setv('quat', num(0)),
    setv('tay_den', num(0)), setv('tay_quat', num(0)), setv('dang_pha', num(0)), setv('da_tuoi', num(0)),
    setv('t_bom', num(0)), setv('t_pha', num(0)), setv('am', num(0)), setv('sang', num(0)), setv('bay_gio', num(0)), setv('nhiet', num(0)), setv('dat', num(0)), setv('lan_tuoi_bu', num(0)), setv('chua_dong_bo', num(1)),
    conn, pub('online', text('1')), bcast(CAIDAT), onboard2))
place(start, 0, 0)

# ================= 2. MỖI 10 GIÂY: TỰ CHĂM SÓC =================
gio_hien_tai = setv('bay_gio', arith('ADD', arith('MULTIPLY', rtc('GIỜ'), num(100)), rtc('PHÚT')))
def light():
    b = blk('uno_sensor_light'); field(b, 'PIN', 'A0'); r = blk('math_round'); field(r, 'OP', 'ROUND'); return value(r, 'NUM', b)
# Chỉ đọc cảm biến ở đây (đọc DHT20 ở hai nơi cùng lúc làm chương trình bị treo)
doc_cam_bien = chain(setv('nhiet', blk('uno_sensor_dht20_temp')), setv('am', blk('uno_sensor_dht20_humid')),
                     setv('dat', (lambda b: (field(b, 'PIN', 'A1'), b)[1])(blk('uno_sensor_soil'))), setv('sang', light()))
# a) Lịch tưới kiểu báo thức
bao_thuc = OR(EQ(var('bay_gio'), var('gio1')), EQ(var('bay_gio'), var('gio2')), EQ(var('bay_gio'), var('gio3')))
lich_tuoi = iff(bao_thuc,
                iff(EQ(var('da_tuoi'), num(0)), chain(setv('da_tuoi', num(1)), bcast(PHA))),
                setv('da_tuoi', num(0)))
# b) Tưới bù bằng nước sạch khi đất quá khô (cách nhau ít nhất 30 phút, và không tưới bù trong 30 phút đầu sau khi bật mạch). Đọc 0 % là cảm biến lỗi hoặc rút ra: không tưới
tuoi_bu = iff(AND(cmp('GT', var('dat'), num(0)), cmp('LT', var('dat'), var('dat_min')), EQ(var('dang_pha'), num(0)),
                  cmp('GT', arith('MINUS', runtime(), var('lan_tuoi_bu')), num(1800000))),
              chain(setv('lan_tuoi_bu', runtime()), bcast(NUOC)))
# c) Đèn sáng từ giờ bật đến giờ tắt (đến đúng giờ bật hoặc tắt thì bỏ chế độ bật tay)
trong_khung = AND(cmp('GTE', var('bay_gio'), var('den_bat_luc')), cmp('LT', var('bay_gio'), var('den_tat_luc')))
den_lich = chain(
    iff(OR(EQ(var('bay_gio'), var('den_bat_luc')), EQ(var('bay_gio'), var('den_tat_luc'))), setv('tay_den', num(0))),
    iff(EQ(var('tay_den'), num(0)),
        iff(trong_khung,
            iff(OR(EQ(var('den'), num(0)), cmp('NEQ', var('mau_den'), var('mau_lich'))),
                chain(setv('mau_den', var('mau_lich')), led_on())),
            iff(EQ(var('den'), num(1)), led_off()))))
# d) Quạt theo nhiệt độ
quat_tu_dong = iff(EQ(var('tay_quat'), num(0)), chain(
    iff(AND(cmp('GT', var('nhiet'), var('nhiet_max')), EQ(var('quat'), num(0))),
        chain(relay(1, 1), setv('quat', num(1)))),
    iff(AND(cmp('LT', var('nhiet'), arith('MINUS', var('nhiet_max'), num(1))), EQ(var('quat'), num(1))),
        chain(relay(1, 0), setv('quat', num(0))))))
# e) An toàn: bơm bật tay quá 60 giây thì tự tắt
an_toan = iff(AND(EQ(var('dang_pha'), num(0)), cmp('GT', arith('MINUS', runtime(), var('t_bom')), num(60000))),
              chain(relay(2, 0), relay(3, 0), relay(4, 0)))
tong_pha = arith('MULTIPLY', arith('ADD', arith('ADD', var('giay_dd'), var('giay_nuoc')), arith('ADD', arith('ADD', var('giay_tron'), var('giay_tuoi')), num(60))), num(1000))
pha_qua_lau = iff(AND(EQ(var('dang_pha'), num(1)), cmp('GT', arith('MINUS', runtime(), var('t_pha')), tong_pha)),
                  chain(relay(2, 0), relay(3, 0), relay(4, 0), setv('dang_pha', num(0))))
timer(10, chain(doc_cam_bien, gio_hien_tai, lich_tuoi, tuoi_bu, den_lich, quat_tu_dong, an_toan, pha_qua_lau, bcast(BAO)), 0, 900)

# ================= 3. MỖI 60 GIÂY: BÁO CÀI ĐẶT ĐANG DÙNG, LẤY GIỜ TỪ INTERNET CHO RTC (đến khi được) =================
settime = blk('uno_scheduler_set_time'); field(settime, 'GMT', '+7')
rtc_set = blk('pcf8563_settime')
for name, idx in (('YEAR', 0), ('MONTH', 1), ('DATE', 2), ('HOUR', 4), ('MINUTE', 5), ('SECOND', 6)):
    value(rtc_set, name, tonum(sched_time(idx)))
value(rtc_set, 'DAY', num(1))
# thứ tự các ô của khối đặt giờ RTC giống bản v6: YEAR, MONTH, DATE, DAY, HOUR, MINUTE, SECOND
order = ['YEAR', 'MONTH', 'DATE', 'DAY', 'HOUR', 'MINUTE', 'SECOND']
vals = {v.get('name'): v for v in rtc_set.findall(q('value'))}
for v in list(rtc_set): rtc_set.remove(v)
for n in order: rtc_set.append(vals[n])
timer(60, chain(bcast(CAIDAT), iff(EQ(var('chua_dong_bo'), num(1)), chain(
    settime,
    iff(AND(cmp('GTE', tonum(sched_time(0)), num(2025)), cmp('LT', tonum(sched_time(4)), num(24))), chain(rtc_set, setv('chua_dong_bo', num(0))))
))), 0, 2600)

# ================= 4. PHA VÀ TƯỚI =================
pha = iff(EQ(var('dang_pha'), num(0)), chain(
    setv('dang_pha', num(1)), setv('t_pha', runtime()), bcast(BAO),
    relay(3, 1), sleep(var('giay_dd')), relay(3, 0),
    relay(2, 1), sleep(var('giay_nuoc')), relay(2, 0),
    sleep(var('giay_tron')),
    relay(4, 1), sleep(var('giay_tuoi')), relay(4, 0),
    setv('dang_pha', num(0)), bcast(BAO)))
on_bcast(PHA, pha, 0, 3200)
# Tưới bù khi đất khô: chỉ bơm nước sạch vào bình pha rồi tưới lên cây
tuoi_nuoc = iff(EQ(var('dang_pha'), num(0)), chain(
    setv('dang_pha', num(1)), setv('t_pha', runtime()), bcast(BAO),
    relay(2, 1), sleep(var('giay_nuoc')), relay(2, 0),
    relay(4, 1), sleep(var('giay_tuoi')), relay(4, 0),
    setv('dang_pha', num(0)), bcast(BAO)))
on_bcast(NUOC, tuoi_nuoc, 0, 3900)

# ================= 5. GỬI TRẠNG THÁI VÀ CÀI ĐẶT ĐANG DÙNG =================
trang_thai = join('{"nhietdo":', var('nhiet'), ',"doam":', var('am'), ',"doamdat":', var('dat'), ',"anhsang":', var('sang'),
                  ',"den":', var('den'), ',"quat":', var('quat'),
                  ',"nuoc":', relay_state(2), ',"dd":', relay_state(3), ',"tuoi":', relay_state(4),
                  ',"phatuoi":', var('dang_pha'), ',"gio":', var('bay_gio'), '}')
on_bcast(BAO, pub('trangthai', trang_thai), 1300, 3200)
cai_dat = join('{"gio1":', var('gio1'), ',"gio2":', var('gio2'), ',"gio3":', var('gio3'),
               ',"giay_dd":', var('giay_dd'), ',"giay_nuoc":', var('giay_nuoc'), ',"giay_tron":', var('giay_tron'),
               ',"giay_tuoi":', var('giay_tuoi'), ',"den_bat":', var('den_bat_luc'), ',"den_tat":', var('den_tat_luc'),
               ',"mau":"', var('mau_lich'), '","dat_min":', var('dat_min'), ',"nhiet_max":', var('nhiet_max'), '}')
on_bcast(CAIDAT, pub('caidat_mach', cai_dat), 1300, 3600)

# ================= 6. NHẬN CÀI ĐẶT TỪ WEB (giữ lại trên máy chủ) =================
y = 0
for topic, vn in (('gio1', 'gio1'), ('gio2', 'gio2'), ('gio3', 'gio3'),
                  ('giay_dd', 'giay_dd'), ('giay_nuoc', 'giay_nuoc'), ('giay_tron', 'giay_tron'), ('giay_tuoi', 'giay_tuoi'),
                  ('den_bat', 'den_bat_luc'), ('den_tat', 'den_tat_luc'), ('dat_min', 'dat_min'), ('nhiet_max', 'nhiet_max')):
    on_topic('caidat/' + topic, chain(setv(vn, tonum(msg())), bcast(CAIDAT)), 2600, y); y += 170
on_topic('caidat/mau', chain(setv('mau_lich', msg()), bcast(CAIDAT)), 2600, y); y += 170

# Web gửi giờ hiện tại "năm,tháng,ngày,thứ,giờ,phút,giây" để chỉnh module RTC (dự phòng khi không lấy được giờ Internet)
def lget(i):
    b = blk('lists_getIndex'); ET.SubElement(b, q('mutation'), {'statement': 'false', 'at': 'true'})
    field(b, 'MODE', 'GET'); field(b, 'WHERE', 'FROM_START'); value(b, 'VALUE', var('ds_gio')); return value(b, 'AT', num(i))
split = blk('lists_split'); ET.SubElement(split, q('mutation'), {'mode': 'SPLIT'}); field(split, 'MODE', 'SPLIT')
value(split, 'INPUT', msg()); value(split, 'DELIM', text(','))
dat_rtc = blk('pcf8563_settime')
for i, name in enumerate(['YEAR', 'MONTH', 'DATE', 'DAY', 'HOUR', 'MINUTE', 'SECOND'], 1):
    value(dat_rtc, name, tonum(lget(i)))
on_topic('dongho', chain(setv('ds_gio', split), dat_rtc, setv('chua_dong_bo', num(0))), 2600, y)

# ================= 7. NHẬN LỆNH BẬT TẮT TỪ WEB =================
y = 0
X = 3600
# đèn: 1 bật, 0 tắt, 2 trở về chạy theo giờ
on_topic('lenh/den', chain(
    iff(msg_is('2'), setv('tay_den', num(0)),
        chain(setv('tay_den', num(1)), iff(msg_is('1'), led_on(), led_off()))),
    bcast(BAO)), X, y); y += 330
on_topic('lenh/mau', chain(setv('mau_den', msg()), iff(EQ(var('den'), num(1)), neo(var('mau_den'))), bcast(BAO)), X, y); y += 220
on_topic('lenh/quat', chain(
    iff(msg_is('2'), setv('tay_quat', num(0)),
        chain(setv('tay_quat', num(1)),
              iff(msg_is('1'), chain(relay(1, 1), setv('quat', num(1))), chain(relay(1, 0), setv('quat', num(0)))))),
    bcast(BAO)), X, y); y += 380
for topic, r in (('nuoc', 2), ('dd', 3), ('tuoi', 4)):
    on_topic('lenh/' + topic, chain(
        iff(EQ(var('dang_pha'), num(0)),
            iff(msg_is('1'), chain(relay(r, 1), setv('t_bom', runtime())), relay(r, 0))),
        bcast(BAO)), X, y); y += 300
on_topic('lenh/phatuoi', iff(msg_is('1'), bcast(PHA)), X, y)

out = dict(mode='block', xmlText=ET.tostring(root, encoding='unicode'), python='',
           name='vuon_dau_thong_minh_v7', extensions=v6['extensions'], device=v6.get('device', 'yolouno'))
json.dump(out, open(dst, 'w'), ensure_ascii=False)
n = sum(1 for _ in root.iter(q('block')))
print('xong:', n, 'khối,', len(VARS), 'biến,', sum(1 for b in root if b.tag == q('block')), 'nhóm khối')
print('biến:', VARS)
