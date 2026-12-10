use std::io::ErrorKind;
use std::net::{SocketAddr, ToSocketAddrs, UdpSocket};
use std::time::Duration;

use serde_json;

use crate::protocol::{GalvoStatus, Target};

pub fn parse_target_json(buf: &[u8]) -> Result<Target, String> {
    serde_json::from_slice::<Target>(buf).map_err(|e| format!("invalid target JSON: {e}"))
}

pub fn status_json(status: &GalvoStatus) -> Result<Vec<u8>, String> {
    serde_json::to_vec(status).map_err(|e| format!("status JSON failed: {e}"))
}

pub struct UdpProtocol {
    socket: UdpSocket,
}

impl UdpProtocol {
    pub fn bind(addr: &str) -> Result<Self, String> {
        let socket = UdpSocket::bind(addr).map_err(|e| format!("cannot bind {addr}: {e}"))?;
        Ok(Self { socket })
    }

    pub fn recv_target(&self) -> Result<(Target, SocketAddr), String> {
        let mut buf = [0u8; 4096];
        let (len, peer) = self
            .socket
            .recv_from(&mut buf)
            .map_err(|e| format!("UDP receive failed: {e}"))?;
        if len == 0 {
            return Err("empty UDP datagram".to_string());
        }
        let target = parse_target_json(&buf[..len])?;
        Ok((target, peer))
    }

    pub fn recv_target_or_timeout(
        &self,
        timeout: Duration,
    ) -> Result<Option<(Target, SocketAddr)>, String> {
        self.socket
            .set_read_timeout(Some(timeout))
            .map_err(|e| format!("UDP read timeout failed: {e}"))?;
        let mut buf = [0u8; 4096];
        match self.socket.recv_from(&mut buf) {
            Ok((0, _)) => Err("empty UDP datagram".to_string()),
            Ok((len, peer)) => Ok(Some((parse_target_json(&buf[..len])?, peer))),
            Err(e) if matches!(e.kind(), ErrorKind::TimedOut | ErrorKind::WouldBlock) => Ok(None),
            Err(e) => Err(format!("UDP receive failed: {e}")),
        }
    }

    pub fn send_status<S: ToSocketAddrs>(
        &self,
        status: &GalvoStatus,
        addr: S,
    ) -> Result<(), String> {
        let bytes = status_json(status)?;
        self.socket
            .send_to(&bytes, addr)
            .map_err(|e| format!("UDP status send failed: {e}"))?;
        Ok(())
    }

    pub fn local_addr(&self) -> Result<SocketAddr, String> {
        self.socket
            .local_addr()
            .map_err(|e| format!("cannot read local UDP address: {e}"))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn udp_transport_round_trips_a_target_and_status() {
        let protocol = UdpProtocol::bind("127.0.0.1:0").unwrap();
        let local = protocol.local_addr().unwrap();
        let target = Target {
            x: 0.5,
            y: -0.5,
            laser: true,
            epoch: 1,
            sent_ns: 10_000,
        };
        let json = serde_json::to_vec(&target).unwrap();
        std::net::UdpSocket::bind("127.0.0.1:0")
            .unwrap()
            .send_to(&json, local)
            .unwrap();

        let (received, peer) = protocol.recv_target().unwrap();
        assert_eq!(received, target);

        let status = GalvoStatus::nominal(20_000, received.epoch);
        protocol.send_status(&status, peer).unwrap();
    }

    #[test]
    fn recv_target_or_timeout_returns_none_on_timeout() {
        let protocol = UdpProtocol::bind("127.0.0.1:0").unwrap();
        let received = protocol
            .recv_target_or_timeout(Duration::from_millis(50))
            .unwrap();
        assert!(received.is_none());
    }

    #[test]
    fn empty_udp_datagram_is_rejected() {
        let protocol = UdpProtocol::bind("127.0.0.1:0").unwrap();
        let local = protocol.local_addr().unwrap();
        std::net::UdpSocket::bind("127.0.0.1:0")
            .unwrap()
            .send_to(&[], local)
            .unwrap();
        assert!(protocol.recv_target().is_err());
    }
}
