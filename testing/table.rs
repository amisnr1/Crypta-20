use std::io::{self, Write};

fn main() {
    print!("What is your name? ");
    io::stdout().flush().unwrap();

    let mut name = String::new();
    io::stdin().read_line(&mut name).unwrap();

    println!("Hello, {}! This is Rust.", name.trim());
    for i in 1..=5 {
        println!("{i} x 9 = {}", i * 9);
    }
}
