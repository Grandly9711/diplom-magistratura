"""Owned TLS response faults, not the production feed implementation.

Uses the same explicit test server certificate and actual client-CA verification.
Only controlled public bytes are served; request journals contain no credentials.
"""
import gzip
import http.server
import ssl
import threading

class Responder:
 """Own an isolated TLS fixture that serves a chosen response variant for one
 trust-state stream.

 Keep a log of requests and a shutdown signal so each case can compare a client result
 with what the service observed.
 """
 def __init__(self,private,group,body,mode):
  self.requests=[];self.stop=threading.Event();owner=self
  class Handler(http.server.BaseHTTPRequestHandler):
   """Record the incoming path, HTTP method, host and TLS version.

   Return the response variant chosen by the test, including controlled redirects or
   encoded bodies, so delivery validation can be checked at the consumer.
   """
   protocol_version='HTTP/1.1'
   def log_message(self,*args):pass
   def do_GET(self):
    owner.requests.append(dict(path=self.path,host=self.headers.get('Host'),method='GET',tls=self.connection.version()))
    status=200;data=body;extra={}
    if mode=='status':status=202
    elif mode=='redirect' and self.path!='/redirected':status=302;extra['Location']='/redirected';data=b''
    elif mode=='not-modified':status=304;data=b''
    elif mode=='gzip':data=gzip.compress(body);extra['Content-Encoding']='gzip'
    elif mode=='oversized':data=b'x'*65537
    elif mode=='slow':owner.stop.wait(6)
    self.send_response(status);self.send_header('Content-Type','text/plain' if mode=='content-type' else 'application/json')
    for k,v in extra.items():self.send_header(k,v)
    self.send_header('Content-Length',str(len(data)+(100 if mode=='truncated' else 0)));self.send_header('Connection','close');self.end_headers()
    try:self.wfile.write(data);self.wfile.flush()
    except (BrokenPipeError,ConnectionResetError,ssl.SSLError):pass
    self.close_connection=True
  self.server=http.server.HTTPServer(('127.0.0.1',0),Handler);self.port=self.server.server_port;ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.minimum_version=ssl.TLSVersion.TLSv1_3;ctx.load_cert_chain(private/('feed-'+group.lower()+'.pem'),private/('feed-'+group.lower()+'.key'));ctx.load_verify_locations(private/'feed-ca.pem');ctx.verify_mode=ssl.CERT_REQUIRED;ctx.options|=ssl.OP_NO_TICKET;self.server.socket=ctx.wrap_socket(self.server.socket,server_side=True);self.thread=threading.Thread(target=self.server.serve_forever,kwargs=dict(poll_interval=.05),daemon=True);self.thread.start()
 def close(self):self.stop.set();self.server.shutdown();self.server.server_close();self.thread.join(5)
