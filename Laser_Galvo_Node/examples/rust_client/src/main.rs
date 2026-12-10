use std::env;
use std::net::UdpSocket;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

fn env_or(name: &str, fallback: &str) -> String {
    env::var(name)
        .ok()
        .filter(|value| !value.is_empty())
        .unwrap_or_else(|| fallback.to_string())
}

fn laser_from_env() -> bool {
    match env::var("GALVO_LASER") {
        Ok(value) if value == "off" || value == "false" || value == "0" => false,
        _ => true,
    }
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let host = env_or("GALVO_HOST", "rp4");
    let port = env_or("GALVO_PORT", "9001");

    let offset_ns: i64 = env_or("GALVO_CLOCK_ADJUST_NS", "0")
        .parse()
        .unwrap_or(0);

    let sent_ns = SystemTime::now().duration_since(UNIX_EPOCH)?.as_nanos() as i64 + offset_ns;
    let laser = laser_from_env();

    let target_json = format!(
        r#"{{"x":0.0,"y":0.0,"laser":{laser},"epoch":1,"sent_ns":{sent_ns}}}"#
    );

    let socket = UdpSocket::bind("0.0.0.0:0")?;
    let addr = format!("{host}:{port}");
    socket.send_to(target_json.as_bytes(), addr.as_str())?;
    socket.set_read_timeout(Some(Duration::from_millis(1000)))?;

    let mut buf = [0u8; 4096];
    let len = socket.recv(&mut buf)?;
    println!("{}", String::from_utf8_lossy(&buf[..len]));

    Ok(())
}
