"""背景爬蟲執行緒。

執行緒安全原則（重要）：

* 本執行緒 **完全不會** 操作任何 tkinter widget，只透過 ``bridge.post()``
  送出事件，由主執行緒的 ``after()`` 迴圈更新介面。
* 讀寫設定一律透過 ``ConfigStore``（內含 RLock），讀取使用 deep copy。
"""

from __future__ import annotations

import random
import threading
import time
from typing import Callable, Dict, List, Optional, Set, Tuple

from .config_store import ConfigStore
from .dedupe import NotifyDedupe
from .filters import evaluate_listing
from .models import AppConfig, ItemEntry, Listing, listing_page_url, listing_ssr_url
from .notifiers import Notifier, format_telegram_message
from .ssr_parser import PAGE_SIZE, PageResult, SSRParseError, parse_listings_json, parse_ssr_page
from .steam_client import SteamClient, SteamCooldownError, SteamError

# Steam 列表依「價格（由低至高）」排序，但含手續費的顯示價有少量逆序（實測約 2.4%），
# 因此整頁最低價超過上限一段餘裕後才停止翻頁。
EARLY_STOP_MARGIN = 1.10


class CrawlerWorker(threading.Thread):
    """掃描所有啟用中的物品，比對條件後發送通知。"""

    def __init__(
        self,
        store: ConfigStore,
        bridge,
        notifier: Notifier,
        file_log: Optional[Callable[[str], None]] = None,
    ):
        super().__init__(daemon=True, name="naraka-crawler")
        self._store = store
        self._bridge = bridge
        self._notifier = notifier
        self._file_log = file_log
        self._stop = threading.Event()
        self._once = threading.Event()
        self._dedupe = NotifyDedupe()
        # Telegram 失敗而等待重試的掛單：桌面通知只在第一次嘗試時顯示，避免每輪洗版
        self._toasted: Set[Tuple[str, str, float]] = set()
        self._client = SteamClient(log=self._log, stop_event=self._stop)

    # ── 控制 ────────────────────────────────────────────────────
    def stop(self) -> None:
        self._stop.set()

    def scan_once(self) -> None:
        self._once.set()

    @property
    def stopping(self) -> bool:
        return self._stop.is_set()

    # ── 主迴圈 ──────────────────────────────────────────────────
    def run(self) -> None:
        self._log("info", "爬蟲啟動")
        self._bridge.post("status", running=True)
        while not self._stop.is_set():
            cfg = self._store.snapshot()
            self._dedupe.load(cfg.notified)
            hits = 0
            try:
                hits = self._cycle(cfg)
            except SteamCooldownError as exc:
                self._log("warn", f"{exc}；暫停期間不送出請求")
                self._post_cooldown()
            except SteamError as exc:
                self._log("error", f"Steam 錯誤：{exc}")
            except Exception as exc:  # 任何單輪錯誤都不能讓執行緒死掉
                self._log("error", f"未預期錯誤：{exc!r}")

            if self._once.is_set():
                self._once.clear()
                self._log("info", "單次掃描完成")
                self._bridge.post("cycle_done", hits=hits, next_at=None)
                break

            delay = random.uniform(
                cfg.crawler.interval_min_sec, cfg.crawler.interval_max_sec
            )
            # 暫停期尚未結束時，把等待時間拉到結束之後，避免整輪只換來錯誤
            cooldown = self._client.cooldown_remaining
            if cooldown > 0:
                delay = max(delay, float(cooldown) + 1.0)
            self._log("info", f"等待 {delay:.0f} 秒後進行下一次掃描…")
            self._bridge.post("cycle_done", hits=hits, next_at=time.time() + delay)
            if self._stop.wait(delay):
                break

        self._log("info", "爬蟲已停止")
        self._bridge.post("status", running=False, next_at=None)

    # ── 單輪掃描 ────────────────────────────────────────────────
    def _cycle(self, cfg: AppConfig) -> int:
        items = [i for i in cfg.items if i.enabled and i.hash_name]
        if not items:
            self._log("warn", "沒有啟用中的監控物品，請先於「監控清單」新增物品")
            return 0

        self._client.apply(cfg)
        started = time.time()
        self._log("info", f"── 掃描開始（{len(items)} 個物品）──")
        self._bridge.post("scan_start", total=len(items))

        hits = 0
        for item in items:
            if self._stop.is_set():
                break
            if self._client.in_cooldown():  # 暫停期 → 直接中止本輪，不再打任何請求
                self._log(
                    "warn",
                    f"Steam {self._client.cooldown_label}中"
                    f"（剩 {self._client.cooldown_remaining} 秒），本輪中止",
                )
                self._post_cooldown()
                return hits
            hits += self._process_item(cfg, item)
            delay = random.uniform(cfg.crawler.delay_min_sec, cfg.crawler.delay_max_sec)
            if self._stop.wait(delay):
                break

        self._log("info", f"── 掃描結束（{time.time() - started:.1f} 秒）──")
        return hits

    def _post_cooldown(self) -> None:
        self._bridge.post(
            "cooldown",
            seconds=self._client.cooldown_remaining,
            label=self._client.cooldown_label,
        )

    def _process_item(self, cfg: AppConfig, item: ItemEntry) -> int:
        label = item.display

        # 註：原本這裡先用 market/search/render 做「最低價預檢」以省請求，
        # 但實測該端點的 sell_price 與列表頁價格單位不一致（回傳約 124.78，
        # 列表頁同一件商品顯示 NT$4,032），且 currency 參數被 Steam 忽略。
        # 若拿它跟價格上限比較，會在使用者設定低價上限時整批靜默漏報，
        # 因此已移除；改以實際抓到的掛單計算本輪最低價。

        # ① 詳細爬取
        try:
            listings, truncated = self._scrape(cfg, item)
        except SteamCooldownError:
            raise
        except SteamError as exc:
            self._log("error", f"{label}｜爬取失敗：{exc}")
            self._bridge.post("item_done", item_id=item.id, hits=0, total=0, error=str(exc))
            return 0

        if not listings:
            self._log("warn", f"{label}｜取得 0 筆掛單")
            self._bridge.post("item_done", item_id=item.id, hits=0, total=0, empty=True)
            return 0

        # ② 條件篩選（每個物品用自己的條件）
        detected = self._detect_slot_count(listings)
        matched: List[Tuple[Listing, object]] = []
        for listing in listings:
            result = evaluate_listing(listing, item.criteria)
            if result.matched:
                matched.append((listing, result))
            elif cfg.crawler.verbose:
                self._log(
                    "info", f"    {listing.summary()}｜{result.reason_text()}"
                )

        # 實際格數與設定不符時提示；自動模式下把偵測結果回報給 UI
        self._report_slot_count(item, detected)

        cheapest = min(listings, key=lambda x: x.price_ntd)
        dearest = max(listings, key=lambda x: x.price_ntd)
        note = "（已達分頁上限，結果可能不完整）" if truncated else ""
        price_hint = (
            f"價格 {cheapest.price_text}~{dearest.price_text}"
            if dearest.price_ntd > cheapest.price_ntd
            else f"價格 {cheapest.price_text}"
        )
        slot_hint = f"· {detected} 格" if detected else "· 星格解析失敗"
        crit = item.criteria
        crit_desc = (
            f"{'不限價' if crit.unlimited_price else f'≤ {crit.price_summary}'}"
            f" · {item.slot_count_text}"
        )
        self._log(
            "info",
            f"{label}｜取得 {len(listings)} 筆（{price_hint}{slot_hint}）"
            f"，條件 {crit_desc}，符合 {len(matched)} 筆{note}",
        )

        if not matched:
            self._bridge.post("item_done", item_id=item.id, hits=0, total=len(listings))
            return 0

        # ③ 通知：相同序號且同價略過；同序號改價時重新通知。
        # 先以 peek 判斷，通知確定送達才寫入去重紀錄；Telegram 失敗的掛單下一輪重試。
        notified = 0
        baseline_added = False
        for listing, result in matched:
            state, old_price = self._dedupe.peek(
                item.id, listing.listing_number, listing.price_ntd
            )
            if state == "baseline":
                self._dedupe.observe(item.id, listing.listing_number, listing.price_ntd)
                self._log(
                    "info",
                    f"    ↷ {listing.summary()}｜舊紀錄建立價格基準，略過",
                )
                baseline_added = True
                continue
            if state == "same":
                self._log("info", f"    ↷ {listing.summary()}｜符合條件且價格未變，略過")
                continue
            price_change = ""
            if state == "changed":
                price_change = f"｜價格變動 NT${old_price:,.2f} → {listing.price_text}"
            self._log(
                "hit",
                f"★ 命中 {label}｜{listing.summary()}{price_change}｜{result.reason_text()}",
            )
            delivered = self._notify(cfg, item, listing, state == "changed", old_price)
            if delivered:
                self._dedupe.observe(item.id, listing.listing_number, listing.price_ntd)
                self._save_notified()
                baseline_added = False  # 已一併存檔
            notified += 1
        if baseline_added:
            self._save_notified()

        self._bridge.post(
            "item_done", item_id=item.id, hits=notified, total=len(listings)
        )
        return notified

    @staticmethod
    def _detect_slot_count(listings: List[Listing]) -> int:
        """本頁實際出現的星格格數（取最常見者）。"""
        counts: Dict[int, int] = {}
        for listing in listings:
            if listing.slots:
                counts[len(listing.slots)] = counts.get(len(listing.slots), 0) + 1
        if not counts:
            return 0
        return max(counts.items(), key=lambda kv: kv[1])[0]

    def _report_slot_count(self, item: ItemEntry, detected: int) -> None:
        """把實際格數送到 UI；與設定不符時給警告。

        格數是使用者手動指定的，這裡只負責把「設定 vs 實際」的落差喊出來，
        不會把偵測結果寫回條件。實際比對一律以 ``criteria.slot_count`` 為準。
        """
        if not detected:
            return
        self._bridge.post("slots_detected", item_id=item.id, detected=detected)
        if detected == item.criteria.slot_count:
            return
        self._log(
            "warn",
            f"{item.display}｜條件設為 {item.criteria.slot_count} 格，但實際掛單是 {detected} 格，"
            f"將不會有任何命中（可在條件頁改為另一個格數）",
        )

    def _notify(
        self, cfg: AppConfig, item: ItemEntry, listing: Listing,
        price_changed: bool = False, old_price: Optional[float] = None,
    ) -> bool:
        """發送通知；回傳 False 代表 Telegram 未送達，呼叫端不可寫入去重紀錄。"""
        title = f"💰 {item.display} 價格變動！" if price_changed else f"🎯 {item.display} 新上架！"
        price_note = (
            f"價格變動: NT${old_price:,.2f} → {listing.price_text}\n"
            if price_changed and old_price is not None else ""
        )
        message = (
            f"星格: {listing.slots_text}\n"
            f"{price_note}價格: {listing.price_text}\n"
            f"序號: {listing.listing_number or '?'}\n"
            f"伺服器: {listing.available_server or '?'}\n{listing.url}"
        )
        # 同一筆掛單（同價）因 Telegram 失敗而重試時，不重複跳桌面通知與閃爍
        toast_key = (item.id, listing.listing_number, listing.price_ntd)
        if toast_key not in self._toasted:
            if cfg.desktop_notify:
                # 桌面通知會建立 Win32 視窗，交回主執行緒執行較安全
                self._bridge.post("toast", title=title, message=message)
            # 工作列閃爍與桌面通知無關，一律通知；要不要閃由 UI 端開關決定
            self._bridge.post("attention")

        if cfg.telegram.usable:
            ok = self._notifier.send_telegram(
                cfg.telegram.token,
                cfg.telegram.chat_id,
                format_telegram_message(item, listing, old_price if price_changed else None),
            )
            self._log(
                "sent" if ok else "error",
                f"    ↪ Telegram {'已通知' if ok else '通知失敗，下一輪掃描會重試'}"
                f"：{listing.listing_number}",
            )
            if not ok:
                self._toasted.add(toast_key)
                return False
        else:
            self._log("info", "    ↪ Telegram 未啟用或設定不完整，略過")

        self._toasted.discard(toast_key)
        return True

    def _save_notified(self) -> None:
        self._store.save_notified(self._dedupe.to_dict())

    # ── 分頁爬取 ────────────────────────────────────────────────
    def _scrape(self, cfg: AppConfig, item: ItemEntry) -> Tuple[List[Listing], bool]:
        listings: List[Listing] = []
        seen: set = set()
        total = 0
        start = 0
        empty_streak = 0
        truncated = False

        for page in range(cfg.crawler.max_pages):
            if self._stop.is_set():
                break

            html = self._client.get_text(listing_ssr_url(item.hash_name, start=start))
            try:
                result = parse_ssr_page(html, item.hash_name)
            except SSRParseError as exc:
                result, fallback_error = self._fallback_json(item, start)
                if result is None:
                    self._log(
                        "warn",
                        f"{item.display}｜SSR 頁面解析失敗：{exc}；"
                        f"JSON 備援失敗：{fallback_error}",
                    )
                    break

            if result.total_count:
                total = max(total, result.total_count)

            fresh = []
            for listing in result.listings:
                if listing.listing_number and listing.listing_number in seen:
                    continue
                if listing.listing_number:
                    seen.add(listing.listing_number)
                fresh.append(listing)
            listings.extend(fresh)
            empty_streak = 0 if fresh else empty_streak + 1

            if total and start + PAGE_SIZE >= total:
                break
            if not result.listings or empty_streak >= 2:
                break
            if self._beyond_price_cap(item, result.listings):
                self._log(
                    "info",
                    f"{item.display}｜第 {page + 1} 頁最低價已超過上限，後續頁面略過",
                )
                break
            if page + 1 >= cfg.crawler.max_pages:
                truncated = total > len(listings)
                break

            start += PAGE_SIZE
            delay = random.uniform(cfg.crawler.delay_min_sec, cfg.crawler.delay_max_sec)
            if self._stop.wait(delay):
                break

        return listings, truncated

    @staticmethod
    def _beyond_price_cap(item: ItemEntry, listings: List[Listing]) -> bool:
        """整頁最低價已明顯高於價格上限時，後續頁面不可能命中。"""
        if item.criteria.unlimited_price:
            return False
        prices = [listing.price_ntd for listing in listings if listing.price_ntd > 0]
        return bool(prices) and min(prices) > item.criteria.max_price_ntd * EARLY_STOP_MARGIN

    def _fallback_json(self, item: ItemEntry, start: int) -> Tuple[Optional[PageResult], str]:
        """嘗試舊版 JSON 端點，並回傳失敗原因以利判斷 Steam 的實際回應。"""
        try:
            payload = self._client.get_json(listing_page_url(item.hash_name, start=start))
        except SteamCooldownError:
            raise
        except SteamError as exc:
            return None, str(exc)
        if not isinstance(payload, dict):
            return None, "回應不是 JSON 物件"
        if not (payload.get("assets") or payload.get("listinginfo")):
            return None, "回應缺少 assets/listinginfo（可能被 Steam 驗證、限流或改版）"
        try:
            result = parse_listings_json(payload, item.hash_name)
        except Exception as exc:
            return None, f"JSON 掛單資料解析失敗：{exc}"
        if not result.listings:
            return None, "JSON 回應沒有可解析的掛單"
        return result, ""

    # ── 日誌 ────────────────────────────────────────────────────
    def _log(self, level: str, text: str) -> None:
        self._bridge.post("log", level=level, text=text)
        if self._file_log is not None:
            try:
                self._file_log(f"[{level}] {text}")
            except Exception:
                pass
