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

fn serve(pki: &Path, cert: &str, path: &str) -> Result<(), Box<dyn Error>> {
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
    tcp.set_read_timeout(Some(Duration::from_secs(5)))?;
    tcp.set_write_timeout(Some(Duration::from_secs(5)))?;
    let mut tls = match builder.build().accept(tcp) {
        Ok(stream) => stream,
        Err(HandshakeError::Failure(mid)) => {
            if let Some(err) = mid.error().io_error() {
                if !matches!(err.kind(), io::ErrorKind::ConnectionReset | io::ErrorKind::BrokenPipe | io::ErrorKind::UnexpectedEof) {
                    return Err(format!("TLS I/O error: {err}").into());
                }
            }
            println!(r#"{{"stage":"tls_refused","http_bytes":0,"gets":0}}"#);
            return Ok(());
        }
        Err(err) => return Err(format!("TLS setup: {err}").into()),
    };
    let mut header = Vec::new();
    let mut block = [0_u8; 1024];
    while !header.windows(4).any(|w| w == b"\r\n\r\n") {
        let count = match tls.ssl_read(&mut block) {
            Ok(n) => n,
            Err(err) => {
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
                println!(r#"{{"stage":"tls_closed","http_bytes":0,"gets":0}}"#);
                return Ok(());
            }
            return Err("incomplete HTTP request".into());
        }
        header.extend_from_slice(&block[..count]);
        if header.len() > HEADER_LIMIT {
            return Err("HTTP header exceeded fixture limit".into());
        }
    }
    let expected = format!("GET {path} HTTP/1.1\r\n");
    if !header.starts_with(expected.as_bytes()) {
        return Err("unexpected application request reached the server".into());
    }
    write!(tls, "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}", BODY.len(), BODY)?;
    tls.flush()?;
    println!(r#"{{"stage":"http","http_bytes":{},"gets":1}}"#, header.len());
    Ok(())
}

fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<String> = std::env::args().collect();
    if args.len() != 4 || !matches!(args[2].as_str(), "server-a" | "server-b") {
        return Err("usage: aprime-mtls-server PKI server-a|server-b PATH".into());
    }
    serve(Path::new(&args[1]), &args[2], &args[3])
}
