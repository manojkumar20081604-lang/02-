import readline from 'node:readline/promises';
import { stdin, stdout } from 'node:process';
import type { AgentRunner } from '../agent/agent.js';

export function startCli(agent: AgentRunner): void {
  const rl = readline.createInterface({ input: stdin, output: stdout });

  console.log('Dexter CLI ready. Type "exit" to quit.\n');

  void (async () => {
    while (true) {
      const text = (await rl.question('you> ')).trim();
      if (!text) {
        continue;
      }
      if (text === 'exit' || text === 'quit') {
        break;
      }

      try {
        const answer = await agent('cli', text);
        console.log(`\ndexter> ${answer}\n`);
      } catch (error) {
        console.error(`\n[error] ${error instanceof Error ? error.message : String(error)}\n`);
      }
    }

    rl.close();
  })();
}
