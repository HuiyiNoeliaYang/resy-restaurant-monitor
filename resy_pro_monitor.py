import asyncio
import httpx
import random
import logging
import os
import time
import re
import pytz
from datetime import datetime, time as pytime
from typing import List, Optional, Tuple, Dict
from collections import OrderedDict

# --- 工程化配置与强类型校验 ---
class Config:
    RESY_API_KEY = os.getenv("RESY_API_KEY")
    RESY_AUTH_TOKEN = os.getenv("RESY_AUTH_TOKEN")
    TG_TOKEN = os.getenv("TG_TOKEN")
    TG_CHAT_ID = os.getenv("TG_CHAT_ID")
    
    # --- 关键修复：URL 路由匹配 ---
    # 纽约地区的餐厅通常对应 "new-york-ny"
    CITY_SLUG = "new-york-ny"
    # Artesano 的 Slug 是 "artesano"；4 Charles 的正式 Slug 是 "4-charles-prime-rib"
    VENUE_SLUG = "4-charles-prime-rib"  
    # 餐厅数字 ID：用于 API 请求
    VENUE_ID = 834  
    
    TARGET_DATES = ["2025-12-30", "2025-12-31","2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04", "2026-01-05", "2026-01-06"]
    TIME_WINDOW_STR = ("11:30", "22:30")
    POLL_INTERVAL = (45, 90)
    NOTIFY_COOLDOWN = 600
    HISTORY_MAX_SIZE = 500  
    
    NY_TZ = pytz.timezone("America/New_York")
    SLEEP_WINDOW_STR = ("02:00", "07:00")
    BLACKOUT_WINDOWS_STR = [("08:58", "09:15")]

    @staticmethod
    def parse_time(t_str: str) -> pytime:
        match = re.search(r'(\d{2}:\d{2}(?::\d{2})?)', t_str)
        if not match: raise ValueError(f"Time format error: {t_str}")
        t_val = match.group(1)
        fmt = "%H:%M:%S" if t_val.count(':') == 2 else "%H:%M"
        return datetime.strptime(t_val, fmt).time()

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')

class ResyMonitorV7:
    def __init__(self):
        self.window_start = Config.parse_time(Config.TIME_WINDOW_STR[0])
        self.window_end = Config.parse_time(Config.TIME_WINDOW_STR[1])
        self.sleep_range = (Config.parse_time(Config.SLEEP_WINDOW_STR[0]), 
                            Config.parse_time(Config.SLEEP_WINDOW_STR[1]))
        self.blackouts = [(Config.parse_time(b[0]), Config.parse_time(b[1])) 
                          for b in Config.BLACKOUT_WINDOWS_STR]
        
        self.history = OrderedDict() 
        self._validate_credentials()

    def _validate_credentials(self):
        if not all([Config.RESY_API_KEY, Config.RESY_AUTH_TOKEN, Config.TG_TOKEN, Config.TG_CHAT_ID]):
            raise SystemExit("Environment variables missing!")

    def _is_time_in_range(self, t: pytime, start: pytime, end: pytime) -> bool:
        if start <= end:
            return start <= t <= end
        return t >= start or t <= end

    def _update_lru_history(self, key: tuple):
        self.history[key] = time.time()
        self.history.move_to_end(key, last=True) 
        if len(self.history) > Config.HISTORY_MAX_SIZE:
            self.history.popitem(last=False)

    async def _send_tg(self, client: httpx.AsyncClient, text: str):
        url = f"https://api.telegram.org/bot{Config.TG_TOKEN}/sendMessage"
        payload = {
            "chat_id": Config.TG_CHAT_ID, 
            "text": text,
            "parse_mode": "Markdown",
            "disable_web_page_preview": False 
        }
        try:
            resp = await client.post(url, json=payload, timeout=10)
            if resp.status_code != 200:
                logging.error(f"TG HTTP Error: {resp.status_code}")
        except Exception as e:
            logging.error(f"TG Network Failure: {e}")

    async def fetch_slots(self, client: httpx.AsyncClient, date: str) -> Optional[dict]:
        url = "https://api.resy.com/4/find"
        headers = {
            "Authorization": f'ResyAPI api_key="{Config.RESY_API_KEY}"',
            "X-Resy-Auth-Token": Config.RESY_AUTH_TOKEN,
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Chrome/121.0.0.0 Safari/537.36",
        }
        params = {"lat": 40.735, "long": -74.001, "day": date, "party_size": 2, "venue_id": Config.VENUE_ID}

        try:
            resp = await client.get(url, headers=headers, params=params, timeout=12)
            if resp.status_code == 429:
                await asyncio.sleep(60)
                return None
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            logging.error(f"Fetch Error [{date}]: {type(e).__name__}")
            return None

    def process_slots(self, data: dict, date: str) -> List[str]:
        try:
            raw_slots = data['results']['venues'][0]['slots']
        except (KeyError, IndexError, TypeError): return []

        now_ts = time.time()
        matches = []
        for s in raw_slots:
            time_str = s.get('date', {}).get('start', "").split(' ')[-1]
            try:
                slot_time = Config.parse_time(time_str)
            except ValueError: continue
            
            if self._is_time_in_range(slot_time, self.window_start, self.window_end):
                seating = s.get('config', {}).get('type', 'Unknown')
                key = (date, time_str, seating)
                
                if key not in self.history or (now_ts - self.history[key] > Config.NOTIFY_COOLDOWN):
                    matches.append(f"{time_str} [{seating}]")
                    self._update_lru_history(key)
                elif key in self.history:
                    self.history.move_to_end(key, last=True)
        return list(OrderedDict.fromkeys(matches))

    async def run(self):
        logging.info(f"Monitor Started. Target: {Config.CITY_SLUG}/{Config.VENUE_SLUG}")
        limits = httpx.Limits(max_connections=10, max_keepalive_connections=5)
        
        async with httpx.AsyncClient(http2=True, limits=limits) as resy_client, \
                   httpx.AsyncClient(limits=limits) as tg_client:
            
            while True:
                now_ny = datetime.now(Config.NY_TZ).time()
                if self._is_time_in_range(now_ny, *self.sleep_range) or any(self._is_time_in_range(now_ny, b[0], b[1]) for b in self.blackouts):
                    await asyncio.sleep(300)
                    continue

                start_loop = time.time()
                for date in Config.TARGET_DATES:
                    data = await self.fetch_slots(resy_client, date)
                    if data:
                        found = self.process_slots(data, date)
                        if found:
                            # --- 关键逻辑：构建完整的城市+餐厅路径 ---
                            resy_link = f"https://resy.com/cities/{Config.CITY_SLUG}/venues/{Config.VENUE_SLUG}?date={date}&seats=2"
                            
                            alert = (
                                f"🎯 *Restaurant Found!*\n"
                                f"📅 Date: `{date}`\n"
                                f"🍴 Slots: `{', '.join(found)}`\n\n"
                                f"🔗 [Click Here to Reserve]({resy_link})"
                            )
                            await self._send_tg(tg_client, alert)
                    await asyncio.sleep(random.uniform(2, 4))

                elapsed = time.time() - start_loop
                actual_sleep = max(10, random.randint(*Config.POLL_INTERVAL) - elapsed)
                await asyncio.sleep(actual_sleep)

if __name__ == "__main__":
    try:
        asyncio.run(ResyMonitorV7().run())
    except KeyboardInterrupt:
        logging.info("Stopped.")