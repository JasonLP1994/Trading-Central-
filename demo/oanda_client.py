"""Talk to an OANDA PRACTICE account. There is no setting, option or variable for a real-money address."""
import json
import ssl
import urllib.error
import urllib.parse
import urllib.request

from bot.config import SafetyError

PRACTICE = "https://api-fxpractice.oanda.com"


class Unreachable(Exception):
    """No clear answer. The request may or may not have been carried out."""


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """Never carry the key to another address."""
    def redirect_request(self, *args):
        return None


class Client:
    def __init__(self, key):
        if not key or not all(c.isascii() and (c.isalnum() or c == "-") for c in key):
            raise SafetyError("that does not look like an OANDA key")
        self._key, self.account = key, None
        self._opener = urllib.request.build_opener(_NoRedirects)

    def _call(self, method, path, query=None, body=None):
        url = f"{PRACTICE}/v3/{path}" + (f"?{urllib.parse.urlencode(query)}" if query else "")
        request = urllib.request.Request(url, json.dumps(body).encode() if body else None, method=method)
        request.add_header("Authorization", f"Bearer {self._key}")
        request.add_header("Content-Type", "application/json")
        request.add_header("Accept-Datetime-Format", "UNIX")
        try:
            with self._opener.open(request, timeout=20) as reply:
                return json.loads(reply.read())
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise SafetyError("OANDA did not accept the key. Use a key from your DEMO account.") from None
            if e.code >= 500 or e.code == 429:
                raise Unreachable(f"OANDA error {e.code}") from None
            try:
                why = json.loads(e.read()).get("errorMessage", "")
            except ValueError:
                why = ""
            raise SafetyError(f"OANDA refused the request ({e.code}). {why}") from None
        except (OSError, ValueError) as e:
            if isinstance(getattr(e, "reason", None), ssl.SSLCertVerificationError):
                raise SafetyError("Python cannot check OANDA's certificate. In Applications, open the Python folder "
                                  "and double-click 'Install Certificates.command', then try again.") from None
            raise Unreachable(f"no clear answer from OANDA ({type(e).__name__})") from None

    def _mine(self, path):
        if not self.account:
            raise SafetyError("no account chosen")
        return f"accounts/{urllib.parse.quote(self.account, safe='')}/{path}"

    def accounts(self):
        """Accounts this key can use. MetaTrader accounts are left out: OANDA says not to label their trades."""
        return [a["id"] for a in self._call("GET", "accounts")["accounts"] if not a.get("mt4AccountID")]

    def summary(self):
        return self._call("GET", self._mine("summary"))["account"]

    def instrument(self, name):
        found = self._call("GET", self._mine("instruments"), {"instruments": name})["instruments"]
        if len(found) != 1 or found[0]["name"] != name:
            raise SafetyError(f"this account does not offer {name}")
        return found[0]

    def candles(self, name, start, size="M5"):
        data = self._call("GET", f"instruments/{name}/candles",
                          {"price": "MBA", "granularity": size, "from": int(start.timestamp()), "count": 5000})
        if (data["instrument"], data["granularity"]) != (name, size):
            raise SafetyError("OANDA sent prices for something else")
        return data["candles"]

    def price(self, name):
        return self._call("GET", self._mine("pricing"), {"instruments": name, "includeHomeConversions": "true"})

    def trades(self):
        return self._call("GET", self._mine("trades"), {"state": "ALL", "count": 500})["trades"]

    def trade(self, trade_id):
        return self._call("GET", self._mine(f"trades/{int(trade_id)}"))["trade"]

    def order(self, order):
        return self._call("POST", self._mine("orders"), body={"order": order})

    def close(self, trade_id):
        return self._call("PUT", self._mine(f"trades/{int(trade_id)}/close"), body={"units": "ALL"})
