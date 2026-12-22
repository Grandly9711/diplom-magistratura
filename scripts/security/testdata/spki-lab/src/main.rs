//! One local mTLS transaction. The harness gives us an already accepted
//! loopback TCP socket on stdin after the fixed SOCKS5 negotiation.
//! Stdout is a separate pipe for server observations.
use openssl::ssl::{
    ErrorCode, HandshakeError, SslAcceptor, SslFiletype, SslMethod, SslVerifyMode, SslVersion,
};
use std::error::Error;
use std::io::{self, Write};
use std::net::TcpStream;
use std::os::fd::AsFd;
use std::path::Path;
use std::time::Duration;

const BODY: &str = r#"{"probe":"spki"}"#;
const HEADER_LIMIT: usize = 8192;

/// Server-side observations for one accepted local connection. The harness
/// measures TCP accepts and SOCKS CONNECT messages before passing the socket
/// here, so either of those counters may be positive when both HTTP counts are zero.
#[derive(Default)]
struct Observations {
    /// Decrypted application bytes read from the client, including partial headers.
    http_bytes: usize,
    /// Complete, bodyless GET requests for the exact fixture path.
    gets: usize,
    /// Classified handshake failure when OpenSSL reports one to this server.
    tls_reason: Option<&'static str>,
}

/// Consume complete HTTP headers from the decrypted stream. A request can span
/// several TLS reads, and one read can contain several requests. Count a GET only
/// after its path, framing and absence of a body have been checked.
fn count_requests(
    pending: &mut Vec<u8>,
    path: &str,
    obs: &mut Observations,
) -> Result<(), Box<dyn Error>> {
    while let Some(end) = pending.windows(4).position(|w| w == b"\r\n\r\n") {
        if end + 4 > HEADER_LIMIT {
            return Err("HTTP header exceeded fixture limit".into());
        }
        let mut lines = std::str::from_utf8(&pending[..end])?.split("\r\n");
        if lines.next() != Some(&format!("GET {path} HTTP/1.1")) {
            return Err("unexpected application request reached the server".into());
        }
        for header in lines {
            let (name, value) = header.split_once(':').ok_or("expected an HTTP header")?;
            if name.eq_ignore_ascii_case("transfer-encoding")
                || (name.eq_ignore_ascii_case("content-length") && value.trim() != "0")
            {
                return Err("expected a bodyless fixture GET".into());
            }
        }
        obs.gets += 1;
        pending.drain(..end + 4);
    }
    if pending.len() > HEADER_LIMIT {
        return Err("HTTP header exceeded fixture limit".into());
    }
    Ok(())
}

/// Run the TLS 1.3 server on the loopback socket supplied by the harness. Require a
/// client certificate issued by the fixture CA and return the last observed protocol
/// stage. The caller retains the counters even when a protocol error interrupts a run.
fn serve(
    pki: &Path,
    cert: &str,
    path: &str,
    obs: &mut Observations,
) -> Result<&'static str, Box<dyn Error>> {
    let mut builder = SslAcceptor::mozilla_intermediate_v5(SslMethod::tls_server())?;
    builder.set_min_proto_version(Some(SslVersion::TLS1_3))?;
    builder.set_max_proto_version(Some(SslVersion::TLS1_3))?;
    builder.set_ca_file(pki.join("ca.pem"))?;
    builder.set_certificate_file(pki.join(format!("{cert}.pem")), SslFiletype::PEM)?;
    builder.set_private_key_file(pki.join(format!("{cert}.key")), SslFiletype::PEM)?;
    builder.check_private_key()?;
    builder.set_verify(SslVerifyMode::PEER | SslVerifyMode::FAIL_IF_NO_PEER_CERT);

    let fd = io::stdin().as_fd().try_clone_to_owned()?;
    let tcp = TcpStream::from(fd);
    if !tcp.peer_addr()?.ip().is_loopback() {
        return Err("a loopback peer is required".into());
    }
    // The harness enforces its ten-second deadline across all phases.
    // Also bound I/O when the server is invoked on its own.
    tcp.set_read_timeout(Some(Duration::from_secs(15)))?;
    tcp.set_write_timeout(Some(Duration::from_secs(15)))?;
    let mut tls = match builder.build().accept(tcp) {
        Ok(stream) => stream,
        Err(HandshakeError::Failure(mid)) => {
            let reason = mid
                .error()
                .ssl_error()
                .and_then(|stack| stack.errors().last())
                .filter(|e| e.library() == Some("SSL routines"))
                .and_then(|e| e.reason());
            obs.tls_reason = Some(match reason {
                Some("peer did not return a certificate") => "client_certificate_missing",
                Some("unsupported protocol" | "version too low") => "protocol_version",
                _ => "other",
            });
            if let Some(err) = mid.error().io_error() {
                if !matches!(
                    err.kind(),
                    io::ErrorKind::ConnectionReset
                        | io::ErrorKind::BrokenPipe
                        | io::ErrorKind::UnexpectedEof
                ) {
                    return Err(format!("TLS I/O error: {err}").into());
                }
            }
            return Ok("tls_refused");
        }
        Err(err) => return Err(format!("TLS setup: {err}").into()),
    };
    let mut header = Vec::new();
    let mut block = [0_u8; 1024];
    let mut replied = false;
    loop {
        let count = match tls.ssl_read(&mut block) {
            Ok(n) => n,
            Err(err) => {
                if replied
                    && header.is_empty()
                    && err.io_error().is_some_and(|cause| {
                        matches!(
                            cause.kind(),
                            io::ErrorKind::TimedOut | io::ErrorKind::WouldBlock
                        )
                    })
                {
                    return Ok("http");
                }
                // A client may close after inspecting the server certificate.
                // Socket timeouts or internal failures invalidate the trial.
                let closed = match err.io_error() {
                    Some(cause) => matches!(
                        cause.kind(),
                        io::ErrorKind::ConnectionReset
                            | io::ErrorKind::BrokenPipe
                            | io::ErrorKind::UnexpectedEof
                    ),
                    None => matches!(
                        err.code(),
                        ErrorCode::ZERO_RETURN | ErrorCode::SSL | ErrorCode::SYSCALL
                    ),
                };
                if !closed {
                    return Err(err.into());
                }
                0
            }
        };
        if count == 0 {
            if header.is_empty() {
                return Ok(if replied { "http" } else { "tls_closed" });
            }
            return Err("incomplete HTTP request".into());
        }
        obs.http_bytes += count;
        header.extend_from_slice(&block[..count]);
        count_requests(&mut header, path, obs)?;
        if obs.gets > 0 && !replied {
            write!(tls, "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}", BODY.len(), BODY)?;
            tls.flush()?;
            // The peer may read through EOF after the fixed-length reply.
            tls.get_ref()
                .set_read_timeout(Some(Duration::from_millis(250)))?;
            replied = true;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn counts_complete_gets_across_reads() {
        let get = b"GET /feed HTTP/1.1\r\nHost: fixture\r\n\r\n";
        for split in [0, 3, get.len()] {
            let mut obs = Observations::default();
            let mut pending = get.to_vec();
            pending.extend_from_slice(&get[..split]);
            count_requests(&mut pending, "/feed", &mut obs).unwrap();
            pending.extend_from_slice(&get[split..]);
            count_requests(&mut pending, "/feed", &mut obs).unwrap();
            assert_eq!(obs.gets, 2);
            assert!(pending.is_empty());
        }
        let mut obs = Observations::default();
        let mut framed = b"GET /feed HTTP/1.1\r\nContent-Length: 32\r\n\r\n".to_vec();
        framed.extend_from_slice(get);
        assert!(count_requests(&mut framed, "/feed", &mut obs).is_err());
        assert_eq!(obs.gets, 0);
    }
}

/// Select a fixture server identity and report the observed stage and counters on
/// stdout. Process failure remains distinguishable from an expected TLS refusal.
fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<String> = std::env::args().collect();
    if args.len() != 4 || !matches!(args[2].as_str(), "server-a" | "server-b") {
        return Err("usage: aprime-mtls-server PKI server-a|server-b PATH".into());
    }
    let mut obs = Observations::default();
    let result = serve(Path::new(&args[1]), &args[2], &args[3], &mut obs);
    let stage = result.as_ref().copied().unwrap_or("protocol_error");
    let reason = obs
        .tls_reason
        .map_or("null".to_owned(), |r| format!("\"{r}\""));
    println!(
        r#"{{"stage":"{stage}","tls_reason":{reason},"http_bytes":{},"gets":{}}}"#,
        obs.http_bytes, obs.gets
    );
    result.map(|_| ())
}
