"""Actual owned-PKI PostgreSQL proxy: lose one committed reply, then pass through.

Every session uses explicit fixture client/server mTLS and real backend COMMIT.
Only protocol tags/connection counts are observed; credentials/bodies are not
recorded. This is a test fault, never a runtime retry or authority service.
"""
import socket
import ssl
import threading

class OnceCommitLoss:
 """Make the commit acknowledgement ambiguous in the owned trust-state cycle experiment.

 The harness observes the client result and reads persistent state separately, since a
 failed reply alone cannot establish whether the database committed.
 """
 def __init__(self,private,address,port,server_name,statement):
  self.private,self.address,self.backend_port,self.server_name=private,address,port,server_name;self.statement=statement.encode();self.connections=[];self.workers=[];self.errors=[];self.accepted=0;self.sql_sessions=0;self.cancel_requests=0;self.lock=threading.Lock();self.committed=threading.Event();self.stopping=threading.Event();self.listener=socket.socket();self.listener.bind(('127.0.0.1',0));self.listener.listen(8);self.listener.settimeout(.2);self.port=self.listener.getsockname()[1];self.thread=threading.Thread(target=self.serve,daemon=True);self.thread.start()
 @staticmethod
 def exact(connection,size):
  data=b''
  while len(data)<size:
   chunk=connection.recv(size-len(data))
   if not chunk:raise EOFError()
   data+=chunk
  return data
 def serve(self):
  while not self.stopping.is_set():
   try:raw,_=self.listener.accept()
   except socket.timeout:continue
   except OSError:return
   with self.lock:self.accepted+=1
   worker=threading.Thread(target=self.session,args=(raw,),daemon=True);self.workers.append(worker);worker.start()
 def session(self,raw):
  connections=[]
  try:
   raw.settimeout(15);assert self.exact(raw,8)==bytes.fromhex('0000000804d2162f');raw.sendall(b'S');p=self.private;server=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);server.minimum_version=ssl.TLSVersion.TLSv1_3;server.load_cert_chain(p/'database.pem',p/'database.key');server.load_verify_locations(p/'ca.pem');server.verify_mode=ssl.CERT_REQUIRED;front=server.wrap_socket(raw,server_side=True);connections.append(front)
   back_raw=socket.create_connection((self.address,self.backend_port),timeout=15);back_raw.sendall(bytes.fromhex('0000000804d2162f'));assert self.exact(back_raw,1)==b'S';client=ssl.create_default_context(cafile=str(p/'ca.pem'));client.load_cert_chain(p/'db-client.pem',p/'db-client.key');back=client.wrap_socket(back_raw,server_hostname=self.server_name);connections.append(back);self.connections.extend(connections)
   size=self.exact(front,4);startup=self.exact(front,int.from_bytes(size,'big')-4)
   # pgx can open a TLS cancellation connection while closing a broken SQL
   # connection. Count only PostgreSQL startup frames as new SQL sessions.
   code=int.from_bytes(startup[:4],'big')
   with self.lock:
    if code==80877102:self.cancel_requests+=1
    elif code>>16==3:self.sql_sessions+=1
   back.sendall(size+startup);armed,commit=threading.Event(),threading.Event()
   def forward():
    try:
     while True:
      head=self.exact(front,5);payload=self.exact(front,int.from_bytes(head[1:],'big')-4)
      if head[:1]in(b'Q',b'P')and self.statement in payload:armed.set()
      if armed.is_set()and head[:1]==b'Q'and payload.rstrip(b'\x00').strip().lower()==b'commit':commit.set()
      back.sendall(head+payload)
    except(OSError,EOFError):pass
   threading.Thread(target=forward,daemon=True).start()
   while True:
    head=self.exact(back,5);payload=self.exact(back,int.from_bytes(head[1:],'big')-4)
    if commit.is_set()and head[:1]==b'C'and payload==b'COMMIT\x00':
     with self.lock:
      drop=not self.committed.is_set()
      if drop:self.committed.set()
     if drop:break
    front.sendall(head+payload)
  except(EOFError,OSError):pass
  except Exception as error:self.errors.append(str(error))
  finally:
   for connection in connections:
    try:connection.shutdown(socket.SHUT_RDWR)
    except OSError:pass
    connection.close()
   raw.close()
 def close(self):
  self.stopping.set();self.listener.close()
  for connection in self.connections:
   try:connection.shutdown(socket.SHUT_RDWR)
   except OSError:pass
   connection.close()
  self.thread.join(2)
  for worker in self.workers:worker.join(2)
