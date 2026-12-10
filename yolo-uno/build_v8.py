"""Tạo chương trình Yolo UNO v8 (v7 + Bluetooth) cho Vườn Dâu Thông Minh.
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
CHI_BLE = len(sys.argv) > 3 and sys.argv[3] == 'chi_bluetooth'   # bản thi: chỉ Bluetooth, không WiFi/MQTT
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

# ======================================================================
# v8: Bluetooth + MQTT. Mọi lệnh và cài đặt đi vào một hàm chung xu_ly(ten, gt)
# Web gửi qua Bluetooth dạng "ten=gt" (ví dụ "gio1=700"), qua MQTT topic caidat/<ten>, lenh/<ten>
# Mạch gửi trạng thái qua cả hai đường. Không có WiFi mạch vẫn tự chạy và vẫn nói chuyện qua Bluetooth.
# ======================================================================
PHA, BAO, CAIDAT, NUOC, MANG = '1', '2', '3', '4', '5'
# '1' pha và tưới, '2' gửi trạng thái, '3' gửi cài đặt đang dùng, '4' tưới bù nước sạch, '5' kết nối WiFi + MQTT

def colour(c): b = blk('colour_picker'); field(b, 'COLOUR', c); return b
def led_mach(c): b = blk('uno_basic_onboard_rgb_led'); return value(b, 'COLOR', colour(c))
def led_on(): return chain(neo(var('mau_den')), setv('den', num(1)))
def led_off(): return chain(neo(text('#000000')), setv('den', num(0)))
def ble_ok(): return blk('ble_is_connected')
def ble_send(v): b = blk('ble_send_string'); return value(b, 'x', v)
def wifi_ok(): b = blk('uno_wifi_check_status'); field(b, 'STATE', 'CONNECTED'); return b
def split(v, d):
    b = blk('lists_split'); ET.SubElement(b, q('mutation'), {'mode': 'SPLIT'}); field(b, 'MODE', 'SPLIT')
    value(b, 'INPUT', v); return value(b, 'DELIM', text(d))
def lget(lst, i, from_end=False):
    b = blk('lists_getIndex'); ET.SubElement(b, q('mutation'), {'statement': 'false', 'at': 'true'})
    field(b, 'MODE', 'GET'); field(b, 'WHERE', 'FROM_END' if from_end else 'FROM_START')
    value(b, 'VALUE', lst); return value(b, 'AT', num(i))
def is_(name): return EQ(var('ten'), text(name))
def gt_is(v): return EQ(var('gt'), text(v))
def call_xu_ly(ten_blk, gt_blk):
    b = blk('procedures_callnoreturn'); m = ET.SubElement(b, q('mutation'), {'name': 'xu_ly'})
    ET.SubElement(m, q('arg'), {'name': 'ten'}); ET.SubElement(m, q('arg'), {'name': 'gt'})
    value(b, 'ARG0', ten_blk); return value(b, 'ARG1', gt_blk)
def mqtt_ok(): return AND(EQ(var('mqtt_ok'), num(1)), wifi_ok())

# ================= 1. KHỞI ĐỘNG (không chờ WiFi) =================
neo_setup = blk('yolouno_neopixel_setup'); field(neo_setup, 'pin', 'D3'); value(neo_setup, 'neo', num(60))
start = blk('uno_event_start')
stmt(start, 'ONSTART', chain(
    led_mach('#ff0000'), neo_setup, neo(text('#000000')), relay(0, 0),
    # cài đặt mặc định, sẽ được thay bằng cài đặt web gửi xuống
    setv('gio1', num(-1)), setv('gio2', num(-1)), setv('gio3', num(-1)),
    setv('giay_dd', num(3)), setv('giay_nuoc', num(10)), setv('giay_tron', num(20)), setv('giay_tuoi', num(30)),
    setv('den_bat_luc', num(600)), setv('den_tat_luc', num(2200)), setv('mau_lich', text('#ffffff')),
    setv('dat_min', num(40)), setv('nhiet_max', num(32)),
    # trạng thái
    setv('mau_den', var('mau_lich')), setv('den', num(0)), setv('quat', num(0)),
    setv('tay_den', num(0)), setv('tay_quat', num(0)), setv('dang_pha', num(0)), setv('da_tuoi', num(0)),
    setv('t_bom', num(0)), setv('t_pha', num(0)), setv('am', num(0)), setv('sang', num(0)), setv('bay_gio', num(0)),
    setv('nhiet', num(0)), setv('dat', num(0)), setv('lan_tuoi_bu', num(0)),
    *([] if CHI_BLE else [setv('mqtt_ok', num(0)), setv('lan_noi', num(0))]), setv('ds_ngay', split(text('26,1,1,4'), ',')),
    # đèn trên mạch xanh dương: đã chạy, Bluetooth sẵn sàng (bản đủ: đang thử WiFi)
    setv('can_bao_cd', num(0)), led_mach('#0000ff'), None if CHI_BLE else bcast(MANG)))
place(start, 0, 0)

# '5': chờ 5 giây cho Bluetooth bật xong rồi kết nối WiFi + MQTT. Không được thì 5 phút sau thử lại, và chỉ thử khi không có ai nối Bluetooth.
conn = blk('uno_mqtt_connect_custom_servers')
for k, v in (('SERVER', 'broker.emqx.io'), ('PORT', '1883'), ('WIFI', 'TEN_WIFI'), ('PASSWORD', 'MAT_KHAU_WIFI'), ('USERNAME', ''), ('KEY', '')):
    field(conn, k, v)
if not CHI_BLE: on_bcast(MANG, chain(setv('lan_noi', runtime()), sleep(num(5)), conn, setv('mqtt_ok', num(1)),
                     pub('online', text('1')), led_mach('#00ff00'), bcast(CAIDAT)), 0, 1000)

# ================= 2. MỖI 10 GIÂY: TỰ CHĂM SÓC =================
gio_hien_tai = setv('bay_gio', arith('ADD', arith('MULTIPLY', rtc('GIỜ'), num(100)), rtc('PHÚT')))
def rnd(b): r = blk('math_round'); field(r, 'OP', 'ROUND'); return value(r, 'NUM', b)
def light(): b = blk('uno_sensor_light'); field(b, 'PIN', 'A0'); return rnd(b)
def soil(): b = blk('uno_sensor_soil'); field(b, 'PIN', 'A1'); return rnd(b)
# Chỉ đọc cảm biến ở đây (đọc DHT20 ở hai nơi cùng lúc làm chương trình bị treo)
doc_cam_bien = chain(setv('nhiet', blk('uno_sensor_dht20_temp')), setv('am', blk('uno_sensor_dht20_humid')),
                     setv('dat', soil()), setv('sang', light()))
# a) Lịch tưới kiểu báo thức
bao_thuc = OR(EQ(var('bay_gio'), var('gio1')), EQ(var('bay_gio'), var('gio2')), EQ(var('bay_gio'), var('gio3')))
lich_tuoi = iff(bao_thuc,
                iff(EQ(var('da_tuoi'), num(0)), chain(setv('da_tuoi', num(1)), bcast(PHA))),
                setv('da_tuoi', num(0)))
# b) Tưới bù bằng nước sạch khi đất quá khô (cách nhau ít nhất 30 phút, không tưới bù trong 30 phút đầu sau khi bật). Đọc 0 % là cảm biến lỗi: không tưới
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
# e) An toàn: bơm bật tay quá 60 giây thì tự tắt; pha và tưới chạy quá lâu thì tắt hết bơm
an_toan = iff(AND(EQ(var('dang_pha'), num(0)), cmp('GT', arith('MINUS', runtime(), var('t_bom')), num(60000))),
              chain(relay(2, 0), relay(3, 0), relay(4, 0)))
tong_pha = arith('MULTIPLY', arith('ADD', arith('ADD', var('giay_dd'), var('giay_nuoc')), arith('ADD', arith('ADD', var('giay_tron'), var('giay_tuoi')), num(60))), num(1000))
pha_qua_lau = iff(AND(EQ(var('dang_pha'), num(1)), cmp('GT', arith('MINUS', runtime(), var('t_pha')), tong_pha)),
                  chain(relay(2, 0), relay(3, 0), relay(4, 0), setv('dang_pha', num(0))))
timer(10, chain(doc_cam_bien, gio_hien_tai, lich_tuoi, tuoi_bu, den_lich, quat_tu_dong, an_toan, pha_qua_lau, bcast(BAO)), 0, 1300)

# MỖI 1 GIÂY: có cài đặt mới thì báo lên một lần
timer(1, iff(EQ(var('can_bao_cd'), num(1)), chain(setv('can_bao_cd', num(0)), bcast(CAIDAT))), 0, 2700)
# ================= 3. MỖI 60 GIÂY: BÁO CÀI ĐẶT, THỬ LẠI WIFI =================
def khong(x): n = blk('logic_negate'); return value(n, 'BOOL', x)
thu_lai_wifi = None if CHI_BLE else iff(AND(EQ(var('mqtt_ok'), num(0)), khong(ble_ok()),
                       cmp('GT', arith('MINUS', runtime(), var('lan_noi')), num(300000))), bcast(MANG))
timer(60, chain(bcast(CAIDAT), None if CHI_BLE else thu_lai_wifi), 0, 2900)

# ================= 4. PHA VÀ TƯỚI, TƯỚI BÙ =================
pha = iff(EQ(var('dang_pha'), num(0)), chain(
    setv('dang_pha', num(1)), setv('t_pha', runtime()), bcast(BAO),
    relay(3, 1), sleep(var('giay_dd')), relay(3, 0),
    relay(2, 1), sleep(var('giay_nuoc')), relay(2, 0),
    sleep(var('giay_tron')),
    relay(4, 1), sleep(var('giay_tuoi')), relay(4, 0),
    setv('dang_pha', num(0)), bcast(BAO)))
on_bcast(PHA, pha, 0, 3900)
tuoi_nuoc = iff(EQ(var('dang_pha'), num(0)), chain(
    setv('dang_pha', num(1)), setv('t_pha', runtime()), bcast(BAO),
    relay(2, 1), sleep(var('giay_nuoc')), relay(2, 0),
    relay(4, 1), sleep(var('giay_tuoi')), relay(4, 0),
    setv('dang_pha', num(0)), bcast(BAO)))
on_bcast(NUOC, tuoi_nuoc, 0, 4700)

# ================= 5. GỬI TRẠNG THÁI, CÀI ĐẶT: MQTT (nếu có mạng) + BLUETOOTH (nếu đang nối) =================
# Tin Bluetooth ngắn (dưới 20 ký tự) để chắc chắn đi trọn một gói
nghi = lambda: sleep(num(0.03))
trang_thai = join('{"nhietdo":', var('nhiet'), ',"doam":', var('am'), ',"doamdat":', var('dat'), ',"anhsang":', var('sang'),
                  ',"den":', var('den'), ',"quat":', var('quat'),
                  ',"nuoc":', relay_state(2), ',"dd":', relay_state(3), ',"tuoi":', relay_state(4),
                  ',"phatuoi":', var('dang_pha'), ',"gio":', var('bay_gio'), '}')
on_bcast(BAO, chain(
    iff(ble_ok(), chain(
        ble_send(join('D:', var('den'), ',', var('quat'), ',', relay_state(2), ',', relay_state(3), ',', relay_state(4),
                      ',', var('dang_pha'), ',', var('bay_gio'))), nghi(),
        ble_send(join('T:', var('nhiet'), ',', var('am'))), nghi(),
        ble_send(join('E:', var('dat'), ',', var('sang'))))),
    None if CHI_BLE else iff(mqtt_ok(), pub('trangthai', trang_thai))), 1500, 3900)
cai_dat = join('{"gio1":', var('gio1'), ',"gio2":', var('gio2'), ',"gio3":', var('gio3'),
               ',"giay_dd":', var('giay_dd'), ',"giay_nuoc":', var('giay_nuoc'), ',"giay_tron":', var('giay_tron'),
               ',"giay_tuoi":', var('giay_tuoi'), ',"den_bat":', var('den_bat_luc'), ',"den_tat":', var('den_tat_luc'),
               ',"mau_lich":"', var('mau_lich'), '","dat_min":', var('dat_min'), ',"nhiet_max":', var('nhiet_max'), '}')
on_bcast(CAIDAT, chain(
    iff(ble_ok(), chain(
        ble_send(join('C1:', var('gio1'), ',', var('gio2'), ',', var('gio3'))), nghi(),
        ble_send(join('C2:', var('giay_dd'), ',', var('giay_nuoc'), ',', var('giay_tron'), ',', var('giay_tuoi'))), nghi(),
        ble_send(join('C3:', var('den_bat_luc'), ',', var('den_tat_luc'))), nghi(),
        ble_send(join('C4:', var('dat_min'), ',', var('nhiet_max'))), nghi(),
        ble_send(join('C5:', var('mau_lich'))))),
    None if CHI_BLE else iff(mqtt_ok(), pub('caidat_mach', cai_dat))), 1500, 4600)

# ================= 6. HÀM XỬ LÝ CHUNG: xu_ly(ten, gt) =================
ensure_var('ten'); ensure_var('gt')
xl = []
for name, vn in (('gio1', 'gio1'), ('gio2', 'gio2'), ('gio3', 'gio3'),
                 ('giay_dd', 'giay_dd'), ('giay_nuoc', 'giay_nuoc'), ('giay_tron', 'giay_tron'), ('giay_tuoi', 'giay_tuoi'),
                 ('den_bat', 'den_bat_luc'), ('den_tat', 'den_tat_luc'), ('dat_min', 'dat_min'), ('nhiet_max', 'nhiet_max')):
    xl.append(iff(is_(name), chain(setv(vn, tonum(var('gt'))), setv('can_bao_cd', num(1)))))
xl.append(iff(is_('mau_lich'), chain(setv('mau_lich', var('gt')), setv('can_bao_cd', num(1)))))
# lệnh bật tắt. đèn, quạt: 1 bật, 0 tắt, 2 về tự động
xl.append(iff(is_('den'), chain(
    iff(gt_is('2'), setv('tay_den', num(0)),
        chain(setv('tay_den', num(1)), iff(gt_is('1'), led_on(), led_off()))), bcast(BAO))))
xl.append(iff(is_('mau'), chain(setv('mau_den', var('gt')), iff(EQ(var('den'), num(1)), neo(var('mau_den'))), bcast(BAO))))
xl.append(iff(is_('quat'), chain(
    iff(gt_is('2'), setv('tay_quat', num(0)),
        chain(setv('tay_quat', num(1)),
              iff(gt_is('1'), chain(relay(1, 1), setv('quat', num(1))), chain(relay(1, 0), setv('quat', num(0)))))),
    bcast(BAO))))
for name, r in (('nuoc', 2), ('dd', 3), ('tuoi', 4)):
    xl.append(iff(is_(name), chain(
        iff(EQ(var('dang_pha'), num(0)),
            iff(gt_is('1'), chain(relay(r, 1), setv('t_bom', runtime())), relay(r, 0))), bcast(BAO))))
xl.append(iff(AND(is_('phatuoi'), gt_is('1')), bcast(PHA)))
xl.append(iff(is_('hoi'), chain(bcast(BAO), setv('can_bao_cd', num(1)))))
# chỉnh giờ RTC. MQTT: dongho = "năm,tháng,ngày,thứ,giờ,phút,giây"; Bluetooth gửi 2 phần dn = "năm,tháng,ngày,thứ", dg = "giờ,phút,giây"
def rtc_from(lst_date, lst_time):
    b = blk('pcf8563_settime')
    for i, n in enumerate(['YEAR', 'MONTH', 'DATE', 'DAY']): value(b, n, tonum(lget(var(lst_date), i + 1)))
    off = 5 if lst_time == lst_date else 1
    for i, n in enumerate(['HOUR', 'MINUTE', 'SECOND']): value(b, n, tonum(lget(var(lst_time), off + i)))
    return b
xl.append(iff(is_('dongho'), chain(setv('ds_gio', split(var('gt'), ',')), rtc_from('ds_gio', 'ds_gio'), bcast(BAO))))
xl.append(iff(is_('dn'), setv('ds_ngay', split(var('gt'), ','))))
xl.append(iff(is_('dg'), chain(setv('ds_gio', split(var('gt'), ',')), rtc_from('ds_ngay', 'ds_gio'), bcast(BAO))))
proc = blk('procedures_defnoreturn')
m = ET.SubElement(proc, q('mutation'))
ET.SubElement(m, q('arg'), {'name': 'ten', 'varid': 'v_ten'}); ET.SubElement(m, q('arg'), {'name': 'gt', 'varid': 'v_gt'})
field(proc, 'NAME', 'xu_ly'); stmt(proc, 'STACK', chain(*xl))
place(proc, 2700, 0)

# ================= 7. NHẬN TỪ BLUETOOTH: "ten=gt" (bỏ dấu "!" phía trước nếu có) =================
ble_rx = blk('uno_ble_on_receive_string')
stmt(ble_rx, 'ACTION', chain(
    setv('b_ds', split(lget(split(blk('uno_ble_get_value'), '!'), 1, from_end=True), '=')),
    iff(EQ(lget(var('b_ds'), 1), text('PING')), ble_send(text('PONG')),
        call_xu_ly(lget(var('b_ds'), 1), lget(var('b_ds'), 1, from_end=True)))))
place(ble_rx, 1500, 5300)
# Thư viện Bluetooth của OhStem có thể xếp tin "ten=gt" vào loại "tên = giá trị": nhận cả loại này
ble_nv = blk('uno_ble_on_receive_name_value')
ten_nv = lget(split(blk('uno_ble_get_name'), '!'), 1, from_end=True)
gt_nv = lget(split(join('', blk('uno_ble_get_value')), '.'), 1)   # đổi về chuỗi, bỏ phần '.0' nếu thư viện đổi sang số thực
stmt(ble_nv, 'ACTION', call_xu_ly(ten_nv, gt_nv))
place(ble_nv, 1500, 5600)
# Bluetooth vừa nối: gửi ngay trạng thái và cài đặt
ble_con = blk('uno_ble_on_connected'); stmt(ble_con, 'ACTION', chain(bcast(BAO), setv('can_bao_cd', num(1))))
place(ble_con, 1500, 5800)

# ================= 8. NHẬN TỪ MQTT: 2 kênh =================
# lenh: "ten=gt" giống Bluetooth
if not CHI_BLE: on_topic('lenh', chain(setv('b_ds', split(msg(), '=')),
                       call_xu_ly(lget(var('b_ds'), 1), lget(var('b_ds'), 1, from_end=True))), 5200, 0)
# caidat (giữ lại trên máy chủ): gio1,gio2,gio3,giay_dd,giay_nuoc,giay_tron,giay_tuoi,den_bat,den_tat,dat_min,nhiet_max,mau
cd_vars = ['gio1', 'gio2', 'gio3', 'giay_dd', 'giay_nuoc', 'giay_tron', 'giay_tuoi', 'den_bat_luc', 'den_tat_luc', 'dat_min', 'nhiet_max']
if not CHI_BLE: on_topic('caidat', chain(setv('b_ds', split(msg(), ',')),
                         *[setv(v, tonum(lget(var('b_ds'), i + 1))) for i, v in enumerate(cd_vars)],
                         setv('mau_lich', lget(var('b_ds'), 12)), setv('can_bao_cd', num(1))), 5200, 400)

out = dict(mode='block', xmlText=ET.tostring(root, encoding='unicode'), python='',
           name='vuon_dau_thong_minh_v8_chi_bluetooth' if CHI_BLE else 'vuon_dau_thong_minh_v9_bluetooth_wifi', extensions=v6['extensions'], device=v6.get('device', 'yolouno'))
json.dump(out, open(dst, 'w'), ensure_ascii=False)
n = sum(1 for _ in root.iter(q('block')))
print('xong:', n, 'khối,', len(VARS), 'biến,', sum(1 for b in root if b.tag == q('block')), 'nhóm khối')
