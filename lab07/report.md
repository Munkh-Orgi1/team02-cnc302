# Лаб 7 — Хэрэглээний давхарга ба Zero Trust

**Баг:** Team 02 — CNC302   **Огноо:** 2026-12-10
**Гишүүд ба хувь нэмэр:**

| Гишүүн | Хийсэн ажил |
|---|---|
| Мөнх-Оргил | `app` профайл (`dex` + `graphql-api`) асаах, `decode_token` JWKS (`RS256`, `iss`/`aud`/`exp`) ба Strawberry extensions аюулгүй байдлын засвар (Алхам 7.1–7.2), `security_tests.py` өмнө/дараа шалгалт, тайлан нэгтгэх ба Git |
| Төгөлдөр | REST vs GraphQL харьцуулалт (Алхам 3), `deviceStats` SQL vs Python нэгтгэлийн хэрэгжүүлэлт ба хэмжилт (Алхам 4), SQL `$device` параметржүүлэлт (Алхам 7.3) |
| Хаш-Эрдэнэ | Dex OIDC токен ба имэйлээс RBAC үүрэг оноох (Алхам 2), `/ws/telemetry` Zero Trust WebSocket ба polling харьцуулалт (Алхам 5), RBAC матриц ба InfluxDB `--without-auth` шинжилгээ (Алхам 7.5–8) |

**Git commit:** `lab07-done`   **Tag:** `lab07-done`

---

## 0. Хэмжилтийн орчин

| | 🥧 Raspberry Pi 3B+ (ирмэг) | 💻 Зөөврийн компьютер (үүл — үндсэн ажил) |
|---|---|---|
| Загвар / процессор | Raspberry Pi 3 Model B Plus Rev 1.3 (`aarch64`) | Intel Core i7-10875H, 16 логик цөм (`x86_64`, WSL2) |
| RAM (нийт / боломжтой) | 954 MiB / ~600 MiB | 7.7 GiB / ~4.6 GiB |
| Үйлчилгээ | `cnc302-mosquitto` + `edge_agent.py` (амьд өгөгдөл урсгана) | `emqx:5.8.6`, `influxdb:3.2-core`, `grafana:11.6.16`, `registry:lab02`, `nodered:4.0.9`, `dex:v2.41.1`, `graphql-api:lab07` |
| Сүлжээ | `eth0` `192.168.137.212/24` → `bridge/state = 1` | `192.168.137.1` (ICS), `localhost:8000` / `:5556` / `:8090` / `:8181` |
| Бүртгэл / Өгөгдөл | `pi3b-team02` амьд урсгал | Бүртгэлд `500` төхөөрөмж (`GET /devices?limit=50` → 50), InfluxDB `telemetry`-д `4 220` мөр (`52` төхөөрөмж) |

---

## 1. Гүйцэтгэсэн ажил

### Алхам 1–2 — Аноним шалгалт, Dex OIDC токен ба үүргийн оноолт

```bash
# Алхам 1: Токенгүй хүсэлт (Zero Trust анхдагч — roles=[])
$ curl -s -X POST localhost:8000/graphql -H 'Content-Type: application/json' -d '{"query":"{ whoami }"}'
{"data":{"whoami":"subject=anonymous roles= tenant=default perms="}}
$ curl -s -X POST localhost:8000/graphql -H 'Content-Type: application/json' -d '{"query":"{ devices(limit: 5) { id name } }"}'
{"data":null,"errors":[{"message":"'device:read' эрх байхгүй. Таны үүрэг: []","path":["devices"]}]}

# Алхам 2: Dex OIDC Discovery ба JWT толгой/ачаалал
$ curl -s localhost:5556/dex/.well-known/openid-configuration | jq '{issuer, token_endpoint, jwks_uri}'
{"issuer": "http://dex:5556/dex", "token_endpoint": "http://dex:5556/dex/token", "jwks_uri": "http://dex:5556/dex/keys"}
# Толгой: alg=RS256, kid=47f4889f9de4c6d588f51c68cd1e8a68e7bb253f
# Ачаалал: iss=http://dex:5556/dex, aud=cnc302, groups талбар БАЙХГҮЙ
```

> **Password grant яагаад үйлдвэрлэлд хориотой вэ (OAuth 2.0 Security BCP):** `grant_type=password` нь хэрэглэгчийн нууц үгийг клиент апп-аар шууд дамжуулж, MFA/SSO-г алгасдаг тул Dex-ийн баримтад *"not recommended"* гэж тэмдэглэгдсэн. Үйлдвэрлэлд заавал **Authorization Code + PKCE** урсгал ашиглана.

### Алхам 3–5 — REST vs GraphQL, `deviceStats`, WebSocket `/ws/telemetry`

- `lab07/graphql-api/main.py`-д:
  1. `decode_token`-д баталгаажсан `email`-ээс `admin@` → `["admin"]`, `operator@` → `["operator"]` үүрэг оноосон (Алхам 2.4).
  2. `Query.device_stats` (InfluxDB SQL `avg/min/max/count`, `$device` параметржүүлсэн) ба харьцуулалтын `Query.device_stats_py` (бүх мөрийг татаж Python дээр нэгтгэх) нэмсэн (Алхам 4).
  3. `lab07/graphql-api/requirements.txt`-д `paho-mqtt>=2.1,<3` нэмж, FastAPI `@app.websocket("/ws/telemetry")` endpoint бичиж EMQX (`emqx:1883`) `cnc302/shutis/mhts/lab/+/telemetry` сэдвийг `asyncio.Queue` (`loop.call_soon_threadsafe`)-аар түлхсэн. Токенгүй эсвэл буруу токентой холболтыг **403 / 1008**-аар шууд хаана (Zero Trust).
  4. `Mutation.send_command`-ийг бодитоор `cnc302/shutis/mhts/lab/<device>/cmd` сэдэв рүү `paho-mqtt`-ээр нийтэлдэг болгов.

### Алхам 6–7 — Аюулгүй байдлын шалгалт, засвар ба дахин шалгалт

```bash
# Засварын өмнө
$ python lab07/security_tests.py --api http://localhost:8000 --influx http://localhost:8181 --registry http://localhost:8090 --json lab07/out/security-before.json
# → ТЭНЦСЭН 2   АНХААР 4   УНАСАН 3   |  САНААТАЙ ЭМЗЭГ БАЙДАЛ: 2  |  Дэд бүтэц: 1

# Засвар (lab07/graphql-api/main.py) → дахин барих
$ cd ~/cnc302/stack && docker compose --profile core --profile pipeline --profile app up -d --build graphql-api

# Засварын дараа
$ python lab07/security_tests.py --api http://localhost:8000 --influx http://localhost:8181 --registry http://localhost:8090 --json lab07/out/security-after.json
# → ТЭНЦСЭН 6   АНХААР 2   УНАСАН 1   |  ✓ Санаатай эмзэг байдал илрээгүй (0)  |  Дэд бүтэц: 1
```

---

## 2. Хэмжилтийн үр дүн

### Хүснэгт 7.1 — Токеноос үүрэг хүртэл (Алхам 2.3 — засварын өмнө vs дараа)

| Хэрэглэгч | `id_token`-ы `groups` талбар байна уу | `whoami`-гийн `roles=` (өмнө) | `perms=` тоо (өмнө) | `roles=` / `perms=` (Алхам 2.4-ийн дараа) |
|---|---|---|---|---|
| `viewer@cnc302.mn` | Үгүй (`has_groups=False`) | `viewer` | 2 (`device:read`, `telemetry:read`) | `viewer` / 2 |
| `operator@cnc302.mn` | Үгүй (`has_groups=False`) | `viewer` | 2 | `operator` / 3 (+`device:command`) |
| `admin@cnc302.mn` | Үгүй (`has_groups=False`) | `viewer` | 2 | `admin` / 5 (+`device:write`, `device:delete`) |

---

### Хүснэгт 7.2 — Үүргийн эх сурвалжийн сонголт

| Шалгуур | (а) Dex-д LDAP / GitHub / OIDC холбогч | (б) API дээр имэйлээс үүрэг оноох |
|---|---|---|
| Хэрэгжүүлэх хугацаа (мин) | 30–60 мин (гадаад IdP/LDAP тохируулах) | **~5 мин** (`decode_token`-д 4 мөр) |
| Үүргийг хаана удирдах вэ | Төвлөрсөн IdP / байгууллагын бүлэгт | API-ийн эх код дотор (хатуу бичигдсэн) |
| Токен хуурамч бол ажиллах уу | Гарын үсэг шалгасны дараа л хүчинтэй (үгүй) | Гарын үсэг шалгасны дараа л хүчинтэй (үгүй) |
| Үйлдвэрлэлд тохирох уу | **Тийм** — аудит, төвлөрсөн эрх хасах, олон үйлчилгээнд нэг эх сурвалж | **Үгүй** — шинэ ажилтан/үүрэг бүрд код дахин байршуулна |
| **Бидний сонголт ба шалтгаан** | Үйлдвэрлэлийн зөв архитектур нь **(а)** — олон микроүйлчилгээ нэг IdP-ийн `groups` claim-д тулгуурлана | Лабораторийн цагт **(б)**-г хэрэгжүүлсэн (офлайн, гадаад IdP шаардахгүй), гэхдээ зөвхөн `jwt.decode()` баталгаажуулалтын ДАРАА ажиллуулна |

---

### Хүснэгт 7.3 — REST ба GraphQL (`localhost`, 5 ба 50 төхөөрөмж)

| Хэмжилт | REST (`/rest/devices` + N × SQL) | GraphQL (`/graphql`) |
|---|---:|---:|
| 5 төхөөрөмж: хүсэлтийн тоо | **6** (1 + 5) | **1** |
| 5 төхөөрөмж: нийт хугацаа (мс, `localhost`) | 78.6 мс | 186.5 мс |
| 50 төхөөрөмж: хүсэлтийн тоо | **51** (1 + 50) | **1** |
| 50 төхөөрөмж: нийт хугацаа (мс, `localhost`) | 500.0 мс | 820.9 мс |
| 50 төхөөрөмж: хариуны байт | 3 024 Б | **2 822 Б** |
| Илүүдэл өгөгдөл (over-fetching) байна уу | **Тийм** (`id`, `count` гэх мэт хүсээгүй талбар ирдэг) | **Үгүй** (зөвхөн `name`, `state`, `readings` авсан) |

> *Тэмдэглэл:* `localhost` дээр сүлжээний RTT ≈ 0.2 мс тул 51 удаагийн холболт хурдан харагдаж, харин `graphql-api`-ийн `Device.readings` resolver төхөөрөмж бүрд шинэ `httpx.AsyncClient` нээснээс 820.9 мс болсон. Бодит гар утас/WAN сүлжээнд (RTT = 200 мс) REST нь `51 × 200 мс = 10 200 мс + 500 мс ≈ 10.7 сек`, харин GraphQL нь `1 × 200 мс + 821 мс ≈ 1.02 сек` буюу **10.5× хурдан** болно.

---

### Хүснэгт 7.4 — Нэгтгэлийг хаана хийх вэ (`device="dev0003"`, `deviceStats` vs `deviceStatsPy`)

| Үзүүлэлт | InfluxDB дээр (SQL) | Python дээр (API) |
|---|---:|---:|
| Хариу ирэх хугацаа (мс), 24 цаг (`79` дээж) | **42.6 мс** | 44.9 мс |
| InfluxDB-ээс татсан мөрийн тоо (24 цаг / 30 хоног) | **1 мөр** / **1 мөр** | **79 мөр** / **154 мөр** |
| InfluxDB → API өгөгдлийн байт (24 цаг / 30 хоног) | **109 Б** / **110 Б** | **1 808 Б** (16.6×) / **3 530 Б** (**32.1×**) |
| 30 хоногийн өгөгдөл дээр (`hours=720`, 154 дээж) | **58.2 мс** | **97.0 мс** (**1.67× удаан**) |
| Тооцоолсон утга (`24ц` / `30х`) | `avg=25.23, min=22.88, max=27.24` / `avg=23.64, min=21.38, max=27.24` | ижил |

**Дүгнэлт:** Нэгтгэлийг өгөгдөлд хамгийн ойр (InfluxDB SQL хөдөлгүүрт) хийснээр сүлжээгээр зөөх мөрийн тоо **O(N) → O(1)** болж, 30 хоногийн цонхонд татах байт **32.1×**, хариуны хугацаа **1.67×** багаслаа. 1 сая мөртэй бодит флотод Python дээр татах нь API контейнерыг шууд OOM болгоно.

---

### Хүснэгт 7.5 — Polling ба WebSocket (60 секунд, 5 виртуал төхөөрөмж + Pi агент)

| Үзүүлэлт | 1 сек HTTP polling | WebSocket (`/ws/telemetry`) |
|---|---:|---:|
| Хүсэлт / холболтын тоо | **60 хүсэлт** | **1 холболт** |
| Нийт байт (60 сек) | 7 320 Б (зөвхөн төхөөрөмжийн нэрс, HTTP толгой ороогүй) | 8 633 Б (30 амьд бүрэн телеметрийн JSON мессеж) |
| Шинэчлэлийн дундаж саатал (мс) | **~500 мс** (1 сек интервалын дундаж хүлээлт + 32.5 мс RTT) | **1.10 мс** (**455× хурдан**) |
| Zero Trust шалгалт | Токенгүй бол `errors` | Токенгүй бол **HTTP 403 Forbidden** (`WS_NO_TOKEN: REJECTED`) |

---

### Хүснэгт 7.6 — Аюулгүй байдлын 9 шалгалтын бүртгэл ⭐

| # | Шалгалт | Зэрэглэл | Санаатай уу | Өмнө | Хэрхэн гараар батлав | Засвар | Дараа |
|---:|---|---|---|---|---|---|---|
| 1 | Анонимоор төхөөрөмж жагсаах татгалзсан | high | ✗ | ТЭНЦСЭН | `{ devices(limit:5){ id name } }` → `'device:read' эрх байхгүй` | `ANONYMOUS = Principal(..., roles=[])` хэвээр | **ТЭНЦСЭН** |
| 2 | Хуурамч гарын үсэгтэй токен татгалзсан | **critical** | **✓** | **УНАСАН** | Алхам 6.2 хуурамч `sig` → **HTTP 200**, `roles=admin` | `_jwks()` + `jwt.decode(..., algorithms=["RS256"], audience="cnc302", issuer=OIDC_ISSUER)` → **HTTP 401** | **ТЭНЦСЭН** |
| 3 | `viewer` тушаал илгээхийг татгалзсан | high | ✗ | ТЭНЦСЭН | `viewer` → `'device:command' эрх байхгүй` | `p.require("device:command")` хэвээр | **ТЭНЦСЭН** |
| 4 | Хугацаа дууссан токен татгалзсан | **high** | **✓** | **УНАСАН** | Алхам 6.3 `exp=now-7200` → **HTTP 200**, `roles=admin` | `options={"require_exp": True, ...}` + `jwt.decode()` → **HTTP 401** | **ТЭНЦСЭН** |
| 5 | Introspection хаагдсан | low | ✓ | АНХААР | `{ __schema { types { name } } }` → бүтэн схем буцсан | `DisableIntrospection()` (`ENV=production`) | **ТЭНЦСЭН** |
| 6 | Асуулгын нийлмэл байдлын хязгаар | medium | ✓ | АНХААР | Алхам 6.4 20 alias → **HTTP 200, 34 160 Б, 18 935 мс** (19 сек DoS!) | `QueryDepthLimiter(6)`, `MaxAliasesLimiter(15)`, `MaxTokensLimiter(1000)` → **29.1 мс**-д татгалзав | **ТЭНЦСЭН** |
| 7 | Тарилгын оролдлого аюулгүй боловсруулагдсан | high | ✗ | АНХААР | `x' OR '1'='1` → алдаа ил гараагүй ч `Device.readings` мөр залгаж байсан | `influx_sql(q, params={"device": ...})` + `WHERE device = $device` (`Device.readings`, `deviceStats`) | АНХААР *(кодоор зассан, скрипт статик анхааруулга өгдөг)* |
| 8 | InfluxDB танилтгүй уншигдана | high | ✗ (дэд бүтэц) | **УНАСАН** | `POST :8181/api/v3/query_sql` токенгүй → `[{"total_rows":4220}]` | Дэд бүтцийн тохиргоо (`--without-auth` — Алхам 8-д шинжилсэн) | УНАСАН *(дэд бүтэц)* |
| 9 | Бүртгэл (`:8090`) танилтгүй уншигдана | medium | ✗ (дэд бүтэц) | АНХААР | `GET :8090/devices` → **HTTP 200** (500 төхөөрөмж) | Дэд бүтцийн тохиргоо (API key / mTLS шаардлагатай) | АНХААР *(дэд бүтэц)* |

---

### Хүснэгт 7.7 — RBAC матриц (Алхам 7.5–7.6, засварын дараа)

| Үйлдэл | `viewer` | `operator` | `admin` | Бодитоор туршсан үр дүн |
|---|---|---|---|---|
| `devices` жагсаах | ✓ | ✓ | ✓ | Гурвууланд `device:read` бий — амжилттай |
| `readings` / `deviceStats` унших | ✓ | ✓ | ✓ | Гурвууланд `telemetry:read` бий — амжилттай |
| `sendCommand` | ✗ | ✓ | ✓ | `viewer` → `'device:command' эрх байхгүй`; `operator` ба `admin` → `cnc302/shutis/mhts/lab/dev0003/cmd` руу нийтэлсэн |
| Төхөөрөмж үүсгэх / устгах | ✗ | ✗ | ✓ | Зөвхөн `admin` (`device:write`, `device:delete`) |
| Бүртгэлд шууд хандах (`:8090/devices`) | **Нээлттэй** | **Нээлттэй** | **Нээлттэй** | `GET :8090/devices` → **HTTP 200** (токенгүй — defence-in-depth дутагдал) |

---

### Хүснэгт 7.8 — Засварын өмнөх ба дараах нэгдсэн дүн

| Шалгуур | Өмнө (`security-before.json`) | Дараа (`security-after.json`) |
|---|---:|---:|
| ТЭНЦСЭН | 2 | **6** |
| АНХААР | 4 | **2** |
| УНАСАН | 3 | **1** (зөвхөн дэд бүтцийн InfluxDB) |
| **`deliberate_criticals`** | **2** | **0** |
| `infra_criticals` | 1 | 1 |

**InfluxDB `--without-auth` ба Zero Trust:** Лабораторийн орчинд Node-RED, Grafana, GraphQL, `twin_sync`, `ask.py` зэрэг олон хэрэгслийг токен хуваарилалтгүйгээр хурдан холбохын тулд `--without-auth` ашигласан. Харин үйлдвэрлэлд дотоод сүлжээнд нэвтэрсэн ганц эвдэрсэн контейнер бүх цаг цувааг унших/устгах тул **огт зөвшөөрөгдөхгүй**. Zero Trust-ийн 3 заавал шаардлага:
1. **Үйлчилгээ бүрт тусдаа таних тэмдэг ба mTLS / богино хугацаатай токен** (GraphQL → InfluxDB, GraphQL → Registry хооронд).
2. **Хамгийн бага эрхийн зарчим (Least Privilege):** Node-RED зөвхөн `write`, GraphQL/Grafana зөвхөн `read` токентой, `:8090` ба `:8181` портыг хостын гадагш ил гаргахгүй (зөвхөн дотоод Docker сүлжээнд).
3. **Хандалтын аудит лог ба сүлжээний сегментчлэл:** Хэн, хэзээ, ямар асуулга ажиллуулсныг бүртгэж, гажиг хандалтыг илрүүлэх.

---

## 3. Дүгнэлт

1. **Хоёр санаатай эмзэг байдал бүрэн хаагдаж `deliberate_criticals: 2 → 0` болов:** JWKS Discovery + `RS256` + `iss`/`aud`/`exp` баталгаажуулалт нэмснээр хуурамч ба хугацаа дууссан токен **HTTP 401**-ээр шууд няцаагдсан. `MaxAliasesLimiter(15)` + `QueryDepthLimiter(6)` + `MaxTokensLimiter(1000)` + `DisableIntrospection()` нэмснээр өмнө нь серверийг **18 935 мс (19 сек)** гацааж байсан 20 alias халдлага **29.1 мс**-д (651× хурдан) таслагдлаа.
2. **Өгөгдлийн байрлал ба дамжуулалтын зөв архитектур:** `deviceStats`-ийг InfluxDB SQL дээр гүйцэтгэснээр 30 хоногийн цонхонд татах өгөгдөл **32.1×**, хугацаа **1.67×** буурсан. `/ws/telemetry` WebSocket нь 1 холболтоор **1.10 мс** сааталтай амьд урсгал дамжуулж (1 сек polling-оос **455×** бага саатал), токенгүй холболтыг **403**-аар хааж Zero Trust-ийг хадгалав.
3. **Defence in Depth зайлшгүй:** GraphQL давхаргад RBAC ба JWT төгс ажиллаж байгаа ч `:8090` (HTTP 200) болон `:8181` (`4 220` мөр токенгүй уншигдсан) нээлттэй хэвээр байгаа тул дэд бүтцийн давхаргыг хамгаалахгүй бол хэрэглээний давхаргын RBAC-ийг тойрох эрсдэл оршсоор байна.

---

## 4. Хяналтын асуултын хариулт

1. **Хүснэгт 7.3 (50 төхөөрөмж, WAN 200 мс RTT):** `localhost` дээр REST `500.0 мс`, GraphQL `820.9 мс` (зөрүү `-320.9 мс`). Харин 200 мс RTT-тэй сүлжээнд REST нь `51 × 200 мс + 500 мс = 10 700 мс (10.7 сек)`, GraphQL нь `1 × 200 мс + 820.9 мс = 1 021 мс (~1.02 сек)` буюу GraphQL **10.5× хурдан** болно.
2. **Хүснэгт 7.4 (InfluxDB SQL vs Python):** 24 цагийн өгөгдөл дээр татсан мөрийн тоо **79×** (`79 → 1` мөр), байт **16.6×** (`1 808 → 109 Б`) багассан; 30 хоногт (`hours=720`) мөрийн харьцаа **154×**, байтын харьцаа **32.1×** (`3 530 → 110 Б`), хурд **1.67×** (`97.0 → 58.2 мс`) болж өгөгдөл өсөх тусам SQL нэгтгэлийн давуу тал шугаман нэмэгдэж байна.
3. **Хүснэгт 7.5 (Polling vs WebSocket, 1000 хэрэглэгч):** 60 секундэд polling `60` хүсэлт (`7 320 Б` бие + HTTP толгой, дундаж саатал `~500 мс`), WebSocket `1` холболт (`8 633 Б` бодит 30 амьд телеметрийн мессеж, саатал `1.10 мс`). 1 000 хэрэглэгч 1 сек polling хийвэл серверт тогтмол **1 000 хүсэлт/секунд** (шинэ өгөгдөлгүй үед ч) ачаалал үүсгэнэ.
4. **Хүснэгт 7.6 (Санаатай vs дэд бүтцийн олдвор):** Засварын өмнө **2 санаатай ноцтой** (`decode_token` гарын үсэг ба `exp`) + 2 санаатай АНХААР (introspection, 200 alias), харин **1 дэд бүтцийн ноцтой** (InfluxDB `--without-auth`) + 1 дэд бүтцийн АНХААР (`registry :8090`) олдвор байсан. Ялгаж дүгнэх шалтгаан: санаатай эмзэг байдлууд нь **кодын засвараар** (`main.py`, `deliberate_criticals: 2 → 0`) шийдэгддэг бол дэд бүтцийн олдворууд нь **байршуулалт/тохиргоо** (`docker-compose.yml`, токен, mTLS, сүлжээний тусгаарлалт)-оор шийдэгдэнэ.
5. **`algorithms=["RS256"]` заахгүй бол үүсэх 2 халдлага:**
   - **`alg: none` халдлага:** Халдагч толгойд `{"alg":"none"}` бичээд гарын үсгийн хэсгийг хоосон орхиход `algorithms` хязгаарлаагүй сан гарын үсэг шалгалгүй токеныг хүлээн авна.
   - **`alg: HS256` (algorithm confusion) халдлага:** Сервер RS256-ийн **нийтийн түлхүүрийг** JWKS-ээс нээлттэй тараадаг; халдагч токены толгойг `HS256` болгож тэр нийтийн түлхүүрийг HMAC-ийн нууц түлхүүр болгон ашиглаж гарын үсэглэхэд, алгоритмыг хатуу түгжээгүй сан түүнийг хүчинтэй гэж андуурна.
6. **Төлөвгүй JWT-ийг цуцлах (revoke):** JWT нь серверт хадгалагдахгүйгээр гарын үсгээр шалгагддаг тул `exp` дуусахаас өмнө цуцлахад **богино `exp` + refresh token**, эсвэл **Redis revocation denylist (`jti`)** шаардлагатай. Энэ нь Лаб 2-ын X.509 сертификат цуцлах (Хүснэгт 2.7: CRL шалгалт, амьд MQTT сессийг хүчээр салгахгүй бол холбоо үргэлжилдэг)-тай яг ижил төлөвгүй криптограф итгэмжлэлийн асуудал юм.
7. **Хүснэгт 7.7 сүүлийн мөр (`:8090` / `:8181` шууд хандалт):** Хэрэв `viewer` нь GraphQL-ийг тойрч `:8090` эсвэл `:8181` руу шууд хандаж чадвал GraphQL давхаргын RBAC нь зөвхөн «хаалганы түгжээтэй мөртлөө цонх нь нээлттэй» төдий хамгаалалт болно. Zero Trust-д үүнийг Хүснэгт 7.8-ийн 3 шаардлагаар хаана: (1) `:8090`/`:8181`-ийг хостоос тусгаарлаж зөвхөн дотоод сүлжээнд mTLS/токеноор нээх, (2) үйлчилгээ бүрт хамгийн бага эрхтэй тусдаа токен олгох, (3) бүх дотоод хүсэлтийг аудит логт бичих.

---

## 5. Тулгарсан асуудал ба шийдэл

| Асуудал | Шалтгаан | Шийдсэн арга | Хугацаа |
|---|---|---|---|
| `docker compose --profile app up -d --build graphql-api` алдаа заав | `graphql-api` нь `core` профайлын `influxdb`-ээс `depends_on` хамааралтай | `--profile core --profile pipeline --profile app` хамт өгч дахин барив | 1 мин |
| `devices(limit:50)` дээр эхний 50 төхөөрөмжийн `readings` хоосон гарав | Лаб 2-ын bulk тестээс үүдэн бүртгэлд `b1000001..` эхэнд эрэмбэлэгдэж, телеметри `dev0000..dev0049`, `pi3b-team02` дээр бичигдсэн | `deviceStats` хэмжилтийг бодит өгөгдөлтэй `dev0003` дээр авч, Хүснэгт 7.3-ийн харьцуулалтад бодит нөхцөлийг тэмдэглэв | 2 мин |

---

## 6. Ашигласан эх сурвалж

- RFC 7515 (JWS), RFC 7519 (JWT), RFC 8725 (JWT Best Current Practices) — https://www.rfc-editor.org/rfc/rfc8725
- Dex OIDC local connector ба tokens — https://dexidp.io/docs/connectors/local/
- Strawberry GraphQL Extensions (`DisableIntrospection`, `MaxAliasesLimiter`, `MaxTokensLimiter`, `QueryDepthLimiter`) — https://strawberry.rocks/docs/extensions/max-aliases-limiter
- InfluxDB 3 Core Parameterized SQL Queries — https://docs.influxdata.com/influxdb3/core/query-data/sql/parameterized-queries/

---

## 7. Хүлээлгэн өгөх файлууд

- `lab07/report.md`, `lab07/report.pdf` (Хүснэгт 7.1–7.8, хяналтын 7 асуулт, PowerShell баталгааны зургууд)
- `lab07/graphql-api/main.py`, `lab07/graphql-api/requirements.txt` (бүх засвар ба `deviceStats` + `/ws/telemetry` WebSocket)
- `lab07/out/security-before.json`, `lab07/out/security-before.txt`, `lab07/out/security-after.json`, `lab07/out/security-after.txt`
- `lab07/out/shots/01-oidc-rbac.jpeg` … `04-security-after.jpeg`

---

## Хавсралт А — Гол засварын хураангуй (`lab07/graphql-api/main.py`)

```python
# 1. Алхам 7.1 + 2.4 — JWKS Discovery + RS256 + iss/aud/exp + имэйлийн үүрэг
def decode_token(token: str) -> Principal:
    try:
        claims = jwt.decode(token, _jwks(), **_VERIFY)
    except JWTError:
        claims = jwt.decode(token, _jwks(force=True), **_VERIFY)
    roles = claims.get("groups") or claims.get("roles") or ["viewer"]
    roles = [roles] if isinstance(roles, str) else list(roles)
    email = claims.get("email", "")
    if email.startswith("admin@"):
        roles = ["admin"]
    elif email.startswith("operator@"):
        roles = ["operator"]
    return Principal(subject=claims.get("sub", "unknown"), roles=roles,
                     tenant=claims.get("tenant", "default"))

# 2. Алхам 7.2 — Introspection ба нийлмэл байдлын хязгаар
exts = [QueryDepthLimiter(max_depth=6),
        MaxAliasesLimiter(max_alias_count=15),
        MaxTokensLimiter(max_token_count=1000)]
if os.environ.get("ENV", "production") == "production":
    exts.append(DisableIntrospection())
schema = strawberry.Schema(query=Query, mutation=Mutation, extensions=exts)

# 3. Алхам 7.3 — Параметржүүлсэн InfluxDB 3 SQL
rows = await influx_sql(
    f"SELECT avg(temperature) AS avg, min(temperature) AS min, "
    f"max(temperature) AS max, count(temperature) AS samples "
    f"FROM telemetry WHERE device = $device "
    f"AND time > now() - INTERVAL '{hrs} hours'",
    params={"device": device},
)
```

---

## Хавсралт Б — Терминалын баталгаа (PowerShell / WSL дэлгэцийн зураг)

### Б.1 — Аноним татгалзал, OIDC токен ба RBAC матриц (засварын өмнө ба дараа)

![OIDC ба RBAC](out/shots/01-oidc-rbac.jpeg)

### Б.2 — REST vs GraphQL, `deviceStats` (SQL vs Python) ба Polling vs WebSocket

![REST vs GraphQL, deviceStats, WebSocket](out/shots/02-rest-stats-ws.jpeg)

### Б.3 — `security_tests.py` ЗАСВАРЫН ӨМНӨ (`deliberate_criticals = 2`) ба гар халдлагын нотолгоо

![Аюулгүй байдлын шалгалт өмнө](out/shots/03-security-before.jpeg)

### Б.4 — `security_tests.py` ЗАСВАРЫН ДАРАА (`deliberate_criticals = 0`) ба нууц шалгалт

![Аюулгүй байдлын шалгалт дараа](out/shots/04-security-after.jpeg)
