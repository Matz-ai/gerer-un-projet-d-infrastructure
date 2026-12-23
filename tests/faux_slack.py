"""Faux Slack local pour les tests : répond 500 pendant la panne, puis 200. Rien ne sort de la machine."""
import argparse
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def serveur(port=0, panne_s=0):
    fin_panne = time.time() + panne_s
    recus = []

    class Webhook(BaseHTTPRequestHandler):
        def do_POST(self):
            corps = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            en_panne = time.time() < fin_panne
            print(f"faux Slack : {'500 (panne)' if en_panne else '200'} {corps['text']}", flush=True)
            if not en_panne:
                recus.append(corps["text"])
            self.send_response(500 if en_panne else 200)
            self.end_headers()

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", port), Webhook)
    httpd.recus = recus
    return httpd


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--panne", type=int, default=0, help="secondes de panne au démarrage")
    args = parser.parse_args()
    serveur(args.port, args.panne).serve_forever()
