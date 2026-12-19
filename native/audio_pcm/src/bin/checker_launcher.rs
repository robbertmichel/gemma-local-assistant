//! Assessment-only Rust boundary over the same pinned whisper.cpp executable.
//! This is not a Rust implementation of Whisper inference.
use std::os::unix::process::CommandExt;
use std::process::Command;

fn main() {
    let mut args = std::env::args_os().skip(1);
    let Some(binary) = args.next() else {
        eprintln!("Supply an existing whisper.cpp executable and arguments");
        std::process::exit(2);
    };
    // Replace this process: no second resident model or supervising interpreter.
    let error = Command::new(binary).args(args).exec();
    eprintln!("Native checker could not start: {error}");
    std::process::exit(1);
}
