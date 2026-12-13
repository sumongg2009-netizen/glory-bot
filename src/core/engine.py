import asyncio
import json
import os
import random
import socket
import ssl
import struct
import time
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import aiohttp
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

from src.paths import (
    ACCOUNTS_FILE, TOKEN_CACHE_FILE, DEVICES_FILE,
    GLORY_FILE, CLAN_HISTORY_FILE, TEAMS_DIR,
)

AES_KEY = bytes([89, 103, 38, 116, 99, 37, 68, 69, 117, 104, 54, 37, 90, 99, 94, 56])
AES_IV = bytes([54, 111, 121, 90, 68, 114, 50, 50, 69, 51, 121, 99, 104, 106, 77, 37])
HEX_KEY = "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3"

REGION_LANG = {
    "BD": "bn", "IND": "hi", "PK": "ur", "SG": "en", "ID": "id",
    "ME": "ar", "TH": "th", "VN": "vi", "BR": "pt", "US": "en", "NA": "en",
}

MAX_MATCH_DURATION = 1500
MATCH_IDLE_TIMEOUT = 22.0
BR_MODE_ID = 1
BR_MAP_ID = 1

class BotState:
    def __init__(self):
        self.accounts: Dict[str, dict] = {}
        self.workers: Dict[str, asyncio.Task] = {}
        self.logs: List[dict] = []
        self.total_glory = 0
        self.total_matches = 0
        self.start_time = time.time()
        self.paused: set = set()
        self.creating = False
        self.create_meta: Dict[str, Any] = {
            "active": False, "done": 0, "total": 0,
            "stage": "Idle", "region": "", "clan_id": "",
        }

    def log(self, msg: str, level: str = "info"):
        t = datetime.now().strftime("%H:%M:%S")
        self.logs.append({"t": time.time(), "time": t, "msg": str(msg), "level": level})
        if len(self.logs) > 500:
            self.logs = self.logs[-500:]
        print(f"[{t}] [{level.upper()}] {msg}", flush=True)

    def update_status(self, uid, status):
        if uid in self.accounts:
            self.accounts[uid]["status"] = status
            self.accounts[uid]["updated_at"] = time.time()

    def is_paused(self, uid) -> bool:
        return str(uid) in self.paused

state = BotState()

def _load_json(path, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default

def _save_json(path, data):
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, default=str)
        os.replace(tmp, path)
    except Exception:
        pass

def load_glory() -> int:
    return int(_load_json(GLORY_FILE, {}).get("glory", 0))

def save_glory(n: int):
    _save_json(GLORY_FILE, {"glory": n, "updated_at": datetime.now().isoformat()})

def add_glory(n: int = 1):
    cur = load_glory()
    save_glory(cur + n)
    state.total_glory = cur + n
    return cur + n

def get_device(uid: str) -> dict:
    devs = _load_json(DEVICES_FILE, {})
    k = str(uid)
    if k in devs and isinstance(devs[k], dict):
        return devs[k]
    dev = {
        "unique_device_id": f"Google|{uuid.uuid4()}",
        "client_ip": random.choice([
            f"103.{random.randint(4,15)}.{random.randint(0,255)}.{random.randint(1,254)}",
            f"202.{random.randint(134,140)}.{random.randint(0,255)}.{random.randint(1,254)}",
        ]),
        "brand": "samsung", "model": "samsung SM-E135F",
        "gpu_renderer": "Mali-G52",
        "system_software": "Android OS 14 / API-34 (UP1A.231005.007/E135FXXSEEZE2)",
    }
    devs[k] = dev
    _save_json(DEVICES_FILE, devs)
    return dev

def _load_token_cache() -> dict:
    return _load_json(TOKEN_CACHE_FILE, {})

def _save_token_cache(cache: dict):
    _save_json(TOKEN_CACHE_FILE, cache)

def cache_get(uid: str) -> Optional[dict]:
    return _load_token_cache().get(str(uid))

def cache_set(uid: str, data: dict):
    c = _load_token_cache()
    c[str(uid)] = {**data, "cached_at": time.time()}
    _save_token_cache(c)

def cache_invalidate(uid: str):
    c = _load_token_cache()
    if str(uid) in c:
        del c[str(uid)]
        _save_token_cache(c)

async def resolve_host(hostname: str) -> str:
    try:
        socket.inet_aton(hostname)
        return hostname
    except OSError:
        pass
    try:
        loop = asyncio.get_running_loop()
        info = await asyncio.wait_for(
            loop.getaddrinfo(hostname, None, family=socket.AF_INET), timeout=2.5
        )
        if info:
            return info[0][4][0]
    except Exception:
        pass
    return hostname

def _encode_varint(n: int) -> bytes:
    if n < 0:
        return b""
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            break
    return bytes(out)

def _clan_join_payload(clan_id: str) -> bytes:
    raw = _encode_varint(0x08) + _encode_varint(int(clan_id))
    return AES.new(AES_KEY, AES.MODE_CBC, AES_IV).encrypt(pad(raw, 16))

async def join_clan(jwt_token: str, clan_id: str, region="BD", server_url=None) -> Tuple[bool, str]:
    if not jwt_token:
        return False, "No jwt"
    base = (server_url or "https://clientbp.ppmainecoonghj.com").rstrip("/")
    url = f"{base}/RequestJoinClan"
    host = base.replace("https://", "").replace("http://", "").split("/")[0]
    try:
        payload = _clan_join_payload(clan_id)
        hdrs = {
            "Authorization": f"Bearer {jwt_token}",
            "X-Unity-Version": "2018.4.12f1",
            "X-GA": "v1 1",
            "ReleaseVersion": "OB55",
            "Content-Type": "application/octet-stream",
            "Host": host,
        }
        conn = aiohttp.TCPConnector(family=socket.AF_INET, ssl=False)
        async with aiohttp.ClientSession(connector=conn, timeout=aiohttp.ClientTimeout(total=12)) as s:
            async with s.post(url, headers=hdrs, data=payload) as r:
                if r.status == 200:
                    state.log(f"[CLAN] Join request sent for {clan_id} ({region})", "success")
                    return True, ""
                return False, (await r.text())[:100]
    except Exception as e:
        return False, str(e)

async def login_account(uid: str, password: str, region: str = "BD") -> Optional[dict]:
    cached = cache_get(uid)
    if cached:
        return cached

    region = region.upper()
    grant_hdrs = {
        "Host": "100067.connect.garena.com",
        "User-Agent": "Dalvik/2.1.0 (Linux; U; Android 12; SM-G998B)",
        "Content-Type": "application/x-www-form-urlencoded",
    }
    grant_data = {
        "uid": str(uid), "password": password,
        "response_type": "token", "client_type": "2",
        "client_secret": HEX_KEY, "client_id": "100067",
    }
    conn = aiohttp.TCPConnector(family=socket.AF_INET, ssl=False)
    async with aiohttp.ClientSession(connector=conn, timeout=aiohttp.ClientTimeout(total=15)) as s:
        for _ in range(4):
            try:
                async with s.post(
                    "https://100067.connect.garena.com/oauth/guest/token/grant",
                    headers=grant_hdrs, data=grant_data
                ) as r:
                    if r.status == 403:
                        return "BANNED"
                    if r.status != 200:
                        await asyncio.sleep(0.5)
                        continue
                    rj = await r.json()
                    open_id = rj.get("open_id")
                    access_token = rj.get("access_token")
                    if not (open_id and access_token):
                        return None
                    break
            except Exception:
                await asyncio.sleep(0.5)
        else:
            return None

    dev = get_device(uid)
    from src.core.guest_generator import build_login_and_data_payloads
    release_v = "OB55"
    game_version = "1.134.21"
    login_url = "https://loginbp.ppmainecoonghj.com/"
    lang = REGION_LANG.get(region, "en")

    major_payload, login_payload = build_login_and_data_payloads(
        access_token, open_id, 4, game_version, lang, region,
        client_ip=dev["client_ip"], device_id=dev["unique_device_id"],
        device_profile=dev,
    )

    major_hdrs = {
        "Host": "loginbp.ppmainecoonghj.com",
        "Content-Type": "application/x-www-form-urlencoded",
        "ReleaseVersion": release_v,
        "Authorization": "Bearer ",
        "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
        "X-GA": "v1 1",
        "X-GA-SV": str(int(time.time())),
        "X-Unity-Version": "2018.4.12f1",
    }
    async with aiohttp.ClientSession(connector=conn, timeout=aiohttp.ClientTimeout(total=12)) as s:
        try:
            async with s.post(f"{login_url.rstrip('/')}/MajorLogin",
                              headers=major_hdrs, data=major_payload) as r:
                if r.status != 200:
                    return None
                body = await r.read()
        except Exception:
            return None

    from src.core.proto_dec import decode_protobuf_dict
    res = None
    for off in [0, 64, 48, 32, 16, 8]:
        if off >= len(body):
            continue
        cand = decode_protobuf_dict(body[off:])
        if cand and "8" in cand:
            res = cand
            break
    if not res:
        return None

    jwt_token = (res.get("8") or {}).get("data")
    server_url = (res.get("10") or {}).get("data") or "https://clientbp.ppmainecoonghj.com"
    account_id = (res.get("1") or {}).get("data") or uid
    server_time = (res.get("21") or {}).get("data") or int(time.time())

    if not jwt_token:
        return None

    getdata_hdrs = dict(major_hdrs)
    getdata_hdrs["Authorization"] = f"Bearer {jwt_token}"
    getdata_hdrs["Host"] = server_url.replace("https://", "").replace("http://", "").split("/")[0]
    async with aiohttp.ClientSession(connector=conn, timeout=aiohttp.ClientTimeout(total=10)) as s:
        try:
            async with s.post(f"{server_url.rstrip('/')}/GetLoginData",
                              headers=getdata_hdrs, data=login_payload) as r:
                ld = None
                if r.status == 200:
                    ld_body = await r.read()
                    for off in [0, 64, 48, 32, 16]:
                        if off >= len(ld_body):
                            continue
                        cand = decode_protobuf_dict(ld_body[off:])
                        if cand:
                            ld = cand
                            break
        except Exception:
            ld = None

    nickname = "r4advai_" + str(uid)[-4:]
    func_addrs = "202.81.106.94:39699"
    info_addrs = "202.81.106.13:39801"
    if ld:
        nickname = (ld.get("4") or {}).get("data") or nickname
        func_addrs = (ld.get("14") or {}).get("data") or func_addrs
        info_addrs = (ld.get("32") or {}).get("data") or info_addrs

    acc = {
        "uid": str(uid), "password": password, "account_id": str(account_id),
        "nickname": nickname, "region": region,
        "token": jwt_token, "server_url": server_url,
        "functional_addrs": func_addrs,
        "informational_addrs": info_addrs,
        "access_token": access_token, "server_time": int(server_time),
    }
    cache_set(uid, acc)
    return acc

async def account_worker(uid: str, password: str, region="BD", clan_id="", group_id="default"):
    uid = str(uid)
    try:
        state.update_status(uid, "CONNECTING")
        state.log(f"[LOGIN] {uid} ({region})", "info")
        acc = await login_account(uid, password, region)
        if acc == "BANNED":
            state.update_status(uid, "BANNED")
            return
        if not acc:
            state.update_status(uid, "LOGIN_FAIL")
            state.log(f"[LOGIN] failed {uid}", "error")
            return

        state.log(f"[OK] {uid} → {acc['nickname']}", "success")
        state.update_status(uid, "ONLINE")

        if clan_id:
            await join_clan(acc["token"], clan_id, region, acc["server_url"])

        addrs = acc.get("functional_addrs") or "202.81.106.94:39699"
        host, port_s = addrs.split(":", 1)
        port = int(port_s)
        rip = await resolve_host(host)

        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(rip, port, family=socket.AF_INET),
                timeout=8.0
            )
        except Exception as e:
            state.log(f"[TCP] connect fail {uid}: {e}", "error")
            return

        uid_hex = f"{int(acc['account_id']):016x}"
        ts_hex = f"{int(acc['server_time']):08x}"
        enc = AES.new(AES_KEY, AES.MODE_CBC, AES_IV).encrypt(
            pad(acc["token"].encode(), 16)
        ).hex()
        enc_len = f"{len(enc)//2:08x}"
        reg = region.upper()
        pfx = "7219" if reg in ("BD", "ID") else ("7214" if reg == "IND" else "7215")
        startup = bytes.fromhex(f"{pfx}{uid_hex}{ts_hex}00000000{enc_len}{enc}")
        writer.write(startup)
        await writer.drain()
        writer.write(bytes.fromhex("0219" if reg in ("BD","ID") else "0214" if reg=="IND" else "0215"))
        await writer.drain()
        state.log(f"[GATEWAY] connected {uid} → {rip}:{port}", "success")

        buf = bytearray()
        while not state.is_paused(uid):
            try:
                chunk = await asyncio.wait_for(reader.read(4096), timeout=1.0)
                if not chunk:
                    break
                buf.extend(chunk)
                while len(buf) >= 5:
                    if buf[1] == 0 and len(buf) >= 5:
                        flen = int.from_bytes(buf[2:5], "big")
                        total = 5 + flen
                        if 0 < flen <= 65536 and len(buf) >= total:
                            frame = bytes(buf[:total])
                            del buf[:total]
                            await handle_frame(frame, acc, uid, region, group_id)
                            continue
                    break
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                state.log(f"[READ] {uid}: {e}", "error")
                break

        try:
            writer.close()
            await writer.wait_closed()
        except Exception:
            pass
        state.update_status(uid, "OFFLINE")

    except Exception as e:
        state.log(f"[WORKER] {uid}: {e}", "error")
        state.update_status(uid, "ERROR")

async def handle_frame(frame: bytes, acc: dict, uid: str, region: str, group_id: str):
    if frame.startswith(b"\x03\x00") and len(frame) >= 150:
        state.log(f"[MATCH] found for {uid}", "success")
        add_glory(1)
        state.total_matches += 1

async def account_loop(uid, password, region="BD", clan_id="", group_id="default"):
    state.workers[str(uid)] = asyncio.current_task()
    while True:
        try:
            await account_worker(uid, password, region, clan_id, group_id)
            await asyncio.sleep(1.5)
        except asyncio.CancelledError:
            state.update_status(uid, "OFFLINE")
            break
        except Exception as e:
            state.log(f"[LOOP] {uid}: {e}", "error")
            await asyncio.sleep(2)

async def create_squad(region: str, clan_id: str, count: int = 4):
    state.creating = True
    state.create_meta = {
        "active": True, "done": 0, "total": count,
        "stage": f"Generating {count} accounts for {region}...",
        "region": region, "clan_id": clan_id,
    }
    try:
        from src.core.guest_generator import AccountGenerator
        loop = asyncio.get_running_loop()

        def cb(msg):
            state.log(msg, "info")

        accounts = await loop.run_in_executor(
            None,
            lambda: AccountGenerator.generate_batch(
                count=count, region=region, prefix="r4advai",
                active_mode=True, callback=cb,
            )
        )
        state.create_meta["done"] = len(accounts)
        state.log(f"[GEN] {len(accounts)}/{count} accounts ready", "success")

        gid = clan_id or f"grp_{int(time.time())}"
        team_file = os.path.join(TEAMS_DIR, f"group_{gid}.json")
        _save_json(team_file, {
            "clan_id": clan_id, "region": region, "group_id": gid,
            "created_at": time.time(), "accounts": accounts,
        })

        for a in accounts:
            uid = str(a["uid"])
            state.accounts[uid] = {
                "uid": uid, "nickname": a.get("name", uid), "region": region,
                "status": "CONNECTING", "clan_id": clan_id, "updated_at": time.time(),
            }
            task = asyncio.create_task(account_loop(
                uid, a["password"], region, clan_id, gid
            ))
            state.workers[uid] = task
        state.log(f"[LAUNCH] {len(accounts)} bots started", "success")
    except Exception as e:
        state.log(f"[SQUAD] {e}", "error")
    finally:
        state.creating = False
        state.create_meta["active"] = False

def cancel_worker(uid):
    uid = str(uid)
    if uid in state.workers:
        try:
            state.workers[uid].cancel()
        except Exception:
            pass
        state.workers.pop(uid, None)
    state.accounts.pop(uid, None)
    cache_invalidate(uid)
