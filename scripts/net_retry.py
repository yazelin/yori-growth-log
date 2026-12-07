"""網路呼叫的退避重試：碰到 429、5xx、連不上，先等一下再打同一個服務，不要立刻換備用。

2026-12-07 那次 llmshare 連續回 429 約三分鐘，舊程式每次馬上換 gemini-web 寫稿、審稿失敗直接算退稿，
三輪語氣閘門全被吃掉。11-27 是產圖服務 DNS 一時查不到、11-29 是 503，都是等一下就好的錯。

每次等待照 DELAYS（有 Retry-After 就取較大者，最多 300 秒）。整支程式共用一份等待額度 BUDGET 秒，
用完就不再等、直接把錯丟出去，讓呼叫端照原本的方式處理（換備用、記失敗）。
"""
import json, socket, sys, time, urllib.error, urllib.request

RETRY_CODES = {429, 500, 502, 503, 504}
DELAYS = (20, 40, 80, 160)          # 單次呼叫最多等約 5 分鐘
BUDGET = 20 * 60                    # 整支程式最多花 20 分鐘在等待
_spent = [0.0]


def retryable(e):
    if isinstance(e, urllib.error.HTTPError):
        return e.code in RETRY_CODES
    return isinstance(e, (urllib.error.URLError, TimeoutError, socket.timeout, ConnectionError))


def _retry_after(e):
    try:
        return min(float(e.headers.get("Retry-After")), 300)
    except Exception:
        return 0


def urlopen_retry(req, timeout, delays=DELAYS, opener=None, sleep=None, label=""):
    """跟 urllib.request.urlopen 一樣回傳回應；可重試的錯先照 delays 等，額度用完才丟出。"""
    opener = opener or urllib.request.urlopen
    sleep = sleep or time.sleep
    for i in range(len(delays) + 1):
        try:
            return opener(req, timeout=timeout)
        except Exception as e:
            if not retryable(e) or i == len(delays):
                raise
            wait = max(delays[i], _retry_after(e) if isinstance(e, urllib.error.HTTPError) else 0)
            if _spent[0] + wait > BUDGET:
                print(f"{label or '網路呼叫'}：等待額度用完，不再重試（{e}）", file=sys.stderr)
                raise
            print(f"{label or '網路呼叫'}：{e}，{wait:.0f} 秒後重試同一個服務", file=sys.stderr)
            _spent[0] += wait
            sleep(wait)


def load_json(req, timeout, **kw):
    return json.load(urlopen_retry(req, timeout, **kw))
