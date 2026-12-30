const readline = require("readline");

const rl = readline.createInterface({ input: process.stdin, output: process.stdout });

rl.question("What is your name? ", (name) => {
  console.log(`Hello, ${name}! This is JavaScript.`);
  for (let i = 1; i <= 5; i++) {
    console.log(`${i} x 7 = ${i * 7}`);
  }
  rl.close();
});
