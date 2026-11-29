"""A stand-in for Telegram's bot API on the test machine (tests/vm/verify.sh, watch).

It answers every sendMessage with 200 and appends the message's text, every line of it on a line
of its own, to the file named as its argument. It listens on 127.0.0.1:8099 only, and only
for the test.

    python3 fake_telegram.py /root/telegram.log
"""

import http.server
import sys
import urllib.parse

LOG = sys.argv[1]


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):  # quiet: the messages go to LOG
        pass

    def do_POST(self):  # the name http.server asks for
        length = int(self.headers.get("Content-Length", 0))
        fields = urllib.parse.parse_qs(self.rfile.read(length).decode())
        with open(LOG, "a", encoding="utf-8") as log:
            log.write(fields.get("text", [""])[0].rstrip("\n") + "\n")
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")


http.server.HTTPServer(("127.0.0.1", 8099), Handler).serve_forever()
