# CNC302 — Багийн Unified Namespace (UNS) схем

**Баг:** Team 02 — `shutis / mhts / lab / pi3b-team02`
**Огноо:** 2026-11-19
**Хамрах хүрээ:** Лаб 3-аас Лаб 8 хүртэлх бүх сэдвийн нэршил

---

## 1. Шатлал — түвшин бүр юу гэсэн үг вэ

```
cnc302 / <site> / <area> / <line> / <device> / <channel> [/ <subchannel>]
```

| Түвшин | Утга | Манай төслийн утга | Жишээ |
|---|---|---|---|
| `cnc302` | Платформын угтвар | Курсын нэг namespace — бүх баг нэг брокертэй | `cnc302` |
| `<site>` | Үйлдвэрийн талбай / сургууль | `shutis` = ШУТИС | `shutis` |
| `<area>` | Талбай доторх бүс / цех | `mhts` = Мэдээлэл, холбоо, технологийн сургууль | `mhts` |
| `<line>` | Үйлдвэрлэлийн шугам / лаборатори | `lab` = лабораторийн шугам | `lab` |
| `<device>` | Төхөөрөмжийн ID (цахим биш, логик) | `pi3b-team02` — ирмэгийн зангилаа; `dev0000`…`dev0199` — виртуал флот | `pi3b-team02` |
| `<channel>` | Сувгийн төрөл (хаалттай жагсаалт) | `telemetry`, `status`, … | `telemetry` |
| `<subchannel>` | Зөвхөн нийлмэл сувгийн дэд хэсэг | `bridge/state`, `ota/chunk/N` | `state` |

**Дүрэм:** сегмент бүр `^[a-z0-9][a-z0-9._-]{0,31}$` — жижиг үсэг, тоо, `.` `_` `-`; зай, том үсэг, кирилл **хориотой**. Энэ дүрэм `lab03/uns_tree.py`-ийн `SEG_RE`-д бичигдсэн бөгөөд `--strict` үүнийг шалгана.

---

## 2. Сувгийн жагсаалт — чиглэл, QoS, retained, гүүр

| Суваг | Чиглэл | QoS | Retained | Гүүрээр | Жишээ сэдэв |
|---|---|---|---|---|---|
| `telemetry` | ирмэг → үүл | 0 (хэвийн) / 1 (шалгалт) | үгүй | `out` ✓ | `cnc302/shutis/mhts/lab/pi3b-team02/telemetry` |
| `health` | ирмэг → үүл | 0 | үгүй | `out` ✓ | `cnc302/shutis/mhts/lab/pi3b-team02/health` |
| `status` | ирмэг → үүл | 1 | **тийм** (LWT) | `out` ✓ | `cnc302/shutis/mhts/lab/pi3b-team02/status` |
| `anomaly` | ирмэг → үүл | 1 | үгүй | `out` ✓ | `cnc302/shutis/mhts/lab/pi3b-team02/anomaly` |
| `bridge/state` | ирмэг → үүл | 1 | **тийм** | `out` ✓ | `cnc302/shutis/mhts/lab/pi3b-team02/bridge/state` |
| `cmd` | үүл → ирмэг | 1 | үгүй | `in` ✓ | `cnc302/shutis/mhts/lab/pi3b-team02/cmd` |
| `cmd/ack` | ирмэг → үүл | 1 | үгүй | `out` ✓ | `cnc302/shutis/mhts/lab/pi3b-team02/cmd/ack` |
| `config` | үүл → ирмэг | 1 | **тийм** | `in` ✓ | `cnc302/shutis/mhts/lab/pi3b-team02/config` |
| `ota/offer` | үүл → ирмэг | 1 | үгүй | `in` ✓ | `cnc302/shutis/mhts/lab/pi3b-team02/ota/offer` |
| `ota/state` | ирмэг → үүл | 1 | **тийм** | `out` ✓ | `cnc302/shutis/mhts/lab/pi3b-team02/ota/state` |
| `attributes` | ирмэг → үүл | 0 | **тийм** | `out` ✓ | `cnc302/shutis/mhts/lab/pi3b-team02/attributes` |
| `event` | ирмэг → үүл | 1 | үгүй | `out` ✓ | `cnc302/shutis/mhts/lab/pi3b-team02/event` |

> ⚠ `cmd/ack`, `ota/*`, `attributes`, `event` нь **Лаб 4–7-д** идэвхжинэ. Одоо агент зөвхөн `telemetry`, `health`, `status`, `anomaly`, `cmd`-г ашигладаг (`edge/agent/edge_agent.py::build_topics`). Схемд урьдчилан тодорхойлсон нь дараа нэмэхэд нэршил эвдрэхгүйн тулд.

---

## 3. Retained — аль нь, яагаад

| Сэдэв | Retained | Шалтгаан |
|---|---|---|
| `status` | **тийм** | LWT. Агент унахад брокер `{"online": false}` нийтэлнэ. Шинэ захиалагч холбогдмогц төхөөрөмжийн сүүлийн төлөвийг шууд авна — флотын 200 төхөөрөмжийн төлөвийг мэдэхийн тулд 200 мессеж хүлээх шаардлагагүй. |
| `bridge/state` | **тийм** | `notifications true` нь `1`/`0` гэж нийтэлдэг. Үүл дээр `mosquitto_sub -t '…/bridge/state' -C 1` гэхэд гүүрийн одоогийн төлөв шууд ирнэ. |
| `config` | **тийм** | Төхөөрөмж дахин асахад сүүлийн тохиргоог авна. Үүл тохиргоогоо илгээхээ мартсан ч ирмэг зөв ажиллана. |
| `attributes` | **тийм** | Фирмвер, загвар, байршил — ховор өөрчлөгдөнө, шинэ захиалагч шууд авах ёстой. |
| `ota/state` | **тийм** | `IDLE`/`DOWNLOADING`/`APPLIED`/`FAILED` — дараагийн OTA эхлэхээс өмнө сүүлийн төлөвийг мэдэх ёстой. |
| `telemetry`, `health`, `anomaly` | үгүй | Урсгал өгөгдөл. Retained болговол санах ойд хуучирсан нэг утга үлдэж, шинэ захиалагч худал өгөгдөл авна. |
| `cmd`, `ota/offer` | үгүй | Командыг дахин асаасан төхөөрөмж гүйцэтгэх ёсгүй — retained команд нь давхар гүйцэтгэл үүсгэнэ. |

---

## 4. Командын урсгал ба гүүрний нийцэл

### 4.1 Урсгал

```
        ┌──────────── үүл (EMQX, laptop) ────────────┐
        │  Dashboard / Lab 6 дүрэм / Lab 7 script     │
        └────────────────┬────────────────────────────┘
                         │ publish  cnc302/shutis/mhts/lab/+/cmd   QoS 1
                         ▼
        ┌──────────── гүүр (in) ──────────────────────┐
        │  cnc302/shutis/mhts/lab/+/cmd    in 1       │
        │  cnc302/shutis/mhts/lab/+/config in 1       │
        │  cnc302/shutis/mhts/lab/+/ota/#  in 1       │
        └────────────────┬────────────────────────────┘
                         ▼
        ┌──────────── ирмэг (Pi mosquitto) ───────────┐
        │  edge_agent  subscribe  …/cmd  QoS 1        │
        └────────────────┬────────────────────────────┘
                         │ publish  …/cmd/ack  QoS 1
                         ▼
                   гүүр (out) → үүл
```

**Хариулт хаанаас ирэх вэ:** `cmd/ack` — ижил `<device>` түвшинд, `out` дүрмээр үүл рүү явна. `cnc302/shutis/#` нь `cmd/ack`-ыг хамарна, тиймээс гүүрний `in` дүрэмд нэмэх шаардлагагүй.

**`config`-ийн хариу:** `status` дотор `config_version` талбар нэмэгдэнэ — тусад нэмэлт суваг нээхгүй.

### 4.2 Гүүрний дүрэмтэй тулгалт

| Гүүрний дүрэм | Юу дамжуулна | Схемд нийцэж байна уу |
|---|---|---|
| `topic cnc302/shutis/# out 1` | ирмэг → үүл бүх суваг | ✅ `telemetry`, `health`, `status`, `anomaly`, `bridge/state`, `cmd/ack`, `ota/state`, `event`, `attributes` |
| `topic cnc302/shutis/mhts/lab/+/cmd in 1` | үүл → ирмэг команд | ✅ |
| `topic cnc302/shutis/mhts/lab/+/config in 1` | үүл → ирмэг тохиргоо | ✅ |
| `topic cnc302/shutis/mhts/lab/+/ota/# in 1` | үүл → ирмэг OTA | ✅ `ota/offer`, `ota/chunk/N`, `ota/commit` |

**Гүүрний QoS 1:** гүүр нь `out 1` тул ирмэгийн QoS 0 мессежийг хүртэл QoS 1 болгож дамжуулна. Энэ нь «QoS 2 төгсгөл-төгсөх хадгалагдана» гэсэн үг **биш** — Хүснэгт 3.4-ийн `bridge` мөрийн тайлбарт үүнийг бичсэн.

---

## 5. Хориглосон хэв маяг

| Хэв маяг | Яагаад буруу | Хэрхэн засах |
|---|---|---|
| `cnc302/UB/Campus/Line 1/DEV-1/temp` | Том үсэг, зай, 5-р түвшин буруу, `temp` нь зөвшөөрөгдөөгүй суваг | `cnc302/shutis/mhts/line01/dev1/telemetry` |
| `sensors/room12/temperature` | Угтвар `cnc302` биш; шатлалгүй | `cnc302/shutis/mhts/line01/room12/telemetry` |
| `cnc302/ub/campus/line01/dev1/telemetry/raw` | 7 хэсэгтэй, гэхдээ `telemetry` нь нийлмэл суваг биш | `cnc302/shutis/mhts/line01/dev1/telemetry` |
| `…/bench` | `bench` нь `CHANNELS`-д байхгүй — хэмжилтийн түр зуурын сэдэв | Хэмжилтэд тусдаа угтвар: `bench/cnc302/…` эсвэл `CHANNELS`-д `bench` нэмэх (бид **тусдаа угтвар** сонгосон) |
| `cnc302/shutis/mhts/lab/#` нийтлэх | Нийтлэгдсэн сэдэвт `#`/`+` байж болохгүй (§4.7.1) | Тодорхой сэдэв бич |

---

## 6. `bench`-ийн шийдвэр

Алхам 3.4-ийн хэмжилтийн сэдэв `cnc302/shutis/mhts/lab/pi3b-team02/bench` нь `CHANNELS`-д байхгүй тул `--strict`-д **зөрчил** болно.

**Бидний сонголт: `bench`-ийг UNS-д оруулахгүй.**

| | Сонголт A: `CHANNELS`-д нэмэх | Сонголт B: тусдаа угтвар (**сонгосон**) |
|---|---|---|
| Хэмжилтийн сэдэв | `cnc302/…/pi3b-team02/bench` | `bench/cnc302/shutis/mhts/lab/pi3b-team02` |
| `--strict` | цэвэр болно | цэвэр болно |
| UNS-ийн утга | Хэмжилтийн түр зуурын сэдэв үйлдвэрийн namespace-д орно | UNS нь зөвхөн бодит өгөгдлийн суваг агуулна |
| Гүүр | `out` дүрмээр үүл рүү явна (хүсээгүй) | гүүрээр явахгүй (`cnc302/` угтваргүй) |
| Лаб 5 дахь нөлөө | InfluxDB-д хог бичнэ | цэвэр |

**Үндэслэл:** UNS бол **үйлдвэрлэлийн** өгөгдлийн гэрээ. Хэмжилтийн синтетик траффик тэр гэрээнд орох ёсгүй — эс бөгөөс Лаб 5-д InfluxDB-д 500×9 = 4500 хуурамч утга орж, Grafana самбарыг гажуудуулна. Тиймээс хэмжилтийг `bench/` тусдаа угтварт гаргасан.

**Одоогийн байдал:** Алхам 3.4-д `cnc302/…/bench` ашигласан (README-ийн заавар). `--strict`-д тэр сэдэв зөрчил болох нь **хүлээгдэж байсан** бөгөөд бид үүнийг зөв шийдвэр гэж тэмдэглэв. Лаб 4-өөс эхлэн `bench/` угтварт шилжинэ.

---

## 7. 10 жилийн дараа шинэ талбай нэмэхэд эвдрэх үү

**Эвдрэхгүй.** Шатлал нь талбайн тооноос хамааралгүй:

```
cnc302 / shutis      / mhts / lab      / pi3b-team02 / telemetry
cnc302 / shutis      / mhts / line02   / pi3b-team09 / telemetry
cnc302 / erdenet     / ubt  / line-A   / gw-01       / telemetry
cnc302 / erdenet     / ubt  / line-B   / gw-07       / telemetry
cnc302 / choir      / open / pit-01    / truck-14    / telemetry
```

Шинэ талбай нэмэхэд зөвхөн **утга** нэмэгдэнэ — **бүтэц** өөрчлөгдөхгүй. Шалгагч, гүүрний дүрэм, InfluxDB-ийн tag бүтэц бүгд ажилласаар байна.

**Ганц эрсдэл:** `CNC302` угтвар нь курсын тохиролцоо. Бодит үйлдвэрт компаний нэрээр солигдоно. Тэр үед `--prefix` параметр болон гүүрний дүрмийг л солиход хангалттай — бүтэц хэвээр.

**Хоёр дахь эрсдэл:** `<device>`-ийн тоо 10 жилд өснө (200 → 20 000). `telemetry` сэдвийн хэв маяг ижил тул `cnc302/+/+/+/+/telemetry` гэсэн нэг захиалгаар бүгдийг авч болно. `+` нь нэг түвшинг л орлуулдаг тул гүнзгийрэхгүй — энэ нь зөв.

---

## 8. Шалгагчийн гэрээ (CI)

```bash
$PY lab03/uns_tree.py --host localhost --seconds 20 --strict --prefix cnc302
echo "гарах код: $?"
```

| Нөхцөл | Гарах код | Утга |
|---|---|---|
| Бүх сэдэв схемд нийцэв | `0` | CI дамжина |
| Нэг ч зөрчил байхгүй, гэхдээ мессеж ирээгүй | `1` | Флот ажиллахгүй — CI-д ч мөн бүтэлгүй |
| Зөрчил байна | `1` | CI унана |

**Хэмжсэн үр дүн (Лаб 3, 2026-11-19):**

- Агентын ердийн урсгал: **207 сэдэв, 0 зөрчил, гарах код 0** ✅
- Гурван буруу сэдэв нэмсэн: **210 сэдэв, 3 зөрчил (1.4 %), гарах код 1** ✅

**CI-д оруулахын ашиг:** нэршлийн зөрчил production-д орохоос өмнө баригдана. 200 төхөөрөмжтэй флот дээр нэг буруу сэдэв нь InfluxDB-д хог бичнэ, Grafana самбар хоосон болно, debugging хэдэн цаг авна. 20 секундын шалгалт үүнийг таслан зогсооно.

**CI-д оруулахын эрсдэл:** шалгагчийн `CHANNELS` жагсаалт **хатуу кодлосон**. Шинэ суваг нэмэхэд (жишээ нь Лаб 6-д `prediction`) шалгагчийг шинэчлэхээ мартвал CI худал унана. Шийдэл: `CHANNELS`-ийг `uns-schema.txt` файлаас уншдаг болгож, схем бичигдсэн газар нэг л эх сурвалжтай болгох. Одоогийн код үүнийг хийхгүй — гараар синхрончлох ёстой.

---

## 9. Бүрэн жишээ — 12 сэдэв

```
cnc302/shutis/mhts/lab/pi3b-team02/telemetry
cnc302/shutis/mhts/lab/pi3b-team02/health
cnc302/shutis/mhts/lab/pi3b-team02/status
cnc302/shutis/mhts/lab/pi3b-team02/anomaly
cnc302/shutis/mhts/lab/pi3b-team02/bridge/state
cnc302/shutis/mhts/lab/pi3b-team02/attributes
cnc302/shutis/mhts/lab/pi3b-team02/event
cnc302/shutis/mhts/lab/pi3b-team02/cmd
cnc302/shutis/mhts/lab/pi3b-team02/cmd/ack
cnc302/shutis/mhts/lab/pi3b-team02/config
cnc302/shutis/mhts/lab/pi3b-team02/ota/offer
cnc302/shutis/mhts/lab/pi3b-team02/ota/state
```

Виртуал флотын жишээ (Лаб 5-д InfluxDB-д бичигдэнэ):

```
cnc302/shutis/mhts/line01/dev0000/telemetry
cnc302/shutis/mhts/line01/dev0000/status
cnc302/shutis/mhts/line02/dev0001/telemetry
cnc302/shutis/mhts/line03/dev0005/telemetry
```
