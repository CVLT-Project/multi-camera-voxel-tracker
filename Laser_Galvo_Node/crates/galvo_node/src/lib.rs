pub mod clock;
pub mod estop;
pub mod model;
pub mod monitor;
pub mod node;
pub mod protocol;
pub mod safety;
pub mod sim;
pub mod transport;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum NodeMode {
    Bench,
    System,
}
