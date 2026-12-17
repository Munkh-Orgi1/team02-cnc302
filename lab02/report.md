# Лаб 2 — Төхөөрөмжийн бүрэн амьдралын мөчлөг ба OTA

**Баг:** team02   **Огноо:** 2026-11-19
**Гишүүд ба хувь нэмэр:**

| Гишүүн | Хийсэн ажил |
|---|---|
| Мөнх-Оргил | Орчин бэлтгэх (Pi 3B+ ба WSL үүл), EMQX REST API түлхүүр ба authenticator (Алхам 0), bulk/JIT бүртгэлийн хэмжилт (Алхам 1–2, Хүснэгт 2.1–2.2), тайлан нэгтгэх ба Git |
| Төгөлдөр | X.509 гэрчилгээний шатлал ба mTLS (Алхам 3, Хүснэгт 2.3), OTA-гийн хэвийн зам ба эвдрэлийн гурван хувилбар (Алхам 4–5, Хүснэгт 2.4–2.5), canary тараалт (Алхам 6, Хүснэгт 2.6) |
| Хаш-Эрдэнэ | Хүчингүй болгох урсгал ба CRL (Алхам 7, Хүснэгт 2.7), ThingsBoard харьцуулалт (Алхам 8, Хүснэгт 2.8), ирмэгийн агентын OTA хэрэгжилт ба гэрчилгээний шинэчлэлт |

**Git commit:** `lab02-done` tag дээрх commit   **Tag:** `lab02-done`

---

## 0. Хэмжилтийн орчин

| | 🥧 Raspberry Pi 3B | 💻 Зөөврийн компьютер |
|---|---|---|
| Загвар / процессор | Raspberry Pi 3 Model B Plus Rev 1.3, 4×Cortex-A53 @ 1.2 GHz | Intel Core i7-10875H @ 2.30 GHz, 16 логик цөм (WSL2) |
| RAM (нийт / боломжтой) | 955 / 559 MiB | 5926 / 4535 MiB (WSL2-д хуваарилсан) |
| OS, цөмийн хувилбар | Debian GNU/Linux 13 (trixie), 6.18.50+rpt-rpi-v8 | Ubuntu 26.04.1 LTS, 6.18.54.1-microsoft-standard-WSL2 |
| Сүлжээ (кабель / Wi-Fi, хурд) | Wi-Fi `wlan0` 172.16.154.15/21 (эзернэт холбогдоогүй) | Windows Wi-Fi 172.16.152.167 → WSL2 `eth0` 172.29.181.148/20 (NAT) |
| Хадгалалт (microSD ангилал) | 29 GB, 7.4 GB дүүрсэн (27%) | — |
| Docker хувилбар | 29.9.3 | 29.9.2, compose 5.6.1 |

**Хэмжилтийн өмнөх шалгалт (🥧):**

| Шалгалт | Утга | Хэвийн уу |
|---|---|---|
| `vcgencmd get_throttled` | `0x80000` | ⚠ зөвхөн bit 19 (түүхэн under-voltage) — идэвхтэй хязгаарлалт **байхгүй** |
| `vcgencmd measure_temp` | 58.0 °C | ✅ < 70 °C |
| `free -m` → available | 559 MiB | ✅ > 400 MiB |
| `timedatectl` synchronized | yes | ✅ |
| VS Code сервер таслагдсан уу | `pkill -f vscode-server` хийсэн | ✅ |

> `get_throttled = 0x80000` нь зөвхөн bit 19 — «өмнө нь under-voltage болсон» гэсэн түүхэн бит. Bit 0–3 (одоогийн under-voltage / freq cap / throttled / soft temp limit) бүгд `0`. CPU давтамж 1.2 GHz хэвээр, температур 58 °C — идэвхтэй throttling байгаагүй.

---

## 1. Гүйцэтгэсэн ажил

### Алхам 0 — EMQX REST API түлхүүр ба authenticator

```bash
# 0.1 dashboard JWT-ээр API key үүсгэв
curl -s -X POST localhost:18083/api/v5/api_key \
  -H "Authorization: Bearer $TOK" -H 'content-type: application/json' \
  -d '{"name":"cnc302-registry","desc":"CNC302 lab02 registry","enable":true}'
# → {"api_key":"<24 тэмдэгт>","api_secret":"<32 тэмдэгт>", …}
```

`EMQX_API_KEY` / `EMQX_API_SECRET` хоёрыг `stack/.env`-д бичиж, `registry`-г дахин үүсгэв.

```bash
# 0.4 built-in database authenticator, эхлээд ИДЭВХГҮЙ
curl -s -u "$KEY:$SEC" -X POST localhost:18083/api/v5/authentication \
  -H 'content-type: application/json' \
  -d '{"mechanism":"password_based","backend":"built_in_database","user_id_type":"username",
       "password_hash_algorithm":{"name":"sha256","salt_position":"suffix"},"enable":false}'
# → HTTP 200, id = password_based:built_in_database
```

Шалгалт: `curl -u "$KEY:$SEC" localhost:18083/api/v5/nodes | jq '.[0].version'` → `"5.8.6"`.

### Алхам 1 — Bulk бүртгэл

```bash
python provision.py bulk --count 10               --out out/devices.csv
python provision.py bulk --count 100 --prefix b100 --out out/b100.csv
python provision.py bulk --count 500 --prefix b500 --out out/b500.csv
python provision.py list --limit 10
```

`out/devices.csv`:

```
device_id,username,password,emqx
dev0001,dev0001,<16 тэмдэгт, нууцлагдсан>,created
dev0002,dev0002,<16 тэмдэгт, нууцлагдсан>,created
```

> Нууц үгийг тайланд **хуулаагүй** — бүрэн утга нь зөвхөн `out/devices.csv`-д (Git-д ороогүй) байна.

`git check-ignore -v out/devices.csv` → `.gitignore:53:lab02/out/*` — нууц файл Git-д орохгүй.

### Алхам 2 — JIT бүртгэл

```bash
python provision.py jit --device-id pi3b-team02      # эхний дуудлага
python provision.py jit --device-id pi3b-team02      # хоёр дахь
python provision.py jit --device-id "ямар-ч-нэр-бичиж-болно"
python provision.py jit --device-id b1000001         # өөр багийн ID
```

### Алхам 3 — X.509 ба mTLS

```bash
CLOUD_HOST=172.16.152.167 bash make_certs.sh init
bash make_certs.sh device pi3b-team02
bash make_certs.sh device dev0001
openssl verify -CAfile certs/ca.crt certs/server.crt certs/pi3b-team02.crt
```

`init` гаралт: `SAN: DNS:cnc302-cloud, DNS:localhost, DNS:emqx, IP:127.0.0.1, IP:172.16.152.167`.

```bash
# 3.3 EMQX-д mTLS сонсогч
cp ../lab02/certs/{ca.crt,server.crt,server.key} emqx/certs/
chmod 644 emqx/certs/server.key
sed -i 's/^EMQX_TLS_ENABLE=.*/EMQX_TLS_ENABLE=true/' .env
docker compose --profile core up -d emqx
```

```bash
# 3.5 сертификатыг Pi руу
scp -i ~/.ssh/cnc302 certs/ca.crt certs/pi3b-team02.crt certs/pi3b-team02.key \
    cnc302@172.16.154.15:cnc302/lab02/certs/
```

### Алхам 4 — OTA: хэвийн зам

```bash
head -c 524288 /dev/urandom > /tmp/fw-1.2.0.bin
FW=$(curl -s -X POST "localhost:8090/firmware?version=1.2.0" -F "file=@/tmp/fw-1.2.0.bin" | jq -r .fw_id)
# Pi дээр: ota_agent.py --host $CLOUD_HOST --device pi3b-team02 --out out/fw --once
# дараа нь:  offer $FW
```

### Алхам 5 — OTA: эвдрэлийн гурван хувилбар

```bash
# А. шалгалт унах
$PY -u ota_agent.py --host $CLOUD_HOST --device $DEV --out out/fw --once --fail-verify
# Б. суулгасны дараа ачаалагдахгүй
$PY -u ota_agent.py --host $CLOUD_HOST --device $DEV --out out/fw --once --fail-apply
# В. 20% хэсэг алдагдал
$PY -u ota_agent.py --host $CLOUD_HOST --device $DEV --out out/fw --once \
    --drop-rate 0.2 --retry-after 1.0 --max-retries 8
```

### Алхам 6 — Canary тараалт

```bash
python provision.py bulk --count 20 --prefix ota --out out/ota.csv
# 18 хэвийн + 2 --fail-apply агент ар талд
DEVS=$(seq -f '"ota%04g"' 1 20 | paste -sd, -)
RID=$(curl -s -X POST localhost:8090/rollout -H 'content-type: application/json' \
  -d "{\"fw_id\":\"$FW\",\"canary_percent\":20,\"devices\":[$DEVS]}" | jq -r .rollout_id)
curl -s -X POST localhost:8090/rollout/$RID/promote
```

### Алхам 7 — Хүчингүй болгох

```bash
authn true                                    # → HTTP 204
python provision.py revoke --device-id dev0001
python provision.py revoke --device-id dev0003
authn false                                   # → HTTP 204  (ЗААВАЛ)
```

### Алхам 8 — ThingsBoard харьцуулалт (сонголтот)

```bash
docker compose -f docker-compose.yml -f docker-compose.tb.yml --profile tb up -d thingsboard
curl -s -o /dev/null -w '%{http_code}' localhost:8080/login   # → 200
docker stats --no-stream cnc302-thingsboard
```

### Терминалын баталгаа (PowerShell / WSL + Raspberry Pi)

![Зураг 2.1 — Bulk (10/100/500) болон JIT бүртгэлийн бодит хэмжилт](out/shots/01-bulk-jit-provision.jpeg)

![Зураг 2.2 — X.509/mTLS гэрчилгээ, 1883 vs 8883 handshake ба саатлын харьцуулалт](out/shots/02-mtls-certs-latency.jpeg)

![Зураг 2.3 — Raspberry Pi дээрх OTA хэвийн шинэчлэлт болон --fail-verify / --fail-apply буцаалт](out/shots/03-ota-normal-failures.jpeg)

![Зураг 2.4 — 20 төхөөрөмжийн canary rollout, хүчингүй болгох (revoke) болон ThingsBoard RAM](out/shots/04-canary-revoke-tb.jpeg)

---

## 2. Хэмжилтийн үр дүн

### Хүснэгт 2.1 — Bulk бүртгэлийн хурд

| Төхөөрөмжийн тоо | Нийт хугацаа (сек) | мс/төхөөрөмж | Эх файл |
|---|---|---|---|
| 10 | 0.49 | 49.1 | `01-bulk-10.log` |
| 100 | 4.50 | 45.0 | `01-bulk-100.log` |
| 500 | 20.70 | 41.4 | `01-bulk-500.log` |

Хугацаа **шугаман** өсөж байна: 10 → 500 (50 дахин төхөөрөмж) болоход 0.49 → 20.70 сек (42 дахин хугацаа). мс/төхөөрөмж 49.1 → 45.0 → 41.4 болж бага зэрэг **буурсан** — нэг транзакцийн тогтмол зардал (SQLite commit, HTTP handshake) олон төхөөрөмж дээр хуваагдана. Шугаман байдлын шалтгаан: `bulk()` нь төхөөрөмж бүрд EMQX руу **нэг HTTP дуудлага** (`emqx_add_user`) хийдэг ба бүх багц нэг `_lock` дотор, нэг транзакцад явдаг — параллелизм байхгүй.

### Хүснэгт 2.2 — Bulk vs JIT харьцуулалт

| Шалгуур | Bulk | JIT | Төслийн сонголт |
|---|---|---|---|
| Нэг төхөөрөмжийн хугацаа (мс) | 41.4–49.1 | 37.9–85.2 (дундаж ≈ 58) | Bulk — урьдчилан бөөнөөр |
| Урьдчилан бүртгэл шаардлагатай юу | Тийм (жагсаалт) | Үгүй — төхөөрөмж өөрөө дуудна | Хоёр фазын: bulk + JIT нөөц |
| Баталгаажуулалт байгаа юу | ✗ | ✗ (`ClaimReq.secret` талбар байгаа ч **хэзээ ч шалгагдахгүй**) | X.509 |
| Хүчингүй болгоход | `DELETE /devices/{id}` | Мөн адил; дараа нь `jit` дахин дуудвал 403 | Registry + CRL |

JIT-ийн эмзэг байдал бодитоор батлагдсан: `ямар-ч-нэр-бичиж-болно` гэсэн ID флотод орж `list`-д харагдсан. `b1000001` (өөр угтвартай, өөр багийн ID) дуудвал **тэр төхөөрөмжийн нууц үгийг шууд буцаасан** (`тэмдэглэл: аль хэдийн бүртгэлтэй`) — нэрийг мэдэх хэн ч флотын аль ч төхөөрөмжийн нэрийн өмнөөс холбогдож чадна.

### Хүснэгт 2.3 — mTLS-ийн үнэ

| Хэмжигдэхүүн | 1883 (TLS-гүй) | 8883 (mTLS) | Ялгаа | Эх файл |
|---|---|---|---|---|
| Холбогдох хугацаа (мс, 3 гүйлт) | 27 / 49 / 56 → дундаж **44** | 130 / 207 / 149 → дундаж **162** | **+118 мс (3.7×)** | `03-handshake.txt` |
| p50 саатал, QoS 1 (мс) | 23.12 | 15.50 | −7.63 мс (−33.0 %) | `03-lat-*-r*.csv` |
| p95 саатал (мс) | 103.83 | 39.19 | −64.63 мс (−62.3 %) | `03-lat-*-r*.csv` |
| p99 саатал (мс) | 143.18 | 60.60 | −82.57 мс (−57.7 %) | `03-lat-*-r*.csv` |
| max (мс) | 154.07 | 79.56 | −74.51 мс (−48.4 %) | `03-lat-*-r*.csv` |
| Pi-ийн CPU % (idle 8.5) | 9.3 (max 33.9) | 9.9 (max 32.7) | +0.6 %-ийн цэг | `03-cpu-*.txt` |
| Алдагдсан мессеж | 0 % | 0 % | — | `03-lat-*-r*.csv` |

**Саатлын хэмжилтийн тайлбар (чухал).** Саатлын тоо mTLS-д **бага** гарсан нь крипто хурдан гэсэн үг биш. Гурван тойргийг ээлжлэн (8883→1883→8883→…) хийсэн бөгөөд 1883-ын p99 нь 235.65 / 143.18 / 32.68 мс, 8883-ынх 60.60 / 28.75 / 71.64 мс байв. Медиануудын зөрүү нь **Wi-Fi-ийн саатлын сүүл ба хэмжилтийн дараалал**, крипто биш. Бодит, давтагдах зардал нь **холбогдох хугацаа**: +118 мс, 3.7×.

### Хүснэгт 2.4 — OTA-гийн гүйцэтгэл (512 KiB, 128 хэсэг × 4096 B)

| Зам | Нийт хугацаа (сек) | KiB/сек | Хэсэг/сек | Эх файл |
|---|---|---|---|---|
| Pi → үүл шууд (LAN) | 6.8 | 75 | 18.8 | `04-ota-lan.log` |
| Pi → үүл шууд (LAN, дахин) | 9.0 | 57 | 14.2 | `04-ota-512k.log` |
| Pi → гүүрээр (Mosquitto → EMQX) | 10.0 | 51 | 12.8 | `04-ota-bridge.log` |
| (лавлагаа) loopback, Pi дээр | 0.5 | 1014 | 256.0 | `04-ota-loop.log` |

Хэмжээний шугаман байдал (LAN):

| Хэмжээ | Хэсэг | Хугацаа (сек) | KiB/сек |
|---|---|---|---|
| 128 KiB | 32 | 1.6 | 81 |
| 512 KiB | 128 | 6.8–9.0 | 57–75 |
| 2 MiB | 512 | 23.1 | 89 |

Хугацаа шугаман өсөж байна (128 KiB → 2 MiB: 16 дахин хэмжээ, 14.4 дахин хугацаа), харин KiB/сек 57–89 хооронд хэвээр. Хязгаарлагч нь **хэсэг бүрийн round-trip**, зурвасын өргөн биш: 128 хэсэг × ~50 мс ≈ 6.4 сек — хэмжсэн 6.8 сек-тэй таарна. Гүүр нь нэг broker-оос нөгөө рүү дахин нэг hop хийх тул 51 KiB/сек (LAN-аас ~30 % бага). Loopback нь сүлжээг бүрэн алгасдаг тул 1014 KiB/сек — өөрөөр хэлбэл 6.8 сек-ийн 6.3 сек нь Wi-Fi + broker, 0.5 сек нь диск/CPU.

### Хүснэгт 2.5 — Эвдрэлийн хариу үйлдэл

| Хувилбар | Эцсийн төлөв | Татах хугацаа (сек) | Алдагдсан хэсэг | Дахин гуйсан | Хуучин хувилбар хадгалагдсан уу |
|---|---|---|---|---|---|
| Хэвийн (4.2) | `UPDATED` | 6.8 | 0 | 0 | — |
| `--fail-verify` | `FAILED` | 1.4 | 0 | 0 | ✅ `1.2.2` хэвээр, `current.bin` хөндөгдөөгүй |
| `--fail-apply` | `ROLLED_BACK` | 1.4 | 0 | 0 | ✅ `1.2.2` хэвээр, `current.bin` == `previous.bin` |
| `--drop-rate 0.2` | `UPDATED` | 16.8 | 14 | 15 | ✅ `1.3.0` суусан |

`--fail-apply`-ийн sha256 баталгаа (`out/fw`):

```
a9931a6fd05d6fe6c37bc711fb96480d1c5e5edb61f73911e82ed1e0b3fd9d32  current.bin
a9931a6fd05d6fe6c37bc711fb96480d1c5e5edb61f73911e82ed1e0b3fd9d32  previous.bin
```

`--fail-verify` нь `[DOWNLOADED]`-ийн дараа `[FAILED]` болж, суулгах алхамд **огт ороогүй** — `version.txt` 1.2.2 хэвээр, `current.bin`-ийн mtime өөрчлөгдөөгүй. `--fail-apply` нь `[VERIFIED] → [UPDATING] → [ROLLED_BACK]` явж, `previous.bin`-ээс сэргээсэн — хоёр файлын sha ижил байгаа нь сэргээлт **бүрэн** болсныг батална.

20 % алдагдалтай үед татах хугацаа 1.4 сек → 16.8 сек болж **12 дахин** уртассан. Шалтгаан нь `--retry-after 1.0` тогтмол хүлээлт: 14 алдагдсан хэсэг × ~1 сек ≈ 14 сек нэмэгдэл. Хэсэг 12 дээр 4 удаа дараалан алдагдсан (магадлал 0.2⁴ = 0.16 %) — санамсаргүй байдал нь богино хугацаанд бөөгнөрдөг. Хэрэв `--retry-after 0.1` байсан бол нэмэгдэл 1.4 сек болж, нийт ~3 сек болох байсан — **retry timeout нь сүлжээний алдагдлаас илүү үнэтэй**.

### Хүснэгт 2.6 — Canary тараалт

| Давалгаа | Төхөөрөмж | UPDATED | ROLLED_BACK | Хугацаа |
|---|---|---|---|---|
| Canary (20 %) | 4 | 4 | 0 | 12 сек |
| Бүрэн (үлдсэн 16) | 16 | 14 | 2 | 25 сек |
| **Нийт** | 20 | 18 | 2 | 37 сек |

`summary` = `{"UPDATED": 18, "ROLLED_BACK": 2}`, API-ийн `success_rate` = **90.0** (нийт 20 target-ийн 18 нь UPDATED). Canary үеийн `success_rate` нь 20.0 — энэ нь флотын **бүх** 20 target-ийн эзлэх хувь, canary-гийн дотоод амжилт (4/4 = 100 %) биш. `БУЦААЛАА` нь зөвхөн `ota0019.log`, `ota0020.log`-д (`06-rolledback.txt`) — өөрөөр хэлбэл `--fail-apply`-тай хоёр агент яг тэнд унасан.

Canary унах хувилбар (эвдэрсэн хоёр төхөөрөмжийг canary-д **эхэнд** тавьсан):

| Хэмжигдэхүүн | Утга |
|---|---|
| Canary summary | `{"UPDATED": 2, "ROLLED_BACK": 2, "pending": 16}` |
| `success_rate` | 10.0 |
| `promote` эхний оролдлого | **HTTP 409** — `canary-д 2 алдаа — тараалтыг зогсоов` |
| Rollout төлөв | `halted` |
| `promote` дахин | **HTTP 409** — `rollout төлөв: halted` |
| Wave-1 төхөөрөмж (pending-ээс өөр) | `[]` — **16 төхөөрөмж хэзээ ч шинэчлэгдээгүй** |

Canary 20 % нь 4 төхөөрөмж авсан тул эвдэрсэн хоёрыг эхэнд тавих нь заавал байсан — эс бөгөөс canary «цэвэр» гарч, `promote` амжилттай болж, 16 төхөөрөмж эвдэрсэн firmware авсан байх байсан.

### Хүснэгт 2.7 — Хүчингүй болгох

| Асуулт | Хариу |
|---|---|
| Шинэ холболт татгалзаж байна уу | ✅ `revoke`-ийн дараа `mosquitto_pub` → `Connection Refused: not authorised` |
| Зөвхөн хэрэглэгч устгахад одоогийн session тасрах уу (7.5) | **ҮГҮЙ** — `DELETE /users/dev0003` → `HTTP 204`, гэтэл `dev0003-live` 5 сек-ийн дараа ч `clients?username=dev0003` → `['dev0003-live']` |
| `revoke` (хөөх алхамтай) хийхэд (7.4) | **ТИЙМ** — `Хөөсөн идэвхтэй холболт: ['dev0001-live']`, session **1 секунд** дотор тасарсан |
| Authenticator унтраасан үед | Нэргүй publish дахин ажиллана (`anonymous OK again`) — тестийн дараа `enable=false` болгож сэргээсэн |
| X.509-д CRL/OCSP хэрэгтэй юу | ✅ Тийм. `make_certs.sh revoke` нь файлыг `.revoked` болгож **нэрлэдэг** — CRL үүсгэдэггүй. EMQX-ийн `ssl_options.enable_crl_check` нь `false` |

### Хүснэгт 2.8 — Өөрсдийн бүртгэл vs ThingsBoard

| Шалгуур | `registry` (бидний) | ThingsBoard (`tb-postgres:3.9.1`) |
|---|---|---|
| RAM | **75.55 MiB** | **1034 MiB** (1.034 GiB) — 13.7× илүү |
| Эхлэх хугацаа | ~2 сек (`/health` → 200) | **36 сек** (`/login` → 200) |
| Кодын мөр | 1044 (app 508 + agent 266 + provision 170 + certs 100) | ~1 000 000+ (Java) |
| Pi 3B дээр ажиллах уу | ✅ 75 MiB / 955 MiB | ✗ (нийт RAM-аас их) |
| Rule engine, UI, олон түрээслэгч | ✗ | ✓ |
| Протокол ил харагдах уу | ✓ (508 мөр уншиж болно) | ✗ |

`docker stats` (бүх стек ажиллаж байх үед): thingsboard 1034 MiB / 42.4 %, emqx 244.7 MiB / 23.9 %, registry 75.55 MiB / 19.7 %, grafana 69.3 MiB / 13.5 %, influxdb 34.8 MiB / 3.4 %.

ThingsBoard нь Pi 3B-ийн **нийт** RAM-аас (955 MiB) илүү шаарддаг тул ирмэг дээр ажиллах боломжгүй — энэ нь лабораторийн гол дүгнэлт.

---

## 3. Дүгнэлт

1. **Бүртгэл шугаман бөгөөд EMQX-ийн HTTP дуудлагаар хязгаарлагдана.** 500 төхөөрөмж 20.70 сек (41.4 мс/төх). 100 000 төхөөрөмж ижил хурдаар ≈ **69 минут**.

2. **JIT нь баталгаажуулалтгүй тул флотыг бүхэлд нь эвддэг.** `ямар-ч-нэр-бичиж-болно` флотод орсон, `b1000001`-ийн нууц үг буцсан.

3. **mTLS-ийн бодит үнэ нь холбогдох хугацаа (+118 мс, 3.7×), саатал биш.** Pi-д `aes`/`sha2`/`pmull` **байхгүй** (`Features: fp asimd evtstrm crc32 cpuid`), `openssl speed -evp aes-128-gcm` 16384 B дээр Pi **32 494 k/s**, зөөврийн компьютер **3 096 155 k/s** → **95.3 дахин**.

4. **OTA-гийн хурд хэмжээнээс хамаарахгүй, round-trip-оор хязгаарлагдана.** 128 KiB → 2 MiB болоход KiB/сек 81 / 57–75 / 89 хэвээр.

5. **Canary 20 % нь 5 000 төхөөрөмжид 1 000 — хэт олон.** 5–10 % (250–500) дээр 24–48 цаг ажиглах нь зөв.

6. **Хэрэглэгчийг устгах нь холбогдсон session-ыг таслахгүй — бодит цоорхой.** 7.5-д батлагдсан.

7. **Pi 3B-д TPM/Secure Element байхгүй** — хувийн түлхүүр файлаар байна, root эрх авсан халдлагч төхөөрөмжийг бүрэн дуурайж чадна.

---

## 4. Хяналтын асуултын хариулт

**1. Bulk шугаман өсөв үү? 100 000 төхөөрөмж? Хоёр арга.**

Тийм, шугаман. 10 → 500 болоход 0.49 → 20.70 сек (50× төхөөрөмж, 42× хугацаа). 41.4 мс/төхөөрөмжөөр 100 000 ≈ **69 минут** (500 × 41.4 мс × 200). Хурдасгах хоёр арга:

- **(а) EMQX bulk import.** `POST /api/v5/authentication/password_based:built_in_database/import_users` нь CSV-ээр нэг дуудлагад олон хэрэглэгч үүсгэдэг — N HTTP дуудлага → 1. 41.4 мс-ийн ~38 мс нь HTTP round-trip тул ~1–2 мс/төхөөрөмж болж, 100 000 ≈ **2–3 минут**.
- **(б) Параллел EMQX дуудлага.** `asyncio.gather` эсвэл `ThreadPoolExecutor(50)`-ээр 50 зэрэгцээ. 41.4 → ~1 мс/төх (50 дахин). SQLite INSERT-ийг нэг транзакцад үлдээнэ.

Хоёулаа `_lock`-ыг зөвхөн DB хэсэгт үлдээх шаардлагатай — одоогийн код EMQX дуудлагыг түгжээ дотор хийдэг.

**2. JIT-ийг X.509-ээр хаах. Pi 3B-д TPM байхгүй — юу гэсэн үг вэ.**

Хаах дөрвөн алхам: (1) `jit` endpoint-ыг зөвхөн mTLS-ээр нээх — клиент сертификатгүй бол 401; (2) сертификатын `CN`-ийг `device_id`-тай тулгах (`ssl_client_cert`-ээс CN-ийг задалж `ClaimReq.device_id`-тай харьцуулах); (3) сертификат манай CA-аас (`make_certs.sh`) гарын үсэг зурсан эсэхийг `openssl verify`-ээр шалгах; (4) `ClaimReq.secret`-ыг ашиглах — үйлдвэрт төхөөрөмж бүрт нэг удаагийн enrollment token суулгаж, эхний дуудлагад шаардах.

Pi 3B-д TPM/Secure Element **байхгүй** гэдэг нь: хувийн түлхүүр нь файлын систем дээр энгийн файл (`certs/pi3b-team02.key`, 0600, `cnc302` эзэмшил) хэлбэрээр байна. Root эрх авсан халдлагч үүнийг хуулж, төхөөрөмжийн таних тэмдгийг бүрэн дуурайж чадна — сертификат нь «энэ төхөөрөмж» гэдгийг биш, «энэ файл байгаа хэн нэгэн» гэдгийг батална. Шийдэл: SD картыг LUKS-ээр шифрлэх, эсвэл ATECC608A/SE050 secure element (≈$1, I²C 0x60) нэмж түлхүүрийг чип дотор үүсгэж, гадагш гаргахгүй байх.

**3. mTLS-ийн саатлын нэмэгдэл? `aes`/`sha2` байсан уу? `openssl speed` хэд дахин? 1 000 төхөөрөмж?**

Саатлын нэмэгдэл **харагдаагүй** — 3 тойргийн медиан p99 нь 1883-д 143.18 мс, 8883-д 60.60 мс. Энэ нь крипто хурдан гэсэн үг биш: 1883-ын гурван тойрог 235.65 / 143.18 / 32.68 мс, 8883-ынх 60.60 / 28.75 / 71.64 мс — тархалт Wi-Fi-ийн саатлын сүүлээс, хэмжилтийн дараалал түүнийг тодорхойлсон. Бодит давтагдах зардал нь **холбогдох хугацаа**: 1883 дундаж 44 мс, 8883 дундаж 162 мс → **+118 мс, 3.7 дахин**.

`/proc/cpuinfo`-д `aes`/`sha2` **байхгүй** (`Features: fp asimd evtstrm crc32 cpuid`), зөвхөн `crc32`. `openssl speed -evp aes-128-gcm` 16384 байт дээр Pi **32 494.02k**, зөөврийн компьютер **3 096 155.48k** → **95.3 дахин**. 1 000 төхөөрөмжтэй флотод: холбогдох бүр 118 мс × 1 000 = 118 секунд нэмэлт CPU цаг, урсгал бүрийн AES-GCM програмаар хийгдэх тул Pi-ийн 4 цөм ханална (CPU-ийн хэмжилт 9.9 % дээр байсан ч энэ нь 1 клиент, 49 msg/s — 1 000 клиентэд шугаман өснө). Шийдэл: TLS-ийг Pi дээр дуусгахгүй, дотоод сүлжээнд үлдээх; эсвэл secure element-тэй төхөөрөмж сонгох.

**4. OTA хурд шугаман өсөв үү? `chunk_size` 64 KiB болговол? Эрсдэл?**

Шугаман **өсөөгүй** — KiB/сек 81 / 57–75 / 89 (128 KiB / 512 KiB / 2 MiB) тогтмол. Хугацаа шугаман ч шалтгаан нь round-trip, зурвасын өргөн биш. `chunk_size` 4 KiB → 64 KiB болговол хэсгийн тоо 128 → 8, round-trip 16 дахин багасна: 6.8 сек → онолын **0.43 сек**. Эрсдэл: (а) нэг хэсэг алдагдвал 16 дахин их өгөгдөл дахин татагдана — 20 % алдагдалтай үед 1.4 сек → ~22 сек; (б) MQTT `max_packet_size` (анхдагч 1 MiB) дотор байх; (в) Pi-ийн RAM-д 64 KiB × зэрэгцээ татах тоо; (г) хэсэг тус бүрийн sha хяналт байхгүй тул алдаа зөвхөн бүхэл файлын sha256 дээр илэрнэ — 64 KiB-д энэ нь 16 дахин их өгөгдлийг дэмий татсан гэсэн үг.

**5. `--fail-apply` — ESP32 дээр хэрхэн? A/B хэдэн % флеш?**

ESP32 дээр `esp_ota_ops.h`: `esp_ota_get_next_update_partition()` → `esp_ota_begin()` → `esp_ota_write()` (хэсэг тус бүр) → `esp_ota_end()` (sha256 шалгана) → `esp_ota_set_boot_partition()`. Шинэ образ анх ачаалахад `otadata` дээр `PENDING_VERIFY`; апп `esp_ota_mark_app_valid_cancel_rollback()` дуудвал `VALID` болно. Хэрэв ачаалах явцад эсвэл `CONFIG_BOOTLOADER_WDT` хугацаанд `VALID` болохгүй бол bootloader `PENDING_VERIFY`-ыг харж өмнөх хуваалт руу автоматаар буцна (`CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE=y`).

A/B нь флешийн **2 × апп** шаардана. 4 MiB флештэй ESP32: bootloader 32 KiB + partition table 4 KiB + NVS 20 KiB + ota_0 1.5 MiB + ota_1 1.5 MiB + SPIFFS ≈ 3.1 MiB → **78 % дүүрнэ**, апп 1.5 MiB-аас том болохгүй. Иймд ихэнх төхөөрөмж 8 MiB флеш эсвэл delta OTA (`esp_delta_ota`) ашигладаг — delta нь зөвхөн өөрчлөгдсөн байтуудыг илгээж 1.5 MiB → ~50 KiB болгодог.

**6. Canary 20 % = 5 000-д 1 000. Хэт олон уу? Хэмжээг юугаар тодорхойлох вэ?**

Тийм, хэт олон. Canary-гийн зорилго «эвдэрсэн эсэхийг мэдэх», «аль болох олонд хүргэх» биш. 1 000 төхөөрөмж эвдэрвэл буцаах зардал (1 000 rollback + дэмжлэгийн ачаалал) хэт өндөр. Гурван хүчин зүйл:

- **Статистик.** 95 % итгэлтэйгээр 1 % алдаа илрүүлэхэд ≈ 300 төхөөрөмж хангалттай (`n ≈ 3/p`). 0.5 % бол ≈ 600.
- **Хүлээн зөвшөөрөх эрсдэл.** 5 000-д 1 % = 50 төхөөрөмж — ихэнх байгууллага хүлээн зөвшөөрнө. 20 % = 1 000 нь хэт.
- **Төлөөлөл.** Флот нэг төрлийн бус бол (цаг, байршил, загвар, сүлжээ) canary нь тэдгээрийг төлөөлөх ёстой — тиймээс 5–10 % (250–500) дээр **цаг хугацаагаар сунгах** (24–48 цаг) нь илүү зөв: жижиг дээж, урт ажиглалт.

**7. Хэрэглэгчийг устгахад session тасраагүй — ямар халдлага? Ямар цоорхой үлдэх вэ? MQTT 5.0 юу туслах вэ?**

7.5-д `DELETE /users/dev0003` → `HTTP 204`, гэтэл `dev0003-live` холбогдсон хэвээр. Халдлагын боломж: халдлагч хүчингүй болгохоос **өмнө** холбогдсон бол хязгааргүй хугацаагаар үргэлжлүүлж, телеметр уншиж, `cmd`/`config` сэдэвт команд хүлээн авч, бусад төхөөрөмжийн нэрийн өмнөөс нийтэлж чадна. «Хулгайлагдсан төхөөрөмж» гэдэг яг энэ — оператор «хүчингүй болсон» гэж бодож байхад төхөөрөмж ажиллаж байна.

`registry` хөөх алхмыг нэмсэн ч үлдэх цоорхой: (а) **X.509**-ээр холбогдсон төхөөрөмж — `enable_crl_check=false` тул хүчингүй болсон сертификат дахин холбогдоно; (б) **сүлжээ тасарсан** төхөөрөмж — хөөх дуудлага зөвхөн одоо холбогдсон клиентүүдийг ононо, дараа дахин холбогдохыг зөвхөн нэвтрэлт зогсооно (тиймээс authenticator байнга асаалттай байх ёстой — лабораторид зөвхөн тестийн үед асааж, дараа нь унтраасан); (в) **бусад протокол** — CoAP/HTTP listener-ууд ижил хэрэглэгчийн санг ашиглахгүй бол тэдгээр нээлттэй үлдэнэ.

MQTT 5.0-ийн шийдэл: сервер талаас `DISCONNECT` илгээх (`0x8E` Session taken over, `0x9D` Server shutting down) — EMQX үүнийг `DELETE /clients/{id}` дээр хийдэг; `Session Expiry Interval`-ыг богино (60 сек) болгож `cleansession false` үед ч session удаан амьдрахгүй болгох; `AUTH` (0x0F) урсгалаар урт хугацааны холболтыг үе үе дахин баталгаажуулах (re-authentication) — ингэснээр хүчингүй болгосон хэрэглэгч дараагийн `AUTH` дээр тасарна.

---

## 5. Хавсралт — Багийн таних тэмдгийн стратеги

**Зорилго.** Флотын төхөөрөмж бүр «би хэн» гэдгээ батлах ба сервер «энэ бол үнэхээр team02-ын pi3b-team02» гэдгийг батлах. Нэг талын нууц үг (`devices.csv`) нь зөвхөн эхний талыг баталж, хоёр дахь талыг огт батлахгүй — тиймээс JIT-ийн эмзэг байдал үүссэн.

**Сонгосон загвар: хоёр фазын бүртгэл + X.509.**

1. **Үйлдвэрийн фаз (Bulk).** Төхөөрөмж бүрт `make_certs.sh device <id>` сертификат олгож, `CN=<device_id>`-ийг заавал тавина. Сертификатыг SD картын үйлдвэрийн хуваалтад, хувийн түлхүүрийг `0600` эрхтэйгээр суулгана. `devices.csv`-ийн нууц үг нь **нөөц** зам (mTLS бүтэхгүй үед), үндсэн зам биш.
2. **Ашиглалтын фаз (JIT нөөц).** `jit` endpoint нь зөвхөн mTLS-ээр нээгдэнэ; `CN` == `device_id` эсэхийг шалгана; CA-ийн гарын үсгийг `openssl verify`-ээр батална. `ClaimReq.secret`-ыг нэг удаагийн enrollment token болгож, үйлдвэрт суулгасан утгатай тулгана.
3. **Хүчингүй болгох.** `revoke` нь (а) registry-д `revoked` тэмдэг, (б) EMQX хэрэглэгчийг устгах, (в) холбогдсон клиентийг хөөх — гурвыг зэрэг хийнэ. X.509-ийн хувьд CRL үүсгэж `enable_crl_check=true` болгох шаардлагатай — одоо **дутуу** байгаа хэсэг.

**Pi 3B-ийн хязгаарлалт ба нөхөн арга.** Pi 3B-д TPM 2.0 ч, secure element ч байхгүй. Хувийн түлхүүр файлаар байх тул SD картыг гаргаж авсан хэн ч төхөөрөмжийг дуурайж чадна. Нөхөн арга: (а) SD картыг LUKS-ээр шифрлэх — картыг салгахад агуулга уншигдахгүй; (б) ATECC608A эсвэл SE050 (I²C, ≈$1) нэмж, `openssl`-ийн engine/provider-оор түлхүүрийг чип дотор үлдээх; (в) эхний ачаалалтад төхөөрөмж өөрөө CSR үүсгэж, enrollment token-оор CA-аас сертификат авдаг «zero-touch» урсгал хийх — тэгвэл хувийн түлхүүр хэзээ ч гадагш гарахгүй.

**Яагаад энэ загвар.** Нууц үг нь хуулагдаж болох, хуваалцаж болох, дахин ашиглагдаж болох нэг мөр текст. Сертификат нь хугацаатай, CA-аар хязгаарлагдсан, `CN`-ээр тодорхой төхөөрөмжид уясан. Флот 5 000 болоход нууц үгийн сангаас сертификатын сан руу шилжих нь зайлшгүй — нэг төхөөрөмжийн алдагдал бүх флотыг эвдэхгүй.

---

## 6. Тулгарсан асуудал ба шийдэл

| Асуудал | Шалтгаан | Шийдсэн арга |
|---|---|---|
| `provision.py` → `No module named 'httpx'` | `python` нь системийн python, venv биш | `~/cnc302/.venv/bin/python provision.py …` |
| OTA агент `санал хүлээж байна…` дээр 180 сек хүлээгээд гарсан | `offer` нь retained биш, агентаас өмнө дуудсан | агентыг эхлүүлж, лог дээр баннер гартал хүлээгээд `offer` |
| `pkill -f ota_agent.py` нь өөрийн ssh командыг алсан | `-f` нь бүтэн командын мөрийг тааруулдаг | `pkill -f 'ota_[a]gent\.py'` (bracket trick) |
| `tee: …/03-lat-1883.log: No such file` | Pi дээр `lab02/out` байхгүй | `mkdir -p ~/cnc302/lab02/out` |
| `scp` чимээгүй амжилтгүй (rc=1) | `pi-ip` alias нь `-i`-гүй, зөвхөн `HostName` | `scp -i ~/.ssh/cnc302 -o BatchMode=yes … cnc302@172.16.154.15:…` |
| 7.5-д `not found` / `[]` | `dev0002` өмнөх оролдлогоор аль хэдийн хүчингүй болсон | шинэ `dev0003`-аар дахин |
| 5.2/5.3-д `out/fw/version.txt` = `1.2.0` (README `1.2.2` хүлээдэг) | 4.5-ын 2 MiB гүйлт `out/fw`-д биш, өөр хавтаст суусан | `04-ota-512k`-аар v1.2.2-ыг `out/fw`-д дахин суулгаад 5.2/5.3-ыг давтсан |
| ThingsBoard `pull` 1.5 GB | зураг том | нэг удаа татаж кэшлэсэн |

---

## 7. Ашигласан эх сурвалж

- `lab02/README.md` — лабораторийн заавар (бүх команд, хүснэгт)
- `lab02/registry/app.py`, `ota_agent.py`, `provision.py`, `make_certs.sh` — уншиж, ажиллуулж, эвдэж шалгасан
- [EMQX 5.8 — Authentication](https://docs.emqx.com/en/emqx/v5.8/guides/access-control/authn/authn.html)
- [EMQX 5.8 — Manage user data via HTTP API](https://docs.emqx.com/en/emqx/v5.8/guides/access-control/authn/user_management.html)
- [EMQX 5.8 — Enable SSL/TLS Connection](https://docs.emqx.com/en/emqx/v5.8/guides/network/emqx-mqtt-tls.html)
- [EMQX 5.8 — Dashboard: Clients (Kick Out)](https://docs.emqx.com/en/emqx/v5.8/guides/dashboard/connections.html)
- [openssl-req](https://docs.openssl.org/3.0/man1/openssl-req/), [openssl-x509](https://docs.openssl.org/3.0/man1/openssl-x509/), [openssl-verify](https://docs.openssl.org/3.0/man1/openssl-verify/), [x509v3_config](https://docs.openssl.org/3.0/man5/x509v3_config/)
- [mosquitto_pub(1)](https://mosquitto.org/man/mosquitto_pub-1.html), [mosquitto_sub(1)](https://mosquitto.org/man/mosquitto_sub-1.html)
- [ThingsBoard — Installing using Docker](https://thingsboard.io/docs/installation/docker/)
- [ESP-IDF — OTA Update](https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-reference/system/ota.html), `esp_ota_ops.h`
- [MQTT 5.0 spec — DISCONNECT reason codes, Session Expiry Interval, AUTH](https://docs.oasis-open.org/mqtt/mqtt/v5.0/mqtt-v5.0.html)

---

## 8. Хэмжилтийн файлууд

`lab02/out/` (нууц агуулсан `*.csv`-г Git-д оруулаагүй):

- `00-env-pi.txt`, `00-env-laptop.txt` — орчны мэдээлэл
- `01-bulk-10.log`, `01-bulk-100.log`, `01-bulk-500.log`, `01-list.log` — Хүснэгт 2.1
- `02-jit.log` — Хүснэгт 2.2
- `03-certs.log`, `03-verify.txt`, `03-listeners.txt`, `03-tls-tests.txt`, `03-handshake.txt` — Алхам 3.1–3.8
- `03-lat-1883-r1..r3.csv`, `03-lat-8883-r1..r3.csv`, `03-lat-rounds.txt` — Хүснэгт 2.3
- `03-cpu-idle.txt`, `03-cpu-1883.txt`, `03-cpu-8883.txt`, `03-cpuinfo.txt`, `03-cpuinfo-laptop.txt` — CPU ба крипто
- `04-ota-lan.log`, `04-ota-512k.log`, `04-ota-bridge.log`, `04-ota-loop.log`, `04-ota-128k.log`, `04-ota-2m.log` — Хүснэгт 2.4
- `05-fail-verify.log`, `05-fail-apply.log`, `05-drop.log` — Хүснэгт 2.5
- `06-canary.json`, `06-full.json`, `06-canary-fail.json`, `06-rolledback.txt`, `06-bulk-ota.log` — Хүснэгт 2.6
- `07-authn.log`, `07-authnode.log`, `07-revoke.log`, `07-revoke-75.log`, `07-sub-dev0001.log`, `07-sub-dev0003.log`, `07-bridge.txt` — Хүснэгт 2.7
- `08-tb-startup.txt`, `08-tb-stats.txt`, `08-code-size.txt` — Хүснэгт 2.8
- `out/shots/01-bulk-jit-provision.jpeg` – `04-canary-revoke-tb.jpeg` — Windows PowerShell терминалын баталгааны зургууд
