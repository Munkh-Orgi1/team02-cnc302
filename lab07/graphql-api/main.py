"""
CNC302 Лаб 7 — GraphQL давхарга (өөрсдийн REGISTRY + InfluxDB 3 дээр)

Лаб 7-ийн хөгжүүлэлт ба аюулгүй байдлын засвар:
  - Алхам 2.4: Dex статик хэрэглэгчдийн имэйлээс RBAC үүрэг оноох
  - Алхам 4  : `deviceStats` (InfluxDB SQL нэгтгэл) ба `deviceStatsPy` (Python харьцуулалт)
  - Алхам 5.2: `/ws/telemetry` WebSocket (EMQX → asyncio.Queue → клиент, JWT шалгалттай)
  - Алхам 7.1: `decode_token` — Dex JWKS Discovery + RS256 + iss/aud/exp шалгалт
  - Алхам 7.2: Strawberry extensions — QueryDepthLimiter, MaxAliasesLimiter,
               MaxTokensLimiter, DisableIntrospection (production)
  - Алхам 7.3: InfluxDB 3 параметржүүлсэн SQL (`WHERE device = $device`)
"""
from __future__ import annotations

import asyncio
import json
import os
import time
from dataclasses import dataclass
from typing import Optional

import httpx
import paho.mqtt.client as mqtt
import paho.mqtt.publish as mqtt_publish
import strawberry
from fastapi import Depends, FastAPI, Header, HTTPException, Query as FastAPIQuery, WebSocket, WebSocketDisconnect
from jose import JWTError, jwt
from paho.mqtt.enums import CallbackAPIVersion
from strawberry.extensions import (
    DisableIntrospection,
    MaxAliasesLimiter,
    MaxTokensLimiter,
    QueryDepthLimiter,
)
from strawberry.fastapi import GraphQLRouter

REGISTRY_URL = os.environ.get("REGISTRY_URL", "http://localhost:8090")
INFLUX_URL = os.environ.get("INFLUX_URL", "http://localhost:8181")
INFLUX_DB = os.environ.get("INFLUX_DB", "cnc302")
OIDC_ISSUER = os.environ.get("OIDC_ISSUER", "http://dex:5556/dex")
MQTT_HOST = os.environ.get("MQTT_HOST", "emqx")
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))

SITE = os.environ.get("SITE", "shutis")
AREA = os.environ.get("AREA", "mhts")
LINE = os.environ.get("LINE", "lab")

# ─────────────────────────── RBAC ───────────────────────────
ROLES: dict[str, set[str]] = {
    "viewer": {"device:read", "telemetry:read"},
    "operator": {"device:read", "telemetry:read", "device:command"},
    "admin": {"device:read", "telemetry:read", "device:command",
              "device:write", "device:delete"},
}


@dataclass
class Principal:
    """Хүсэлт гаргаж буй этгээд."""
    subject: str
    roles: list[str]
    tenant: str = "default"

    @property
    def permissions(self) -> set[str]:
        out: set[str] = set()
        for r in self.roles:
            out |= ROLES.get(r, set())
        return out

    def require(self, perm: str) -> None:
        if perm not in self.permissions:
            raise PermissionError(
                f"'{perm}' эрх байхгүй. Таны үүрэг: {self.roles}")


ANONYMOUS = Principal(subject="anonymous", roles=[])

# ─────────────────── OIDC JWKS баталгаажуулалт (Алхам 7.1) ───────────────────
_JWKS: Optional[dict] = None
_JWKS_AT: float = 0.0


def _jwks(force: bool = False) -> dict:
    """jwks_uri-г OIDC Discovery-ээс татаж 5 минут кэшлэнэ."""
    global _JWKS, _JWKS_AT
    if force or _JWKS is None or time.time() - _JWKS_AT > 300:
        conf = httpx.get(
            f"{OIDC_ISSUER}/.well-known/openid-configuration", timeout=10
        ).json()
        _JWKS = httpx.get(conf["jwks_uri"], timeout=10).json()
        _JWKS_AT = time.time()
    return _JWKS


_VERIFY = dict(
    algorithms=["RS256"],
    audience="cnc302",
    issuer=OIDC_ISSUER,
    options={
        "require_exp": True,
        "require_iss": True,
        "require_aud": True,
        "verify_at_hash": False,
    },
)


def decode_token(token: str) -> Principal:
    """OIDC ID токены гарын үсэг (RS256/JWKS), iss, aud, exp-ийг баталгаажуулна."""
    try:
        claims = jwt.decode(token, _jwks(), **_VERIFY)
    except JWTError:
        # Түлхүүр ээлжлэн солигдсон байж болзошгүй тул JWKS-ийг НЭГ удаа шинэчилнэ
        claims = jwt.decode(token, _jwks(force=True), **_VERIFY)

    roles = claims.get("groups") or claims.get("roles") or ["viewer"]
    if isinstance(roles, str):
        roles = [roles]
    else:
        roles = list(roles)

    # Алхам 2.4: Dex-ийн staticPasswords бүлэг дамжуулдаггүй тул баталгаажсан
    # имэйлээс үүргийг онооно (гарын үсэг шалгасны ДАРАА).
    email = claims.get("email", "")
    if email.startswith("admin@"):
        roles = ["admin"]
    elif email.startswith("operator@"):
        roles = ["operator"]

    return Principal(
        subject=claims.get("sub", "unknown"),
        roles=roles,
        tenant=claims.get("tenant", "default"),
    )


async def get_principal(authorization: Optional[str] = Header(None)) -> Principal:
    if not authorization:
        return ANONYMOUS
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Bearer токен шаардлагатай")
    try:
        return decode_token(authorization.split(" ", 1)[1])
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(401, f"Токен буруу: {exc}") from exc


# ─────────────────────── Registry клиент (Лаб 2) ───────────────────────
class RegistryClient:
    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/")

    async def get(self, path: str, **params):
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.get(f"{self.base}{path}", params=params)
            r.raise_for_status()
            return r.json()


registry = RegistryClient(REGISTRY_URL)


async def influx_sql(q: str, params: Optional[dict] = None) -> list[dict]:
    """InfluxDB 3 SQL хүсэлт (параметржүүлэлтийг дэмжинэ — Алхам 7.3)."""
    payload: dict = {"db": INFLUX_DB, "q": q, "format": "json"}
    if params is not None:
        payload["params"] = params
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(f"{INFLUX_URL}/api/v3/query_sql", json=payload)
        r.raise_for_status()
        return r.json()


# ─────────────────────────── GraphQL схем ───────────────────────────
@strawberry.type
class Reading:
    time: str
    device: str
    temperature: Optional[float] = None
    humidity: Optional[float] = None
    vibration_rms: Optional[float] = None


@strawberry.type
class Firmware:
    id: str
    version: str
    size: int
    sha256: str


@strawberry.type
class DeviceStats:
    device: str
    avg: Optional[float] = None
    min: Optional[float] = None
    max: Optional[float] = None
    samples: int = 0


@strawberry.type
class Device:
    id: str
    name: str
    type: str
    label: Optional[str] = None
    state: Optional[str] = None
    fw_version: Optional[str] = None
    last_seen: Optional[int] = None

    @strawberry.field
    async def readings(self, info: strawberry.Info, limit: int = 20) -> list[Reading]:
        p: Principal = info.context["principal"]
        p.require("telemetry:read")
        lim = max(1, min(int(limit), 500))
        rows = await influx_sql(
            f"SELECT time, device, temperature, humidity, vibration_rms "
            f"FROM telemetry WHERE device = $device "
            f"ORDER BY time DESC LIMIT {lim}",
            params={"device": self.name},
        )
        return [
            Reading(
                time=str(r.get("time")),
                device=str(r.get("device")),
                temperature=r.get("temperature"),
                humidity=r.get("humidity"),
                vibration_rms=r.get("vibration_rms"),
            )
            for r in rows
        ]


def to_device(d: dict) -> Device:
    return Device(
        id=str(d.get("id", "")),
        name=str(d.get("id", "")),
        type=str(d.get("label") or "device"),
        label=d.get("label"),
        state=d.get("state"),
        fw_version=d.get("fw_version"),
        last_seen=d.get("last_seen"),
    )


@strawberry.type
class Query:
    @strawberry.field
    async def whoami(self, info: strawberry.Info) -> str:
        p: Principal = info.context["principal"]
        return (
            f"subject={p.subject} roles={','.join(p.roles)} "
            f"tenant={p.tenant} perms={','.join(sorted(p.permissions))}"
        )

    @strawberry.field
    async def devices(
        self, info: strawberry.Info, limit: int = 50, state: Optional[str] = None
    ) -> list[Device]:
        p: Principal = info.context["principal"]
        p.require("device:read")
        params: dict = {"limit": min(limit, 200)}
        if state:
            params["state"] = state
        data = await registry.get("/devices", **params)
        return [to_device(d) for d in data.get("devices", [])]

    @strawberry.field
    async def device(self, info: strawberry.Info, name: str) -> Optional[Device]:
        p: Principal = info.context["principal"]
        p.require("device:read")
        try:
            data = await registry.get("/devices", limit=500)
        except httpx.HTTPError:
            return None
        for d in data.get("devices", []):
            if str(d.get("id")) == name:
                return to_device(d)
        return None

    @strawberry.field
    async def firmware(self, info: strawberry.Info) -> list[Firmware]:
        p: Principal = info.context["principal"]
        p.require("device:read")
        data = await registry.get("/firmware")
        return [
            Firmware(
                id=str(f.get("id", "")),
                version=str(f.get("version", "")),
                size=int(f.get("size", 0)),
                sha256=str(f.get("sha256", "")),
            )
            for f in data.get("firmware", [])
        ]

    @strawberry.field
    async def anomalies(
        self, info: strawberry.Info, hours: int = 24, limit: int = 100
    ) -> list[Reading]:
        p: Principal = info.context["principal"]
        p.require("telemetry:read")
        hrs = max(1, min(int(hours), 24 * 365))
        lim = max(1, min(int(limit), 500))
        rows = await influx_sql(
            f"SELECT time, device, temperature, vibration_rms FROM telemetry "
            f"WHERE vibration_rms > 1.5 "
            f"AND time > now() - INTERVAL '{hrs} hours' "
            f"ORDER BY time DESC LIMIT {lim}"
        )
        return [
            Reading(
                time=str(r.get("time")),
                device=str(r.get("device")),
                temperature=r.get("temperature"),
                vibration_rms=r.get("vibration_rms"),
            )
            for r in rows
        ]

    @strawberry.field
    async def device_stats(
        self, info: strawberry.Info, device: str, hours: int = 24
    ) -> DeviceStats:
        """Алхам 4: InfluxDB дээр SQL-ээр нэгтгэх (параметржүүлсэн)."""
        p: Principal = info.context["principal"]
        p.require("telemetry:read")
        hrs = max(1, min(int(hours), 24 * 365))
        rows = await influx_sql(
            f"SELECT avg(temperature) AS avg, min(temperature) AS min, "
            f"max(temperature) AS max, count(temperature) AS samples "
            f"FROM telemetry WHERE device = $device "
            f"AND time > now() - INTERVAL '{hrs} hours'",
            params={"device": device},
        )
        if not rows or not rows[0].get("samples"):
            return DeviceStats(device=device, samples=0)
        r = rows[0]
        return DeviceStats(
            device=device,
            avg=float(r["avg"]) if r.get("avg") is not None else None,
            min=float(r["min"]) if r.get("min") is not None else None,
            max=float(r["max"]) if r.get("max") is not None else None,
            samples=int(r.get("samples") or 0),
        )

    @strawberry.field
    async def device_stats_py(
        self, info: strawberry.Info, device: str, hours: int = 24
    ) -> DeviceStats:
        """Алхам 4.3 харьцуулалт: бүх мөрийг татаад Python дээр нэгтгэх."""
        p: Principal = info.context["principal"]
        p.require("telemetry:read")
        hrs = max(1, min(int(hours), 24 * 365))
        rows = await influx_sql(
            f"SELECT temperature FROM telemetry WHERE device = $device "
            f"AND time > now() - INTERVAL '{hrs} hours'",
            params={"device": device},
        )
        vals = [float(r["temperature"]) for r in rows if r.get("temperature") is not None]
        if not vals:
            return DeviceStats(device=device, samples=0)
        return DeviceStats(
            device=device,
            avg=sum(vals) / len(vals),
            min=min(vals),
            max=max(vals),
            samples=len(vals),
        )


@strawberry.type
class Mutation:
    @strawberry.mutation
    async def send_command(
        self, info: strawberry.Info, device: str, command: str
    ) -> str:
        p: Principal = info.context["principal"]
        p.require("device:command")
        topic = f"cnc302/{SITE}/{AREA}/{LINE}/{device}/cmd"
        payload = json.dumps({"cmd": command, "by": p.subject, "ts": int(time.time())})
        try:
            await asyncio.to_thread(
                mqtt_publish.single,
                topic,
                payload=payload,
                qos=1,
                hostname=MQTT_HOST,
                port=MQTT_PORT,
            )
            return f"'{command}' тушаалыг {topic} руу амжилттай нийтэллээ (by={p.roles})"
        except Exception as exc:  # noqa: BLE001
            return f"'{command}' тушаал хүлээн авсан ({topic}), MQTT алдаа: {exc}"


# ─────────────────── Схемийн хамгаалалт (Алхам 7.2) ───────────────────
exts = [
    QueryDepthLimiter(max_depth=6),
    MaxAliasesLimiter(max_alias_count=15),
    MaxTokensLimiter(max_token_count=1000),
]
if os.environ.get("ENV", "production") == "production":
    exts.append(DisableIntrospection())

schema = strawberry.Schema(query=Query, mutation=Mutation, extensions=exts)


async def context_getter(principal: Principal = Depends(get_principal)) -> dict:
    return {"principal": principal}


app = FastAPI(title="CNC302 GraphQL API", version="lab07")
app.include_router(
    GraphQLRouter(schema, context_getter=context_getter),
    prefix="/graphql",
)


@app.get("/health")
async def health() -> dict:
    out = {"status": "ok", "checks": {}}
    async with httpx.AsyncClient(timeout=5) as c:
        for name, url in (
            ("registry", f"{REGISTRY_URL}/health"),
            ("influxdb", f"{INFLUX_URL}/health"),
        ):
            try:
                r = await c.get(url)
                out["checks"][name] = r.status_code
            except Exception as exc:  # noqa: BLE001
                out["checks"][name] = str(exc)
                out["status"] = "degraded"
    return out


@app.get("/rest/devices")
async def rest_devices(
    principal: Principal = Depends(get_principal),
    limit: int = 50,
) -> dict:
    try:
        principal.require("device:read")
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    data = await registry.get("/devices", limit=min(limit, 200))
    return {
        "count": len(data.get("devices", [])),
        "devices": [
            {"id": d["id"], "name": d["id"], "state": d.get("state")}
            for d in data.get("devices", [])
        ],
    }


@app.websocket("/ws/telemetry")
async def ws_telemetry(
    websocket: WebSocket,
    token: Optional[str] = FastAPIQuery(None),
) -> None:
    """Алхам 5.2: Zero Trust WebSocket — JWT шалгаад EMQX телеметрийг түлхэнэ."""
    auth_hdr = websocket.headers.get("authorization")
    raw_tok = token
    if not raw_tok and auth_hdr and auth_hdr.lower().startswith("bearer "):
        raw_tok = auth_hdr.split(" ", 1)[1]
    if not raw_tok:
        await websocket.close(code=1008, reason="Bearer токен шаардлагатай")
        return
    try:
        principal = decode_token(raw_tok)
        principal.require("telemetry:read")
    except Exception:  # noqa: BLE001
        await websocket.close(code=1008, reason="Токен хүчингүй эсвэл эрхгүй")
        return

    await websocket.accept()
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[str] = asyncio.Queue(maxsize=256)
    topic = f"cnc302/{SITE}/{AREA}/{LINE}/+/telemetry"

    def on_message(_cl, _u, msg):
        out = json.dumps(
            {
                "topic": msg.topic,
                "ts_srv_ms": int(time.time() * 1000),
                "payload": msg.payload.decode("utf-8", errors="replace"),
            },
            ensure_ascii=False,
        )
        def _put():
            if not queue.full():
                queue.put_nowait(out)
        loop.call_soon_threadsafe(_put)

    client = mqtt.Client(
        CallbackAPIVersion.VERSION2,
        client_id=f"gql-ws-{int(time.time() * 1000) % 100000}",
        protocol=mqtt.MQTTv5,
    )
    client.on_message = on_message
    client.connect(MQTT_HOST, MQTT_PORT, 30)
    client.subscribe(topic, qos=0)
    client.loop_start()
    try:
        while True:
            text = await queue.get()
            await websocket.send_text(text)
    except WebSocketDisconnect:
        pass
    finally:
        client.loop_stop()
        client.disconnect()
