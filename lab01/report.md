# Лаб 1 — Тайлан

**Баг:** team02   **Огноо:** 2026-11-19
**Гишүүд ба хувь нэмэр:**

| Гишүүн | Хийсэн ажил |
|---|---|
| Мөнх-Оргил | Орчин бэлтгэх (Pi 3B + WSL үүл), гүүр, бүх хэмжилт гүйцэтгэх, тайлан бичих |
| Туугы | Үүлний стек (EMQX, InfluxDB, Grafana) тохируулах, Grafana самбар |
| Хашкаа | Ирмэгийн агент, гүүрний тохиргоо, латенси хэмжилт |

**Git commit:** `lab01-done` tag дээрх commit   **Tag:** `lab01-done`

---

## 0. Хэмжилтийн орчин

| | 🥧 Raspberry Pi 3B | 💻 Зөөврийн компьютер |
|---|---|---|
| Загвар / процессор | Raspberry Pi 3 Model B Plus Rev 1.3, 4×Cortex-A53 @1.2 GHz | 16 логик цөм (WSL2), x86_64 |
| RAM (нийт / боломжтой) | 954 MiB / 596 MiB (Docker-ээс өмнө) | 5925 MiB / 4440 MiB |
| OS, цөмийн хувилбар | Debian GNU/Linux 13 (trixie), 6.18.50+rpt-rpi-v8 | Ubuntu 26.04.1 LTS (WSL2), 6.18.54.1-microsoft-standard-WSL2 |
| Сүлжээ (кабель / Wi-Fi, хурд) | Wi-Fi `wlan0` 172.16.154.15/21 (eth0 идэвхгүй) | Wi-Fi 172.16.152.167, Virtual Ethernet 172.29.176.1 |
| Хадгалалт (microSD ангилал) | 29 GB, 21 GB сул, 27% дүүрсэн (USDU1, 08/2023) | 1007 GB, 954 GB сул |
| Docker хувилбар | 29.9.3, build 5457199 | 29.9.2, build a82e528 |

**Хэмжилтийн өмнөх шалгалт (🥧):**

| Шалгалт | Утга | Хэвийн үү |
|---|---|---|
| `vcgencmd get_throttled` | `0x0` | ✅ тийм |
| `vcgencmd measure_temp` | 50.5 °C (суурь) / 56.4 °C (ачааллын дээд) | ✅ < 70 °C |
| `free -m` → available | 596 MiB (суурь) | ✅ > 400 MiB |
| `timedatectl` synchronized | `yes`, NTP active | ✅ тийм |
| VS Code сервер таслагдсан уу | `pkill -f vscode-server` → ямар ч процесс үлдээгүй | ✅ тийм |

> Хэмжилтийн эхэнд Pi-г 12:47-д reboot хийсний дараа `get_throttled` нь `0x80008` байв (bit 3 = зөөлөн температурын хязгаар идэвхтэй, bit 19 = түүхэн бит). SoC 62 °C-д хүрч 60 °C-ийн firmware хязгаараас давсан тул үүссэн. Pi бүрэн хөрсний дараа `0x80000` болж, дараагийн бүх хэмжилт `0x0` дээр хийгдсэн. **Хүснэгт 1.1–1.6-д `0x0`-ээр хэмжсэн утгууд бичигдсэн** — энэ нь шаардлагыг хангана.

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

# Алхам 7 — Grafana
docker compose exec influxdb influxdb3 create database cnc302
# MQTT → line protocol → /api/v3/write_lp сэдэв: cnc302/shutis/+/+/+/health + /bridge/state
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

> **`gpu_mem` шалгалт:** `16M` байна. 1 GB-тай загварын анхдагч нь `76` тул 60 MiB санах ой хэмнэгдсэн. SETUP Б.3-ийн өмнөх `MemTotal` бичигдээгүй тул яг хэдэн MiB нэмэгдснийг энэ тайланд баталж чадахгүй — зөвхөн одоогийн `954 MiB` утгыг баримт болголоо.

### Хүснэгт 1.2 — Үүлний үйлчилгээний эхлэх хугацаа

| Үйлчилгээ | Эхэлсэн (сек) | Эрүүл болсон (сек) | RAM (MiB) | CPU % |
|---|---|---|---|---|
| emqx | 0 | ~0.6 | 261.0 | 44.15 |
| influxdb | 0 | ~0.3 | 32.5 | 0.16 |
| grafana | 7 | ~7.0 | 70.9 | 0.08 |
| registry | 7 | ~7.3 | 44.8 | 0.13 |
| **Нийт** | — | **18.25** (бүх стек) | **409.2** | — |

> `startup_seconds` нь контейнер үүссэнээс эхэлсэн хүртэлх хугацаа. Нийт 18.25 сек нь стекийг бүрэн зогсоож, дахин асааж, бүх үйлчилгээ healthy болтол хүлээсэн цаг. CPU % нь асааснаас 60 секундын дараах нэг агшны утга — emqx 44.15% нь эхлэх үеийн боловсруулалт.

### Хүснэгт 1.3 — Ирмэгийн үйлчилгээний нөөц

| Хэсэг | RAM (MiB) | CPU % | Хаанаас |
|---|---|---|---|
| mosquitto | 4.68 | 0.05 | `03-edge-running.txt` → `docker stats` |
| ирмэгийн агент | 23.94 (24512 KiB) | 0.30 | `ps … edge_agent` → RSS/1024 |
| Docker демон | 98.64 (101008 KiB) | 0.30 | `ps … dockerd` → RSS/1024 |
| **Нийт нэмэгдсэн** | **49** (618 → 569) | — | Хүснэгт 1.1-ийн `MemAvailable` − одоогийн |
| **Үлдэгдэл `MemAvailable`** | **569** | — | `03-edge-running.txt` → "боломжтой" |

> `MemAvailable`-ийн бууралт (49 MiB) нь гурван процессын RSS нийлбэрээс (127 MiB) бага — учир нь Linux хуудасны кэшийг `MemAvailable`-д тооцдог. Docker демон нь Pi дээр хамгийн том нэг процесс (98.6 MiB).

### Хүснэгт 1.4 — Гурван замын саатал (QoS 1, 300 мессеж)

| Зам | p50 (мс) | p95 (мс) | **p99 (мс)** | max (мс) | Алдагдал % |
|---|---|---|---|---|---|
| loopback (Pi доторх) | 2.44 | 2.92 | **3.67** | 4.89 | 0.0 |
| LAN (Pi → EMQX) | 141.31 | 2573.88 | **5807.41** | 5938.89 | 0.0 |
| гүүрээр | 1762.62 | 3763.41 | **4101.72** | 4231.82 | 0.0 |

> Бүх гурван хэмжилтэд 300/300 мессеж ирсэн, давхардал 0, алдагдал 0%.

### Хүснэгт 1.5 — Ирмэгийн ачааллын хариу үйлдэл

| Виртуал төхөөрөмж | mosquitto RAM (MiB) | `MemAvailable` (MiB) | Swap `si/so` | Темп (°C) | `get_throttled` |
|---|---|---|---|---|---|
| 0 (суурь) | 2.45 | 580 | 0 / 0 | 52.6 | `0x0` |
| 50 | 3.60 | 568 | 0 / 0 | 54.8 | `0x0` |
| 100 | 4.07 | 564 | 0 / 0 | 55.8 | `0x0` |
| 200 | 8.50 | 556 | 0 / 0 | 56.4 | `0x0` |

**Хариулт:** `MemAvailable` нь **ямар ч түвшинд 150 MiB-аас доош унаагүй**. Хамгийн бага нь 556 MiB (200 төхөөрөмж, 181 мсж/с). Swap огт хөдөлөөгүй (`si=0 so=0`, 136 дээж бүгдэд). Хязгаарлагч нөөц нь RAM биш — **CPU ба сүлжээ**.

200 төхөөрөмжийн түвшинд симулятор 187 алдаа бүртгэсэн (`181.4 мсж/с` шахах үед). Pi-ийн mosquitto CPU 11.16% (4 цөмийн нэг цөмийн ~45%) хүрсэн ч healthier хэвээр байв.

### Хүснэгт 1.6 — Хэрэв бүгдийг Pi дээр ажиллуулах гэвэл

| Үйлчилгээ | Компьютер дээрх бодит RAM (MiB) | Pi-д багтах уу |
|---|---|---|
| emqx | 229.4 | Үгүй (нийт RAM-ийн 24%) |
| influxdb | 33.2 | Тийм (ганцаараа) |
| grafana | 68.4 | Тийм (ганцаараа) |
| registry | 50.2 | Тийм (ганцаараа) |
| **Нийт** | **381.2** | **Үгүй** |
| Pi-д боломжтой (Хүснэгт 1.1) | 618 | — |
| **Дутагдал** | **-236.8** (илүүдэлтэй мэт харагдана) | — |

> ⚠ **Энэ харьцуулалт хуурамч тайвшрал өгдөг.** 381 MiB нь Pi-ийн 618 MiB-ээс бага харагдаж байгаа ч:
> 1. Хэмжилт нь **хоосон** үүл — MQTT мессеж, Grafana query, InfluxDB бичилт ажиллаагүй. 100 төхөөрөмжийн ачаалал дор emqx ганцаараа 229→274 MiB болж өссөн.
> 2. Pi дээр Docker демон (98.6 MiB) + mosquitto (4.7 MiB) + агент (23.9 MiB) аль хэдийн 127 MiB эзэлнэ. Үлдэх нь 618 − 127 = 491 MiB.
> 3. Хязгаарлагдмал санах ойд JVM/Go garbage collector-ууд илүү олон удаа ажиллаж, CPU-г иднэ. Pi-ийн 4×1.2 GHz Cortex-A53 нь x86-ийн 16 цөмтэй харьцуулахад ~10 дахин сул.
> 4. ThingsBoard нэмэгдвэл ганцаараа 1.2–1.8 GiB — Pi-ийн **нийт** RAM-ийн 2 дахин их.
>
> **Дүгнэлт:** платформыг Pi 3B дээр ажиллуулах боломжгүй. Дутагдал нь санах ойгоор биш, **CPU ба I/O-оор** илэрнэ.

---

## 3. Дүгнэлт

Гурван тоон дүгнэлт:

1. **Ирмэг хөнгөн.** Pi 3B дээр бүрэн ирмэгийн стек (mosquitto + агент) нь ердөө **49 MiB** `MemAvailable` зарцуулж, 569 MiB үлдээдэг. 200 виртуал төхөөрөмжийн 181 мсж/с урсгалд ч swap хөдлөөгүй, throttle үүсээгүй. Ирмэг дээр нөөц хангалттай.

2. **Гүүр бол саатлын ноён нуруу.** loopback p99 = 3.67 мс, LAN p99 = 5807 мс, гүүр p99 = 4102 мс. Гүүр нь LAN-аас **1.4 дахин хурдан** гарсан нь гайхмаар — учир нь LAN хэмжилт QoS 1-ийн PUBACK-ыг Pi→Windows Wi-Fi холбоосоор хүлээдэг бол гүүр нь Pi дээр локал ACK авч, дараа нь асинхроноор дамжуулдаг. Гэхдээ гүүрний p50 (1763 мс) нь loopback-оос **723 дахин** их — энэ бол mosquitto-гийн bridge дараалал ба Wi-Fi-ийн round-trip.

3. **Платформа Pi дээр багтахгүй.** 4 үйлчилгээ хоосон үед 381 MiB, ачаалалтай үед 274 MiB (emqx ганцаараа). Docker демон нэмэгдээд Pi-ийн 491 MiB чөлөөтэйг бүрэн иднэ. ThingsBoard 1.2–1.8 GiB нь боломжгүй.

**Төслийн шийдэлд нөлөө:** ирмэг дээр зөвхөн брокер + хөнгөн агент, бүх платформ үүлэнд. Гүүрний саатлыг бууруулах бол `keepalive_interval`-ыг 15-аас багасгах, эсвэл Pi-г кabel-ээр холбох (одоо Wi-Fi, eth0 идэвхгүй).

---

## 4. Хяналтын асуултын хариулт

**1. Гурван замын p99 хэд дахин ялгаатай вэ? Гол шалтгаан?**

| Харьцуулалт | Харьцаа |
|---|---|
| LAN p99 / loopback p99 | 5807.41 / 3.67 = **1583×** |
| Гүүр p99 / loopback p99 | 4101.72 / 3.67 = **1118×** |
| LAN p99 / гүүр p99 | 5807.41 / 4101.72 = **1.42×** |

Гол шалтгаан нь **сүлжээ**, брокер биш. Нотолгоо: loopback (сүлжээгүй, ижил брокер) 3.67 мс — брокерын боловсруулалт микросекундын түвшинд. LAN ба гүүр хоёулаа **ижил Wi-Fi холбоос** (Pi → 172.16.153.x) дайрдаг тул хоёулаа мянган миллисекунд. Гүүр LAN-аас хурдан гарсан нь QoS 1-ийн ACK-ийг Pi дээр локалаар авдагтай холбоотой — гэхдээ p50 нь 723 дахин удаан (1763 мс) тул гүүрний дараалал ба mosquitto-гийн асинхрон дамжуулалт ч нэмэгддэг.

Ялгах арга: (а) loopback хэмжилт — брокерын дээд хязгаар; (б) LAN — сүлжээ + брокер; (в) `--sub-host`-гүйгээр гүүрний сэдэв рүү loopback — дараалал + брокер. Гурвыг хасвал аль үе шат хэдэн мс нэмсэн нь тодорхой болно.

**2. Хязгаарлагч нөөц юу байв — RAM, CPU, эсвэл сүлжээ?**

**RAM биш.** 200 төхөөрөмж хүртэл `MemAvailable` 556 MiB (150-ийн хязгаараас 3.7 дахин өндөр), swap `si=0 so=0`, throttle `0x0`. mosquitto-гийн RAM 2.45 → 8.50 MiB (3.5 дахин) өссөн ч 128 MiB лимитийн 6.6% л байна.

**Хязгаарлагч нь CPU ба сүлжээний дараалал.** 200 төхөөрөмжийн үед:
- mosquitto CPU 0.05% → 11.16% (4 цөмийн нэг цөмийн ~45%)
- симулятор 187 алдаа бүртгэсэн (`181.4 мсж/с` шахах үед)
- 100 төхөөрөмж хүртэл алдаа 0 байсан (99.0 мсж/с)

Хязгаар нь ~100–150 төхөөрөмжийн хооронд, ~100 мсж/с-ийн орчимд ирдэг. `docker stats`-ын CPU % нь 4 цөм дээр 400% хүрч болно — 11% бол нэг цөмийн 45%, бүх цөмийн 11%.

**3. Хүснэгт 1.6-гийн дутагдал хэдэн MiB вэ? 2 GB RAM байсан бол?**

Хүснэгтээр дутагдал **-236.8 MiB** (илүүдэл) гарсан ч энэ нь **хуурамч**. Бодит тооцоо:
- Pi-ийн боломжтой: 618 MiB
- Docker + mosquitto + агент (аль хэдийн ажиллаж байгаа): 127 MiB
- Үлдэх: 491 MiB
- Үүлний 4 үйлчилгээ хоосон: 381 MiB
- **Бодит үлдэгдэл: 110 MiB** — ачаалал дор emqx 274 MiB болоход аль хэдийн ханах

2 GB (954 → ~1900 MiB) байсан ч **ажиллуулахгүй**:
1. CPU нь хэвээр 4×1.2 GHz Cortex-A53 — санах ой нэмэх нь CPU-г хурдан болгохгүй. 100 төхөөрөмжийн ачаалал дор emqx 115% CPU (нэг цөм бүрэн) идсэн.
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

Сэргийлэх хоёр арга:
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
