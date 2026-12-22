"""Owned test-PKI multi-connection PG proxy; withhold only floor CAS COMMIT result.

Inspector clock and separate recorder sessions can connect simultaneously.
TLS and actual server commit are real; this is not a simulated SQL error.
"""
import socket
import ssl
import threading


class FloorCommitLoss:
    """Make the commit acknowledgement ambiguous in the owned Pod checkpoint-floor
    update experiment.

    The harness observes the client result and reads persistent state separately, since
    a failed reply alone cannot establish whether the database committed.
    """
    def __init__(self, private, address, statement):
        self.statement=statement.encode()
        self.private, self.address = private, address
        self.connections, self.workers, self.errors = [], [], []
        self.committed, self.stopping = threading.Event(), threading.Event()
        self.listener = socket.socket(); self.listener.bind(('127.0.0.1', 0)); self.listener.listen(4); self.listener.settimeout(.2)
        self.port = self.listener.getsockname()[1]
        self.thread = threading.Thread(target=self.serve, daemon=True); self.thread.start()

    @staticmethod
    def exact(connection, size):
        data = b''
        while len(data) < size:
            chunk = connection.recv(size - len(data))
            if not chunk:
                raise EOFError()
            data += chunk
        return data

    def serve(self):
        while not self.stopping.is_set():
            try:
                raw, _ = self.listener.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            worker = threading.Thread(target=self.session, args=(raw,), daemon=True); self.workers.append(worker); worker.start()

    def session(self, raw):
        connections = []
        try:
            raw.settimeout(30); assert self.exact(raw, 8) == bytes.fromhex('0000000804d2162f'); raw.sendall(b'S')
            p = self.private
            server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); server.load_cert_chain(str(p/'database.pem'), str(p/'database.key'))
            server.load_verify_locations(str(p/'ca.pem')); server.verify_mode = ssl.CERT_REQUIRED
            front = server.wrap_socket(raw, server_side=True); connections.append(front)
            back_raw = socket.create_connection((self.address, 5432), timeout=30); back_raw.sendall(bytes.fromhex('0000000804d2162f')); assert self.exact(back_raw, 1) == b'S'
            client = ssl.create_default_context(cafile=str(p/'ca.pem')); client.load_cert_chain(str(p/'db-client.pem'), str(p/'db-client.key'))
            back = client.wrap_socket(back_raw, server_hostname='floor.fixture.test'); connections.append(back); self.connections.extend(connections)
            size = self.exact(front, 4); back.sendall(size + self.exact(front, int.from_bytes(size, 'big')-4))
            armed, commit = threading.Event(), threading.Event()
            def forward():
                try:
                    while True:
                        head = self.exact(front, 5); payload = self.exact(front, int.from_bytes(head[1:], 'big')-4)
                        if head[:1] in (b'Q', b'P') and self.statement in payload:
                            armed.set()
                        if armed.is_set() and head[:1] == b'Q' and payload.rstrip(b'\x00').strip().lower() == b'commit':
                            commit.set()
                        back.sendall(head + payload)
                except (OSError, EOFError):
                    pass
            threading.Thread(target=forward, daemon=True).start()
            while True:
                head = self.exact(back, 5); payload = self.exact(back, int.from_bytes(head[1:], 'big')-4)
                if commit.is_set() and head[:1] == b'C' and payload == b'COMMIT\x00':
                    self.committed.set(); break
                front.sendall(head + payload)
        except (EOFError, OSError):
            pass
        except Exception as error:
            self.errors.append(str(error))
        finally:
            for connection in connections:
                try:
                    connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                connection.close()

    def close(self):
        self.stopping.set(); self.listener.close()
        for connection in self.connections:
            try:
                connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            connection.close()
        self.thread.join(2)
        for worker in self.workers:
            worker.join(2)
