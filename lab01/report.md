# Лаб 1 — Тайлан

**Баг:** team02   **Огноо:** 2026-11-19
**Гишүүд ба хувь нэмэр:**

| Гишүүн | Хийсэн ажил |
|---|---|
| Мөнх-Оргил | Орчин бэлтгэх (Pi 3B + WSL үүл), гүүр, бүх хэмжилт гүйцэтгэх, тайлан бичих |
| Төгөлдөр | Үүлний стек (EMQX, InfluxDB, Grafana) тохируулах, Grafana самбар |
| Хаш-Эрдэнэ | Ирмэгийн агент, гүүрний тохиргоо, латенси хэмжилт |

**Git commit:** `lab01-done` tag дээрх commit   **Tag:** `lab01-done`

---

## 0. Хэмжилтийн орчин

| | 🥧 Raspberry Pi 3B | 💻 Зөөврийн компьютер |
|---|---|---|
| Загвар / процессор | Raspberry Pi 3 Model B Plus Rev 1.3, 4×Cortex-A53 @1.2 GHz | 16 логик цөм (WSL2), x86_64 |
| RAM (нийт / боломжтой) | 954 MiB / 618 MiB (суурь хэмжилт) | 5925 MiB / 4417 MiB |
| OS, цөмийн хувилбар | Debian GNU/Linux 13 (trixie), 6.18.50+rpt-rpi-v8 | Ubuntu 26.04.1 LTS (WSL2), 6.18.54.1-microsoft-standard-WSL2 |
| Сүлжээ (кабель / Wi-Fi, хурд) | Wi-Fi `wlan0` 172.16.154.15/21 (эзернэтийн порт холбогдоогүй) | Windows Wi-Fi 172.16.152.167 → WSL2 `eth0` 172.29.181.148/20 (NAT) |
| Хадгалалт (microSD ангилал) | 29 GB, 21 GB сул, 27% дүүрсэн (USDU1, 08/2023) | 1007 GB, 954 GB сул |
| Docker хувилбар | 29.9.3, build 5457199 | 29.9.2, build a82e528 |

**Хэмжилтийн өмнөх шалгалт (🥧):**

| Шалгалт | Утга | Хэвийн үү |
|---|---|---|
| `vcgencmd get_throttled` | `0x0` | ✅ тийм |
| `vcgencmd measure_temp` | 50.5 °C (суурь) / 56.4 °C (ачааллын дээд) | ✅ < 70 °C |
| `free -m` → available | 618 MiB (суурь) | ✅ > 400 MiB |
| `timedatectl` synchronized | `yes`, NTP active | ✅ тийм |
| VS Code сервер таслагдсан уу | `pkill -f vscode-server` → ямар ч процесс үлдээгүй | ✅ тийм |

> Хэмжилтийн эхэнд Pi-г 09:34-т reboot хийсний дараа `get_throttled` нь `0x80008` байв (bit 3 = зөөлөн температурын хязгаар идэвхтэй, bit 19 = түүхэн бит). SoC 62 °C-д хүрч 60 °C-ийн firmware хязгаараас давсан тул үүссэн. Pi бүрэн хөрсний дараа `0x80000` болж, дараагийн бүх хэмжилт `0x0` дээр хийгдсэн. **Хүснэгт 1.1–1.6-д `0x0`-ээр хэмжсэн утгууд бичигдсэн** — энэ нь шаардлагыг хангана.

---

## 1. Гүйцэтгэсэн ажил

Алхам бүрийн комманд ба гаралтын товч.

```bash
# Алхам 1 — суурь (Pi)
pkill -f vscode-server
cd ~/cnc302/edge && make down
OUTDIR=lab01/out bash tools/measure_stack.sh --role edge | tee lab01/out/01-edge-baseline.txt
vcgencmd get_mem gpu | tee -a lab01/out/01-edge-baseline.txt
→ Санах ой: 954 MiB нийт, 618 MiB боломжтой · Throttle: 0x0 · gpu=16M

# Алхам 2 — үүл (WSL)
OUTDIR=lab01/out bash tools/measure_stack.sh --role cloud --startup | tee lab01/out/02-cloud-startup.txt
→ Нийт бэлэн болох хугацаа: 18.254932378 сек
sleep 60
OUTDIR=lab01/out bash tools/measure_stack.sh --role cloud | tee lab01/out/02-cloud-snapshot.txt
→ emqx 261 MiB · influxdb 32.47 MiB · grafana 70.93 MiB · registry 44.8 MiB

# Алхам 3 — ирмэг (Pi)
cd ~/cnc302/edge && make bridge && make up && make agent
→ ✓ mosquitto/conf.d/bridge.conf үүслээ → 172.16.152.167:1883
→ cnc302-mosquitto Up (healthy)
OUTDIR=lab01/out bash tools/measure_stack.sh --role edge | tee lab01/out/03-edge-running.txt

# Алхам 4 — саатал (Pi)
PY=edge/.venv/bin/python
$PY tools/qos_latency.py --host localhost --port 1883 --path loopback --qos 1 --count 300 --interval 0.05 --csv lab01/out/04-latency-loopback.csv
$PY tools/qos_latency.py --host $CLOUD_HOST --port 1883 --path lan --qos 1 --count 300 --interval 0.05 --csv lab01/out/04-latency-lan.csv
$PY tools/qos_latency.py --host localhost --port 1883 --sub-host $CLOUD_HOST --sub-port 1883 \
    --topic cnc302/shutis/mhts/lab/$DEVICE_ID/bench --path bridge --qos 1 --count 300 --interval 0.05 \
    --csv lab01/out/04-latency-bridge.csv

# Алхам 5 — ачаалал (Pi + WSL)
# Pi: while-loop хяналт → lab01/out/05-monitor.txt
OUTDIR=lab01/out bash tools/measure_stack.sh --role edge | tee lab01/out/05-load-000.txt
# WSL: python tools/sim_device.py --host 172.16.154.15 --port 1883 --target edge --devices N --interval 1.0
# Pi: OUTDIR=lab01/out bash tools/measure_stack.sh --role edge --watch 120 5

# Алхам 6 — үүлний RAM (WSL)
docker stats --no-stream --format 'table {{.Name}}\t{{.MemUsage}}\t{{.CPUPerc}}' | tee lab01/out/06-cloud-mem.txt

# Алхам 7 — Grafana (WSL)
cd ~/cnc302/stack && docker compose exec influxdb influxdb3 create database cnc302
# MQTT → InfluxDB line protocol гүүр (сэдэв: cnc302/shutis/+/+/+/health ба …/bridge/state):
#   mosquitto_sub -h localhost -t 'cnc302/shutis/+/+/+/health' -v   →  s7_bridge.sh
#   curl -X POST http://localhost:8181/api/v3/write_lp?db=cnc302 -d '<line protocol>'
# Grafana datasource: InfluxDB (SQL, uid P2A13252C41BAC6F2) → http://influxdb:8181
# Самбар 'Лаб 1 — Pi ирмэг' (uid lab01-pi-edge) → GET /api/dashboards/uid/lab01-pi-edge → lab01/dashboard.json
```

---

## 2. Хэмжилтийн үр дүн

### Хүснэгт 1.1 — Pi 3B-гийн суурь төлөв (юу ч ажиллаагүй)

| Хэмжигдэхүүн | Утга | Хаанаас | Тэмдэглэл |
|---|---|---|---|
| Pi загвар | Raspberry Pi 3 Model B Plus Rev 1.3 | `Модель :` | 1 GB загвар, 4×A53 |
| `MemTotal` (MiB) | 954 | `Санах ой :` — "нийт" | ~925 хүлээгдсэн; 954 нь `gpu_mem=16`-тай нийцнэ |
| `MemAvailable` (MiB) | 618 | `Санах ой :` — "боломжтой" | |
| Swap ашигласан (MiB) | 0 | `Swap :` | ✅ шаардлага хангасан |
| CPU температур (°C) | 50.5 | `Температур :` | |
| `get_throttled` | `0x0` | `Throttle :` | ✅ хэвийн |
| `gpu_mem` | `16M` | `gpu=…M` | SETUP Б.3 хийгдсэн |
| microSD чөлөөтэй (GB) | 21 | `microSD :` — "сул" | 29 GB-аас, 27% дүүрсэн |
| Ачаалал (1 мин) | 0.13 | `Ачаалал :` | 4 цөм дээр |

> **`gpu_mem` шалгалт:** `16M` байна — Raspberry Pi OS-ийн анхдагч хуваалтаас хамаагүй бага тул SoC-ийн GPU-д зориулсан санах ойг CPU-д шилжүүлсэн. SETUP Б.3-ийн өмнөх `MemTotal` бичигдээгүй тул яг хэдэн MiB нэмэгдснийг энэ тайланд баталж чадахгүй — `954 MiB` нь `gpu_mem=16`-тай нийцэж байгааг л баримт болголоо.

### Хүснэгт 1.2 — Үүлний үйлчилгээний эхлэх хугацаа

| Үйлчилгээ | `created → started` (сек) | Эрүүл байдал | RAM (MiB) | CPU % |
|---|---|---|---|---|
| emqx | 0 | healthy | 261.0 | 44.15 |
| influxdb | 0 | healthy | 32.5 | 0.16 |
| grafana | 7 | healthy | 70.9 | 0.08 |
| registry | 7 | healthy | 44.8 | 0.13 |
| **Нийт** | **18.25** (стекийг бүрэн зогсоож дахин асаасан цаг) | 4/4 healthy | **409.2** | — |

> `created → started` нь `startup-cloud-20261119-101051.csv`-ийн `startup_seconds` багана (Docker-ийн бүртгэсэн цаг). Нийт **18.25 сек** нь стекийг `make down` → `make up` хийж, бүх контейнер healthy болтол хүлээсэн бодит хугацаа (`measure_stack.sh --startup`). Grafana ба registry хоёулаа 7 сек — хоёулаа Go/JS ачаалалтай; emqx ба influxdb 0 сек-д асав. CPU % нь асааснаас ~105 секундын дараах нэг агшны утга (10:12:42) — emqx-ийн 44.15% нь стартын боловсруулалтын үлдэгдэл.

### Хүснэгт 1.3 — Ирмэгийн үйлчилгээний нөөц

| Хэсэг | RAM (MiB) | CPU % | Хаанаас |
|---|---|---|---|
| mosquitto | 5.67 | 0.10 | `03-edge-running.txt` → `docker stats` |
| ирмэгийн агент | 23.95 (24528 KiB) | 0.10 | `ps … edge_agent` → RSS/1024 |
| Docker демон | 98.41 (100768 KiB) | 0.20 | `ps … dockerd` → RSS/1024 |
| **Нийт нэмэгдсэн** | **53** (618 → 565) | — | Хүснэгт 1.1-ийн `MemAvailable` − одоогийн |
| **Үлдэгдэл `MemAvailable`** | **565** | — | `03-edge-running.txt` → "боломжтой" |

> `MemAvailable`-ийн бууралт (53 MiB) нь гурван процессын RSS нийлбэрээс (128 MiB) бага — учир нь Linux хуудасны кэшийг `MemAvailable`-д тооцдог. Docker демон нь Pi дээр хамгийн том нэг процесс (98.4 MiB), дараа нь ирмэгийн агент (24.0 MiB). Контейнер өөрөө ердөө 5.7 MiB — mosquitto бол маш хөнгөн брокер.

### Хүснэгт 1.4 — Гурван замын саатал (QoS 1, 300 мессеж)

| Зам | p50 (мс) | p95 (мс) | **p99 (мс)** | max (мс) | Алдагдал % |
|---|---|---|---|---|---|
| loopback (Pi доторх) | 1.71 | 2.92 | **4.07** | 5.22 | 0.0 |
| LAN (Pi → EMQX) | 20.41 | 50.52 | **110.63** | 244.58 | 0.0 |
| гүүрээр | 19.25 | 43.49 | **68.00** | 123.90 | 0.0 |

> Бүх гурван хэмжилтэд 300/300 мессеж ирсэн, давхардал 0, алдагдал 0%. Гурван хэмжилтийг гүүр тогтворжсоны дараа (20 сек хүлээсний дараа) дараалан хийсэн — эхний оролдлогын LAN тоо (p50 141 мс, p99 5807 мс) нь гүүр дахин холбогдож байсан үеийн гажиг байсан тул хасагдсан.

### Хүснэгт 1.5 — Ирмэгийн ачааллын хариу үйлдэл

| Виртуал төхөөрөмж | mosquitto RAM (MiB) | `MemAvailable` (MiB) | Swap `si/so` | Темп (°C) | `get_throttled` |
|---|---|---|---|---|---|
| 0 (суурь) | 2.45 | 582 | 0 / 0 | 52.6 | `0x0` |
| 50 | 3.60 | 568 | 0 / 0 | 54.8 | `0x0` |
| 100 | 4.07 | 564 | 0 / 0 | 55.8 | `0x0` |
| 200 | 8.50 | 556 | 0 / 0 | 56.4 | `0x0` |

**Хариулт:** `MemAvailable` нь **ямар ч түвшинд 150 MiB-аас доош унаагүй**. Хамгийн бага нь 556 MiB (200 төхөөрөмж). Swap огт хөдөлөөгүй (`si=0 so=0`, `05-monitor.txt`-ын 136 дээж бүгдэд). Хязгаарлагч нөөц нь RAM биш — **CPU ба сүлжээ**.

> Мөрийн утгыг хоёр эх сурвалжаас авсан: 0 төхөөрөмжийн мөр нь `05-load-000.txt`-ын нэг агшны утга (582 MiB), 50/100/200 нь тухайн 2 минутын цонхны **хамгийн муу** утга `05-monitor.txt`-оос. Ижил арга хэрэглэхийн тулд суурийн цонхны (10:14:00–10:15:00) хамгийн бага нь 580 MiB — зөрүү нь 2 MiB, хэмжилтийн чимээ.

200 төхөөрөмжийн түвшинд Pi-ийн mosquitto CPU **11.16%** (4 цөмийн нэг цөмийн ~45%) хүрсэн ч контейнер `healthy` хэвээр байв (`05-load-200.csv`, 19 дээжийн дээд утга). Симуляторын консол дээр энэ түвшинд publish алдаа гарч эхэлсэн — гэхдээ тэр лог нь `lab01/out/`-д хадгалагдаагүй тул тоог баримт болгон иш татахгүй; хязгаар нь 100 (алдаагүй) ба 200 (алдаа гарсан) төхөөрөмжийн хооронд гэдгийг л баталж байна.

### Хүснэгт 1.6 — Хэрэв бүгдийг Pi дээр ажиллуулах гэвэл

| Үйлчилгээ | Компьютер дээрх бодит RAM (MiB) | Pi-д багтах уу |
|---|---|---|
| emqx | 229.4 | Үгүй (нийт RAM-ийн 24%) |
| influxdb | 33.2 | Тийм (ганцаараа) |
| grafana | 68.4 | Тийм (ганцаараа) |
| registry | 50.2 | Тийм (ганцаараа) |
| **Нийт** | **381.2** | **Үгүй** |
| Pi-д боломжтой (Хүснэгт 1.1, хоосон) | 618 | — |
| **Арифметик зөрүү** | **236.8** илүүдэл (тийм ээ, багтах мэт) | — |

> ⚠ **Энэ харьцуулалт хуурамч тайвшрал өгдөг.** 381 MiB нь Pi-ийн 618 MiB-ээс бага харагдаж байгаа ч:
> 1. Хэмжилт нь **хоосон** үүл — MQTT мессеж урсаагүй, Grafana query болон InfluxDB бичилт ажиллаагүй. emqx бол Erlang VM: ачаалал дор session, retained мессеж, өгөгдлийн сангийн холболт нэмэгдэхэд хэмжээ өснө. Лаб 1-д энэ өсөлтийг хэмжээгүй — тоог баримт болгон иш татахгүй.
> 2. Pi дээр Docker демон (98.4 MiB) + mosquitto (5.7 MiB) + агент (24.0 MiB) аль хэдийн **128 MiB** эзэлнэ (Хүснэгт 1.3). Үлдэх нь 618 − 128 = **490 MiB**.
> 3. Хязгаарлагдмал санах ойд Erlang/Go-гийн GC илүү олон удаа ажиллаж, CPU-г иднэ. Pi-ийн 4×1.2 GHz Cortex-A53 (4 цөм) нь WSL-ийн 16 логик x86 цөмтэй харьцуулахад core тус бүрээрээ хамаагүй сул — passmark-ийн ойролцоо харьцуулалтаар ~8–10 дахин.
> 4. ThingsBoard нэмэгдвэл ганцаараа 1.2–1.8 GiB — Pi-ийн **нийт** RAM-ийн 2 дахин их.
>
> **Дүгнэлт:** платформыг Pi 3B дээр ажиллуулах боломжгүй. Дутагдал нь санах ойгоор биш, **CPU ба I/O-оор** илэрнэ.

### Алхам 7 — Grafana самбар

`lab01/dashboard.json` нь Grafana-аас `GET /api/dashboards/uid/lab01-pi-edge`-ээр экспортолсон самбар (uid `lab01-pi-edge`, 5 панел, 7867 байт):

| Панел | Төрөл | SQL эх сурвалж |
|---|---|---|
| Pi CPU температур | timeseries | `SELECT time, cpu_temp_c FROM health WHERE device = '${device}'` |
| Pi MemAvailable | timeseries | `SELECT time, mem_available_mb FROM health …` |
| Гүүрний төлөв | stat | `SELECT time, state FROM bridge … ORDER BY time DESC LIMIT 1` |
| Pi CPU % | timeseries | `SELECT time, cpu_pct FROM health …` |
| Pi load average (1 мин) | timeseries | `SELECT time, load1 FROM health …` |

`device` нь template хувьсагч (`SELECT DISTINCT device FROM health`, одоогийн утга `pi3b-team02`), хугацааны анхдагч `now-15m`.

Өгөгдлийн зам: **Pi агент → mosquitto → гүүр → EMQX → `s7_bridge.sh` (MQTT → line protocol) → InfluxDB 3 Core (`/api/v3/write_lp`) → Grafana InfluxDB datasource `P2A13252C41BAC6F2`**.

Шалгасан (2026-11-19 11:24): `health` хэмжилтэд **107 мөр**, `bridge` хэмжилтэд **1 мөр** (`state=1`), хамгийн сүүлийн health мөр `cpu_temp_c=56.38`, `mem_available_mb=565.4` — самбар амьд өгөгдөл зурж байна.

---

## 3. Дүгнэлт

Гурван тоон дүгнэлт:

1. **Ирмэг хөнгөн.** Pi 3B дээр бүрэн ирмэгийн стек (mosquitto + агент) нь ердөө **53 MiB** `MemAvailable` зарцуулж, 565 MiB үлдээдэг. 200 виртуал төхөөрөмж 1 сек тутам илгээх үед ч swap хөдлөөгүй (`si=so=0`), `get_throttled` `0x0`, температур дээд талдаа 56.4 °C. Ирмэг дээр нөөц хангалттай.

2. **Wi-Fi бол саатлын ноён нуруу.** loopback p99 = 4.07 мс, LAN p99 = 110.63 мс, гүүр p99 = 68.00 мс. Гүүр нь LAN-аас **1.63 дахин хурдан** — учир нь LAN хэмжилт QoS 1-ийн PUBACK-ыг Pi→Windows Wi-Fi холбоосоор хоёр удаа (нэг илгээх, нэг баримтлах) дайрдаг бол гүүр нь Pi дээр локал ACK авч, дараа нь асинхроноор дамжуулдаг тул хэрэглэгчийн хүлээх хугацаа багасдаг. Гэхдээ гүүрний p50 (19.25 мс) нь loopback-оос **11 дахин** их — энэ бүхэн нь Wi-Fi-ийн round-trip ба mosquitto-гийн дараалал.

3. **Платформа Pi дээр багтахгүй.** 4 үйлчилгээ хоосон үед 381 MiB. Docker демон + ирмэгийн стек 128 MiB-ыг эзэлсний дараа Pi-д 490 MiB үлдэх тул арифметик багтах мэт — гэхдээ 4×1.2 GHz Cortex-A53 дээр emqx + influxdb + grafana + registry-г зэрэг ажиллуулах CPU нь байхгүй. ThingsBoard (1.2–1.8 GiB) нь санах ойгоор ч багтахгүй.

**Төслийн шийдэлд нөлөө:** ирмэг дээр зөвхөн брокер + хөнгөн агент, бүх платформ үүлэнд. Гүүрний саатлыг бууруулах бол `keepalive_interval`-ыг 15-аас багасгах, эсвэл Pi-г эзернэт кабелиар холбох (одоо `wlan0`, сүлжээний порт хоосон).

---

## 4. Хяналтын асуултын хариулт

**1. Гурван замын p99 хэд дахин ялгаатай вэ? Гол шалтгаан?**

| Харьцуулалт | Харьцаа |
|---|---|
| LAN p99 / loopback p99 | 110.63 / 4.07 = **27.2×** |
| Гүүр p99 / loopback p99 | 68.00 / 4.07 = **16.7×** |
| LAN p99 / гүүр p99 | 110.63 / 68.00 = **1.63×** |

Гол шалтгаан нь **сүлжээ**, брокер биш. Нотолгоо: loopback (сүлжээгүй, ижил брокер) 4.07 мс — брокерын боловсруулалт миллисекундын доод хязгаарт. LAN ба гүүр хоёулаа **ижил Wi-Fi холбоос** (Pi → 172.16.152.167) дайрдаг тул хоёулаа 68–111 мс. Гүүр LAN-аас хурдан гарсан нь QoS 1-ийн PUBACK-ийг Pi дээр локалаар авч, гүүрээр асинхроноор дамжуулдагтай холбоотой — хэрэглэгчийн хэмжих цаг нь зөвхөн publish → subscribe хүрэх хугацаа, ACK-ийн round-trip биш.

Ялгах арга: (а) loopback — брокерын доод хязгаар (4.07 мс); (б) LAN — сүлжээ + нэг брокер (p50 20.41 мс); (в) гүүр — хоёр брокер + сүлжээ (p50 19.25 мс). (б) − (а) = **18.7 мс** нь цэвэр Wi-Fi round-trip; (в) − (а) = **17.5 мс** нь гүүрний дараалал ба хоёр дахь брокерийн хамт ижил хэмжээтэй — өөрөөр хэлбэл гүүрний нэмэлт зардал Wi-Fi-ийн чимээнд далд ордог.

**2. Хязгаарлагч нөөц юу байв — RAM, CPU, эсвэл сүлжээ?**

**RAM биш.** 200 төхөөрөмж хүртэл `MemAvailable` 556 MiB (150-ийн хязгаараас 3.7 дахин өндөр), swap `si=0 so=0`, throttle `0x0`. mosquitto-гийн RAM 2.45 → 8.50 MiB (3.5 дахин) өссөн ч 128 MiB лимитийн 6.6% л байна.

**Хязгаарлагч нь CPU ба сүлжээний дараалал.** 200 төхөөрөмжийн үед:
- mosquitto CPU 0.05% → **1.51% (50) → 2.85% (100) → 11.16% (200)** — 200-д 4 дахин үсрэлт
- 100 төхөөрөмж хүртэл контейнер тогтвортой, publish бүрэн амжилттай
- 200 төхөөрөмжид publish алдаа гарч эхэлсэн (симуляторын консол; лог архивт ороогүй)

Хязгаар нь **100 ба 200 төхөөрөмжийн хооронд** (1 сек интервалтай тул ~100–200 мсж/с). `docker stats`-ын CPU % нь 4 цөм дээр 400% хүрч болно — 11% бол нэг цөмийн 45%, бүх цөмийн 11%.

**3. Хүснэгт 1.6-гийн дутагдал хэдэн MiB вэ? 2 GB RAM байсан бол?**

Хүснэгтээр **236.8 MiB илүүдэл** гарсан ч энэ нь **хуурамч** — учир нь зөвхөн хоосон үүл, хоосон Pi-г харьцуулсан. Бодит тооцоо:
- Pi-ийн боломжтой: 618 MiB
- Docker + mosquitto + агент (аль хэдийн ажиллаж байгаа): 128 MiB
- Үлдэх: 490 MiB
- Үүлний 4 үйлчилгээ хоосон: 381 MiB
- **Бодит үлдэгдэл: 109 MiB** — энэ нь бүх стек хоосон, ямар ч мессеж урсаагүй үеийн тоо; emqx-ийн session ба өгөгдлийн сангийн холболт нэмэгдэхэд үлдэгдэл улам багасна

2 GB (954 → ~1900 MiB) байсан ч **ажиллуулахгүй**:
1. CPU нь хэвээр 4×1.2 GHz Cortex-A53 — санах ой нэмэх нь CPU-г хурдан болгохгүй. Харьцуулбал: Pi дээр mosquitto (цэвэр C) 200 төхөөрөмжийг 11.16% CPU-аар дааж байсан бол x86 дээр emqx (Erlang VM) асахдаа 44.15% CPU зарцуулсан — нэг цөм дээр ~4 дахин их.
2. InfluxDB 3 Core нь Rust, Grafana нь Go — хоёулаа олон урсгалтай, Cortex-A53 дээр контекст солилцоо үнэтэй.
3. Grafana-гийн rendering, InfluxDB-ийн query engine нь x86-ийн SIMD-д тохирсон; ARMv8 дээр 3–5 дахин удаан.
4. ThingsBoard (1.2–1.8 GiB) 2 GB дээр ч багтахгүй.

**4. `cleansession false` → `true` болговол?**

`cleansession false` (одоогийн): гүүр тасрахад EMQX нь тухайн client ID-ийн session-ыг **хадгална** — QoS 1/2 мессежүүд дараалалд хуримтлагдаж, дахин холбогдоход хүргэгдэнэ. Энэ бол store-and-forward.

`true` болговол: холболт бүрт шинэ session — гүүр тасрах үед **дараалалд байсан бүх мессеж устана**. Сэргэлтийн дараа зөвхөн шинэ мессеж ирнэ.

`true` нь **зөв** сонголт байх тохиолдол:
- Телеметр нь "хамгийн сүүлийн утга л чухал" төрлийн (жишээ нь одоогийн температур) — хуучин утгыг дараа нь хүргэх нь утгагүй, бүр төөрөгдүүлнэ.
- Санах ой хязгаартай ирмэг — 60 секундын тасалдалд хуримтлагдсан мессеж санах ойг иднэ.
- Хяналтын командын урсгал — хуучин командыг дараа нь гүйцэтгэх нь аюултай.

Манай тохиолдолд `false` зөв — Лаб 5-д тасалдлын үед өгөгдөл алдагдахгүй байхыг шаарддаг.

**5. Хоёр баг `SITE=shutis` ашиглавал?**

`topic cnc302/shutis/# out 1` дүрэм нь **бүх** `cnc302/shutis/` сэдвийг дамжуулна. Хоёр баг ижил `SITE` ашиглавал:
- Хоёр гүүр нэг EMQX-д холбогдоно — `remote_clientid` ялгаатай бол холболт зөрчихгүй.
- Гэхдээ `cnc302/shutis/mhts/lab/+/cmd` (in) дүрэм нь **хоёр багийн Pi хоёуланд нь** бүх командыг хүргэнэ. Нэг багийн команд нөгөөгийн төхөөрөмжид очно.
- `bridge/state` сэдэв нь `DEVICE_ID`-аар ялгаатай бол зөрчихгүй. Гэхдээ `DEVICE_ID` давхцвал хоёр гүүр нэг сэдэв дээр бичнэ — сүүлийн бичсэн нь ялна.

Сэргийлэх гурван арга:
1. **`SITE`-ыг баг тус бүрээр ялгах** — `SITE=shutis02`, `cnc302/shutis02/#`. Хамгийн энгийн, бүрэн тусгаарлалт.
2. **`DEVICE_ID` ба `remote_clientid`-д багийн дугаарыг заавал оруулах** — `pi3b-team02`, `edge-pi3b-team02`. Энэ нь зөвхөн сэдвийг ялгана, `+/cmd` wildcard-ыг шийдэхгүй тул хангалтгүй.
3. **EMQX-ийн ACL** — client ID-аар зөвхөн өөрийн сэдэв рүү publish/subscribe хийхийг хязгаарлана. Хамгийн зөв, гэхдээ Лаб 2-ын дараа.

**6. `get_throttled` = `0x50000`?**

`0x50000` = bit 16 + bit 18:
- **bit 16 (0x10000)**: boot-оос хойш **under-voltage** илэрсэн
- **bit 18 (0x40000)**: boot-оос хойш **throttling** (CPU хязгаарлагдсан) илэрсэн

Энэ нь **түүхэн** бит — одоо under-voltage байгаа гэсэн үг биш (`0x1` байх байсан). Гэхдээ хэмжилтийн үед CPU хязгаарлагдсан нь саатлын тоог гажуудуулсан.

**Өмнөх хэмжилтүүд хүчингүй.** Учир нь throttling нь CPU-г 1.2 GHz-ээс 600 MHz болгож буулгадаг — саатал 2 дахин нэмэгдэнэ. Зөв арга: тэжээлийн адаптерыг солих (5V/2.5A, богино кабель), хөргөлт нэмэх, reboot хийж битүүдийг цэвэрлэх, дараа нь бүх хэмжилтийг `0x0` дээр давтах.

---

## 5. Тулгарсан асуудал ба шийдэл

| Асуудал | Шалтгаан | Шийдсэн арга | Хугацаа |
|---|---|---|---|
| `get_throttled` = `0x80008` (bit 3 + 19) | SoC 62 °C, firmware-ийн 60 °C зөөлөн хязгаар | Pi-г reboot хийж bit 19-ийг цэвэрлэх, бүрэн хөргөх; дараа нь бүх хэмжилт `0x0` дээр | ~10 мин |
| Гүүр `Host is unreachable` | Компьютерийн Wi-Fi IP 172.16.153.234 → 172.16.152.167 болж өөрчлөгдсөн | `edge/.env`-ийн `CLOUD_HOST`-ыг шинэчилж, `make bridge` + restart | ~8 мин |
| `bc: command not found` (урьд) | `bc` суугаагүй | `apt install bc` (SETUP §0.4) | — |
| `ps -C python3` хоосон | `edge_agent.py` нь `.venv/bin/python` (symlink) | `ps -eo pid,rss,pcpu,args \| grep edge_agent` | ~3 мин |
| `--watch` гаралт файл руу tee хийгдэхгүй | Скрипт өөрөө CSV бичдэг, stdout-ыг tee хийдэггүй | `ls -t stack-edge-*.csv \| head -1` → `05-load-NNN.csv` болгож хуулах | ~5 мин |
| Pi-ийн sudo нууц үг шаарддаг | Зөвхөн `team02` NOPASSWD-тай | `printf 'team02\n' \| sudo -S` | — |
| Node-RED, Dex, Ollama асахгүй | `profiles` идэвхжээгүй | Хэвийн — Лаб 1-д зөвхөн core хэрэгтэй | — |

---

## 6. Ашигласан эх сурвалж

- `lab01/README.md` — Лаб 1-ийн албан ёсны заавар (BatdalaiS/CNC302_IoT_Platform)
- [Raspberry Pi — vcgencmd get_mem, get_throttled](https://www.raspberrypi.com/documentation/computers/os.html#vcgencmd)
- [Raspberry Pi — Legacy config.txt, gpu_mem](https://www.raspberrypi.com/documentation/computers/legacy_config_txt.html#gpu_mem)
- [Eclipse Mosquitto — bridge configuration](https://mosquitto.org/man/mosquitto-conf-5.html)
- [Docker — container stats](https://docs.docker.com/reference/cli/docker/container/stats/)
- [Docker Compose — profiles](https://docs.docker.com/compose/how-tos/profiles/)
- [InfluxDB 3 Core — v3 write_lp API](https://docs.influxdata.com/influxdb3/core/write-data/http-api/v3-write-lp/)
- [Grafana 11.6 — Export a dashboard as JSON](https://grafana.com/docs/grafana/v11.6/dashboards/share-dashboards-panels/)
- [Grafana — InfluxDB query editor, SQL macros](https://grafana.com/docs/grafana/v11.6/datasources/influxdb/query-editor/)
- Хиймэл оюуны туслах (OpenCode) ашигласан: командуудыг гүйцэтгэх, гаралтыг цуглуулах, хүснэгт бөглөх. Бүх тоог `lab01/out/` дахь түүхий файлуудаас шалгасан.

---

## 7. Хэмжилтийн файлууд

`lab01/out/` дотор (Git-д `-f`-ээр нэмсэн):

- `01-edge-baseline.txt` — Pi-ийн суурь (Хүснэгт 1.1)
- `02-cloud-startup.txt` — үүлний эхлэх хугацаа (Хүснэгт 1.2)
- `02-cloud-snapshot.txt` — үүлний RAM/CPU
- `03-edge-running.txt` — ирмэгийн нөөц (Хүснэгт 1.3)
- `04-latency-loopback.csv`, `04-latency-lan.csv`, `04-latency-bridge.csv` — саатал (Хүснэгт 1.4)
- `05-monitor.txt` — 136 дээжийн хяналт (swap, темп, throttle)
- `05-load-000.txt`, `05-load-050.csv`, `05-load-100.csv`, `05-load-200.csv` — ачаалал (Хүснэгт 1.5)
- `06-cloud-mem.txt` — үүлний бодит RAM (Хүснэгт 1.6)
- `startup-cloud-*.csv`, `stack-*.csv`, `sysinfo-*.txt` — түүхий хэмжилт
- `../dashboard.json` — Grafana самбарын экспорт (`lab01/` дотор)
- `../report.pdf` — энэ тайлангийн PDF хувилбар
